// Accessibility: give every form field a programmatic name (screen readers), without changing the layout.
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("input:not([type=hidden]), select, textarea").forEach((el) => {
        if (el.getAttribute("aria-label") || el.getAttribute("aria-labelledby")) return;
        if (el.id && document.querySelector(`label[for="${el.id}"]`)) return;
        if (el.closest("label")) return;
        let text = "";
        const group = el.closest(".input-group, .form-group, .field, div");
        const label = group && group.querySelector("label");
        if (label) text = label.textContent.trim();
        if (!text && el.placeholder) text = el.placeholder.trim();
        if (!text && el.title) text = el.title.trim();
        if (text) el.setAttribute("aria-label", text.slice(0, 120));
    });
});
