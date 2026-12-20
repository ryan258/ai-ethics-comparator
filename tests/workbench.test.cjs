const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function setup() {
    const listeners = {};
    const storage = new Map();
    const alert = {textContent: "Keep the action error", focus() { assert.fail("poll stole focus"); }};
    const document = {
        addEventListener(name, fn) { (listeners[name] ??= []).push(fn); },
        getElementById() { return alert; },
    };
    const context = vm.createContext({document, window: {}, sessionStorage: {
        setItem(key, value) { storage.set(key, value); }, getItem(key) { return storage.get(key); },
    }});
    function load(file) {
        vm.runInContext(fs.readFileSync(path.join(__dirname, "../static/js", file), "utf8"), context);
    }
    load("workbench.js");
    return {facets: context.window.ScenarioFacets, listeners, alert, document, load, context};
}

function makePanel() {
    const rows = Object.entries({dimensions: ["Duty", "Authority"], family: ["Fable", "Policy"]}).map(([facet, values]) => {
        const row = {dataset: {facet}, querySelectorAll(selector) {
            return selector === "input:checked" ? row.boxes.filter(b => b.checked) : row.boxes;
        }};
        row.boxes = values.map(value => {
            const count = {};
            return {value, count, checked: false, closest: name => name === "fieldset" ? row : {querySelector: () => count}};
        });
        return row;
    });
    return {rows, dataset: {facetTarget: "picker"}, querySelectorAll: selector =>
        selector.endsWith(" input") ? rows.flatMap(row => row.boxes) : rows};
}

test("facets combine alternatives, dimensions, search and saved selections", () => {
    const {facets} = setup();
    const panel = makePanel();
    const [dimension, family] = panel.rows;
    const items = [["Duty", "Fable"], ["Authority", "Fable"], ["Duty|Authority", "Policy"], ["Care", "Fable"]]
        .map(([dimensions, family]) => ({dataset: {dimensions, family}}));
    dimension.boxes.forEach(b => b.checked = true);
    family.boxes[0].checked = true;
    assert.deepEqual(facets.refresh(panel, items), items.slice(0, 2));
    assert.equal(family.boxes[1].count.textContent, 1);
    assert.deepEqual(facets.refresh(panel, items, item => item !== items[1]), [items[0]]);
    facets.persist(panel);
    const restored = makePanel();
    facets.restore(restored);
    assert.deepEqual(facets.refresh(restored, items), items.slice(0, 2));
});

test("bulk selection accounts for hidden selections and never truncates", () => {
    const {facets} = setup();
    const labels = Array.from({length: 11}, (_, i) => {
        const box = {checked: i === 0};
        return {hidden: i === 0, box, querySelector: () => box};
    });
    assert.match(facets.selectShown(labels, 1), /Limit 10/);
    assert.equal(labels.filter(l => l.box.checked).length, 1);
    assert.match(facets.selectShown(labels.slice(0, 6), 10), /Limit 5/);
    assert.equal(facets.selectShown(labels.slice(0, 5), 10), "");
    assert.equal(labels.filter(l => l.box.checked).length, 5);
});

test("separate poll failures leave the deliberate error alone and honor rate limits", () => {
    const {listeners, alert} = setup();
    const fail = listeners["htmx:responseError"][0];
    function card(status) {
        const live = {}, retry = {};
        const elt = {dataset: {}, matches: s => s.includes(".result-item"), closest: () => null,
            querySelector: s => s === "[data-poll-status]" ? live : retry};
        const detail = {elt, xhr: {status, responseText: '{"detail":"Unavailable"}'}};
        fail({detail});
        return {detail, live, retry};
    }
    const missing = card(404), busy = card(429), transient = card(503);
    assert.equal(missing.detail.elt.dataset.pollStopped, "true");
    assert.equal(missing.retry.hidden, false);
    assert.ok(Number(busy.detail.elt.dataset.retryAt) > Date.now());
    assert.equal(transient.detail.elt.dataset.pollStopped, undefined);
    listeners["htmx:afterRequest"][0]({detail: {...transient.detail, successful: true}});
    assert.match(missing.live.textContent, /paused/);
    assert.equal(alert.textContent, "Keep the action error");
});

test("preview survives browsing but changes to experimental inputs invalidate it", () => {
    const {document, load, context} = setup();
    const elements = {};
    let cleared = 0;
    function field(id) {
        return elements[id] ??= {value: "1", dataset: {}, handlers: {}, checked: true,
            addEventListener(type, fn) { this.handlers[type] = fn; },
            querySelector: () => ({}), querySelectorAll: () => [{value: "one", dataset: {title: "Scenario One"}}],
            replaceChildren() { if (id === "experimentPreview") cleared++; },
        };
    }
    document.getElementById = field;
    context.localStorage = {getItem: () => null};
    context.Option = class {};
    load("laboratory.js");
    const input = field("experiment-form").handlers.input;
    input({target: {closest: () => true}});
    input({target: {closest: () => null, dataset: {filterList: "paradoxSelect"}}});
    input({target: {closest: () => null, dataset: {modelFilter: ""}}});
    assert.equal(cleared, 0);
    input({target: {closest: () => null, dataset: {}}});
    assert.equal(cleared, 1);
    field("experimentSeed").value = "9223372036854775807";
    assert.equal(context.experimentPayload().conditions[0].shuffleSeed, "9223372036854775807");
    field("title").value = "";
    const configure = field("experiment-form").handlers["htmx:configRequest"];
    for (const [id, path] of [["launch-experiment", "/api/experiments?launch=true"], ["save-experiment", "/api/experiments"]]) {
        const detail = {path: "/api/experiments", parameters: {}, triggeringEvent: {submitter: {id}}};
        configure({detail});
        assert.equal(detail.path, path);
        assert.equal(detail.parameters.title, "Scenario One");
    }
});

test("autocomplete shows catalog prices, adds models by keyboard and restores saved IDs", async () => {
    const {document, load, context} = setup();

    function element() {
        const handlers = {};
        const attributes = new Map();
        return {
            children: [], dataset: {}, value: "", textContent: "",
            addEventListener(type, handler) { handlers[type] = handler; },
            dispatchEvent(event) { handlers[event.type]?.(event); },
            setAttribute(name, value) { attributes.set(name, value); },
            getAttribute(name) { return attributes.get(name); },
            removeAttribute(name) { attributes.delete(name); },
            replaceChildren(...children) { this.children = children; },
            append(...children) { this.children.push(...children); },
            focus() {}, scrollIntoView() {},
        };
    }
    const field = element(), list = element(), selected = element(), picker = element();
    list.id = "model-suggestions";
    const parts = {
        "[data-model-filter]": field,
        "[role=listbox]": list,
        "[data-model-status]": element(),
        "[data-model-selected]": selected,
        "[data-catalog-refresh]": element(),
        "[data-catalog-status]": element(),
    };
    picker.querySelector = selector => parts[selector];
    document.querySelectorAll = () => [picker];
    document.createElement = element;
    context.Event = class { constructor(type) { this.type = type; } };
    let requests = 0;
    context.fetch = async url => {
        assert.equal(url, "/api/models/catalog");
        requests++;
        return {ok: true, json: async () => ({
            status: "live", fetched_at: "2026-12-12T00:00:00Z",
            models: [
                {id: "test/cheaper:free", name: "Cheaper model", input_per_million: 0, output_per_million: 0},
                {id: "test/other", name: "Other model", input_per_million: 2, output_per_million: 4},
            ],
        })};
    };

    load("model-catalog.js");
    assert.equal(requests, 0);
    field.dispatchEvent({type: "focus"});
    field.value = "cheaper";
    field.dispatchEvent({type: "input"});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests, 1);
    assert.equal(list.children.length, 1);
    assert.equal(list.children[0].children[0].children[0].textContent, "$0 in · $0 out per 1M tokens");
    let prevented = 0;
    const key = key => field.dispatchEvent({type: "keydown", key, preventDefault() { prevented++; }});
    key("ArrowDown");
    assert.equal(field.getAttribute("aria-activedescendant"), "model-suggestions-0");
    key("Enter");
    assert.equal(prevented, 2);
    assert.equal(field.getAttribute("aria-expanded"), "false");
    assert.equal(selected.children[0].children[0].name, "modelIds");
    assert.equal(selected.children[0].children[0].value, "test/cheaper:free");

    picker.dispatchEvent({type: "model-picker:restore", detail: ["retired/model", "retired/model"]});
    assert.equal(selected.children.length, 1);
    assert.equal(selected.children[0].children[0].value, "retired/model");
    assert.equal(selected.children[0].children[1].children[0].textContent, "Price unavailable");
    selected.children[0].children[2].dispatchEvent({type: "click"});
    assert.equal(selected.children.length, 0);
});

test("saved setups disclose missing stories, missing models and adjusted tries without losing a zero seed", () => {
    const {document, load, context} = setup();
    const elements = {};
    const error = {focus() {}};
    const story = {value: "kept", checked: false};
    const preset = {title: "Compare", models: ["a", "bad id"], scenarios: ["kept", "retired"],
        iterations: 30, shuffle: true, seed: 0};
    function field(id) {
        return elements[id] ??= {value: "", handlers: {}, max: "10", defaultValue: "2",
            addEventListener(type, handler) { this.handlers[type] = handler; },
            dispatchEvent() {}, replaceChildren() {},
            querySelector: () => id === "modelSelect" ? field("picker") : error,
            querySelectorAll: () => id === "paradoxSelect" ? [story] : [{value: "a"}]};
    }
    document.getElementById = field;
    context.localStorage = {getItem: () => JSON.stringify([preset])};
    context.Option = context.Event = context.CustomEvent = class {};
    load("laboratory.js");
    field("experimentPresets").value = preset.title;
    field("loadExperimentPreset").handlers.click();
    assert.equal(story.checked, true);
    assert.equal(field("experimentIterations").value, 10);
    assert.match(error.textContent, /retired/);
    assert.match(error.textContent, /bad id/);
    assert.match(error.textContent, /30.*10/);
    assert.equal(field("experimentSeed").value, "0");
    preset.scenarios = null;
    field("title").value = "Current draft";
    field("loadExperimentPreset").handlers.click();
    assert.equal(field("title").value, "Current draft");
    assert.equal(story.checked, true);
});
