// ================= إدارة المكتبة القانونية وقاعدة البيانات =================
const btnLegalDepositSingle = document.getElementById("btn-legal-deposit-single");
const btnLegalDepositZip = document.getElementById("btn-legal-deposit-zip");
const btnLegalBrowse = document.getElementById("btn-legal-browse");
const btnLegalUpdateChecker = document.getElementById("btn-legal-update-checker");
const btnLegalClear = document.getElementById("btn-legal-clear");

const legalDepositPane = document.getElementById("legal-deposit-pane");
const legalBrowsePane = document.getElementById("legal-browse-pane");
const legalUpdatePane = document.getElementById("legal-update-pane");
const legalClearPane = document.getElementById("legal-clear-pane");

function showLegalSection(section) {
    if (legalDepositPane) legalDepositPane.style.display = (section === "deposit") ? "block" : "none";
    if (legalBrowsePane) legalBrowsePane.style.display = (section === "browse") ? "block" : "none";
    if (legalUpdatePane) legalUpdatePane.style.display = (section === "update") ? "block" : "none";
    if (legalClearPane) legalClearPane.style.display = (section === "clear") ? "block" : "none";
}

if (btnLegalDepositSingle) {
    btnLegalDepositSingle.addEventListener("click", () => {
        document.getElementById("deposit-pane-title").textContent = "رفع ملف قانوني إلى المكتبة";
        showLegalSection("deposit");
    });
}

if (btnLegalDepositZip) {
    btnLegalDepositZip.addEventListener("click", () => {
        document.getElementById("deposit-pane-title").textContent = "رفع مكتبة ZIP بفولدراتها";
        showLegalSection("deposit");
    });
}

if (btnLegalBrowse) {
    btnLegalBrowse.addEventListener("click", () => {
        showLegalSection("browse");
        loadLegalReferencesList();
    });
}

if (btnLegalUpdateChecker) {
    btnLegalUpdateChecker.addEventListener("click", () => {
        showLegalSection("update");
        populateUpdateSelect();
    });
}

// الرفع: الملف ← المعاينة ← الرفع. لا تصنيف ولا عنوان ولا تواريخ سريان ولا نص يدوي.
const btnSubmitLegalDeposit = document.getElementById("btn-submit-legal-deposit");
if (btnSubmitLegalDeposit) {
    btnSubmitLegalDeposit.addEventListener("click", async () => {
        const fileInput = document.getElementById("legal-file-input");
        const file = fileInput.files[0];

        if (!file) {
            alert("اختر ملف المكتبة أولاً (PDF أو Word أو ZIP أو صورة).");
            return;
        }
        const zipState=file&&/\.zip$/i.test(file.name)?legalZipSession(fileInput):null;
        if(file&&/\.zip$/i.test(file.name)&&!zipState){alert("انتظر ظهور قائمة مستندات الأرشيف، ثم أعد اختيار الملف إن لم تظهر.");return;}
        const pdfReviewComplete=Boolean(file&&/\.pdf$/i.test(file.name)&&pdfReviewState?.fileName===file.name&&pdfReviewState.sessionId&&(pdfReviewState.candidates||[]).every(row=>pdfReviewState.decisions?.[row.page]));
        const wordReviewConfirmed=Boolean(document.getElementById("legal-word-review-confirm")?.checked&&document.getElementById("legal-word-review-text")?.value.trim());

        btnSubmitLegalDeposit.disabled = true;
        btnSubmitLegalDeposit.textContent = "⏳ جاري رفع الملفات إلى المكتبة...";

        const fd = new FormData();
        // الأرشيف يُرفع مرة واحدة عند المراجعة، والإيداع يقرأ النسخة المحفوظة نفسها
        if(zipState){fd.append("zip_session_id",zipState.token);fd.append("review_confirmed","true");}
        const replaceOld=document.getElementById("legal-replace-old");
        if(replaceOld&&replaceOld.checked){fd.append("replace_old","true");}
        else{fd.append("file",file);}
        if(pdfReviewComplete)fd.append("pdf_review_session_id",pdfReviewState.sessionId);
        if(/\.docx$/i.test(file.name)&&wordReviewConfirmed)fd.append("reviewed_text",document.getElementById("legal-word-review-text").value);

        try {
            const res = await fetch("/api/legal/deposit", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                const statusBox = document.getElementById("legal-deposit-status");
                if (statusBox) {
                    statusBox.hidden = false;
                    statusBox.textContent = uploadResultMessage(data);
                }
                fileInput.value = "";
                document.getElementById("legal-word-review-box").hidden=true;
                document.getElementById("legal-word-review-text").value="";
                document.getElementById("legal-word-review-confirm").checked=false;
                zipDepositReviewState.delete(fileInput);document.querySelector("#legal-pdf-review-slot [data-zip-deposit-review]")?.remove();
                resetPdfReview("اختر ملف PDF لعرض الصفحات المرشحة.");
                showLegalSection("browse");
                await loadLegalReferencesList();
            } else {
                alert(apiError(data) || "حدث خطأ أثناء الرفع.");
            }
        } finally {
            btnSubmitLegalDeposit.disabled = false;
            btnSubmitLegalDeposit.textContent = "⬆️ استيراد الملفات إلى المكتبة كما هي";
        }
    });
}

// ---------- تفريغ المكتبة بالكامل: معاينة الأرقام ثم عبارة تأكيد حرفية ----------
// العبارة ثابتة في الواجهة كمان، فلو تعذّر جلب الأرقام يفضل يعرف يكتب إيه ويكمّل.
const CLEAR_PHRASE_FALLBACK = "حذف المكتبة";
let legalClearPhrase = CLEAR_PHRASE_FALLBACK;
let legalClearCountsOk = false;

function legalClearFailMessage(err) {
    const counts = document.getElementById("legal-clear-counts");
    const keeps = document.getElementById("legal-clear-keeps");
    legalClearCountsOk = false;
    const why = !err ? "لا رد من البرنامج"
        : (err.name === "TypeError" ? "مفيش اتصال بالبرنامج"
        : (err.message || "لا رد من البرنامج"));
    if (counts) counts.textContent = "تعذّر حساب الأرقام الآن (" + why + ").";
    if (keeps) keeps.textContent = "تقدر تكمّل برضه: الحذف بيتم فورًا بعد كتابة العبارة. أو دوس «إعادة حساب الأرقام» لو حبيت تشوف الأرقام.";
}

async function loadLegalClearPreview() {
    const counts = document.getElementById("legal-clear-counts");
    const keeps = document.getElementById("legal-clear-keeps");
    const label = document.getElementById("legal-clear-phrase-label");
    const phraseInput = document.getElementById("legal-clear-phrase");
    const confirmBtn = document.getElementById("btn-legal-clear-confirm");
    legalClearPhrase = CLEAR_PHRASE_FALLBACK;
    if (label) label.textContent = legalClearPhrase;     // العبارة ظاهرة من أول لحظة
    if (counts) counts.textContent = "جارٍ حساب ما سيُحذف…";
    if (keeps) keeps.textContent = "";
    if (confirmBtn) confirmBtn.disabled = true;
    if (phraseInput) phraseInput.value = "";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
        const res = await fetch("/api/legal/clear-preview", { signal: controller.signal });
        if (!res.ok) {
            legalClearFailMessage(new Error("رد البرنامج " + res.status));
            return;
        }
        const data = await res.json();
        legalClearPhrase = String(data.phrase || CLEAR_PHRASE_FALLBACK);
        if (label) label.textContent = legalClearPhrase;
        if (data.ok === false) {
            legalClearFailMessage(new Error("الخادم: " + (data.note || "سبب غير معروف")));
            return;
        }
        legalClearCountsOk = true;
        if (counts) {
            counts.innerHTML = data.references
                ? `سيُحذف <strong>${data.references}</strong> مرجعًا، ومعها <strong>${data.files}</strong> ملفًا محفوظًا (الملفات الأصلية كما رُفعت).`
                : "المكتبة فارغة أصلًا؛ لا شيء يُحذف.";
        }
        if (keeps) keeps.textContent = "لن يُمس: " + (data.keeps || []).join("، ") + `. النماذج الاسترشادية عندك: ${data.templates}.`;
        if (label) label.textContent = legalClearPhrase;
        if (confirmBtn) confirmBtn.disabled = true;   // لا يتفعّل إلا بعبارة التأكيد الحرفية
    } catch (err) {
        legalClearFailMessage(err && err.name === "AbortError" ? new Error("ما وصلش رد في ١٠ ثوانٍ") : err);
    } finally {
        clearTimeout(timer);
    }
}

const btnLegalClearRetry = document.getElementById("btn-legal-clear-retry");
if (btnLegalClearRetry) {
    btnLegalClearRetry.addEventListener("click", () => { loadLegalClearPreview(); });
}

if (btnLegalClear) {
    btnLegalClear.addEventListener("click", () => {
        showLegalSection("clear");
        loadLegalClearPreview();
    });
}

const legalClearPhraseInput = document.getElementById("legal-clear-phrase");
if (legalClearPhraseInput) {
    legalClearPhraseInput.addEventListener("input", () => {
        const confirmBtn = document.getElementById("btn-legal-clear-confirm");
        if (!confirmBtn) return;
        const ready = legalClearPhraseInput.value.trim() === (legalClearPhrase || CLEAR_PHRASE_FALLBACK);
        confirmBtn.disabled = !ready;
    });
}

const btnLegalClearConfirm = document.getElementById("btn-legal-clear-confirm");
if (btnLegalClearConfirm) {
    btnLegalClearConfirm.addEventListener("click", async () => {
        const statusBox = document.getElementById("legal-clear-status");
        if (legalClearPhraseInput.value.trim() !== (legalClearPhrase || CLEAR_PHRASE_FALLBACK)) return;
        btnLegalClearConfirm.disabled = true;
        btnLegalClearConfirm.textContent = "⏳ جارٍ أخذ نسخة احتياطية ثم الحذف...";
        const fd = new FormData();
        fd.append("confirm_text", legalClearPhraseInput.value.trim());
        try {
            const res = await fetch("/api/legal/clear-library", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) { showApiError(res); return; }
            if (statusBox) {
                statusBox.hidden = false;
                statusBox.textContent = data.message || "تم تفريغ المكتبة.";
            }
            legalClearPhraseInput.value = "";
            await loadLegalClearPreview();
            await loadLegalReferencesList();
        } catch (err) {
            if (statusBox) { statusBox.hidden = false; statusBox.textContent = "تعذر الحذف: " + err; }
        } finally {
            btnLegalClearConfirm.textContent = "🗑️ حذف كل مراجع المكتبة وملفاتها المحفوظة";
            btnLegalClearConfirm.disabled = true;
        }
    });
}

// ---------- شجرة فولدرات المكتبة ----------
let legalRefsCache = [];
let legalSelectedFolder = null;            // null = كل المكتبة
const legalExpandedFolders = new Set();

// فتح الفولدرات والفولدر المختار يفضلوا زي ما هو بعد إعادة تحميل الصفحة
const LEGAL_TREE_KEY = "jias_legal_tree_v1";
function saveLegalTreeState() {
    try {
        localStorage.setItem(LEGAL_TREE_KEY, JSON.stringify({
            expanded: Array.from(legalExpandedFolders), folder: legalSelectedFolder || ""
        }));
    } catch (e) { /* التخزين المحلي اختياري */ }
}
function restoreLegalTreeState() {
    try {
        const raw = localStorage.getItem(LEGAL_TREE_KEY);
        if (!raw) return;
        const saved = JSON.parse(raw) || {};
        (saved.expanded || []).forEach(path => legalExpandedFolders.add(String(path)));
        if (saved.folder) legalSelectedFolder = String(saved.folder);
    } catch (e) { /* تجاهل حالة قديمة تالفة */ }
}
restoreLegalTreeState();

function legalFolderOf(ref) {
    return String((ref && ref.folder_path) || "").trim();
}

function buildLegalFolderTree(refs) {
    // first = ترتيب أول ظهور داخل الأرشيف (id تصاعدي = ترتيب الرفع)، فالشجرة تترتب زي الأرشيف لا أبجديًا
    const root = { name: "المكتبة القانونية", path: "", children: new Map(), count: 0, first: Infinity };
    refs.forEach(ref => {
        const order = Number(ref.id) || 0;
        root.count += 1;
        if (order && order < root.first) root.first = order;
        const path = legalFolderOf(ref);
        if (!path) return;
        let node = root;
        let acc = "";
        path.split("/").map(part => part.trim()).filter(Boolean).forEach(part => {
            acc = acc ? `${acc}/${part}` : part;
            if (!node.children.has(part)) node.children.set(part, { name: part, path: acc, children: new Map(), count: 0, first: order });
            node = node.children.get(part);
            node.count += 1;
            if (order && (!node.first || order < node.first)) node.first = order;
        });
    });
    return root;
}

function renderLegalTree() {
    const tree = document.getElementById("legal-tree");
    if (!tree) return;
    const root = buildLegalFolderTree(legalRefsCache);
    const rows = [];
    rows.push(`<button type="button" class="legal-tree-node legal-tree-root${legalSelectedFolder ? "" : " is-active"}" data-folder="">
        📚 المكتبة القانونية <span class="legal-tree-count">${root.count}</span></button>`);
    const walk = (node, depth) => {
        Array.from(node.children.values())
            .sort((a, b) => (a.first || 0) - (b.first || 0) || a.name.localeCompare(b.name, "ar"))
            .forEach(child => {
                const hasChildren = child.children.size > 0;
                const expanded = legalExpandedFolders.has(child.path)
                    || legalSelectedFolder === child.path
                    || (legalSelectedFolder || "").startsWith(child.path + "/");
                rows.push(`<div class="legal-tree-row" style="--legal-depth:${depth}">
                    <button type="button" class="legal-tree-toggle" data-tree-toggle="${escapeHtml(child.path)}" aria-label="فتح أو طوي ${escapeHtml(child.name)}">${hasChildren ? (expanded ? "▾" : "◂") : "•"}</button>
                    <button type="button" class="legal-tree-node${legalSelectedFolder === child.path ? " is-active" : ""}" data-folder="${escapeHtml(child.path)}">📁 ${escapeHtml(child.name)} <span class="legal-tree-count">${child.count}</span></button>
                </div>`);
                if (expanded) walk(child, depth + 1);
            });
    };
    walk(root, 0);
    tree.innerHTML = rows.join("");
}

function selectLegalFolder(path) {
    legalSelectedFolder = path ? path : null;
    if (path) legalExpandedFolders.add(path);
    saveLegalTreeState();
    renderLegalTree();
    renderLegalFiles();
}

document.getElementById("legal-tree")?.addEventListener("click", (event) => {
    const toggle = event.target.closest("[data-tree-toggle]");
    if (toggle) {
        const path = toggle.getAttribute("data-tree-toggle");
        if (legalExpandedFolders.has(path)) legalExpandedFolders.delete(path); else legalExpandedFolders.add(path);
        saveLegalTreeState();
        renderLegalTree();
        return;
    }
    const node = event.target.closest("[data-folder]");
    if (node) selectLegalFolder(node.getAttribute("data-folder") || "");
});

// ---------- عارض المستند الأصلي: الملف المحفوظ كما هو، أوفلاين ----------
const viewerState = { id: 0, kind: "", pages: 0, page: 1, tab: "doc", title: "", note: "" };
let viewerUrls = [];

function closeViewer() {
    const overlay = document.getElementById("jias-doc-viewer");
    if (overlay) overlay.style.display = "none";
    viewerUrls.forEach(url => { try { URL.revokeObjectURL(url); } catch (e) {} });
    viewerUrls = [];
}

function ensureViewer() {
    if (document.getElementById("jias-doc-viewer")) return;
    const overlay = document.createElement("div");
    overlay.id = "jias-doc-viewer";
    overlay.style.cssText = "position:fixed;inset:0;z-index:10000;background:rgba(10,25,30,.55);display:none;align-items:center;justify-content:center;padding:18px;";
    overlay.innerHTML = `
      <div style="background:#fff;color:#111;border-radius:12px;width:min(1100px,96vw);height:min(88vh,900px);display:flex;flex-direction:column;overflow:hidden;direction:rtl;box-shadow:0 8px 40px rgba(0,0,0,.35)">
        <div style="display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid #dde;flex-wrap:wrap">
          <strong id="jias-doc-title" style="flex:1;min-width:120px;font-size:.95em"></strong>
          <button type="button" id="jias-doc-tab-doc" class="jias-doc-tab">📄 المستند</button>
          <button type="button" id="jias-doc-tab-text" class="jias-doc-tab">📝 النص المستخرج</button>
          <button type="button" id="jias-doc-close">✕ إغلاق</button>
        </div>
        <div id="jias-doc-note" style="display:none;padding:6px 14px;background:#fff8e1;color:#8a6d1a;font-size:.85em"></div>
        <div id="jias-doc-toolbar" style="display:none;align-items:center;gap:8px;padding:6px 14px;border-bottom:1px solid #eef;font-size:.9em"></div>
        <div id="jias-doc-body" style="flex:1;overflow:auto;background:#f4f6f7;padding:14px;text-align:center"></div>
      </div>`;
    document.body.appendChild(overlay);
    overlay.addEventListener("click", event => { if (event.target === overlay) closeViewer(); });
    document.getElementById("jias-doc-close").addEventListener("click", closeViewer);
    document.getElementById("jias-doc-tab-doc").addEventListener("click", () => { viewerState.tab = "doc"; renderViewer(); });
    document.getElementById("jias-doc-tab-text").addEventListener("click", () => { viewerState.tab = "text"; renderViewer(); });
    document.addEventListener("keydown", event => { if (event.key === "Escape") closeViewer(); });
}

window.openReferenceDocument = async function (id, title) {
    ensureViewer();
    document.getElementById("jias-doc-viewer").style.display = "flex";
    viewerState.id = Number(id);
    viewerState.title = title || "";
    viewerState.tab = "doc";
    viewerState.page = 1;
    viewerState.kind = "";
    viewerState.pages = 0;
    viewerState.note = "";
    document.getElementById("jias-doc-title").textContent = title || "المستند";
    document.getElementById("jias-doc-body").innerHTML = `<p style="color:#556">جارٍ فتح الملف المحفوظ…</p>`;
    try {
        const res = await fetch(`/api/references/${Number(id)}/document`);
        const info = await res.json();
        if (!res.ok) throw new Error(apiError(info) || "تعذر فتح المستند.");
        viewerState.kind = info.kind || "";
        viewerState.pages = Number(info.pages || 0);
        viewerState.note = info.note || "";
        document.getElementById("jias-doc-title").textContent = info.filename || title || "المستند";
    } catch (error) {
        document.getElementById("jias-doc-body").innerHTML =
            `<p style="color:#a33">${escapeHtml(error.message || "تعذر فتح المستند.")}</p>`;
        return;
    }
    renderViewer();
};

function renderViewer() {
    const note = document.getElementById("jias-doc-note");
    note.style.display = viewerState.note ? "block" : "none";
    note.textContent = viewerState.note || "";
    document.getElementById("jias-doc-tab-doc").style.fontWeight = viewerState.tab === "doc" ? "700" : "400";
    document.getElementById("jias-doc-tab-text").style.fontWeight = viewerState.tab === "text" ? "700" : "400";
    if (viewerState.tab === "text") renderViewerText(); else renderViewerDocument();
}

async function renderViewerDocument() {
    const body = document.getElementById("jias-doc-body");
    const toolbar = document.getElementById("jias-doc-toolbar");
    toolbar.style.display = "none";
    toolbar.textContent = "";
    const kind = viewerState.kind;
    if (kind === "pdf") {
        toolbar.style.display = "flex";
        const counter = document.createElement("span");
        counter.id = "jias-doc-page-counter";
        counter.textContent = `${viewerState.page} / ${viewerState.pages || "?"}`;
        const prev = document.createElement("button"); prev.type = "button"; prev.textContent = "◂ السابقة";
        prev.onclick = () => { if (viewerState.page > 1) { viewerState.page -= 1; renderViewerDocument(); } };
        const next = document.createElement("button"); next.type = "button"; next.textContent = "التالية ▸";
        next.onclick = () => { if (viewerState.page < viewerState.pages) { viewerState.page += 1; renderViewerDocument(); } };
        const jump = document.createElement("input"); jump.type = "number"; jump.min = "1"; jump.max = String(viewerState.pages || 1);
        jump.value = String(viewerState.page); jump.style.width = "70px";
        jump.onchange = () => {
            const wanted = Math.max(1, Math.min(Number(jump.value) || 1, viewerState.pages || 1));
            viewerState.page = wanted; renderViewerDocument();
        };
        toolbar.append(prev, counter, next, document.createTextNode("انتقل إلى:"), jump);
        body.innerHTML = `<p style="color:#556">جارٍ رسم الصفحة…</p>`;
        try {
            const res = await fetch(`/api/references/${viewerState.id}/document/page/${viewerState.page}`);
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                throw new Error(apiError(data) || "تعذر رسم الصفحة.");
            }
            const url = URL.createObjectURL(await res.blob());
            viewerUrls.push(url);
            body.innerHTML = "";
            const img = document.createElement("img");
            img.src = url; img.alt = `صفحة ${viewerState.page}`;
            img.style.cssText = "max-width:100%;background:#fff;box-shadow:0 2px 12px rgba(0,0,0,.15)";
            body.appendChild(img);
        } catch (error) {
            body.innerHTML = `<p style="color:#a33">${escapeHtml(error.message)}</p>`;
        }
        return;
    }
    if (kind === "image") {
        body.innerHTML = `<p style="color:#556">جارٍ تحميل الصورة…</p>`;
        try {
            const res = await fetch(`/api/references/${viewerState.id}/document/file`);
            if (!res.ok) throw new Error("تعذر تحميل الصورة المحفوظة.");
            const url = URL.createObjectURL(await res.blob());
            viewerUrls.push(url);
            body.innerHTML = "";
            const img = document.createElement("img");
            img.src = url; img.alt = "المستند";
            img.style.cssText = "max-width:100%;background:#fff;box-shadow:0 2px 12px rgba(0,0,0,.15)";
            body.appendChild(img);
        } catch (error) {
            body.innerHTML = `<p style="color:#a33">${escapeHtml(error.message)}</p>`;
        }
        return;
    }
    if (kind === "word" || kind === "sheet" || kind === "slides" || kind === "text") {
        body.innerHTML = `<p style="color:#556">جارٍ تجهيز عرض المستند…</p>`;
        try {
            const res = await fetch(`/api/references/${viewerState.id}/document/html`);
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                // سبب واضح، ولو كان للملف نص مستخرج نفتح تاب النص تلقائيًا بدل تركه يبحث عنه
                const message = apiError(data) || "تعذر عرض ملف Word.";
                if (data.has_text) {
                    viewerState.tab = "text";
                    document.getElementById("jias-doc-tab-text").style.fontWeight = "700";
                    document.getElementById("jias-doc-tab-doc").style.fontWeight = "400";
                    await renderViewerText();
                    const holder = document.getElementById("jias-doc-body");
                    holder.insertAdjacentHTML("afterbegin",
                        `<p style="color:#a33;background:#fff3f3;padding:8px 12px;border-radius:6px">${escapeHtml(message)}</p>`);
                } else {
                    body.innerHTML = `<p style="color:#a33">${escapeHtml(message)}</p>`;
                }
                return;
            }
            body.innerHTML = "";
            const frame = document.createElement("iframe");
            frame.style.cssText = "width:100%;height:100%;border:0;background:#fff";
            frame.setAttribute("sandbox", "allow-same-origin");
            frame.srcdoc = data.html || "";
            // مستند Word قد يكون صورًا فقط (صفحات ممسوحة داخل الملف): الصور معروضة فعلًا،
            // فلا يجوز أن نستبدلها برسالة «لا نص». الرسالة للحالة التي لا نص فيها ولا صورة.
            const judgeFrame = (retry) => {
                let doc;
                try { doc = frame.contentDocument; } catch (e) { return; }   // لا نعطّل العرض لو تعذر الفحص
                const inner = doc && doc.body;
                if (!inner) return;
                if (String(inner.innerText || "").trim()) {
                    document.getElementById("jias-doc-image-note")?.remove();
                    return;
                }
                if (inner.querySelector("img,table,svg,video,canvas")) {
                    if (!document.getElementById("jias-doc-image-note")) {
                        const note = document.createElement("p");
                        note.id = "jias-doc-image-note";
                        note.style.cssText = "color:#8a6d1a;background:#fff8e1;padding:8px 12px;border-radius:6px;margin:0 0 8px";
                        note.textContent = "هذا المستند صور فقط؛ النص في تاب «النص المستخرج» بعد انتهاء القراءة الآلية.";
                        body.insertBefore(note, frame);
                    }
                    return;
                }
                // لا نص ولا صورة: نعطي الإطار مهلة رسم واحدة قبل الحكم، فلا نتهم تحميلًا بطيئًا
                if (retry) { setTimeout(() => judgeFrame(false), 250); return; }
                body.innerHTML = `<p style="color:#a33">هذا المستند لا يحتوي نصًا ولا صورًا قابلة للعرض. افتح تاب «النص المستخرج» أو الملف الأصلي.</p>`;
            };
            frame.addEventListener("load", () => {
                // إطار srcdoc يُطلق تحميلًا لصفحته الفارغة أولًا؛ لا نحكم على تلك اللحظة
                try { if (frame.contentDocument?.URL === "about:blank") return; } catch (e) { return; }
                requestAnimationFrame(() => judgeFrame(true));
            });
            body.appendChild(frame);
        } catch (error) {
            body.innerHTML = `<p style="color:#a33">${escapeHtml(error.message)}</p>`;
        }
        return;
    }
    body.innerHTML = `<p style="color:#556">${escapeHtml(viewerState.note || "هذه الصيغة لا تُعرض داخل البرنامج. يمكنك تنزيل الملف الأصلي كما هو.")}</p>`;
}

async function renderViewerText() {
    const body = document.getElementById("jias-doc-body");
    const toolbar = document.getElementById("jias-doc-toolbar");
    toolbar.style.display = "none";
    body.innerHTML = `<p style="color:#556">جارٍ تحميل النص المستخرج…</p>`;
    try {
        const res = await fetch(`/api/references/${viewerState.id}/text`);
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر تحميل النص.");
        const text = String(data.content || "").trim();
        body.innerHTML = "";
        const note = document.createElement("p");
        note.style.cssText = "color:#8a6d1a;font-size:.85em;text-align:right;margin:0 0 8px";
        note.textContent = data.source_note || (text ? "" : "لا يوجد نص مستخرج لهذا السجل.");
        const pre = document.createElement("pre");
        pre.dir = "auto";
        pre.style.cssText = "white-space:pre-wrap;text-align:right;background:#fff;padding:18px;border-radius:8px;line-height:1.9;font-family:inherit;font-size:1rem";
        pre.textContent = text || "لا يوجد نص مستخرج لهذا السجل.";
        body.append(note, pre);
    } catch (error) {
        body.innerHTML = `<p style="color:#a33">${escapeHtml(error.message)}</p>`;
    }
}

// ---------- بطاقات الملفات ----------
function legalRefCard(ref) {
    const folder = legalFolderOf(ref) || "جذر المكتبة";
    const id = Number(ref.id);
    const chars = Number(ref.content_length || String(ref.snippet || "").length);
    const charsLabel = ref.text_read_failed ? "تعذّرت قراءة النص الآن" : `${chars} حرف`;
    const code = String(ref.doc_code || "").trim();
    const hits = Number(ref.match_count || 0);
    const snippet = String(ref.snippet || "");
    // ملف قيد قراءة نصه: يُعلن على البطاقة نفسها بدل أن يبدو ناقصًا أو غير موجود في بحث المساعد
    const readingNow = ["pending", "retry"].includes(String(ref.derived_status || ""));
    return `
        <article class="legal-ref-card" data-ref-id="${id}">
            <div class="legal-ref-card-head">
                <div class="legal-ref-meta">
                    ${code ? `<span class="legal-ref-code" title="كود المستند داخل المنظومة">🏷️ ${escapeHtml(code)}</span>` : ""}
                    <span class="legal-ref-badge">📁 ${escapeHtml(folder)}</span>
                    ${referenceReviewButton(ref)}
                </div>
                <button type="button" class="legal-ref-delete" onclick="deleteReferenceAndRefresh(${id})">حذف</button>
            </div>
            <h4 class="legal-ref-title">${escapeHtml(ref.title)}</h4>
            <p class="legal-ref-snippet">${escapeHtml(snippet)}${/…$/.test(snippet) ? "" : "…"}${hits > 1 ? ` <span class="legal-ref-hits">(${hits} إصابة في النص)</span>` : ""}</p>
            <div class="legal-ref-actions">
                <button type="button" class="legal-ref-open-doc" onclick="openReferenceDocument(${id}, ${JSON.stringify(String(ref.title || "")).replace(/"/g, "&quot;")})">📄 فتح المستند</button>
                <button type="button" class="legal-ref-expand" data-expand-target="${id}" onclick="toggleReferenceText(${id})">📖 عرض النص كاملاً (${charsLabel})</button>
                <button type="button" class="legal-ref-map-btn" onclick="openLegalReferenceMap(${id})">🗺️ خريطة المواد</button>
                ${readingNow ? `<span class="legal-ref-reading" title="لم ينته استخراج نص هذا الملف بعد، فلا يدخل بحث المساعد حتى ينتهي">⏳ قيد القراءة — لا يدخل بحث المساعد بعد</span>` : ""}
            </div>
            <pre class="legal-ref-fulltext" id="legal-ref-full-${id}" hidden dir="auto"></pre>
            <div class="legal-ref-map" id="legal-ref-map-${id}" hidden></div>
        </article>`;
}

// عرض النص الكامل داخل نفس الصفحة: زر واحد يفتح النص كله ويطويه، بلا صفحة أخرى
window.toggleReferenceText = async function (id) {
    const box = document.getElementById(`legal-ref-full-${Number(id)}`);
    const button = document.querySelector(`[data-expand-target="${Number(id)}"]`);
    if (!box) return;
    if (!box.hidden) {
        box.hidden = true;
        if (button) button.textContent = box.dataset.collapsedLabel || "📖 عرض النص كاملاً";
        return;
    }
    if (!box.dataset.loaded) {
        if (button) { button.dataset.collapsedLabel = button.textContent; button.disabled = true; button.textContent = "⏳ جاري تحميل النص..."; }
        try {
            const res = await fetch(`/api/references/${Number(id)}/text`);
            const data = await res.json();
            if (!res.ok) throw new Error(apiError(data) || "تعذر تحميل النص الكامل.");
            box.textContent = (data.content || "").trim() || "لا يوجد نص محفوظ لهذا السجل.";
            box.dataset.loaded = "1";
        } catch (error) {
            if (button) { button.disabled = false; button.textContent = button.dataset.collapsedLabel || "📖 عرض النص كاملاً"; }
            alert(error.message || "تعذر تحميل النص الكامل.");
            return;
        }
        if (button) button.disabled = false;
    }
    box.hidden = false;
    if (button) button.textContent = "📖 طوي النص";
    // النص يُفتح حيث يقرأ المستخدم: لو خرج عن الشاشة يُقرَّب إليه بدل تركه يبحث عنه
    const rect = box.getBoundingClientRect();
    if (rect.top < 0 || rect.top > window.innerHeight - 80) box.scrollIntoView({ block: "start" });
};

let legalFullTextResults = null;    // نتائج البحث في النص الكامل من السيرفر
let legalFullTextQuery = "";
let legalSearchTimer = null;

function setLegalSearchStatus(text) {
    const box = document.getElementById("legal-search-status");
    if (box) box.textContent = text || "";
}

async function runLegalFullTextSearch(query) {
    const params = new URLSearchParams({ q: query, limit: "300" });
    const reviewState = document.getElementById("legal-filter-review")?.value || "";
    if (reviewState) params.set("state", reviewState);
    if (legalSelectedFolder) params.set("folder", legalSelectedFolder);
    const res = await fetch(`/api/references/search?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(apiError(data) || "تعذر البحث في النص الكامل.");
    legalFullTextResults = data.references || [];
    legalFullTextQuery = query;
    return legalFullTextResults;
}

function renderLegalFiles() {
    const container = document.getElementById("legal-references-container");
    if (!container) return;
    const query = (document.getElementById("legal-search-input")?.value || "").trim();
    const lowered = query.toLowerCase();
    const reviewState = document.getElementById("legal-filter-review")?.value || "";
    const useFullText = legalFullTextResults !== null && query.length >= 3 && legalFullTextQuery === query;

    let refs;
    if (useFullText) {
        refs = legalFullTextResults.slice();   // السيرفر بحث في النص الكامل المخزّن كله
    } else {
        refs = legalRefsCache.slice();
        if (legalSelectedFolder) {
            refs = refs.filter(ref => {
                const path = legalFolderOf(ref);
                return path === legalSelectedFolder || path.startsWith(legalSelectedFolder + "/");
            });
        }
        if (lowered) {
            refs = refs.filter(ref => String(ref.title || "").toLowerCase().includes(lowered)
                || String(ref.snippet || "").toLowerCase().includes(lowered)
                || String(ref.doc_code || "").toLowerCase().includes(lowered)
                || legalFolderOf(ref).toLowerCase().includes(lowered));
        }
        if (reviewState) refs = refs.filter(ref => referenceReviewState(ref) === reviewState);
    }
    // ترتيب الأرشيف: الـid تصاعدي هو ترتيب الرفع داخل الـZIP. البحث في النص الكامل يفضل بترتيب صلته.
    if (!useFullText && !lowered) {
        refs.sort((a, b) => (Number(a.id) || 0) - (Number(b.id) || 0));
    }
    const viewKey = `${legalSelectedFolder || ""}|${query}|${reviewState}`;
    if (viewKey !== legalLastViewKey) { legalLastViewKey = viewKey; legalShownCount = LEGAL_FILE_PAGE; }

    updateReviewSummary("legal-review-summary", useFullText ? refs : legalRefsCache, refs.length);
    const pathBar = document.getElementById("legal-folder-path-bar");
    if (pathBar) pathBar.textContent = legalSelectedFolder ? `الفولدر الحالي: ${legalSelectedFolder}` : "الفولدر الحالي: كل المكتبة";

    if (!refs.length) {
        container.innerHTML = `<div class="empty-files-msg">${query
            ? "لا يوجد نص مطابق في المكتبة كلها."
            : "لا توجد ملفات مطابقة في هذا الفولدر."}</div>`;
        return;
    }
    // تحميل تدريجي: نرسم دفعة أولى فقط، والباقي بزرار — تفضل سريعة لو الفولدر فيه ألف مرجع
    const visible = refs.slice(0, legalShownCount);
    container.innerHTML = visible.map(legalRefCard).join("")
        + (refs.length > visible.length
            ? `<div class="legal-load-more-wrap"><button type="button" class="legal-load-more" onclick="legalShowMoreFiles()">عرض المزيد (${refs.length - visible.length} متبقي)</button></div>`
            : "");
}

const LEGAL_FILE_PAGE = 60;
let legalShownCount = LEGAL_FILE_PAGE;
let legalLastViewKey = "";
window.legalShowMoreFiles = function () {
    legalShownCount += LEGAL_FILE_PAGE;
    renderLegalFiles();
};

async function loadLegalReferencesList() {
    try {
        const res = await fetch("/api/references/list");
        const data = await res.json();
        legalRefsCache = (data.references || []).filter(r => !isTemplateDoc(r));
        saveLegalTreeState();
        if (legalSelectedFolder && !legalRefsCache.some(r => legalFolderOf(r).startsWith(legalSelectedFolder))) {
            legalSelectedFolder = null;   // الفولدر اختفى بعد الحذف أو التعديل
        }
        renderLegalTree();
        renderLegalFiles();
    } catch (e) {
        console.error("خطأ في تحميل المكتبة القانونية", e);
    }
}

document.getElementById("legal-search-input")?.addEventListener("input", (event) => {
    const query = (event.target.value || "").trim();
    clearTimeout(legalSearchTimer);
    if (query.length < 3) {
        legalFullTextResults = null;
        legalFullTextQuery = "";
        setLegalSearchStatus("");
        renderLegalFiles();
        return;
    }
    legalSearchTimer = setTimeout(async () => {
        setLegalSearchStatus("جارٍ البحث في النص الكامل لكل مراجع المكتبة…");
        try {
            const found = await runLegalFullTextSearch(query);
            setLegalSearchStatus(`بحث في النص الكامل: ${found.length} مرجع مطابق لـ «${query}» من أصل ${legalRefsCache.length}.`);
        } catch (error) {
            legalFullTextResults = null;
            legalFullTextQuery = "";
            setLegalSearchStatus(error.message || "تعذر البحث في النص الكامل.");
        }
        renderLegalFiles();
    }, 350);
});
document.getElementById("legal-filter-review")?.addEventListener("change", () => {
    const query = (document.getElementById("legal-search-input")?.value || "").trim();
    if (query.length >= 3 && legalFullTextResults !== null) {
        void runLegalFullTextSearch(query).then(renderLegalFiles).catch(() => renderLegalFiles());
        return;
    }
    renderLegalFiles();
});

// ---------- خريطة المواد المستخرجة آليًا ----------
function legalMapPane() { return document.getElementById("legal-map-pane"); }

async function openLibraryMap() {
    const pane = legalMapPane();
    if (!pane) return;
    pane.hidden = false;
    const list = document.getElementById("legal-map-list");
    const units = document.getElementById("legal-map-units");
    if (units) { units.hidden = true; units.innerHTML = ""; }
    if (list) list.innerHTML = `<div class="empty-files-msg">جارٍ بناء خريطة المواد…</div>`;
    pane.scrollIntoView({ block: "start" });   // الخريطة العامة تظهر في أول القسم، فتُقرَّب للقارئ
    try {
        const res = await fetch("/api/legal/map?limit=300");
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر بناء خريطة المواد.");
        const summary = document.getElementById("legal-map-summary");
        if (summary) {
            const ocrMissing = Number(data.ocr_missing_count || 0);
            const readingNow = Number(data.reading_pending_count || 0);
            summary.textContent = `${data.document_count} مرجع في المكتبة؛ ${data.unit_count} وحدة مفهرسة آليًا؛ ${data.unmapped_count} مرجع بلا خريطة.`
                + (readingNow ? ` ${readingNow} ملف قيد القراءة الآن.` : "")
                + (ocrMissing ? ` ${ocrMissing} ملفات محتاجة قارئ OCR عربي غير متسطب على هذا الجهاز، فتُقرأ بعد تثبيته.` : "")
                + (data.pending_unknown ? " تعذّر الآن فحص ما هو قيد القراءة، فالأرقام قد تكون ناقصة." : "");
        }
        if (list) {
            list.innerHTML = (data.documents || []).map(doc => `
                <button type="button" class="legal-map-doc${doc.mapped ? "" : " is-unmapped"}" onclick="openLegalReferenceMap(${Number(doc.id)})">
                    <span class="legal-map-doc-title">${escapeHtml(doc.title)}</span>
                    <span class="legal-map-doc-meta">${escapeHtml(doc.doc_code || "")} · ${escapeHtml(doc.folder_path || "جذر المكتبة")} · ${doc.unit_count} وحدة · ${doc.char_count} حرف</span>
                </button>`).join("") || `<div class="empty-files-msg">لا توجد مراجع في المكتبة بعد.</div>`;
        }
    } catch (error) {
        if (list) list.innerHTML = `<div class="empty-files-msg">${escapeHtml(error.message || "تعذر بناء خريطة المواد.")}</div>`;
    }
}

// خريطة مرجع واحد تُعرض حيث يقرأ المستخدم: داخل بطاقة المرجع نفسها إن كانت معروضة على الشاشة.
// قبل ذلك كانت تُعرض دائمًا في أول القسم، فمن يقرأ مستندًا في آخر القائمة يضطر للصعود لأعلى الصفحة
// ليرى الملخص والمواد والأقسام التي طلبها. الخريطة العامة (زر «خريطة المواد») تبقى في أول القسم.
window.openLegalReferenceMap = async function (id) {
    const pane = legalMapPane();
    const units = document.getElementById("legal-map-units");
    if (!pane || !units) return;
    const inline = document.getElementById(`legal-ref-map-${Number(id)}`);
    const host = inline || units;
    if (inline) {
        // الخريطة العامة (لو كانت مفتوحة) تُغلق: خريطة المرجع تظهر في بطاقته هو، فلا تبقى خانة فارغة فوق
        units.hidden = true;
        units.innerHTML = "";
        pane.hidden = true;
        inline.hidden = false;
    } else {
        pane.hidden = false;
        units.hidden = false;
    }
    const loading = `<div class="empty-files-msg">جارٍ قراءة خريطة المرجع…</div>`;
    host.innerHTML = loading;
    const bringIntoView = () => {
        const box = inline || pane;
        const rect = box.getBoundingClientRect();
        if (rect.top < 0 || rect.top > window.innerHeight - 120) box.scrollIntoView({ block: inline ? "start" : "start" });
    };
    if (inline) bringIntoView();
    try {
        const res = await fetch(`/api/references/${Number(id)}/map`);
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر قراءة خريطة المرجع.");
        const title = document.getElementById("legal-map-title");
        if (title) title.textContent = `🗺️ خريطة: ${data.title}`;
        const head = inline
            ? `<div class="legal-map-head"><strong>🗺️ خريطة: ${escapeHtml(data.title || "")}</strong><button type="button" class="legal-ref-delete" onclick="closeLegalReferenceMap(${Number(id)})">إغلاق</button></div>`
            : "";
        if (!data.units || !data.units.length) {
            host.innerHTML = head + (data.text_read_failed
                ? `<div class="empty-files-msg">تعذّرت قراءة نص هذا المرجع من القاعدة الآن، فلا يمكن عرض خريطته. أعد المحاولة؛ وإن تكرر، فالخلل في القراءة لا في الملف نفسه.</div>`
                : `<div class="empty-files-msg">هذا المرجع بلا نص مخزّن، فلا خريطة له. أعد إيداعه بنص مقروء ليدخل الخريطة.</div>`);
            bringIntoView();
            return;
        }
        const kindLabel = data.units[0].kind === "page" ? "صفحة" : data.units[0].kind === "article" ? "مادة" : "مقطع";
        host.innerHTML = head + `<p class="legal-map-units-head">${data.units.length} ${kindLabel} مستخرجة آليًا من النص المخزّن — بلا مراجعة بشرية، فهي فهرس للوصول لا اعتماد.</p>` +
            data.units.map(unit => `
                <div class="legal-map-unit">
                    <div class="legal-map-unit-head">
                        <strong>${Number(unit.unit_no) === 0 ? "تمهيد قبل المادة الأولى" : `${kindLabel} ${unit.unit_no}`}</strong>
                        <span class="legal-map-keywords">${escapeHtml(unit.keywords || "بلا كلمات مفتاحية")}</span>
                    </div>
                    <p class="legal-map-unit-preview">${escapeHtml(unit.preview || unit.label || "")}</p>
                </div>`).join("");
        bringIntoView();
    } catch (error) {
        host.innerHTML = `<div class="empty-files-msg">${escapeHtml(error.message || "تعذر قراءة خريطة المرجع.")}</div>`;
        bringIntoView();
    }
};

window.closeLegalReferenceMap = function (id) {
    const inline = document.getElementById(`legal-ref-map-${Number(id)}`);
    if (!inline) return;
    inline.hidden = true;
    inline.innerHTML = "";
};

document.getElementById("btn-legal-map")?.addEventListener("click", () => void openLibraryMap());
document.getElementById("btn-legal-map-close")?.addEventListener("click", () => {
    const pane = legalMapPane();
    if (pane) pane.hidden = true;
});

async function populateUpdateSelect() {
    const sel = document.getElementById("update-target-select");
    if (!sel) return;
    try {
        const res = await fetch("/api/references/list");
        const data = await res.json();
        const refs = (data.references || []).filter(r => !isTemplateDoc(r));
        sel.innerHTML = `<option value="">-- اختر المرجع المراد تحديثه --</option>` +
            refs.map(r => `<option value="${r.id}">${escapeHtml(r.title)} (${escapeHtml(r.folder_path || r.doc_type)})</option>`).join("");
    } catch (e) {
        console.error("خطأ", e);
    }
}

const btnApplyLegalUpdate = document.getElementById("btn-apply-legal-update");
if (btnApplyLegalUpdate) {
    btnApplyLegalUpdate.addEventListener("click", async () => {
        const refId = document.getElementById("update-target-select").value;
        const newTitle = document.getElementById("update-new-title").value.trim();
        const newContent = document.getElementById("update-new-content").value.trim();

        if (!refId || !newTitle || !newContent) {
            alert("يرجى اختيار المرجع السابق وإدخال عنوان وتصريح التعديل الجديد.");
            return;
        }

        const fd = new FormData();
        fd.append("ref_id", refId);
        fd.append("new_title", newTitle);
        fd.append("new_content", newContent);
        fd.append("effective_from", document.getElementById("update-effective-from")?.value || "");

        const res = await fetch("/api/legal/update-check", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            const box = document.getElementById("legal-update-result-box");
            box.style.display = "block";
            box.innerHTML = `<strong>✅ نتيجة التحديث:</strong> ${esc(data.comparison)}`;
            await populateUpdateSelect();
            await loadAllReferences();
        }
    });
}



// فتح قسم المكتبة يعيد تحميل القائمة تلقائيًا (كانت تبقى فارغة حتى يضغط المستخدم)
(function bindLegalSectionAutoLoad(){
    const link = document.querySelector('[data-target="section-legal-library"]');
    if (!link) return;
    link.addEventListener("click", () => setTimeout(() => {
        if (typeof loadLegalReferencesList === "function") loadLegalReferencesList();
    }, 400));
})();
