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

// ---------- بطاقات الملفات ----------
function legalRefCard(ref) {
    const folder = legalFolderOf(ref) || "جذر المكتبة";
    const id = Number(ref.id);
    const chars = Number(ref.content_length || String(ref.snippet || "").length);
    const code = String(ref.doc_code || "").trim();
    const hits = Number(ref.match_count || 0);
    const snippet = String(ref.snippet || "");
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
                <button type="button" class="legal-ref-expand" data-expand-target="${id}" onclick="toggleReferenceText(${id})">📖 عرض النص كاملاً (${chars} حرف)</button>
                <button type="button" class="legal-ref-map-btn" onclick="openLegalReferenceMap(${id})">🗺️ خريطة المواد</button>
            </div>
            <pre class="legal-ref-fulltext" id="legal-ref-full-${id}" hidden dir="auto"></pre>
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
    try {
        const res = await fetch("/api/legal/map?limit=300");
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر بناء خريطة المواد.");
        const summary = document.getElementById("legal-map-summary");
        if (summary) {
            summary.textContent = `${data.document_count} مرجع في المكتبة؛ ${data.unit_count} وحدة مفهرسة آليًا؛ ${data.unmapped_count} مرجع بلا خريطة.`;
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

window.openLegalReferenceMap = async function (id) {
    const pane = legalMapPane();
    const units = document.getElementById("legal-map-units");
    if (!pane || !units) return;
    pane.hidden = false;
    units.hidden = false;
    units.innerHTML = `<div class="empty-files-msg">جارٍ قراءة خريطة المرجع…</div>`;
    try {
        const res = await fetch(`/api/references/${Number(id)}/map`);
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر قراءة خريطة المرجع.");
        const title = document.getElementById("legal-map-title");
        if (title) title.textContent = `🗺️ خريطة: ${data.title}`;
        if (!data.units || !data.units.length) {
            units.innerHTML = `<div class="empty-files-msg">هذا المرجع بلا نص مخزّن، فلا خريطة له. أعد إيداعه بنص مقروء ليدخل الخريطة.</div>`;
            return;
        }
        const kindLabel = data.units[0].kind === "page" ? "صفحة" : data.units[0].kind === "article" ? "مادة" : "مقطع";
        units.innerHTML = `<p class="legal-map-units-head">${data.units.length} ${kindLabel} مستخرجة آليًا من النص المخزّن — بلا مراجعة بشرية، فهي فهرس للوصول لا اعتماد.</p>` +
            data.units.map(unit => `
                <div class="legal-map-unit">
                    <div class="legal-map-unit-head">
                        <strong>${Number(unit.unit_no) === 0 ? "تمهيد قبل المادة الأولى" : `${kindLabel} ${unit.unit_no}`}</strong>
                        <span class="legal-map-keywords">${escapeHtml(unit.keywords || "بلا كلمات مفتاحية")}</span>
                    </div>
                    <p class="legal-map-unit-preview">${escapeHtml(unit.preview || unit.label || "")}</p>
                </div>`).join("");
    } catch (error) {
        units.innerHTML = `<div class="empty-files-msg">${escapeHtml(error.message || "تعذر قراءة خريطة المرجع.")}</div>`;
    }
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
