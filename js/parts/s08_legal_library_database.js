// ================= إدارة المكتبة القانونية وقاعدة البيانات =================
const btnLegalDepositSingle = document.getElementById("btn-legal-deposit-single");
const btnLegalDepositZip = document.getElementById("btn-legal-deposit-zip");
const btnLegalBrowse = document.getElementById("btn-legal-browse");
const btnLegalUpdateChecker = document.getElementById("btn-legal-update-checker");

const legalDepositPane = document.getElementById("legal-deposit-pane");
const legalBrowsePane = document.getElementById("legal-browse-pane");
const legalUpdatePane = document.getElementById("legal-update-pane");

function showLegalSection(section) {
    if (legalDepositPane) legalDepositPane.style.display = (section === "deposit") ? "block" : "none";
    if (legalBrowsePane) legalBrowsePane.style.display = (section === "browse") ? "block" : "none";
    if (legalUpdatePane) legalUpdatePane.style.display = (section === "update") ? "block" : "none";
}

if (btnLegalDepositSingle) {
    btnLegalDepositSingle.addEventListener("click", () => {
        document.getElementById("deposit-pane-title").textContent = "1. إيداع مرجع قانوني مفرد";
        showLegalSection("deposit");
    });
}

if (btnLegalDepositZip) {
    btnLegalDepositZip.addEventListener("click", () => {
        document.getElementById("deposit-pane-title").textContent = "2. رفع ملف ZIP ومستندات متعددة";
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

const btnSubmitLegalDeposit = document.getElementById("btn-submit-legal-deposit");
if (btnSubmitLegalDeposit) {
    btnSubmitLegalDeposit.addEventListener("click", async () => {
        const cat = document.getElementById("legal-ref-category").value;
        const title = document.getElementById("legal-ref-title").value.trim();
        const topicTags = document.getElementById("legal-ref-tags")?.value.trim() || "";
        const effFrom = document.getElementById("legal-eff-from")?.value || "";
        const effTo = document.getElementById("legal-eff-to")?.value || "";
        const rawText = document.getElementById("legal-raw-text").value.trim();
        const fileInput = document.getElementById("legal-file-input");
        const file = fileInput.files[0];

        if (!title) {
            alert("يرجى إدخال عنوان المرجع أو المادة القانونية.");
            return;
        }
        const reviewedZipDocs=file&&/\.zip$/i.test(file.name)?getReviewedZipDocuments(fileInput):null;
        const pdfReviewComplete=Boolean(file&&/\.pdf$/i.test(file.name)&&pdfReviewState?.fileName===file.name&&pdfReviewState.sessionId&&(pdfReviewState.candidates||[]).every(row=>pdfReviewState.decisions?.[row.page]));
        const wordReviewConfirmed=Boolean(document.getElementById("legal-word-review-confirm")?.checked&&document.getElementById("legal-word-review-text")?.value.trim());

        btnSubmitLegalDeposit.disabled = true;
        btnSubmitLegalDeposit.textContent = "⏳ جاري إيداع المرجع وفهرسته...";

        const fd = new FormData();
        fd.append("doc_type", cat);
        fd.append("title", title);
        fd.append("topic_tags", topicTags);
        fd.append("effective_from", effFrom);
        fd.append("effective_to", effTo);
        fd.append("raw_text", rawText);
        if (file) {
            fd.append("file", file);
            if(pdfReviewComplete)fd.append("pdf_review_session_id",pdfReviewState.sessionId);
            if(/\.docx$/i.test(file.name)&&wordReviewConfirmed)fd.append("reviewed_text",document.getElementById("legal-word-review-text").value);
            if(/\.zip$/i.test(file.name)&&reviewedZipDocs){fd.append("reviewed_zip_texts_json",JSON.stringify(reviewedZipDocs));fd.append("review_confirmed","true");}
        }

        try {
            const res = await fetch("/api/legal/deposit", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                alert(uploadResultMessage(data));
                document.getElementById("legal-ref-title").value = "";
                if (document.getElementById("legal-ref-tags")) document.getElementById("legal-ref-tags").value = "";
                if (document.getElementById("legal-eff-from")) document.getElementById("legal-eff-from").value = "";
                if (document.getElementById("legal-eff-to")) document.getElementById("legal-eff-to").value = "";
                document.getElementById("legal-raw-text").value = "";
                fileInput.value = "";
                document.getElementById("legal-word-review-box").hidden=true;
                document.getElementById("legal-word-review-text").value="";
                document.getElementById("legal-word-review-confirm").checked=false;
                zipDepositReviewState.delete(fileInput);document.querySelector("#legal-pdf-review-slot [data-zip-deposit-review]")?.remove();
                resetPdfReview("اختر ملف PDF لعرض الصفحات المرشحة.");
                showLegalSection("browse");
                await loadLegalReferencesList();
            } else {
                alert(apiError(data) || "حدث خطأ أثناء الإيداع.");
            }
        } finally {
            btnSubmitLegalDeposit.disabled = false;
            btnSubmitLegalDeposit.textContent = "⚙️ استخلاص النصوص وفهرسة المرجع وإدراجه في المكتبة";
        }
    });
}

async function loadLegalReferencesList() {
    const q = document.getElementById("legal-search-input")?.value || "";
    const cat = document.getElementById("legal-filter-category")?.value || "";
    const reviewState = document.getElementById("legal-filter-review")?.value || "";

    try {
        const res = await fetch("/api/references/list");
        const data = await res.json();
        let refs = (data.references || []).filter(r => !isTemplateDoc(r));
        const allRefs = refs;

        if (q.trim()) {
            const term = q.trim().toLowerCase();
            refs = refs.filter(r => r.title.toLowerCase().includes(term) || r.snippet.toLowerCase().includes(term));
        }
        if (cat.trim()) {
            refs = refs.filter(r => r.sub_category === cat || r.doc_type === cat);
        }
        if (reviewState) refs = refs.filter(r => referenceReviewState(r) === reviewState);

        const container = document.getElementById("legal-references-container");
        if (!container) return;
        updateReviewSummary("legal-review-summary", allRefs, refs.length);
        if (!refs.length) {
            container.innerHTML = `<div class="empty-files-msg">لا توجد مراجع قانونية مطابقة في المكتبة.</div>`;
            return;
        }

        container.innerHTML = refs.map(r => `
            <div style="border:1px solid #cbd5d8; border-right:5px solid #136872; border-radius:10px; padding:14px 18px; margin-bottom:10px; background:#f9fbfb; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                <div>
                    <span style="background:#16323c; color:#c59b27; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:bold;">${escapeHtml(r.sub_category || r.doc_type)}</span>
                    ${referenceReviewButton(r)}
                    <h4 style="color:#16323c; margin:6px 0 4px 0;">${escapeHtml(r.title)}</h4>
                    <p style="font-size:13px; color:#556368; line-height:1.5;">${escapeHtml(r.snippet)}...</p>
                </div>
                <button type="button" class="btn-clear-action" style="background:#d9534f;" onclick="deleteReferenceAndRefresh(${r.id})">حذف</button>
            </div>
        `).join("");
    } catch (e) {
        console.error("خطأ في تحميل المكتبة القانونية", e);
    }
}

document.getElementById("legal-search-input")?.addEventListener("input", loadLegalReferencesList);
document.getElementById("legal-filter-category")?.addEventListener("change", loadLegalReferencesList);
document.getElementById("legal-filter-review")?.addEventListener("change", loadLegalReferencesList);

async function populateUpdateSelect() {
    const sel = document.getElementById("update-target-select");
    if (!sel) return;
    try {
        const res = await fetch("/api/references/list");
        const data = await res.json();
        const refs = (data.references || []).filter(r => !isTemplateDoc(r));
        sel.innerHTML = `<option value="">-- اختر المرجع المراد تحديثه --</option>` +
            refs.map(r => `<option value="${r.id}">${escapeHtml(r.title)} (${escapeHtml(r.sub_category || r.doc_type)})</option>`).join("");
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
