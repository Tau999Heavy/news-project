(() => {
    "use strict";

    const form = document.querySelector("form[data-email-check-url]");
    if (!form) return;

    const emailInput = form.querySelector('[name="email"]');
    const banner = document.getElementById(`${emailInput.id}_error`);
    const submitButton = form.querySelector('[type="submit"]');
    const csrfToken = form.querySelector('[name="csrfmiddlewaretoken"]').value;
    const duplicateMessage = banner.textContent.trim();
    let duplicateEmail = banner.dataset.duplicate === "true"
        ? emailInput.value.trim().toLowerCase()
        : null;
    let timer;
    let controller;
    let revision = 0;

    function showState(duplicate, checking = false) {
        banner.hidden = !duplicate;
        submitButton.disabled = duplicate || checking;
        emailInput.setCustomValidity(duplicate ? duplicateMessage : "");
        emailInput.toggleAttribute("data-checking-email", checking);

        const descriptions = new Set(
            (emailInput.getAttribute("aria-describedby") || "")
                .split(/\s+/).filter(Boolean)
        );
        if (duplicate) {
            emailInput.setAttribute("aria-invalid", "true");
            descriptions.add(banner.id);
        } else {
            emailInput.removeAttribute("aria-invalid");
            descriptions.delete(banner.id);
        }
        if (descriptions.size) {
            emailInput.setAttribute("aria-describedby", [...descriptions].join(" "));
        } else {
            emailInput.removeAttribute("aria-describedby");
        }
    }

    async function checkEmail(email, currentRevision) {
        controller = new AbortController();
        try {
            const response = await fetch(form.dataset.emailCheckUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {"X-CSRFToken": csrfToken},
                body: new URLSearchParams({email}),
                signal: controller.signal,
            });
            if (!response.ok) throw new Error("Email check unavailable");
            const result = await response.json();
            if (typeof result.registered !== "boolean") {
                throw new Error("Invalid email check response");
            }
            if (currentRevision !== revision) return;
            duplicateEmail = result.registered ? email.toLowerCase() : null;
            showState(result.registered);
        } catch (error) {
            if (error.name === "AbortError" || currentRevision !== revision) return;
            // Let final server-side validation handle temporary connection errors.
            showState(false);
        }
    }

    function scheduleCheck() {
        const currentRevision = ++revision;
        clearTimeout(timer);
        if (controller) controller.abort();
        emailInput.setCustomValidity("");
        const email = emailInput.value.trim();
        if (!email || !emailInput.validity.valid) {
            showState(false);
            return;
        }
        if (email.toLowerCase() === duplicateEmail) {
            showState(true);
            return;
        }
        showState(false, true);
        timer = setTimeout(() => checkEmail(email, currentRevision), 300);
    }

    // Cover typing, pasted addresses, and browser autofill.
    emailInput.addEventListener("input", scheduleCheck);
    emailInput.addEventListener("change", scheduleCheck);
    form.addEventListener("submit", (event) => {
        if (submitButton.disabled) event.preventDefault();
    });
    scheduleCheck();
})();
