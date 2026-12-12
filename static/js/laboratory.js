const experimentForm = document.getElementById("experiment-form");
const modelSelect = document.getElementById("modelSelect");
const scenarioSelect = document.getElementById("paradoxSelect");
const iterationField = document.getElementById("experimentIterations");
const shuffleField = document.getElementById("experimentShuffle");
const titleField = document.getElementById("title");
const presetSelect = document.getElementById("experimentPresets");
const previewRegion = document.getElementById("experimentPreview");
const planStatus = document.getElementById("experimentPlan");
const formError = experimentForm.querySelector("[data-request-error]");
const presetKey = "ethics.experimentPresets";

function checked(group) {
    return Array.from(group.querySelectorAll("input[type=checkbox][name]:checked"), input => input.value);
}

function experimentPayload() {
    return {
        title: titleField.value.trim(),
        paradoxIds: checked(scenarioSelect),
        conditions: checked(modelSelect).map(modelName => ({
            modelName,
            iterations: Number(iterationField.value),
            shuffleOptions: shuffleField.checked,
        })),
    };
}

function showError(message) {
    formError.textContent = message;
    formError.focus();
}

function validateSelection(payload) {
    if (!payload.paradoxIds.length || !payload.conditions.length) return "Select at least one scenario and one model.";
    if (payload.paradoxIds.length > 10 || payload.conditions.length > 10 || payload.paradoxIds.length * payload.conditions.length > 50) {
        return "A manifest supports up to 10 scenarios, 10 conditions, and 50 total runs.";
    }
    return "";
}

experimentForm.addEventListener("input", event => {
    // Filtering changes what is shown, not what is selected: keep the preview.
    if (event.target.closest(".facet-panel") || event.target.dataset.filterList) return;
    const payload = experimentPayload();
    const runs = payload.paradoxIds.length * payload.conditions.length;
    planStatus.textContent = `${runs} planned runs · ${runs * Number(iterationField.value)} primary iterations`;
    previewRegion.replaceChildren();
    formError.textContent = "";
});

experimentForm.addEventListener("htmx:configRequest", event => {
    if (event.detail.path !== "/api/experiments") return;
    const payload = experimentPayload();
    const error = validateSelection(payload);
    if (error) {
        event.preventDefault();
        showError(error);
        return;
    }
    delete event.detail.parameters.modelIds;
    Object.assign(event.detail.parameters, payload);
});

experimentForm.addEventListener("htmx:afterRequest", event => {
    if (event.detail.successful && event.detail.elt === experimentForm) planStatus.textContent = "Manifest saved. Execute it when ready.";
});

document.getElementById("previewExperiment").addEventListener("click", async event => {
    if (!experimentForm.reportValidity()) return;
    const payload = experimentPayload();
    const error = validateSelection(payload);
    if (error) return showError(error);
    const button = event.currentTarget;
    button.disabled = true;
    formError.textContent = "";
    planStatus.textContent = "Preparing plan…";
    try {
        const response = await fetch("/api/experiments/preview", {
            method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (JSON.stringify(payload) !== JSON.stringify(experimentPayload())) return;
        if (!response.ok) return showError(requestMessage(data));
        planStatus.textContent = `${data.runs} runs · ${data.primaryIterations} primary iterations · up to ${data.maximumProviderRequests} provider requests with fallbacks and retries`;
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "View scenario snapshots, option order and settings";
        const plan = document.createElement("pre");
        plan.className = "json-dump";
        plan.textContent = JSON.stringify({conditions: data.conditions, scenarioSnapshots: data.scenarioSnapshots, promptPreview: data.promptPreview}, null, 2);
        details.append(summary, plan);
        previewRegion.replaceChildren(details);
    } catch {
        showError("The preview could not load. Try again.");
    } finally {
        button.disabled = false;
    }
});

function selectScenarios(include) {
    for (const box of scenarioSelect.querySelectorAll("input[name=paradoxIds]")) box.checked = include(box);
    const filter = document.getElementById("scenarioFilter");
    filter.value = "";
    filter.dispatchEvent(new Event("input", {bubbles: true}));
    experimentForm.dispatchEvent(new Event("input"));
}

document.getElementById("selectGovernancePack").addEventListener("click", () =>
    selectScenarios(box => box.dataset.pack === "governance-starter"));
document.getElementById("selectShutdownPair").addEventListener("click", () =>
    selectScenarios(box => ["alignment_shutdown_veto", "alignment_shutdown_veto_abstention"].includes(box.value)));

function presets() {
    const stored = JSON.parse(localStorage.getItem(presetKey) || "[]");
    if (!Array.isArray(stored)) return [];
    if (stored.length) return stored;
    const old = JSON.parse(localStorage.getItem("ethics.experimentPreset") || "null");
    return old ? [{...old, title: old.title || "Earlier saved setup"}] : [];
}

function refreshPresetOptions(selected = "") {
    const choices = presets().filter(preset => typeof preset?.title === "string");
    presetSelect.replaceChildren(new Option("Choose a setup", ""), ...choices.map(item => new Option(item.title, item.title)));
    presetSelect.value = selected;
}

document.getElementById("saveExperimentPreset").addEventListener("click", () => {
    if (!titleField.value.trim()) return showError("Name this setup in the Experiment Title field first.");
    try {
        const title = titleField.value.trim();
        const setup = {title, models: checked(modelSelect), scenarios: checked(scenarioSelect),
            iterations: Number(iterationField.value), shuffle: shuffleField.checked};
        localStorage.setItem(presetKey, JSON.stringify([setup, ...presets().filter(item => item.title !== title)].slice(0, 25)));
        refreshPresetOptions(title);
        planStatus.textContent = "Setup saved on this device.";
    } catch { showError("Device storage is unavailable."); }
});

document.getElementById("loadExperimentPreset").addEventListener("click", () => {
    try {
        const preset = presets().find(item => item.title === presetSelect.value);
        if (!preset) return showError("Choose a saved setup to restore.");
        for (const [group, values] of [[modelSelect, preset.models], [scenarioSelect, preset.scenarios]]) {
            for (const box of group.querySelectorAll("input[type=checkbox][name]")) box.checked = Array.isArray(values) && values.includes(box.value);
        }
        titleField.value = preset.title;
        iterationField.value = Math.min(Number(iterationField.max), Math.max(1, Number(preset.iterations) || Number(iterationField.defaultValue)));
        shuffleField.checked = preset.shuffle !== false;
        experimentForm.dispatchEvent(new Event("input"));
        document.getElementById("scenarioFilter").dispatchEvent(new Event("input", {bubbles: true}));
    } catch { showError("Saved setup could not be read."); }
});

try { refreshPresetOptions(); } catch {}
