// ================= الإملاء الصوتي في كل خانات التطبيق =================
// وحدة واحدة تخدم كل الأقسام: لا زر بجانب كل خانة، وشريط واحد عائم خارج الأقسام
// (الأقسام تُخفى بـ display:none عند التنقل، فما يوضع داخلها يختفي).
//
// القواعد الثابتة:
// 1) النص يُدرج عند المؤشر ولا يستبدل شيئًا، ولا يغيّر أي سطر موجود.
// 2) لا يُحفظ شيء من الإملاء نفسه: النص يجلس في الخانة، والمستخدم يراجعه ويحفظ بنفسه.
// 3) أوامر الإضافة والتعديل (عدل/أضف/احذف) لا تُنفَّذ هنا إطلاقًا؛ مكانها لوحة المساعد.
//    ولا نُعيد كتابة كلماته: ما سُمع يُكتب كما سُمع.
// 4) أي فشل يعني: لم يُكتب شيء. لا إدراج جزئي.
// 5) زر «تراجع» إما يعمل فعلًا أو يختفي ويقول السبب. لا زر لا يفعل شيئًا.
(function () {
    "use strict";

    const MAX_SECONDS = 60;
    const ALLOWED_INPUT_TYPES = { text: 1, search: 1, url: 1, email: 1, tel: 1 };
    const COMMAND_HINT = /^(?:عدل|عدّل|أضف|اضف|احذف|افتح|ابحث|هات|غيّر|غير|صحح|صحّح|سجل|سجّل)\b/;

    let caret = null;          // { el, start, end } آخر موضع معروف للمؤشر
    let savedRange = null;     // لحقول contenteditable فقط
    let target = null;         // الخانة والموضع لحظة بدء التسجيل
    let recording = false;
    let discard = false;
    let ticker = null;
    let lastInsert = null;     // { el, start, length, text }
    const engine = { checked: false, ok: false, reason: "", hint: "" };

    let ui = null;             // عناصر الشريط بعد بنائه

    // ---------- أدوات ----------
    function esc(s) { return String(s == null ? "" : s); }

    // خانة قسم آخر ما زالت في الصفحة لكنها مخفية: الكتابة فيها كتابة في مكان لا يراه.
    function isVisible(node) {
        try {
            if (!node || !node.isConnected) return false;
            if (typeof node.getClientRects === "function" && node.getClientRects().length === 0) return false;
            return true;
        } catch (e) { return false; }
    }

    function qualifies(node) {
        if (!node || node.nodeType !== 1) return false;
        if (node.getAttribute && node.getAttribute("data-dictate") === "off") return false;
        if (node.disabled || node.readOnly) return false;
        const tag = node.tagName;
        if (tag === "TEXTAREA") return true;
        if (tag === "INPUT") {
            const t = (node.type || "text").toLowerCase();
            return Boolean(ALLOWED_INPUT_TYPES[t]);
        }
        if (node.isContentEditable) return true;
        return false;
    }

    function whyNot(node) {
        if (!node) return "اختر الخانة التي تريد الإملاء فيها أولًا.";
        const tag = node.tagName;
        const t = tag === "INPUT" ? (node.type || "text").toLowerCase() : "";
        if (t === "date" || t === "number" || t === "time" || t === "month" || t === "week") {
            return "هذا الحقل تاريخ أو رقم، والإملاء لا يكتب فيه. اكتبه يدويًا.";
        }
        if (t === "password") return "لا إملاء في خانات كلمات المرور.";
        if (node.disabled || node.readOnly) return "هذه الخانة للعرض فقط ولا تُكتب.";
        return "هذه الخانة لا تقبل الإملاء.";
    }

    function labelOf(node) {
        try {
            if (node.labels && node.labels.length) {
                const t = (node.labels[0].textContent || "").trim();
                if (t) return t.slice(0, 60);
            }
            const aria = (node.getAttribute("aria-label") || "").trim();
            if (aria) return aria.slice(0, 60);
            const cell = node.closest ? node.closest("td") : null;
            if (cell) {
                const row = cell.closest("tr");
                const head = row ? row.querySelector("th,td") : null;
                const name = head ? (head.textContent || "").trim() : "";
                return name ? "خلية «" + name.slice(0, 40) + "» في الجدول" : "خلية في الجدول";
            }
            const ph = (node.getAttribute("placeholder") || "").trim();
            if (ph) return "«" + ph.replace(/[:：]\s*$/, "").slice(0, 45) + "»";
        } catch (e) { /* التسمية للعرض فقط */ }
        return "الخانة المحددة";
    }

    function remember(node) {
        if (!qualifies(node)) return;
        if (node.isContentEditable) {
            const sel = window.getSelection();
            if (sel && sel.rangeCount && node.contains(sel.anchorNode)) {
                try { savedRange = sel.getRangeAt(0).cloneRange(); } catch (e) { savedRange = null; }
            }
            caret = { el: node, start: -1, end: -1 };
            return;
        }
        const start = typeof node.selectionStart === "number" ? node.selectionStart : 0;
        const end = typeof node.selectionEnd === "number" ? node.selectionEnd : start;
        caret = { el: node, start: start, end: end };
    }

    // ---------- الإدراج ----------
    function insertAt(node, at, text) {
        if (node.isContentEditable) {
            node.focus();
            const sel = window.getSelection();
            if (savedRange) { sel.removeAllRanges(); sel.addRange(savedRange); }
            else {
                const r = document.createRange();
                r.selectNodeContents(node); r.collapse(false);
                sel.removeAllRanges(); sel.addRange(r);
            }
            const tn = document.createTextNode(text);
            const r2 = sel.getRangeAt(0);
            r2.deleteContents(); r2.insertNode(tn);
            r2.setStartAfter(tn); r2.collapse(true);
            sel.removeAllRanges(); sel.addRange(r2);
            node.dispatchEvent(new Event("input", { bubbles: true }));
            return { el: node, start: -1, length: text.length, text: text, node: tn };
        }
        const value = node.value || "";
        const pos = Math.max(0, Math.min(at == null ? value.length : at, value.length));
        const before = value.slice(0, pos);
        const after = value.slice(pos);
        // مسافة قبل النص إن التصق بما قبله، ومسافة بعده إن التصق بما يليه
        const payload = (before && !/[\s\u00A0]$/.test(before) ? " " : "") + text +
                        (after && !/^[\s\u00A0،.:؛!؟)]/.test(after) ? " " : "");
        node.focus();
        try { node.setSelectionRange(pos, pos); } catch (e) { /* بعض الحقول لا تقبل التحديد */ }
        if (typeof node.setRangeText === "function") {
            node.setRangeText(payload, pos, pos, "end");
        } else {
            node.value = value.slice(0, pos) + payload + value.slice(pos);
        }
        // إبلاغ التطبيق كما لو كتب بيده: بعض أزرار الحفظ تُفعَّل بمستمع input، وبدونها
        // يُكتب النص على الشاشة ويبقى زر الحفظ معطّلًا.
        node.dispatchEvent(new Event("input", { bubbles: true }));
        const end = pos + payload.length;
        try { node.setSelectionRange(end, end); } catch (e) { /* المؤشر ليس ضروريًا */ }
        return { el: node, start: pos, length: payload.length, text: payload };
    }

    function undoInsert() {
        const rec = lastInsert;
        if (!rec) return;
        const node = rec.el;
        if (!node || !node.isConnected) {
            hideUndo();
            setStatus("تغيّر الحقل أو أُعيد بناؤه بعد الإدراج، فلا يمكن التراجع الآن. النص موجود في الخانة، راجعه واحذف ما لا تريده.");
            return;
        }
        if (node.isContentEditable) {
            if (rec.node && rec.node.isConnected && rec.node.textContent === rec.text) {
                const parent = rec.node.parentNode;
                rec.node.remove();
                node.dispatchEvent(new Event("input", { bubbles: true }));
                lastInsert = null; hideUndo();
                setStatus("تم التراجع، وعاد الحقل كما كان قبل الإملاء.");
                if (parent) { try { node.focus(); } catch (e) {} }
            } else {
                hideUndo();
                setStatus("تغيّر الحقل بعد الإدراج، فلم أتراجع كي لا أحذف شيئًا كتبته أنت.");
            }
            return;
        }
        const value = node.value || "";
        if (value.slice(rec.start, rec.start + rec.length) !== rec.text) {
            hideUndo();
            setStatus("تغيّر الحقل بعد الإدراج، فلم أتراجع كي لا أحذف شيئًا كتبته أنت. احذف النص بنفسك إن أردت.");
            return;
        }
        node.focus();
        node.setRangeText("", rec.start, rec.start + rec.length, "end");
        node.dispatchEvent(new Event("input", { bubbles: true }));
        try { node.setSelectionRange(rec.start, rec.start); } catch (e) { /* لا شيء */ }
        lastInsert = null;
        hideUndo();
        setStatus("تم التراجع، وعاد الحقل كما كان قبل الإملاء.");
    }

    // ---------- الشريط ----------
    function build() {
        if (ui || document.getElementById("jias-dictate")) return;
        const style = document.createElement("style");
        style.textContent = [
            "#jias-dictate{position:fixed;left:16px;bottom:88px;z-index:9998;max-width:min(420px,calc(100vw - 32px));",
            "background:#fff;border:1px solid #dbe3ec;border-radius:14px;box-shadow:0 12px 32px #0f172a2e;",
            "padding:10px 12px;font:inherit;font-size:14px;direction:rtl;text-align:right;color:#0f172a}",
            "#jias-dictate .jd-row{display:flex;align-items:center;gap:8px}",
            "#jias-dictate button{font:inherit;border-radius:10px;border:1px solid #0f766e;background:#fff;color:#0f766e;",
            "padding:7px 12px;cursor:pointer}",
            "#jias-dictate button:disabled{opacity:.5;cursor:not-allowed;border-color:#9aa;color:#667}",
            "#jias-dictate button.jd-primary{background:#0f766e;color:#fff}",
            "#jias-dictate button.jd-rec{background:#b91c1c;border-color:#b91c1c;color:#fff}",
            "#jias-dictate button.jd-quiet{border-color:#cbd5d8;color:#33505c}",
            "#jias-dictate .jd-status{margin-top:6px;font-size:12.5px;line-height:1.5;color:#33505c;min-height:1em}",
            "#jias-dictate .jd-hint{margin-top:4px;font-size:12px;color:#8a6d1a}",
            "#jias-dictate .jd-fallback{margin-top:6px;display:none}",
            "#jias-dictate .jd-fallback textarea{width:100%;box-sizing:border-box;min-height:52px;border:1px solid #cbd5d8;",
            "border-radius:8px;padding:6px;font:inherit;font-size:13px}",
            "#jias-dictate .jd-flash{animation:jdflash 1.6s ease-out}",
            "@keyframes jdflash{0%{box-shadow:0 0 0 3px #0f766e66}100%{box-shadow:0 0 0 0 #0f766e00}}",
            "@media (max-width:640px){#jias-dictate{left:8px;right:8px;bottom:88px;max-width:none}}"
        ].join("");
        document.head.appendChild(style);

        const box = document.createElement("div");
        box.id = "jias-dictate";
        box.setAttribute("role", "region");
        box.setAttribute("aria-label", "الإملاء الصوتي");

        const row = document.createElement("div");
        row.className = "jd-row";

        const mic = document.createElement("button");
        mic.type = "button"; mic.id = "jias-dictate-btn"; mic.className = "jd-primary";
        mic.textContent = "إملاء صوتي"; mic.disabled = true;

        const undo = document.createElement("button");
        undo.type = "button"; undo.id = "jias-dictate-undo"; undo.className = "jd-quiet";
        undo.textContent = "تراجع"; undo.style.display = "none";

        const status = document.createElement("div");
        status.className = "jd-status"; status.id = "jias-dictate-status";
        status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");

        const hint = document.createElement("div");
        hint.className = "jd-hint"; hint.id = "jias-dictate-hint"; hint.style.display = "none";

        const fb = document.createElement("div");
        fb.className = "jd-fallback"; fb.id = "jias-dictate-fallback";
        const fbText = document.createElement("textarea");
        fbText.readOnly = true; fbText.id = "jias-dictate-fallback-text";
        const fbNote = document.createElement("div");
        fbNote.className = "jd-status";
        fbNote.textContent = "لم أجد الخانة بعد التفريغ، فلم أكتب شيئًا. انسخ النص وألصقه حيث تريد.";
        const fbCopy = document.createElement("button");
        fbCopy.type = "button"; fbCopy.className = "jd-quiet"; fbCopy.textContent = "نسخ النص";
        fbCopy.onclick = () => {
            try {
                fbText.select();
                document.execCommand("copy");
                setStatus("تم نسخ النص.");
            } catch (e) { setStatus("انسخ النص يدويًا من الصندوق."); }
        };
        fb.appendChild(fbNote); fb.appendChild(fbText); fb.appendChild(fbCopy);

        row.appendChild(mic); row.appendChild(undo);
        box.appendChild(row); box.appendChild(status); box.appendChild(hint); box.appendChild(fb);
        document.body.appendChild(box);

        // منع الشريط من سرقة التركيز: يبقى المؤشر في الخانة مكانه
        box.addEventListener("mousedown", (e) => { if (e.target.tagName === "BUTTON") e.preventDefault(); });

        mic.onclick = () => { if (recording) stopDictation(false); else startDictation(); };
        undo.onclick = undoInsert;

        ui = { box: box, mic: mic, undo: undo, status: status, hint: hint, fb: fb, fbText: fbText };

        document.addEventListener("keydown", (e) => {
            const key = (e.key || "").toLowerCase();
            if ((e.ctrlKey || e.metaKey) && e.shiftKey && key === "d") {
                e.preventDefault();
                if (recording) stopDictation(false); else startDictation();
            } else if (key === "escape" && recording) {
                e.preventDefault();
                stopDictation(true);
            }
        });
    }

    function setStatus(text) { if (ui) ui.status.textContent = text || ""; }
    function setHint(text) {
        if (!ui) return;
        ui.hint.textContent = text || "";
        ui.hint.style.display = text ? "block" : "none";
    }
    function showUndo() { if (ui) ui.undo.style.display = ""; }
    function hideUndo() { if (ui) ui.undo.style.display = "none"; }
    function hideFallback() { if (ui) { ui.fb.style.display = "none"; ui.fbText.value = ""; } }
    function showFallback(text) {
        if (!ui) return;
        ui.fbText.value = text;
        ui.fb.style.display = "block";
        setStatus("لم أجد الخانة بعد التفريغ، فلم أكتب شيئًا.");
    }

    function currentTarget() {
        const active = document.activeElement;
        if (qualifies(active) && isVisible(active)) return active;
        if (caret && caret.el && caret.el.isConnected && isVisible(caret.el)) return caret.el;
        return null;
    }

    function paintEngine() {
        if (!ui) return;
        if (recording) return;
        if (!engine.checked) {
            ui.mic.disabled = true;
            ui.mic.className = "jd-quiet";
            setStatus("جارٍ التحقق من محرك الصوت…");
            return;
        }
        if (!engine.ok) {
            ui.mic.disabled = true;
            ui.mic.className = "jd-quiet";
            setStatus((engine.reason || "محرك التعرف على الصوت غير متاح على هذا الجهاز.") + "\n" +
                (engine.hint || "ثبّته مرة واحدة: Setup_Voice_Arabic.cmd"));
            return;
        }
        const t = currentTarget();
        if (!t) {
            // لا نُعطّل الزر هنا: التركيز قد لا يصل إلينا كحدث في بعض الحالات،
            // والزر المعطّل بلا سبب مفهوم أسوأ من زر يشرح عند الضغط. الضغط نفسه يعيد حساب الهدف.
            ui.mic.disabled = false;
            ui.mic.className = "jd-quiet";
            const active = document.activeElement;
            const reason = (active && active !== document.body && active.tagName !== "HTML")
                ? whyNot(active) : "اختر الخانة التي تريد الإملاء فيها أولًا، ثم اضغط «إملاء صوتي».";
            setStatus(reason);
            return;
        }
        ui.mic.disabled = false;
        ui.mic.className = "jd-primary";
        setStatus("سيُكتب في: " + labelOf(t) + " — اضغط «إملاء صوتي» (أو Ctrl+Shift+D) واتكلم.");
    }

    function paintRecording(on) {
        if (!ui) return;
        if (on) {
            ui.mic.textContent = "إيقاف وإدراج";
            ui.mic.className = "jd-rec";
            ui.mic.disabled = false;
        } else {
            ui.mic.textContent = "إملاء صوتي";
            paintEngine();
        }
    }

    // ---------- فحص المحرك ----------
    // 401 تعني أن الخزنة مقفلة: ليست إجابة نهائية، وليست سببًا لإعادة السؤال كل ثانية
    // ونصف 120 مرة. ننتظر تغيّر الجلسة ثم نسأل مرة واحدة. وانقطاع الشبكة وحده له
    // انتظار متضاعف (2 ثم 4 ثم 8 ثوانٍ) بحد خمس محاولات.
    let tries = 0;
    let pending = null;
    let armed = false;
    function armOnSession() {
        if (armed || typeof window.onSessionChange !== "function") return;
        armed = true;
        window.onSessionChange(function (token) {
            armed = false;
            if (!token) return;                 // ما زالت مقفلة
            tries = 0;
            checkEngine(false);
        });
    }
    function backoff() {
        if (tries >= 5) {
            engine.checked = true;
            engine.ok = false;
            engine.reason = "لم أستطع الوصول إلى خدمة الصوت داخل البرنامج. أعد تشغيل البرنامج ثم أعد تحميل الصفحة.";
            paintEngine();
            return;
        }
        const wait = Math.min(30000, 2000 * Math.pow(2, tries));
        tries += 1;
        setTimeout(() => checkEngine(true), wait);
    }
    function checkEngine(retry) {
        if (pending) return pending;
        pending = fetch("/api/voice/status")
            .then((r) => r.json().then((d) => ({ status: r.status, d: d || {} }))
                                         .catch(() => ({ status: r.status, d: {} })))
            .then((res) => {
                pending = null;
                if (res.status === 404) {
                    // 404 هنا ليس انقطاعًا مؤقتًا: مسار الصوت غير مسجَّل أصلًا لأن ملفًا من
                    // ملفات البرنامج لم يُحمَّل. لا فائدة من إعادة المحاولة، بل نقول السبب.
                    engine.checked = true;
                    engine.ok = false;
                    engine.reason = "ميزة الصوت غير محمّلة في هذه النسخة من البرنامج: ملف من ملفات البرنامج ناقص.";
                    engine.hint = "انسخ مجلد البرنامج كاملًا من النسخة الأصلية، ولا تستبدل ملفات فردية، ثم أعد التشغيل.";
                    paintEngine();
                    return false;
                }
                if (res.status === 401) {
                    // الخزنة مقفلة: ننتظر فتحها بدل مؤقت يعيد السؤال بلا فائدة.
                    engine.checked = false;
                    engine.ok = false;
                    engine.reason = "الخزنة مقفلة: افتح الخزنة بكلمة المرور، وسيُفحص محرك الصوت تلقائيًا بعد الفتح.";
                    engine.hint = "";
                    paintEngine();
                    armOnSession();
                    return false;
                }
                if (res.status < 200 || res.status >= 300) {
                    if (retry) { backoff(); return false; }
                    engine.checked = true;
                    engine.ok = false;
                    engine.reason = "لم أستطع التحقق من محرك الصوت. تأكد أن الخزنة مفتوحة ثم أعد تحميل الصفحة.";
                    paintEngine();
                    return false;
                }
                engine.checked = true;
                engine.ok = Boolean(res.d.available);
                engine.reason = res.d.reason || "";
                paintEngine();
                return true;
            })
            .catch(() => {
                pending = null;
                if (retry) { backoff(); return false; }
                engine.checked = true;
                engine.ok = false;
                engine.reason = "لم أستطع الوصول إلى خدمة الصوت داخل البرنامج. أعد تشغيل البرنامج ثم أعد تحميل الصفحة.";
                paintEngine();
                return false;
            });
        return pending;
    }

    // ---------- التسجيل ----------
    async function startDictation() {
        if (recording || !ui) return;
        if (!engine.checked) { setStatus("جارٍ التحقق من محرك الصوت…"); await checkEngine(false); }
        if (!engine.ok) { paintEngine(); return; }
        if (!window.jiasVoice || !window.jiasVoice.start) {
            setStatus("وحدة التسجيل لم تُحمَّل في هذه الصفحة. أعد تحميل الصفحة.");
            return;
        }

        const active = document.activeElement;
        let node = qualifies(active) && isVisible(active) ? active
            : (caret && caret.el && caret.el.isConnected && isVisible(caret.el) ? caret.el : null);
        if (!node) {
            setStatus(active && !qualifies(active) ? whyNot(active) : "اختر الخانة التي تريد الإملاء فيها أولًا.");
            return;
        }
        const useCaret = caret && caret.el === node;
        const start = useCaret ? caret.start : (typeof node.selectionStart === "number" ? node.selectionStart : 0);
        const end = useCaret ? caret.end : start;
        target = { el: node, start: start, end: end };
        hideFallback();
        setHint("");

        recording = true; discard = false;
        paintRecording(true);
        const startedAt = Date.now();
        const fieldName = labelOf(node);
        setStatus("جارٍ التسجيل… 0ث / " + MAX_SECONDS + "ث — سيُكتب في: " + fieldName);
        ticker = setInterval(() => {
            const s = Math.floor((Date.now() - startedAt) / 1000);
            setStatus("جارٍ التسجيل… " + s + "ث / " + MAX_SECONDS + "ث — سيُكتب في: " + fieldName);
            if (s >= MAX_SECONDS) stopDictation(false);
        }, 500);

        try {
            await window.jiasVoice.start((audio) => handleAudio(audio), (on) => { if (!on) paintRecording(false); }, MAX_SECONDS);
        } catch (e) {
            clearInterval(ticker); ticker = null; recording = false; paintRecording(false);
            setStatus("لم يبدأ التسجيل. جرّب مرة أخرى.");
            return;
        }
        if (!window.jiasVoice.isRecording()) {
            clearInterval(ticker); ticker = null; recording = false; paintRecording(false);
            setStatus("لم يبدأ التسجيل، والمتصفح لم يسمح باستخدام الميكروفون.");
        }
    }

    function stopDictation(cancel) {
        if (!recording) return;
        if (cancel) discard = true;
        if (window.jiasVoice && window.jiasVoice.stop) {
            window.jiasVoice.stop((audio) => handleAudio(audio), (on) => { if (!on) paintRecording(false); });
        }
    }

    async function handleAudio(audio) {
        if (ticker) { clearInterval(ticker); ticker = null; }
        const wasCancel = discard;
        recording = false; discard = false;
        paintRecording(false);
        if (wasCancel) { setStatus("أُلغي التسجيل، ولم يُكتب شيء."); return; }
        if (!audio) { setStatus("لم يُسجَّل صوت، ولم يُكتب شيء."); return; }

        const tgt = target;
        const t0 = Date.now();
        setStatus("جارٍ التفريغ على هذا الجهاز… 0ث");
        const spin = setInterval(() => {
            setStatus("جارٍ التفريغ على هذا الجهاز… " + Math.floor((Date.now() - t0) / 1000) + "ث");
        }, 500);

        let data = null, ok = false, detail = "";
        try {
            const r = await fetch("/api/voice/transcribe", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ audio: audio, mode: "dictate" })
            });
            ok = r.ok;
            data = await r.json().catch(() => ({}));
            if (!ok) detail = (data && data.detail) || "";
        } catch (e) {
            clearInterval(spin);
            setStatus("تعذر الاتصال بمحرك الصوت المحلي، ولم يُكتب شيء.");
            return;
        }
        clearInterval(spin);

        if (!ok) { setStatus(detail || "تعذر التفريغ، ولم يُكتب شيء."); return; }
        const text = String((data && data.transcript) || "").trim();
        if (!text) { setStatus("لم أسمع شيئًا، ولم يُكتب شيء."); return; }

        if (!tgt || !tgt.el || !tgt.el.isConnected || !isVisible(tgt.el)) { showFallback(text); return; }

        lastInsert = insertAt(tgt.el, tgt.start, text);
        showUndo();
        setHint("");
        try {
            tgt.el.classList.remove("jd-flash");
            void tgt.el.offsetWidth;
            tgt.el.classList.add("jd-flash");
            setTimeout(() => { try { tgt.el.classList.remove("jd-flash"); } catch (e) {} }, 1800);
        } catch (e) { /* التأثير للعرض فقط */ }
        setStatus("أُضيف النص عند المؤشر في: " + labelOf(tgt.el) + " — راجعه ثم احفظ.");
        if (COMMAND_HINT.test(text)) {
            setHint("هذا يشبه أمرًا. أوامر الإضافة والتعديل تُنفَّذ من لوحة المساعد، ولم يُنفَّذ شيء الآن.");
        }
    }

    window.jiasDictate = {
        start: startDictation,
        stop: () => stopDictation(false),
        cancel: () => stopDictation(true),
        undo: undoInsert,
        status: () => (engine.ok ? "ready" : (engine.checked ? "unavailable" : "checking")),
        reason: () => engine.reason
    };

    document.addEventListener("focusin", (e) => {
        remember(e.target);
        if (!recording) paintEngine();
    }, true);
    document.addEventListener("focusout", (e) => { remember(e.target); }, true);
    document.addEventListener("selectionchange", () => {
        const a = document.activeElement;
        if (a && qualifies(a)) remember(a);
    });

    function boot() {
        build();
        paintEngine();          // سطر الحالة لا يبقى فارغًا أثناء الفحص
        checkEngine(true);
    }
    document.addEventListener("DOMContentLoaded", boot);
    setTimeout(boot, 1200);
})();
