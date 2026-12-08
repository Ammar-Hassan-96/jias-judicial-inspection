// ================= إدارة النماذج الاسترشادية =================
const btnTmplUploadZip = document.getElementById("btn-tmpl-upload-zip");
const btnTmplBrowse = document.getElementById("btn-tmpl-browse");
const btnTmplManage = document.getElementById("btn-tmpl-manage");

const tmplUploadPane = document.getElementById("tmpl-upload-pane");
const tmplBrowsePane = document.getElementById("tmpl-browse-pane");
const tmplManagePane = document.getElementById("tmpl-manage-pane");

function showTmplSection(section) {
    if (tmplUploadPane) tmplUploadPane.style.display = (section === "upload") ? "block" : "none";
    if (tmplBrowsePane) tmplBrowsePane.style.display = (section === "browse") ? "block" : "none";
    if (tmplManagePane) tmplManagePane.style.display = (section === "manage") ? "block" : "none";
}

if (btnTmplUploadZip) btnTmplUploadZip.addEventListener("click", () => showTmplSection("upload"));
if (btnTmplBrowse) {
    btnTmplBrowse.addEventListener("click", () => {
        showTmplSection("browse");
        loadTemplatesList();
    });
}
if (btnTmplManage) {
    btnTmplManage.addEventListener("click", () => {
        showTmplSection("manage");
        loadTemplatesList();
    });
}

const btnSubmitTmplUpload = document.getElementById("btn-submit-tmpl-upload");
if (btnSubmitTmplUpload) {
    btnSubmitTmplUpload.addEventListener("click", async () => {
        const cat = document.getElementById("tmpl-category-select").value;
        const targetDoc = document.getElementById("tmpl-target-doc")?.value.trim() || "";
        const topicTags = document.getElementById("tmpl-topic-tags")?.value.trim() || "";
        const rawText = document.getElementById("tmpl-raw-text").value.trim();
        const fileInput = document.getElementById("tmpl-file-input");
        const file = fileInput.files[0];

        const reviewedZipDocs=file&&/\.zip$/i.test(file.name)?getReviewedZipDocuments(fileInput):null;
        const pdfReviewComplete=Boolean(file&&/\.pdf$/i.test(file.name)&&pdfReviewState?.fileName===file.name&&pdfReviewState.sessionId&&(pdfReviewState.candidates||[]).every(row=>pdfReviewState.decisions?.[row.page]));
        const wordReviewConfirmed=Boolean(document.getElementById("tmpl-word-review-confirm")?.checked&&document.getElementById("tmpl-word-review-text")?.value.trim());

        btnSubmitTmplUpload.disabled = true;
        btnSubmitTmplUpload.textContent = "⏳ جاري إيداع النموذج كما هو...";

        const fd = new FormData();
        fd.append("category", cat);
        fd.append("target_doc_type", targetDoc);
        fd.append("topic_tags", topicTags);
        fd.append("raw_text", rawText);
        if (file) {
            fd.append("file", file);
            if(pdfReviewComplete)fd.append("pdf_review_session_id",pdfReviewState.sessionId);
            if(/\.docx$/i.test(file.name)&&wordReviewConfirmed)fd.append("reviewed_text",document.getElementById("tmpl-word-review-text").value);
            if(/\.zip$/i.test(file.name)&&reviewedZipDocs){fd.append("reviewed_zip_texts_json",JSON.stringify(reviewedZipDocs));fd.append("review_confirmed","true");}
        }

        try {
            const res = await fetch("/api/templates/upload", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                alert(uploadResultMessage(data));
                const prevBox = document.getElementById("tmpl-sanitized-preview");
                if (data.sanitized) {
                    prevBox.style.display = "block";
                    prevBox.innerHTML = `<strong>معاينة النسخة المنقحة:</strong><p style="font-size:12px; color:#556368; margin-top:5px;">${escapeHtml(data.sanitized)}...</p>`;
                } else {
                    prevBox.style.display = "none";
                }
                if (document.getElementById("tmpl-target-doc")) document.getElementById("tmpl-target-doc").value = "";
                if (document.getElementById("tmpl-topic-tags")) document.getElementById("tmpl-topic-tags").value = "";
                document.getElementById("tmpl-raw-text").value = "";
                fileInput.value = "";
                document.getElementById("tmpl-word-review-box").hidden=true;
                document.getElementById("tmpl-word-review-text").value="";
                document.getElementById("tmpl-word-review-confirm").checked=false;
                zipDepositReviewState.delete(fileInput);document.querySelector("#tmpl-pdf-review-slot [data-zip-deposit-review]")?.remove();
                resetPdfReview("اختر ملف PDF لعرض الصفحات المرشحة.");
                showTmplSection("browse");
                await loadTemplatesList();
            } else {
                alert(apiError(data) || "حدث خطأ أثناء رفع النموذج.");
            }
        } finally {
            btnSubmitTmplUpload.disabled = false;
            btnSubmitTmplUpload.textContent = "📥 إيداع النموذج كما هو (بلا تنقية ولا تعديل)";
        }
    });
}

let allTemplatesCache = [];

function renderTemplatesLists() {
    const container = document.getElementById("tmpl-cards-container");
    const manageContainer = document.getElementById("tmpl-manage-list-container");
    const term = (document.getElementById("tmpl-search-input")?.value || "").trim().toLowerCase();
    const cat = document.getElementById("tmpl-filter-select")?.value || "";
    const reviewState = document.getElementById("tmpl-filter-review")?.value || "";

    const list = allTemplatesCache.filter(t => {
        if (cat && t.category !== cat) return false;
        if (reviewState && referenceReviewState(t) !== reviewState) return false;
        if (!term) return true;
        return [t.title, t.snippet, t.target_doc_type, t.topic_tags, t.category]
            .some(v => String(v || "").toLowerCase().includes(term));
    });
    updateReviewSummary("tmpl-review-summary", allTemplatesCache, list.length);

    if (!allTemplatesCache.length) {
        if (container) container.innerHTML = `<div class="empty-files-msg">لا توجد نماذج استرشادية معتمدة حالياً.</div>`;
        if (manageContainer) manageContainer.innerHTML = `<div class="empty-files-msg">لا توجد نماذج لإدارتها.</div>`;
        return;
    }
    if (!list.length) {
        const none = `<div class="empty-files-msg">لا توجد نماذج مطابقة للبحث.</div>`;
        if (container) container.innerHTML = none;
        if (manageContainer) manageContainer.innerHTML = none;
        return;
    }

    const card = (t, withDelete) => {
        const id = Number(t.id);
        const chars = Number(t.content_length || String(t.snippet || "").length);
        const charsLabel = t.text_read_failed ? "تعذّرت قراءة النص الآن" : `${chars} حرف`;
        const readingNow = ["pending", "retry"].includes(String(t.derived_status || ""));
        return `
        <div style="border:1px solid #cbd5d8; border-right:5px solid #c59b27; border-radius:10px; padding:14px 18px; margin-bottom:10px; background:#f9fbfb;">
            <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
                <span style="background:#16323c; color:#c59b27; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:bold;">${escapeHtml(t.category)}</span>
                ${t.folder_path ? `<span style="background:#eef3f4; color:#16323c; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:bold;">📁 ${escapeHtml(t.folder_path)}</span>` : ''}
                ${t.target_doc_type ? `<span style="background:#e2ecef; color:#16323c; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:bold;">المحرر: ${escapeHtml(t.target_doc_type)}</span>` : ''}
                ${referenceReviewButton(t)}
                ${withDelete ? `<button type="button" class="btn-clear-action" style="background:#d9534f; margin-right:auto;" onclick="deleteReferenceAndRefresh(${id})">حذف النموذج</button>` : ''}
            </div>
            <h4 style="color:#16323c; margin:6px 0 4px 0;">${escapeHtml(t.title)}</h4>
            <p style="font-size:13px; color:#556368; line-height:1.5;">${escapeHtml(t.snippet)}...</p>
            <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:8px;">
                <button type="button" class="legal-ref-open-doc" onclick="openReferenceDocument(${id}, ${JSON.stringify(String(t.title || "")).replace(/"/g, "&quot;")})">📄 فتح المستند</button>
                <button type="button" class="legal-ref-expand" data-expand-target="${id}" onclick="toggleReferenceText(${id})">📖 عرض النص كاملاً (${charsLabel})</button>
                ${readingNow ? `<span class="legal-ref-reading" title="لم ينته استخراج نص هذا النموذج بعد، فلا يدخل بحث المساعد حتى ينتهي">⏳ قيد القراءة — لا يدخل بحث المساعد بعد</span>` : ""}
            </div>
            <pre class="legal-ref-fulltext" id="legal-ref-full-${id}" hidden dir="auto"></pre>
        </div>`;
    };

    // نفس ترتيب الأرشيف: مجلدات بترتيب ورودها، وتحت كل مجلد ملفاته
    const renderGrouped = (items, withDelete) => {
        const groups = new Map();
        items.forEach(item => {
            const folder = String(item.folder_path || "").trim();
            if (!groups.has(folder)) groups.set(folder, []);
            groups.get(folder).push(item);
        });
        return Array.from(groups.entries()).map(([folder, groupItems]) => `
            <div class="tmpl-folder-group" style="margin-bottom:14px;">
                <div style="font-weight:bold; color:#16323c; margin:0 0 6px; font-size:14px;">📁 ${escapeHtml(folder || "بدون فولدر")} <span style="color:#556368; font-weight:400;">(${groupItems.length})</span></div>
                ${groupItems.map(item => card(item, withDelete)).join("")}
            </div>`).join("");
    };

    if (container) container.innerHTML = renderGrouped(list, false);
    if (manageContainer) manageContainer.innerHTML = renderGrouped(list, true);
}

async function loadTemplatesList() {
    try {
        const res = await fetch("/api/templates/list");
        if (!res.ok) return;
        const data = await res.json();
        allTemplatesCache = data.templates || [];
        renderTemplatesLists();
    } catch (e) {
        console.error("خطأ في جلب النماذج", e);
    }
}

document.getElementById("tmpl-search-input")?.addEventListener("input", renderTemplatesLists);
document.getElementById("tmpl-filter-select")?.addEventListener("change", renderTemplatesLists);
document.getElementById("tmpl-filter-review")?.addEventListener("change", renderTemplatesLists);
