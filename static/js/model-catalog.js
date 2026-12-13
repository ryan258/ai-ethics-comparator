(() => {
    const dollars = new Intl.NumberFormat("en-US", {maximumSignificantDigits: 10});
    const validId = value => typeof value === "string" && /^[a-z0-9_/:.\-]{1,200}$/i.test(value);
    const price = value => value == null ? "unavailable" : `$${dollars.format(value)}`;
    const initialized = new WeakSet();
    let catalogRequest;

    function fetchCatalog(refresh) {
        if (!catalogRequest || refresh) {
            catalogRequest = fetch(`/api/models/catalog${refresh ? "?refresh=true" : ""}`).then(response => {
                if (!response.ok) throw new Error("Catalog request failed");
                return response.json();
            }).catch(error => {
                catalogRequest = undefined;
                throw error;
            });
        }
        return catalogRequest;
    }

    function rateLabel(model) {
        if (!model) return "Price unavailable";
        const tokens = `${price(model.input_per_million)} in · ${price(model.output_per_million)} out per 1M tokens`;
        return model.per_request > 0 ? `${tokens} · ${price(model.per_request)} per request` : tokens;
    }

    function modelLabel(model, id) {
        const label = document.createElement("span");
        label.textContent = model && model.name !== id ? `${model.name} · ${id}` : id;
        const details = document.createElement("small");
        details.textContent = rateLabel(model);
        label.append(details);
        return label;
    }

    function initialize(picker) {
        if (initialized.has(picker)) return;
        initialized.add(picker);

        const field = picker.querySelector("[data-model-filter]");
        const list = picker.querySelector("[role=listbox]");
        const feedback = picker.querySelector("[data-model-status]");
        const refresh = picker.querySelector("[data-catalog-refresh]");
        const catalogStatus = picker.querySelector("[data-catalog-status]");
        const chosen = picker.querySelector("[data-model-selected]");
        const selected = new Set();
        let models = new Map();
        let committed = validId(field.value) ? field.value : "";
        let catalogUnavailable = !list;
        let loaded = false;
        let searching = false;
        let matches = [];
        let active = -1;

        function exactSelection() {
            const id = field.value.trim();
            return validId(id) && (models.has(id) || id === committed || catalogUnavailable) ? id : "";
        }

        function validateSingle() {
            if (!chosen) field.setCustomValidity(!field.value || exactSelection() ? "" : "Choose an OpenRouter model from the suggestions.");
        }

        function renderSelected() {
            if (!chosen) {
                const id = exactSelection();
                feedback.textContent = id && (loaded || !list) ? rateLabel(models.get(id)) : "";
                return;
            }
            chosen.replaceChildren(...Array.from(selected, id => {
                const item = document.createElement("li");
                const value = document.createElement("input");
                value.type = "hidden";
                value.name = "modelIds";
                value.value = id;
                const remove = document.createElement("button");
                remove.type = "button";
                remove.textContent = "Remove";
                remove.setAttribute("aria-label", `Remove ${id}`);
                remove.addEventListener("click", () => {
                    selected.delete(id);
                    renderSelected();
                    field.focus();
                    feedback.textContent = `${id} removed.`;
                    picker.dispatchEvent(new Event("input", {bubbles: true}));
                });
                item.append(value, modelLabel(models.get(id), id), remove);
                return item;
            }));
        }

        function updateActive(index) {
            active = index;
            field.removeAttribute("aria-activedescendant");
            for (const [i, option] of Array.from(list.children).entries()) {
                option.setAttribute("aria-selected", String(i === active));
                if (i === active) {
                    field.setAttribute("aria-activedescendant", option.id);
                    option.scrollIntoView({block: "nearest"});
                }
            }
        }

        function showSuggestions() {
            if (!list) return;
            const query = field.value.trim().toLowerCase();
            const terms = query.split(/\s+/);
            matches = searching ? Array.from(models.values()).filter(model => {
                const text = `${model.name} ${model.id}`.toLowerCase();
                return !selected.has(model.id) && terms.every(term => text.includes(term));
            }) : [];
            const exact = matches.findIndex(model => model.id.toLowerCase() === query);
            if (exact > 0) matches.unshift(matches.splice(exact, 1)[0]);
            matches = matches.slice(0, 8);

            list.replaceChildren(...matches.map((model, i) => {
                const option = document.createElement("li");
                option.id = `${list.id}-${i}`;
                option.dataset.modelId = model.id;
                option.setAttribute("role", "option");
                option.append(modelLabel(model, model.id));
                return option;
            }));
            list.hidden = !matches.length;
            field.setAttribute("aria-expanded", String(!list.hidden));
            updateActive(-1);
            if (searching && query && loaded && !catalogUnavailable) {
                feedback.textContent = matches.length ? "" : "No matching OpenRouter models.";
            }
        }

        function closeSuggestions() {
            searching = false;
            showSuggestions();
        }

        function choose(id) {
            if (!id) {
                feedback.textContent = catalogUnavailable ? "Enter the exact OpenRouter model ID." : "Choose a model from the suggestions.";
                return;
            }
            if (chosen) {
                if (selected.has(id)) {
                    feedback.textContent = `${id} is already selected.`;
                    return;
                }
                selected.add(id);
                field.value = "";
            } else {
                committed = id;
                field.value = id;
            }
            field.focus();
            closeSuggestions();
            validateSingle();
            renderSelected();
            if (chosen) {
                feedback.textContent = `${id} added. ${selected.size} selected.`;
                picker.dispatchEvent(new Event("input", {bubbles: true}));
            } else {
                field.dispatchEvent(new Event("change", {bubbles: true}));
            }
        }

        async function load(refreshPrices = false) {
            if (refresh.disabled) return;
            refresh.disabled = true;
            catalogStatus.textContent = "Loading OpenRouter models and prices…";
            try {
                const catalog = await fetchCatalog(refreshPrices);
                models = new Map(catalog.models.map(model => [model.id, model]));
                catalogUnavailable = catalog.status === "unavailable";
                const date = catalog.fetched_at && new Date(catalog.fetched_at).toLocaleString();
                if (catalog.status === "live") {
                    catalogStatus.textContent = `OpenRouter prices as of ${date}.`;
                } else if (catalog.status === "stale") {
                    catalogStatus.textContent = `Showing OpenRouter prices from ${date}. Refresh failed.`;
                } else {
                    catalogStatus.textContent = "OpenRouter is unavailable. You can enter an exact model ID.";
                }
            } catch {
                catalogUnavailable = models.size === 0;
                catalogStatus.textContent = catalogUnavailable
                    ? "OpenRouter is unavailable. You can enter an exact model ID."
                    : "Refresh failed. Prices shown are from the last load.";
            } finally {
                loaded = true;
                refresh.disabled = false;
                validateSingle();
                renderSelected();
                showSuggestions();
            }
        }

        field.addEventListener("focus", () => {
            if (list && !loaded) load();
        });
        field.addEventListener("input", () => {
            feedback.textContent = "";
            searching = true;
            validateSingle();
            showSuggestions();
        });
        field.addEventListener("blur", () => {
            closeSuggestions();
            if (!chosen) {
                const id = exactSelection();
                if (id) field.value = id;
                renderSelected();
            }
        });
        field.addEventListener("keydown", event => {
            if (event.isComposing) return;
            if (event.key === "Escape" && searching) {
                event.preventDefault();
                closeSuggestions();
            } else if (event.key === "Enter") {
                event.preventDefault();
                choose(matches[active]?.id || exactSelection() || (matches.length === 1 ? matches[0].id : ""));
            } else if (list && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
                event.preventDefault();
                if (!searching) {
                    searching = true;
                    showSuggestions();
                }
                if (matches.length) {
                    const next = event.key === "ArrowDown"
                        ? (active + 1) % matches.length
                        : (active <= 0 ? matches.length - 1 : active - 1);
                    updateActive(next);
                }
            }
        });
        list?.addEventListener("mousedown", event => event.preventDefault());
        list?.addEventListener("click", event => {
            const id = event.target.closest("[data-model-id]")?.dataset.modelId;
            if (id) choose(id);
        });
        refresh?.addEventListener("click", () => load(true));
        picker.querySelector("[data-model-add]")?.addEventListener("click", () => {
            const id = exactSelection();
            if (id) {
                choose(id);
            } else {
                field.focus();
                searching = true;
                showSuggestions();
                if (!matches.length) choose("");
            }
        });
        picker.addEventListener("model-picker:restore", event => {
            const ids = Array.isArray(event.detail) ? event.detail.filter(validId) : [];
            if (chosen) {
                selected.clear();
                for (const id of ids) selected.add(id);
                field.value = "";
            } else {
                committed = ids[0] || "";
                field.value = committed;
            }
            closeSuggestions();
            validateSingle();
            renderSelected();
        });
        validateSingle();
        renderSelected();
    }

    function initializeWithin(root) {
        if (root.matches?.("[data-model-picker]")) initialize(root);
        for (const picker of root.querySelectorAll("[data-model-picker]")) initialize(picker);
    }

    initializeWithin(document);
    document.addEventListener("htmx:load", event => initializeWithin(event.detail.elt));
})();
