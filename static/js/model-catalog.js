(() => {
    const dollars = new Intl.NumberFormat("en-US", {maximumSignificantDigits: 10});
    const price = value => value == null ? "unavailable" : `$${dollars.format(value)}`;

    function rates(model) {
        const tokens = `${price(model.input_per_million)} in · ${price(model.output_per_million)} out`;
        return model.per_request > 0 ? `${tokens} · ${price(model.per_request)} per request` : tokens;
    }

    for (const picker of document.querySelectorAll("[data-model-picker]")) {
        const options = picker.querySelector("[data-model-options]");
        const filter = picker.querySelector("[data-model-filter]");
        const count = picker.querySelector("[data-model-count]");
        const status = picker.querySelector("[data-catalog-status]");
        const refresh = picker.querySelector("[data-catalog-refresh]");
        const single = options instanceof HTMLSelectElement;
        const control = row => single ? row : row.querySelector("input");
        const selected = row => single ? row.selected : control(row).checked;
        const nameLabel = row => single ? row : row.querySelector("[data-model-label]");
        const rows = new Map(Array.from(options.children, row => [control(row).value, row]));
        const configured = new Map(Array.from(rows, ([id, row]) => [id, nameLabel(row).textContent.trim()]));

        function addModel(id, name) {
            let row;
            if (single) {
                row = new Option(name, id);
            } else {
                row = document.createElement("label");
                const input = document.createElement("input");
                input.type = "checkbox";
                input.name = "modelIds";
                input.value = id;
                const label = document.createElement("span");
                label.dataset.modelLabel = "";
                label.textContent = name;
                row.append(input, label);
            }
            options.append(row);
            rows.set(id, row);
            return row;
        }

        function filterModels() {
            if (!filter) return;
            const terms = filter.value.toLowerCase().trim().split(/\s+/);
            let matches = 0;
            let checked = 0;
            for (const [id, row] of rows) {
                const search = `${id} ${row.dataset.modelName || configured.get(id) || ""}`.toLowerCase();
                const matching = terms.every(term => search.includes(term));
                row.hidden = !matching && !selected(row);
                if (matching) matches++;
                if (selected(row)) checked++;
            }
            count.textContent = `${matches} models match · ${checked} selected`;
        }

        function showCatalog(models) {
            if (single) {
                for (const option of options.options) rows.set(option.value, option);
            }
            const liveIds = new Set(models.map(model => model.id));
            for (const [id, row] of rows) {
                if (!id || liveIds.has(id)) continue;
                const saved = configured.get(id);
                if (saved || selected(row) || row.contains(document.activeElement)) {
                    nameLabel(row).textContent = `${saved || id} · Price unavailable`;
                    delete row.dataset.modelName;
                } else {
                    row.remove();
                    rows.delete(id);
                }
            }
            for (const model of models) {
                const row = rows.get(model.id) || addModel(model.id, model.name);
                row.dataset.modelName = model.name;
                const name = model.name === model.id ? model.id : `${model.name} · ${model.id}`;
                const label = nameLabel(row);
                if (single) {
                    label.textContent = `${name} · ${rates(model)}`;
                } else {
                    const details = document.createElement("small");
                    details.textContent = rates(model);
                    label.replaceChildren(name, details);
                }
            }
            const placeholder = rows.get("");
            if (single && placeholder && models.length) {
                placeholder.remove();
                rows.delete("");
            }
            filterModels();
        }

        async function loadCatalog(force = false) {
            refresh.disabled = true;
            status.textContent = "Loading OpenRouter models and prices…";
            try {
                const response = await fetch(`/api/models/catalog${force ? "?refresh=true" : ""}`);
                if (!response.ok) throw new Error("Catalog request failed");
                const catalog = await response.json();
                showCatalog(catalog.models);
                const date = catalog.fetched_at && new Date(catalog.fetched_at).toLocaleString();
                if (catalog.status === "live") {
                    status.textContent = `OpenRouter prices as of ${date}.`;
                } else if (catalog.status === "stale") {
                    status.textContent = `Refresh failed. Showing OpenRouter prices from ${date}.`;
                } else {
                    status.textContent = "OpenRouter prices are unavailable. You can still use configured models.";
                }
            } catch {
                status.textContent = "Could not refresh OpenRouter prices. Any displayed prices are from the last load.";
            } finally {
                refresh.disabled = false;
            }
        }

        if (filter) {
            filter.addEventListener("input", filterModels);
            options.addEventListener("input", filterModels);
            picker.addEventListener("model-picker:restore", event => {
                const ids = new Set(Array.isArray(event.detail) ? event.detail : []);
                for (const id of ids) {
                    if (typeof id === "string" && /^[a-z0-9_/:.\-]{1,200}$/i.test(id) && !rows.has(id)) {
                        addModel(id, `${id} · Saved model`);
                    }
                }
                for (const [id, row] of rows) control(row).checked = ids.has(id);
                filterModels();
            });
            filterModels();
        }
        if (refresh) {
            refresh.addEventListener("click", () => loadCatalog(true));
            loadCatalog();
        }
    }
})();
