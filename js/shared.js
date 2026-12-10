// ================= طبقة مشتركة: جلسة الخزنة + معالجة الأخطاء + تهريب النصوص =================
window.__vaultToken = "";

// من ينتظر فتح الخزنة يستمع هنا بدل أن يسأل السيرفر كل ثانية ونصف.
// الخزنة تُفتح بتغيّر window.__vaultToken، وهو الحدث الوحيد الذي يعنينا.
window.__sessionListeners = [];
window.onSessionChange = function (fn) {
    if (typeof fn !== "function") return function () {};
    window.__sessionListeners.push(fn);
    return function () {
        const i = window.__sessionListeners.indexOf(fn);
        if (i >= 0) window.__sessionListeners.splice(i, 1);
    };
};
window.__notifySession = function () {
    window.__sessionListeners.slice().forEach(function (fn) {
        try { fn(window.__vaultToken); } catch (e) { /* مستمع معطوب لا يوقف الباقين */ }
    });
};

window.apiError = function (data) {
    if (!data || data.detail === undefined) return "";
    const d = data.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
        return d.map(x => (x && x.msg) ? x.msg : String(x)).join("\n");
    }
    try { return JSON.stringify(d); } catch (e) { return ""; }
};

(function () {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async function (input, init) {
        const url = typeof input === "string" ? input : ((input && input.url) || "");
        const isApi = url.startsWith("/api/");
        const hadToken = Boolean(window.__vaultToken);
        init = init || {};
        if (isApi) {
            const headers = new Headers(init.headers || {});
            if (window.__vaultToken) headers.set("X-Vault-Token", window.__vaultToken);
            const dev = localStorage.getItem("jias_device_token");
            if (dev) headers.set("X-Device-Token", dev);
            init = Object.assign({}, init, { headers });
        }
        const res = await originalFetch(input, init);
        if (isApi) {
            // قراءة JSON آمنة: لا تنهار الواجهة إذا كان رد السيرفر نصاً عادياً
            const rawJson = res.json.bind(res);
            res.json = async () => { try { return await rawJson(); } catch (e) { return {}; } };
            if (!res.ok) {
                try { res.__detail = window.apiError(await res.clone().json()); } catch (e) { res.__detail = ""; }
                if (res.status === 401 && hadToken && !url.startsWith("/api/vault/") && window.__lockVault && !window.__locking) {
                    window.__locking = true;
                    alert("انتهت جلسة الخزنة. سيتم إرجاعك لشاشة كلمة المرور.");
                    window.__lockVault();
                }
            }
        }
        return res;
    };
})();

function showApiError(res, fallback) {
    alert((res && res.__detail) || fallback || "حدث خطأ غير متوقع. حاول مرة أخرى.");
}

window.addEventListener("unhandledrejection", (ev) => {
    const msg = String((ev.reason && ev.reason.message) || ev.reason || "");
    if (/Failed to fetch|NetworkError|Load failed/i.test(msg)) {
        alert("تعذر الاتصال بالسيرفر. تأكد من تشغيله ثم أعد المحاولة.");
        ev.preventDefault();
    }
});

// نص عادي من أي قيمة (النموذج اللغوي قد يرجع مصفوفة أو كائناً بدل نص)
function txt(v) {
    if (v === null || v === undefined) return "";
    if (Array.isArray(v)) return v.map(txt).join("\n");
    if (typeof v === "object") return Object.entries(v).map(([k, val]) => `${k}: ${txt(val)}`).join("\n");
    return String(v);
}

// HTML آمن من أي قيمة (يمنع حقن الشيفرة من النصوص المستخرجة من الملفات)
function esc(v) {
    if (v === null || v === undefined) return "";
    if (Array.isArray(v)) return v.map(esc).join("<br>");
    if (typeof v === "object") {
        return Object.entries(v).map(([k, val]) => `<strong>${escapeHtml(k)}:</strong> ${esc(val)}`).join("<br>");
    }
    return escapeHtml(String(v)).replace(/\n/g, "<br>");
}

function safeName(s) {
    return String(s || "").replace(/[\\/:*?"<>|\r\n]+/g, "_").trim().slice(0, 120) || "ملف";
}

function isTemplateDoc(r) {
    return String((r && r.doc_type) || "").includes("نموذج استرشادي");
}

function previewText(s, limit = 280) {
    const t = String(s || "").trim();
    if (!t) return "لا توجد تفاصيل إضافية.";
    return t.length > limit ? t.slice(0, limit) + "…" : t;
}


// طباعة مباشرة: يبني ورقة عربية RTL في إطار مخفي ويطبعها، بدل نسخ الملف خارج المنظومة
window.printDocument = function (title, bodyHtml) {
    const existing = document.getElementById("jias-print-frame");
    if (existing) existing.remove();
    const frame = document.createElement("iframe");
    frame.id = "jias-print-frame";
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = "position:fixed;inset-inline-end:0;bottom:0;width:0;height:0;border:0;visibility:hidden;";
    document.body.appendChild(frame);
    window.__lastPrintHtml = bodyHtml || "";   // أثر للاختبار: آخر ورقة أُرسلت للطباعة
    const doc = frame.contentWindow.document;
    doc.open();
    doc.write(`<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><title>${title || "طباعة"}</title>
      <style>
        @page { size: A4; margin: 18mm 16mm; }
        body { font-family: "Noto Naskh Arabic", "Traditional Arabic", serif; font-size: 14pt; line-height: 1.9; color: #111; }
        h1 { font-size: 18pt; margin: 0 0 10pt; text-align: center; }
        h2 { font-size: 15pt; margin: 14pt 0 6pt; }
        p { margin: 0 0 8pt; }
        .meta { text-align: center; color: #444; font-size: 11pt; margin-bottom: 14pt; }
        .sig { margin-top: 24pt; text-align: left; }
      </style></head><body>${bodyHtml || ""}</body></html>`);
    doc.close();
    const run = () => {
        try { frame.contentWindow.focus(); frame.contentWindow.print(); } catch (e) { /* المتصفح قد يمنع الطباعة الآلية */ }
        setTimeout(() => frame.remove(), 1500);
    };
    if (doc.readyState === "complete") setTimeout(run, 120);
    else frame.onload = () => setTimeout(run, 120);
};
window.printEsc = function (text) {
    return String(text == null ? "" : text).replace(/[&<>]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[ch]));
};
