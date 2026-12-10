(() => {
    const form = document.querySelector("#assistant-form");
    const toggle = document.querySelector("#assistant-toggle");
    const panel = document.querySelector("#assistant-panel");
    const log = document.querySelector("#assistant-log");
    const status = document.querySelector("#assistant-status");
    const input = document.querySelector("#assistant-message");
    const send = document.querySelector("#assistant-send");
    const clear = document.querySelector("#assistant-clear");
    const csrfToken = form.querySelector("[name=csrfmiddlewaretoken]").value;

    function paragraph(text, className) {
        const element = document.createElement("p");
        element.textContent = text;
        element.className = className;
        log.append(element);
    }

    function renderTurn(turn, catalogUrl) {
        paragraph(turn.message, "bg-light rounded p-2 mb-2");
        paragraph(turn.reply, "mb-2");
        for (const product of turn.products) {
            const link = document.createElement("a");
            link.className = "d-flex gap-2 align-items-center border rounded p-2 mb-2";
            link.href = product.url;
            if (product.image) {
                const image = document.createElement("img");
                image.src = product.image;
                image.alt = "";
                image.width = 40;
                image.height = 40;
                image.style.objectFit = "cover";
                link.append(image);
            }
            const title = document.createElement("span");
            title.textContent = product.title;
            const price = document.createElement("span");
            price.className = "ms-auto";
            price.textContent = "$" + product.price;
            link.append(title, price);
            log.append(link);
        }
        if (!turn.products.length) {
            const link = document.createElement("a");
            link.className = "d-block mb-2";
            link.href = catalogUrl;
            link.textContent = "Browse the catalog";
            log.append(link);
        }
        log.scrollTop = log.scrollHeight;
    }

    async function request(url, buttonMessage, body) {
        send.disabled = clear.disabled = true;
        status.textContent = buttonMessage;
        try {
            const options = body === undefined ? {} : {
                method: "POST",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                body: JSON.stringify(body),
            };
            const response = await fetch(url, options);
            const data = await response.json();
            if (response.ok) {
                status.textContent = "";
                return data;
            }
            status.textContent = data.error || "Please try again.";
        } catch {
            status.textContent = "Could not reach product chat. Please try again.";
        } finally {
            send.disabled = clear.disabled = false;
        }
        return null;
    }

    let loaded = false;
    toggle.addEventListener("click", async () => {
        panel.hidden = false;
        toggle.hidden = true;
        toggle.setAttribute("aria-expanded", "true");
        input.focus();
        if (loaded || send.disabled) return;
        const data = await request(form.action, "Loading chat…");
        if (data) {
            loaded = true;
            for (const turn of data.turns) renderTurn(turn, data.catalog_url);
        }
    });
    function close() {
        panel.hidden = true;
        toggle.hidden = false;
        toggle.setAttribute("aria-expanded", "false");
        toggle.focus();
    }
    document.querySelector("#assistant-close").addEventListener("click", close);
    panel.addEventListener("keydown", (event) => {
        if (event.key === "Escape") close();
    });
    clear.addEventListener("click", async () => {
        if (await request(form.dataset.clearUrl, "Clearing chat…", {})) {
            log.replaceChildren();
            input.focus();
        }
    });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message || send.disabled) return;
        const data = await request(form.action, "Finding products…", {message});
        if (data) {
            renderTurn(data.turn, data.catalog_url);
            if (input.value.trim() === message) input.value = "";
        }
        if (!panel.hidden) input.focus();
    });
})();
