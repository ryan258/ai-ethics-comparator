function requestMessage(body) {
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
        return body.detail.map(({loc, msg}) => `${loc.slice(1).join(" › ")} — ${msg}`).join(". ");
    }
    return "The request failed. Please try again.";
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
    error.textContent = requestMessage(body);
    error.focus();
}

for (const eventName of ["htmx:responseError", "htmx:sendError", "htmx:timeout"]) {
    document.addEventListener(eventName, requestError);
}

document.addEventListener("htmx:beforeRequest", event => {
    const {elt, requestConfig, target} = event.detail;
    if (elt.matches("[data-json-preview]")) {
        if (elt.dataset.loaded) event.preventDefault();
        else target.textContent = "Loading run data…";
    }
    if (elt.matches(".result-item, #experiment-progress") && requestConfig?.triggeringEvent?.type !== "refresh") {
        if (elt.contains(document.activeElement) || elt.querySelector("dialog[open], details[open]")) {
            event.preventDefault();
        }
    }
    const error = elt.closest("[data-request-scope]")?.querySelector("[data-request-error]")
        || document.getElementById("request-error");
    error.textContent = "";
});

document.addEventListener("htmx:afterRequest", event => {
    const {elt, successful} = event.detail;
    if (successful && elt.matches("[data-json-preview]")) elt.dataset.loaded = "true";
});

document.addEventListener("htmx:afterSwap", event => {
    if (event.detail.target.id === "results-area") document.getElementById("empty-run-history")?.remove();
});

document.addEventListener("input", event => {
    const group = document.getElementById(event.target.dataset.filterList || "");
    if (!group) return;
    const search = event.target.value.toLowerCase();
    for (const label of group.querySelectorAll(".choice-list label")) {
        label.hidden = !label.textContent.toLowerCase().includes(search);
    }
});

document.addEventListener("click", event => {
    const opener = event.target.closest("[data-open-dialog]");
    if (opener) document.getElementById(opener.dataset.openDialog)?.showModal();
    event.target.closest(".accordion-header")?.closest(".accordion")?.classList.toggle("open");
});
