// ---------- سجلات يتيمة من حذف سابق: تُعرض في نافذة تفريغ المكتبة، ولا تُحذف إلا بضغطة ----------
function orphansNoteAnchor() {
    return document.getElementById("legal-clear-keeps") || document.getElementById("legal-clear-counts");
}

function orphansRowsPhrase(count) {
    if (count === 1) return "صف واحد يتيم";
    if (count === 2) return "صفّان يتيمان";
    if (count >= 3 && count <= 10) return `${count} صفوف يتيمة`;
    return `${count} صفًا يتيمًا`;
}

function orphansSizePhrase(size) {
    if (size < 1024) return `${size} بايت`;
    if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} كيلوبايت`;
    return `${(size / (1024 * 1024)).toFixed(1)} ميجابايت`;
}

async function renderOrphansNote(tries = 0) {
    const anchor = orphansNoteAnchor();
    if (!anchor || !anchor.textContent || !anchor.textContent.trim()) {
        if (tries < 8) setTimeout(() => renderOrphansNote(tries + 1), 250);
        return;
    }
    let box = document.getElementById("legal-orphans-note");
    if (!box) {
        box = document.createElement("div");
        box.id = "legal-orphans-note";
        box.style.cssText = "margin-top:10px;padding:10px 12px;border:1px solid #e9dfc7;border-radius:10px;background:#fbf8f0;color:#6b5a2e;font-size:13px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;";
        anchor.insertAdjacentElement("afterend", box);
    }
    box.textContent = "جارٍ فحص السجلات اليتيمة…";
    try {
        const res = await fetch("/api/system/orphans");
        const data = await res.json();
        if (!res.ok || !data.total_rows) { box.remove(); return; }
        const kb = Math.max(1, Math.round(Number(data.total_bytes || 0) / 1024));
        const text = document.createElement("span");
        text.textContent = `سجلات يتيمة من حذف سابق: ${orphansRowsPhrase(Number(data.total_rows))} (نحو ${kb} كيلوبايت). تنظيفها لا يمسّ أي سجل قائم.`;
        const btn = document.createElement("button");
        btn.type = "button"; btn.textContent = "تنظيف السجلات اليتيمة";
        btn.style.cssText = "background:#fff;border:1px solid #d9c9a0;border-radius:8px;padding:6px 10px;font-size:12px;font-weight:700;color:#6b5a2e;cursor:pointer;";
        btn.addEventListener("click", async () => {
            if (!window.confirm(`سيُحذف ${data.total_rows} صفًا يتيمًا بلا سجل أصلي، ولا يمكن الرجوع بعد التنظيف. تكمّل؟`)) return;
            btn.disabled = true; btn.textContent = "جارٍ التنظيف…";
            const r = await fetch("/api/system/orphans/clean", {
                method: "POST", body: new URLSearchParams({ confirm: "true" })
            });
            const out = await r.json().catch(() => ({}));
            if (window.jiasToast) window.jiasToast(r.ok ? (out.message || "تم تنظيف السجلات اليتيمة.") : (out.detail || "تعذّر التنظيف."));
            box.remove();
        });
        box.replaceChildren(text, btn);
    } catch (e) { box.remove(); }
}

const btnLegalClearOrphans = document.getElementById("btn-legal-clear");
if (btnLegalClearOrphans) {
    btnLegalClearOrphans.addEventListener("click", () => { setTimeout(() => renderOrphansNote(), 300); });
}
