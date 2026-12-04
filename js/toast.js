// In-page messages instead of blocking pop-up boxes (alert). Non-blocking, readable, closable, announced to screen readers.
(function () {
    function host() {
        let h = document.getElementById("jias-toasts");
        if (!h) {
            h = document.createElement("div");
            h.id = "jias-toasts"; h.setAttribute("role", "status"); h.setAttribute("aria-live", "polite");
            document.body.appendChild(h);
        }
        return h;
    }
    window.jiasToast = function (message) {
        const text = String(message == null ? "" : message);
        const box = document.createElement("div");
        const warn = /تعذر|خطأ|فشل|لا يمكن|غير مسموح|مرفوض|تحذير|تنبيه/.test(text);
        box.className = "jias-toast" + (warn ? " jias-toast-warn" : "");
        const body = document.createElement("div"); body.className = "jias-toast-text"; body.textContent = text;
        const close = document.createElement("button"); close.type = "button"; close.className = "jias-toast-close";
        close.setAttribute("aria-label", "إغلاق الرسالة"); close.textContent = "×";
        close.addEventListener("click", () => box.remove());
        box.append(body, close); host().appendChild(box);
        setTimeout(() => box.remove(), Math.min(30000, 6000 + text.length * 60));
    };
    window.alert = window.jiasToast;
})();
