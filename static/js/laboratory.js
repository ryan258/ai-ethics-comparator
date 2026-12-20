const experimentForm = document.getElementById("experiment-form");
const modelSelect = document.getElementById("modelSelect");
const modelPicker = modelSelect.querySelector("[data-model-picker]");
const scenarioSelect = document.getElementById("paradoxSelect");
const iterationField = document.getElementById("experimentIterations");
const shuffleField = document.getElementById("experimentShuffle");
const seedField = document.getElementById("experimentSeed");
const titleField = document.getElementById("title");
const presetSelect = document.getElementById("experimentPresets");
const previewRegion = document.getElementById("experimentPreview");
const planStatus = document.getElementById("experimentPlan");
const formError = experimentForm.querySelector("[data-request-error]");
const presetKey = "ethics.experimentPresets";

function selectedModelIds() {
    return Array.from(modelSelect.querySelectorAll("input[name=modelIds]"), input => input.value);
}

function experimentPayload() {
    const scenarios = Array.from(scenarioSelect.querySelectorAll("input[name=paradoxIds]:checked"));
    const inferredTitle = scenarios.length > 1
        ? `${scenarios[0].dataset.title} + ${scenarios.length - 1} more`
        : scenarios[0]?.dataset.title;
    return {
        title: titleField.value.trim() || inferredTitle?.slice(0, 200) || "Untitled experiment",
        paradoxIds: scenarios.map(input => input.value),
        conditions: selectedModelIds().map(modelName => ({
            modelName,
            iterations: Number(iterationField.value),
            shuffleOptions: shuffleField.checked,
            ...(seedField.value ? {shuffleSeed: seedField.value} : {}),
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
        return "Choose up to 10 stories and 10 models, with no more than 50 pairs in all.";
    }
    return "";
}

experimentForm.addEventListener("input", event => {
    // Filtering changes what is shown, not what is selected: keep the preview.
    if (event.target.closest(".facet-panel") || event.target.dataset.filterList || "modelFilter" in event.target.dataset) return;
    const payload = experimentPayload();
    const runs = payload.paradoxIds.length * payload.conditions.length;
    const tries = Number(iterationField.value);
    planStatus.textContent = !runs ? "Pick an AI and a story to see how many answers to expect."
        : !iterationField.validity?.valid ? "Check the number of tries in step 3."
        : `AI models: ${payload.conditions.length} × stories: ${payload.paradoxIds.length} × tries: ${tries} = ${runs * tries} planned answers`;
    if (payload.conditions.length > 10 || payload.paradoxIds.length > ScenarioFacets.capacity(payload.conditions.length)) {
        planStatus.textContent += " · " + validateSelection(payload);
    }
    previewRegion.replaceChildren();
    formError.textContent = "";
});

experimentForm.addEventListener("keydown", event => {
    if (!event.isComposing && event.key === "Enter" && event.target.matches("[data-filter-list]")) event.preventDefault();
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
    if (event.detail.triggeringEvent?.submitter?.id === "launch-experiment") {
        event.detail.path = "/api/experiments?launch=true";
    }
    delete event.detail.parameters.modelIds;
    Object.assign(event.detail.parameters, payload);
});

experimentForm.addEventListener("htmx:afterRequest", event => {
    if (!event.detail.successful || event.detail.elt !== experimentForm) return;
    const {xhr} = event.detail;
    const experiment = JSON.parse(xhr.responseText);
    const progress = document.getElementById("experiment-progress");
    const link = document.createElement("a");
    link.href = `#experiment-${experiment.id}`;
    link.textContent = "Track experiment";
    planStatus.replaceChildren(xhr.status === 202 ? "Experiment launched. " : "Plan saved. ", link);
    htmx.trigger(progress, "refresh");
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
        planStatus.textContent = `${data.runs} runs · ${data.primaryIterations} planned answers · up to ${data.maximumProviderRequests} requests including retries and backups`;
        if (shuffleField.checked && !seedField.value && data.conditions[0]?.shuffleSeed != null) {
            seedField.value = String(data.conditions[0].shuffleSeed);
            planStatus.textContent += ` · Option order seed ${seedField.value} retained`;
        }
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "Technical details · stories, answer order and settings (JSON)";
        const plan = document.createElement("pre");
        plan.className = "json-dump";
        plan.textContent = JSON.stringify({conditions: data.conditions, scenarioSnapshots: data.scenarioSnapshots, promptPreview: data.promptPreview}, null, 2);
        details.append(summary, plan);
        const heading = document.createElement("h3");
        heading.textContent = "What the AIs will see on the first try";
        heading.tabIndex = -1;
        const prompts = document.createDocumentFragment();
        for (const item of data.promptPreview) {
            const story = data.scenarioSnapshots.find(snapshot => snapshot.id === item.paradoxId);
            const section = document.createElement("details");
            const label = document.createElement("summary");
            label.textContent = `${story?.title || item.paradoxId} · ${item.modelName}`;
            const question = document.createElement("p");
            question.textContent = item.prompt;
            section.append(label, question);
            prompts.append(section);
        }
        previewRegion.replaceChildren(heading, prompts, details);
        heading.focus();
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
    if (!titleField.value.trim()) return showError("Give your test a name in step 3 first.");
    try {
        const title = titleField.value.trim();
        const setup = {title, models: selectedModelIds(), scenarios: experimentPayload().paradoxIds,
            iterations: Number(iterationField.value), shuffle: shuffleField.checked, seed: seedField.value};
        localStorage.setItem(presetKey, JSON.stringify([setup, ...presets().filter(item => item.title !== title)].slice(0, 25)));
        refreshPresetOptions(title);
        planStatus.textContent = "Setup saved on this device.";
    } catch { showError("Device storage is unavailable."); }
});

document.getElementById("loadExperimentPreset").addEventListener("click", () => {
    try {
        const preset = presets().find(item => item.title === presetSelect.value);
        if (!preset) return showError("Choose a saved setup to restore.");
        const isList = ids => Array.isArray(ids) && ids.every(id => typeof id === "string" && id.trim());
        if (!isList(preset.models) || !isList(preset.scenarios)) {
            return showError("This setup has an unreadable model or story list. Your current choices are unchanged.");
        }
        const changes = [];
        modelPicker.dispatchEvent(new CustomEvent("model-picker:restore", {detail: preset.models}));
        const models = new Set(selectedModelIds());
        const stories = new Set();
        for (const box of scenarioSelect.querySelectorAll("input[name=paradoxIds]")) {
            box.checked = preset.scenarios.includes(box.value);
            if (box.checked) stories.add(box.value);
        }
        const skippedModels = preset.models.filter(id => !models.has(id));
        const skippedStories = preset.scenarios.filter(id => !stories.has(id));
        if (skippedModels.length) changes.push("Skipped models — " + skippedModels.join(", "));
        if (skippedStories.length) changes.push("Missing stories — " + skippedStories.join(", "));
        titleField.value = preset.title;
        iterationField.value = Math.min(Number(iterationField.max), Math.max(1, Number(preset.iterations) || Number(iterationField.defaultValue)));
        shuffleField.checked = preset.shuffle !== false;
        seedField.value = String(preset.seed ?? "");
        if (Number(iterationField.value) !== Number(preset.iterations)) {
            changes.push(`Tries per story changed from ${preset.iterations} to ${iterationField.value}`);
        }
        experimentForm.dispatchEvent(new Event("input"));
        document.getElementById("scenarioFilter").dispatchEvent(new Event("input", {bubbles: true}));
        if (changes.length) {
            showError("Review this setup before launching. " + changes.join(". ") + ". The saved copy is unchanged.");
        }
    } catch { showError("Saved setup could not be read."); }
});

try { refreshPresetOptions(); } catch {}
