function requestMessage(body) {
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
        return body.detail.map(({loc, msg}) => `${loc.slice(1).join(" › ")} — ${msg}`).join(". ");
    }
    return "The request failed. Please try again.";
}

// Background polls fire with no triggering event. Their failures must not steal
// focus or erase errors from the user's own actions.
function isPoll(detail) {
    return !detail.requestConfig?.triggeringEvent && detail.elt.matches(".result-item, #experiment-progress");
}

function requestError(event) {
    const element = event.detail.elt;
    if (element.matches("[data-json-preview]")) {
        event.detail.target.textContent = "Could not load the record. Open the preview again to retry.";
        return;
    }
    let body;
    try { body = JSON.parse(event.detail.xhr.responseText); } catch {}
    const error = element.closest("[data-request-scope]")?.querySelector("[data-request-error]")
        || document.getElementById("request-error");
    if (isPoll(event.detail)) {
        // A 4xx will not heal on its own; stop that poll. Network and 5xx errors keep retrying quietly.
        const status = event.detail.xhr?.status || 0;
        if (status >= 400 && status < 500) element.dataset.pollStopped = "true";
        const message = `Live updates paused: ${requestMessage(body)}`;
        if (error.textContent !== message) error.textContent = message;
        return;
    }
    error.textContent = requestMessage(body);
    error.focus();
}

for (const eventName of ["htmx:responseError", "htmx:sendError", "htmx:timeout"]) {
    document.addEventListener(eventName, requestError);
}

document.addEventListener("htmx:beforeRequest", event => {
    const {elt, requestConfig, target} = event.detail;
    if (isPoll(event.detail) && elt.dataset.pollStopped) {
        event.preventDefault();
        return;
    }
    if (elt.matches("[data-json-preview]")) {
        if (elt.dataset.loaded) event.preventDefault();
        else target.textContent = "Loading run data…";
    }
    if (elt.matches(".result-item, #experiment-progress") && requestConfig?.triggeringEvent?.type !== "refresh") {
        if (elt.contains(document.activeElement) || elt.querySelector("dialog[open], details[open]")) {
            event.preventDefault();
        }
    }
    if (isPoll(event.detail)) return;
    const error = elt.closest("[data-request-scope]")?.querySelector("[data-request-error]")
        || document.getElementById("request-error");
    error.textContent = "";
});

document.addEventListener("htmx:afterRequest", event => {
    const {elt, successful} = event.detail;
    if (successful && elt.matches("[data-json-preview]")) elt.dataset.loaded = "true";
    const global = document.getElementById("request-error");
    if (successful && isPoll(event.detail) && global?.textContent.startsWith("Live updates paused")) {
        global.textContent = "";
    }
});

document.addEventListener("htmx:afterSwap", event => {
    if (event.detail.target.id === "results-area") document.getElementById("empty-run-history")?.remove();
});

// Faceted scenario filters. Chips in one fieldset[data-facet] are ORed, rows are
// ANDed with each other and with text search. Items carry their facet values as
// data-<facet> attributes, "|"-joined when multi-valued.
const ScenarioFacets = (() => {
    const values = (item, facet) => (item.dataset[facet] || "").split("|").filter(Boolean);
    const storageKey = panel => `ethics.facets.${panel.dataset.facetTarget}`;
    const chips = panel => panel.querySelectorAll("fieldset[data-facet] input");
    const chipId = box => `${box.closest("fieldset").dataset.facet}:${box.value}`;
    function selections(panel) {
        const chosen = new Map();
        for (const row of panel.querySelectorAll("fieldset[data-facet]")) {
            const ticked = Array.from(row.querySelectorAll("input:checked"), box => box.value);
            if (ticked.length) chosen.set(row.dataset.facet, new Set(ticked));
        }
        return chosen;
    }
    function matches(item, chosen, skipFacet = null) {
        for (const [facet, wanted] of chosen) {
            if (facet !== skipFacet && !values(item, facet).some(value => wanted.has(value))) return false;
        }
        return true;
    }
    function refresh(panel, items, textMatch = () => true) {
        const chosen = selections(panel);
        const base = items.filter(textMatch);
        for (const row of panel.querySelectorAll("fieldset[data-facet]")) {
            const pool = base.filter(item => matches(item, chosen, row.dataset.facet));
            for (const box of row.querySelectorAll("input")) {
                box.closest("label").querySelector("[data-facet-count]").textContent =
                    pool.filter(item => values(item, row.dataset.facet).includes(box.value)).length;
            }
        }
        return base.filter(item => matches(item, chosen));
    }
    function persist(panel) {
        const ticked = Array.from(chips(panel)).filter(box => box.checked).map(chipId);
        try { sessionStorage.setItem(storageKey(panel), JSON.stringify(ticked)); } catch {}
    }
    function restore(panel) {
        let saved = [];
        try { saved = JSON.parse(sessionStorage.getItem(storageKey(panel)) || "[]"); } catch {}
        if (!Array.isArray(saved)) return;
        for (const box of chips(panel)) box.checked = saved.includes(chipId(box));
    }
    return {selections, matches, refresh, persist, restore};
})();
window.ScenarioFacets = ScenarioFacets;

function filterChoiceList(group) {
    const panel = document.querySelector(`.facet-panel[data-facet-target="${group.id}"]`);
    const search = (document.querySelector(`[data-filter-list="${group.id}"]`)?.value || "").trim().toLowerCase();
    const labels = Array.from(group.querySelectorAll(".choice-list label"));
    const textMatch = label => label.textContent.toLowerCase().includes(search);
    const shown = new Set(panel ? ScenarioFacets.refresh(panel, labels, textMatch) : labels.filter(textMatch));
    for (const label of labels) label.hidden = !shown.has(label);
    const summary = group.querySelector("[data-facet-summary]");
    if (summary) {
        const ticked = labels.filter(label => label.querySelector("input").checked);
        const hidden = ticked.filter(label => label.hidden).length;
        summary.textContent = `Showing ${shown.size} of ${labels.length} · ${ticked.length} selected` + (hidden ? ` (${hidden} hidden)` : "");
    }
    if (panel) ScenarioFacets.persist(panel);
}

function choiceGroupFor(target) {
    const panel = target.closest(".facet-panel");
    const group = panel ? document.getElementById(panel.dataset.facetTarget)
        : document.getElementById(target.dataset?.filterList || "") || target.closest(".choice-list")?.closest("fieldset");
    return group?.querySelector(".choice-list") ? group : null;
}

for (const type of ["input", "change"]) {
    document.addEventListener(type, event => {
        const group = choiceGroupFor(event.target);
        if (group) filterChoiceList(group);
    });
}

document.addEventListener("click", event => {
    const button = event.target.closest("[data-facet-select-shown], [data-facet-clear]");
    const group = button?.closest("fieldset");
    if (!group?.querySelector(".choice-list")) return;
    if (button.hasAttribute("data-facet-select-shown")) {
        const unticked = Array.from(group.querySelectorAll(".choice-list label:not([hidden]) input:not(:checked)"));
        for (const box of unticked) box.checked = true;
        if (unticked.length) group.closest("form")?.dispatchEvent(new Event("input"));
    } else {
        for (const box of group.querySelectorAll(".facet-panel input")) box.checked = false;
        const search = document.querySelector(`[data-filter-list="${group.id}"]`);
        if (search) search.value = "";
    }
    filterChoiceList(group);
});

document.addEventListener("DOMContentLoaded", () => {
    for (const panel of document.querySelectorAll(".facet-panel")) {
        const group = document.getElementById(panel.dataset.facetTarget);
        if (!group?.querySelector(".choice-list")) continue;
        ScenarioFacets.restore(panel);
        filterChoiceList(group);
    }
});

document.addEventListener("click", event => {
    const opener = event.target.closest("[data-open-dialog]");
    if (opener) document.getElementById(opener.dataset.openDialog)?.showModal();
    event.target.closest(".accordion-header")?.closest(".accordion")?.classList.toggle("open");
});
