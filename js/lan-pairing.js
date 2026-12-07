// Phone/tablet pairing (only appears on another device when the owner turned on Wi-Fi access on the computer).
document.addEventListener("DOMContentLoaded", async () => {
    if (["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    let status = {};
    try { status = await (await fetch("/api/lan/status")).json(); } catch (e) { return; }
    if (!status.lan_enabled || status.paired) return;
    const box = document.createElement("div");
    box.id = "pairing-overlay"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true");
    box.innerHTML = '<form class="pairing-card"><h2>اقتران هذا الجهاز</h2>' +
        '<p>على شاشة الحاسوب اطلب رمز الاقتران (8 أرقام) ثم اكتبه هنا. الرمز يصلح مرة واحدة ولمدة 5 دقائق.</p>' +
        '<label for="pair-code">رمز الاقتران</label><input id="pair-code" inputmode="numeric" maxlength="8" autocomplete="off" required>' +
        '<label for="pair-name">اسم هذا الجهاز</label><input id="pair-name" value="جهاز لوحي" maxlength="40">' +
        '<p id="pair-msg" class="error-text"></p><button type="submit">اقتران</button></form>';
    document.body.appendChild(box);
    box.querySelector("form").addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const res = await fetch("/api/lan/pair", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code: document.getElementById("pair-code").value.trim(), device_name: document.getElementById("pair-name").value }) });
        const data = await res.json();
        if (res.ok && data.device_token) { localStorage.setItem("jias_device_token", data.device_token); location.reload(); }
        else document.getElementById("pair-msg").textContent = data.detail || "تعذر الاقتران.";
    });
});

// Owner convenience (this computer only): button that shows a fresh one-time pairing code when Wi-Fi access is on.
document.addEventListener("DOMContentLoaded", async () => {
    if (!["127.0.0.1", "localhost", "[::1]"].includes(location.hostname)) return;
    let status = {};
    try { status = await (await fetch("/api/lan/status")).json(); } catch (e) { return; }
    const bar = document.querySelector("#main-screen .nav-action");
    if (!bar) return;
    if (!status.lan_enabled) {
        // Small hint only: explains the existing feature, changes nothing.
        const hint = document.createElement("button");
        hint.type = "button"; hint.id = "lan-hint-btn";
        // على الهاتف يُعرض «الهاتف» فقط حتى يبقى الزر في سطر واحد؛ سطح المكتب كما هو.
        hint.innerHTML = '<span class="lan-hint-long">فتح على الهاتف أو التابلت؟</span>' +
                         '<span class="lan-hint-short">الهاتف</span>';
        hint.addEventListener("click", () => {
            window.jiasToast("لفتح البرنامج على الهاتف أو التابلت:\n1) أغلق البرنامج.\n2) شغّل START_HERE واختر 7.\n" +
                "3) اتبع العنوان ورمز الاقتران في النافذة السوداء.\nالجهاز لازم يكون على نفس شبكة الواي فاي.");
        });
        bar.prepend(hint);
        return;
    }
    const btn = document.createElement("button");
    btn.type = "button"; btn.id = "new-pair-code-btn"; btn.textContent = "رمز اقتران جديد";
    btn.addEventListener("click", async () => {
        const res = await fetch("/api/lan/new-code", { method: "POST" });
        const data = await res.json();
        window.jiasToast(res.ok ? `رمز الاقتران: ${data.code}\nصالح 5 دقائق ولمرة واحدة. اكتبه على الهاتف أو اللوحي.` : (data.detail || "تعذر إنشاء الرمز."));
    });
    bar.prepend(btn);
});
