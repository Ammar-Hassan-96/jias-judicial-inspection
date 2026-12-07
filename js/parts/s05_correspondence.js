// ================= إدارة قسم المكاتبات والطلبات =================
let activeCorrWorkspaceId = null;
let activeCorrKind = null; // 'مكاتبة' | 'طلب'
let corrCurrentState = {
    extractedData: [],
    conflicts: [],
    analysis: {}
};

const corrWorkspaceStatus = document.getElementById("corr-workspace-status");
// نفس القاعدة: لا يقول «لا توجد مساحة عمل» والسجل فيه مكاتبات أو طلبات.
const CORR_IDLE_TEXT = "لا توجد مساحة عمل مفتوحة حالياً";
let corrIdleText = null;
function refreshCorrIdleBadge(savedCount) {
    if (!corrWorkspaceStatus || activeCorrWorkspaceId) return;
    const current = (corrWorkspaceStatus.textContent || "").trim();
    if (current !== CORR_IDLE_TEXT && current !== corrIdleText) return;
    if (!savedCount) { corrIdleText = null; corrWorkspaceStatus.textContent = CORR_IDLE_TEXT; return; }
    let phrase;
    if (savedCount === 1) phrase = "مساحة عمل واحدة محفوظة";
    else if (savedCount === 2) phrase = "مساحتا عمل محفوظتان";
    else if (savedCount <= 10) phrase = `${savedCount} مساحات عمل محفوظة`;
    else phrase = `${savedCount} مساحة عمل محفوظة`;
    corrIdleText = `لا توجد مساحة عمل مفتوحة — لديك ${phrase}. اختر واحدة من «المكاتبات والطلبات السابقة» أو ابدأ واحدة جديدة.`;
    corrWorkspaceStatus.textContent = corrIdleText;
}
async function loadCorrIdleBadge() {
    try {
        const res = await fetch("/api/correspondence/workspaces");
        if (!res.ok) return;
        const data = await res.json();
        refreshCorrIdleBadge((data.items || []).length);
    } catch (e) { /* يبقى النص الافتراضي */ }
}
loadCorrIdleBadge();
// التحميل الأول يسبق فتح الخزنة، فيُعاد الفحص عند الدخول إلى القسم
const corrNavBtn = document.querySelector('[data-target="section-libraries-requests"]');
if (corrNavBtn) corrNavBtn.addEventListener("click", () => setTimeout(loadCorrIdleBadge, 400));
const corrHomePlaceholder = document.getElementById("corr-home-placeholder");
const corrLetterWorkspace = document.getElementById("corr-letter-workspace");
const corrRequestWorkspace = document.getElementById("corr-request-workspace");
const corrArchiveView = document.getElementById("corr-archive-view");

function showCorrView(viewName) {
    if (corrHomePlaceholder) corrHomePlaceholder.style.display = (viewName === "home") ? "block" : "none";
    if (corrLetterWorkspace) corrLetterWorkspace.style.display = (viewName === "letter") ? "block" : "none";
    if (corrRequestWorkspace) corrRequestWorkspace.style.display = (viewName === "request") ? "block" : "none";
    if (corrArchiveView) corrArchiveView.style.display = (viewName === "archive") ? "block" : "none";
}

function switchLetterTab(tabId) {
    document.querySelectorAll(".corr-letter-tab").forEach(b => {
        b.classList.toggle("active-lib-tab", b.getAttribute("data-ltab") === tabId);
    });
    document.querySelectorAll(".corr-letter-pane").forEach(p => {
        p.style.display = (p.id === tabId) ? "block" : "none";
    });
}

function switchReqTab(tabId) {
    document.querySelectorAll(".corr-req-tab").forEach(b => {
        b.classList.toggle("active-lib-tab", b.getAttribute("data-rtab") === tabId);
    });
    document.querySelectorAll(".corr-req-pane").forEach(p => {
        p.style.display = (p.id === tabId) ? "block" : "none";
    });
}

document.querySelectorAll(".corr-letter-tab").forEach(btn => {
    btn.addEventListener("click", () => {
        const t = btn.getAttribute("data-ltab");
        if (t === "ltab-5") renderLetterChecklist();
        switchLetterTab(t);
    });
});

document.querySelectorAll(".corr-req-tab").forEach(btn => {
    btn.addEventListener("click", () => {
        const t = btn.getAttribute("data-rtab");
        if (t === "rtab-6") renderReqChecklist();
        switchReqTab(t);
    });
});

// تعبئة النماذج الاسترشادية وقائمة الملفات المرتبطة بالمنظومة
async function loadCorrTemplatesAndLinks() {
    try {
        const resRefs = await fetch("/api/references/list");
        const dataRefs = await resRefs.json();
        const allModels = (dataRefs.references || []).filter(r => isTemplateDoc(r) && r.eligible_for_generation !== false);
        const corrModels = allModels.filter(r => /مكاتبات|طلبات/.test(r.sub_category || ""));
        const models = corrModels.length ? corrModels : allModels;
        const optionsHtml = `<option value="0">صياغة عامة للمراجعة دون نموذج مخصص</option>` +
            models.map(m => `<option value="${m.id}">${escapeHtml(m.title)} (${escapeHtml(m.sub_category || 'نموذج')})</option>`).join("");

        const ltrTpl = document.getElementById("ltr-template-select");
        const reqTpl = document.getElementById("req-template-select");
        if (ltrTpl) ltrTpl.innerHTML = optionsHtml;
        if (reqTpl) reqTpl.innerHTML = optionsHtml;

        const resItems = await fetch("/api/search?q=");
        const dataItems = await resItems.json();
        const dl = document.getElementById("corr-existing-items-datalist");
        if (dl) {
            dl.innerHTML = (dataItems.results || []).map(it =>
                `<option value="${escapeHtml(it.category)} - ${escapeHtml(it.reference_no || '')} : ${escapeHtml(it.title)}">`
            ).join("");
        }
    } catch (e) {
        console.error("خطأ في تحميل قوائم المكاتبات والطلبات", e);
    }
}

// 1. زر «مكاتبة جديدة»
const btnCorrNewLetter = document.getElementById("btn-corr-new-letter");
if (btnCorrNewLetter) {
    btnCorrNewLetter.addEventListener("click", () => {
        activeCorrWorkspaceId = null;
        activeCorrKind = "مكاتبة";
        corrCurrentState = { extractedData: [], conflicts: [], analysis: {} };
        corrWorkspaceStatus.textContent = "مساحة عمل جديدة: إعداد مكاتبة";

        document.getElementById("ltr-target-entity").value = "";
        document.getElementById("ltr-subject").value = "";
        document.getElementById("ltr-incoming-ref").value = "";
        if (document.getElementById("ltr-out-no")) document.getElementById("ltr-out-no").value = "";
        if (document.getElementById("ltr-out-date")) document.getElementById("ltr-out-date").value = "";
        document.getElementById("ltr-linked-item").value = "";
        document.getElementById("ltr-goal").value = "";
        document.getElementById("ltr-purpose-elements").value = "";
        document.getElementById("ltr-custom-instructions").value = "";
        document.getElementById("ltr-draft-editor").value = "";
        document.getElementById("ltr-conflicts-box").style.display = "none";
        document.getElementById("ltr-extracted-data-box").style.display = "none";
        document.getElementById("ltr-model-reason-box").style.display = "none";

        loadCorrTemplatesAndLinks();
        showCorrView("letter");
        switchLetterTab("ltab-1");
    });
}

// 2. زر «طلب جديد»
const btnCorrNewRequest = document.getElementById("btn-corr-new-request");
if (btnCorrNewRequest) {
    btnCorrNewRequest.addEventListener("click", () => {
        activeCorrWorkspaceId = null;
        activeCorrKind = "طلب";
        corrCurrentState = { extractedData: [], conflicts: [], analysis: {} };
        corrWorkspaceStatus.textContent = "مساحة عمل جديدة: فحص طلب وإعداد رد";

        document.getElementById("req-applicant-name").value = "";
        document.getElementById("req-applicant-entity").value = "";
        document.getElementById("req-date").value = "";
        document.getElementById("req-reg-no").value = "";
        document.getElementById("req-subject").value = "";
        document.getElementById("req-linked-item").value = "";
        document.getElementById("req-demands").value = "";
        document.getElementById("req-user-decision-notes").value = "";
        document.getElementById("req-draft-editor").value = "";
        document.getElementById("req-conflicts-box").style.display = "none";
        document.getElementById("req-extracted-box").style.display = "none";
        document.getElementById("req-examination-result-box").style.display = "none";

        loadCorrTemplatesAndLinks();
        showCorrView("request");
        switchReqTab("rtab-1");
    });
}

// 3. زر «المكاتبات والطلبات السابقة»
const btnCorrArchive = document.getElementById("btn-corr-archive");
if (btnCorrArchive) {
    btnCorrArchive.addEventListener("click", () => {
        showCorrView("archive");
        loadCorrArchiveList();
    });
}

// --- مسار المكاتبات ---
const btnLtrSuggestModel = document.getElementById("btn-ltr-suggest-model");
if (btnLtrSuggestModel) {
    btnLtrSuggestModel.addEventListener("click", async () => {
        const subject = document.getElementById("ltr-subject").value.trim();
        const target = document.getElementById("ltr-target-entity").value.trim();
        const ltype = document.getElementById("ltr-type").value;
        if (!subject) {
            alert("يرجى إدخال موضوع المكاتبة أولاً لاقتراح النموذج المناسب.");
            return;
        }
        btnLtrSuggestModel.disabled = true;
        const fd = new FormData();
        fd.append("subject", subject);
        fd.append("target_entity", target);
        fd.append("letter_type", ltype);
        try {
            const res = await fetch("/api/correspondence/suggest-template", { method: "POST", body: fd });
            const data = await res.json();
            if (data.suggested_id) {
                document.getElementById("ltr-template-select").value = data.suggested_id;
            }
            const reasonBox = document.getElementById("ltr-model-reason-box");
            reasonBox.style.display = "block";
            reasonBox.innerHTML = `<strong>💡 سبب اختيار النموذج المقترح:</strong> ${esc(data.reason)}`;
        } finally {
            btnLtrSuggestModel.disabled = false;
        }
    });
}

const btnLtrSaveStep1 = document.getElementById("btn-ltr-save-step1");
if (btnLtrSaveStep1) {
    btnLtrSaveStep1.addEventListener("click", async () => {
        const party = document.getElementById("ltr-target-entity").value.trim();
        const subject = document.getElementById("ltr-subject").value.trim();
        const goal = document.getElementById("ltr-goal").value.trim();
        if (!party || !subject || !goal) {
            alert("يرجى إدخال الجهة المخاطبة وموضوع المكاتبة والمطلوب تحقيقه.");
            return;
        }
        const fd = new FormData();
        fd.append("ws_id", activeCorrWorkspaceId || 0);
        fd.append("work_kind", "مكاتبة");
        fd.append("party_name", party);
        fd.append("sub_entity", document.getElementById("ltr-type").value);
        fd.append("ref_no", document.getElementById("ltr-incoming-ref").value.trim());
        fd.append("out_no", (document.getElementById("ltr-out-no") || {}).value ? document.getElementById("ltr-out-no").value.trim() : "");
        fd.append("out_date", (document.getElementById("ltr-out-date") || {}).value || "");
        fd.append("subject", subject);
        fd.append("linked_item", document.getElementById("ltr-linked-item").value.trim());
        fd.append("goal_or_demands", goal);
        fd.append("template_id", document.getElementById("ltr-template-select").value || 0);

        const res = await fetch("/api/correspondence/workspaces", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            activeCorrWorkspaceId = data.workspace_id;
            corrWorkspaceStatus.textContent = `مساحة عمل مكاتبة: ${subject}`;
            switchLetterTab("ltab-2");
        }
    });
}

const ltrFilesInput = document.getElementById("ltr-files-input");
const btnBrowseLtrFiles = document.getElementById("btn-browse-ltr-files");
if (btnBrowseLtrFiles && ltrFilesInput) {
    btnBrowseLtrFiles.addEventListener("click", () => ltrFilesInput.click());
    ltrFilesInput.addEventListener("change", () => {
        document.getElementById("ltr-files-badge").textContent = `مستندات محددة: ${ltrFilesInput.files.length}`;
    });
}

const btnLtrExtractDocs = document.getElementById("btn-ltr-extract-docs");
if (btnLtrExtractDocs) {
    btnLtrExtractDocs.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) { alert("يرجى حفظ بيانات المكاتبة أولاً."); return; }
        if (!ltrFilesInput.files.length) { alert("يرجى اختيار المستندات المراد إيداعها."); return; }
        const reviewedUploads=getReviewedUploads(ltrFilesInput);if(reviewedUploads===null)return;

        btnLtrExtractDocs.disabled = true;
        btnLtrExtractDocs.textContent = "⏳ جاري قراءة المستندات واستخلاص البيانات...";
        const fd = new FormData();
        for (const f of ltrFilesInput.files) fd.append("files", f);
        fd.append("reviewed_texts_json",JSON.stringify(reviewedUploads));fd.append("review_confirmed","true");

        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/extract-documents`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                corrCurrentState.extractedData = data.unified_records || [];
                corrCurrentState.conflicts = data.conflicts || [];
                renderExtractedRecordsTable("ltr-extracted-data-box", "ltr-extracted-table-container", "ltr-conflicts-box", "ltr-conflicts-list");
            }
        } finally {
            btnLtrExtractDocs.disabled = false;
            btnLtrExtractDocs.textContent = "⚙️ قراءة المستندات واستخلاص البيانات وربطها بالمصادر والصفحات";
        }
    });
}

function renderExtractedRecordsTable(dataBoxId, tableId, confBoxId, confListId) {
    const cBox = document.getElementById(confBoxId);
    const cList = document.getElementById(confListId);
    if (corrCurrentState.conflicts.length > 0) {
        cBox.style.display = "block";
        cList.innerHTML = corrCurrentState.conflicts.map(c => `<div>• <strong>${esc(c.issue)}:</strong> ${esc(c.details)}</div>`).join("");
    } else {
        cBox.style.display = "none";
    }

    const dBox = document.getElementById(dataBoxId);
    const tCon = document.getElementById(tableId);
    if (corrCurrentState.extractedData.length > 0) {
        dBox.style.display = "block";
        tCon.innerHTML = `
            <table class="data-table">
                <thead><tr><th>البيان</th><th>القيمة المستخلصة</th><th>المصدر ورقم الصفحة</th></tr></thead>
                <tbody>
                    ${corrCurrentState.extractedData.map(r => `
                        <tr><td><strong>${esc(r.field)}</strong></td><td>${esc(r.value)}</td><td>${esc(r.sources)}</td></tr>
                    `).join("")}
                </tbody>
            </table>
        `;
    }
}

const btnLtrAnalyzePurpose = document.getElementById("btn-ltr-analyze-purpose");
if (btnLtrAnalyzePurpose) {
    btnLtrAnalyzePurpose.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        btnLtrAnalyzePurpose.disabled = true;
        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/analyze-letter-purpose`, { method: "POST" });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                document.getElementById("ltr-purpose-elements").value = data.purpose_elements;
            }
        } finally {
            btnLtrAnalyzePurpose.disabled = false;
        }
    });
}

const btnLtrGenerateDraft = document.getElementById("btn-ltr-generate-draft");
if (btnLtrGenerateDraft) {
    btnLtrGenerateDraft.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        btnLtrGenerateDraft.disabled = true;
        btnLtrGenerateDraft.textContent = "⏳ جاري إعداد مشروع المكاتبة...";
        const fd = new FormData();
        fd.append("purpose_elements", document.getElementById("ltr-purpose-elements").value);
        fd.append("custom_instructions", document.getElementById("ltr-custom-instructions").value);
        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/generate-letter-draft`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                document.getElementById("ltr-draft-editor").value = data.draft_text;
                switchLetterTab("ltab-4");
            }
        } finally {
            btnLtrGenerateDraft.disabled = false;
            btnLtrGenerateDraft.textContent = "✍️ إعداد مشروع المكاتبة وفق النموذج المختار إن توفر";
        }
    });
}

const btnLtrToReview = document.getElementById("btn-ltr-to-review");
if (btnLtrToReview) {
    btnLtrToReview.addEventListener("click", () => {
        renderLetterChecklist();
        switchLetterTab("ltab-5");
    });
}

function renderLetterChecklist() {
    const party = document.getElementById("ltr-target-entity").value.trim();
    const subj = document.getElementById("ltr-subject").value.trim();
    const draft = document.getElementById("ltr-draft-editor").value.trim();
    const items = [
        `✅ صحة الصفة الرسمية للجهة المخاطبة (${escapeHtml(party) || 'غير محدد'}).`,
        `✅ اتساق موضوع المكاتبة (${escapeHtml(subj)}) مع المستندات المودعة (${corrCurrentState.extractedData.length} بيان موثق).`,
        `${corrCurrentState.conflicts.length === 0 ? '✅' : '⚠️'} سلامة الأرقام والتواريخ وخلو الأوراق من تعارض غير مراجع.`,
        `${draft.length > 50 ? '✅' : '⚠️'} اكتمال الصياغة الرسمية لمشروع المكاتبة ووضوح المطلوب.`
    ];
    document.getElementById("ltr-checklist-ul").innerHTML = items.map(i => `<li>${i}</li>`).join("");
}

const btnLtrFinalize = document.getElementById("btn-ltr-finalize");
if (btnLtrFinalize) {
    btnLtrFinalize.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        const fd = new FormData();
        fd.append("final_text", document.getElementById("ltr-draft-editor").value);
        const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/finalize`, { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            corrWorkspaceStatus.textContent = "مكاتبة معتمدة نهائياً";
            if (typeof loadAllSavedFiles === "function") loadAllSavedFiles();
            alert(data.message);
        }
    });
}

const btnLtrExportWord = document.getElementById("btn-ltr-export-word");
if (btnLtrExportWord) {
    btnLtrExportWord.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        const fd = new FormData();
        fd.append("final_text", document.getElementById("ltr-draft-editor").value);
        const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/export-word`, { method: "POST", body: fd });
        if (!res.ok) {
            alert("تعذر تصدير ملف Word.");
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = safeName(`مكاتبة_${document.getElementById("ltr-subject").value.trim() || 'رسمية'}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}

// --- مسار الطلبات ---
const btnReqSaveStep1 = document.getElementById("btn-req-save-step1");
if (btnReqSaveStep1) {
    btnReqSaveStep1.addEventListener("click", async () => {
        const applicant = document.getElementById("req-applicant-name").value.trim();
        const subject = document.getElementById("req-subject").value.trim();
        const demands = document.getElementById("req-demands").value.trim();
        if (!applicant || !subject || !demands) {
            alert("يرجى إدخال اسم مقدم الطلب وصفته وموضوع الطلب والمطلوب.");
            return;
        }
        const fd = new FormData();
        fd.append("ws_id", activeCorrWorkspaceId || 0);
        fd.append("work_kind", "طلب");
        fd.append("party_name", applicant);
        fd.append("sub_entity", document.getElementById("req-applicant-entity").value.trim());
        fd.append("ref_date", document.getElementById("req-date").value);
        fd.append("ref_no", document.getElementById("req-reg-no").value.trim());
        fd.append("subject", subject);
        fd.append("linked_item", document.getElementById("req-linked-item").value.trim());
        fd.append("goal_or_demands", demands);

        const res = await fetch("/api/correspondence/workspaces", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            activeCorrWorkspaceId = data.workspace_id;
            corrWorkspaceStatus.textContent = `مساحة عمل طلب: ${subject}`;
            switchReqTab("rtab-2");
        }
    });
}

const reqFilesInput = document.getElementById("req-files-input");
const btnBrowseReqFiles = document.getElementById("btn-browse-req-files");
if (btnBrowseReqFiles && reqFilesInput) {
    btnBrowseReqFiles.addEventListener("click", () => reqFilesInput.click());
    reqFilesInput.addEventListener("change", () => {
        document.getElementById("req-files-badge").textContent = `ملفات محددة: ${reqFilesInput.files.length}`;
    });
}

const btnReqExtractDocs = document.getElementById("btn-req-extract-docs");
if (btnReqExtractDocs) {
    btnReqExtractDocs.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) { alert("يرجى حفظ بيانات الطلب أولاً."); return; }
        if (!reqFilesInput.files.length) { alert("يرجى اختيار ملف الطلب والمرفقات."); return; }
        const reviewedUploads=getReviewedUploads(reqFilesInput);if(reviewedUploads===null)return;

        btnReqExtractDocs.disabled = true;
        btnReqExtractDocs.textContent = "⏳ جاري قراءة الطلب والمستندات...";
        const fd = new FormData();
        for (const f of reqFilesInput.files) fd.append("files", f);
        fd.append("reviewed_texts_json",JSON.stringify(reviewedUploads));fd.append("review_confirmed","true");
        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/extract-documents`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                corrCurrentState.extractedData = data.unified_records || [];
                corrCurrentState.conflicts = data.conflicts || [];
                renderExtractedRecordsTable("req-extracted-box", "req-extracted-table", "req-conflicts-box", "req-conflicts-list");
            }
        } finally {
            btnReqExtractDocs.disabled = false;
            btnReqExtractDocs.textContent = "⚙️ استخلاص عناصر الطلب وربط كل بيان بمصدره وصفحته";
        }
    });
}

const btnReqExamine = document.getElementById("btn-req-examine");
if (btnReqExamine) {
    btnReqExamine.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        btnReqExamine.disabled = true;
        btnReqExamine.textContent = "⏳ جاري فحص الطلب ومطابقته بالمكتبة القانونية...";
        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/examine-request`, { method: "POST" });
            const exam = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                corrCurrentState.analysis = exam;
                document.getElementById("req-nature-output").textContent = txt(exam.request_nature);
                document.getElementById("req-facts-vs-claims-output").textContent = txt(exam.facts_vs_claims);
                document.getElementById("req-legal-basis-output").textContent = txt(exam.legal_basis);
                document.getElementById("req-preliminary-summary-output").textContent = txt(exam.preliminary_summary);
                document.getElementById("req-examination-result-box").style.display = "block";

                const sugBox = document.getElementById("req-suggested-actions-box");
                sugBox.style.display = "block";
                sugBox.innerHTML = `<strong>💡 الإجراءات المقترحة بناءً على الفحص:</strong><br>${esc(exam.suggested_actions_text)}`;
            }
        } finally {
            btnReqExamine.disabled = false;
            btnReqExamine.textContent = "⚖️ بدء فحص الطلب وتحليل الأسانيد";
        }
    });
}

const btnReqGenerateDraft = document.getElementById("btn-req-generate-draft");
if (btnReqGenerateDraft) {
    btnReqGenerateDraft.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        btnReqGenerateDraft.disabled = true;
        btnReqGenerateDraft.textContent = "⏳ جاري إعداد مشروع الرد أو المذكرة...";
        const fd = new FormData();
        fd.append("chosen_action", document.getElementById("req-chosen-action").value);
        fd.append("template_id", document.getElementById("req-template-select").value || 0);
        fd.append("user_decision_notes", document.getElementById("req-user-decision-notes").value);
        try {
            const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/generate-request-draft`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                document.getElementById("req-draft-editor").value = data.draft_text;
                switchReqTab("rtab-5");
            }
        } finally {
            btnReqGenerateDraft.disabled = false;
            btnReqGenerateDraft.textContent = "✍️ إعداد مشروع الرد أو المذكرة";
        }
    });
}

const btnReqToReview = document.getElementById("btn-req-to-review");
if (btnReqToReview) {
    btnReqToReview.addEventListener("click", () => {
        renderReqChecklist();
        switchReqTab("rtab-6");
    });
}

function renderReqChecklist() {
    const appName = document.getElementById("req-applicant-name").value.trim();
    const subj = document.getElementById("req-subject").value.trim();
    const draft = document.getElementById("req-draft-editor").value.trim();
    const items = [
        `✅ صحة بيانات مقدم الطلب وصفته (${escapeHtml(appName)}).`,
        `✅ مطابقة موضوع الطلب (${escapeHtml(subj)}) ومعالجة كافة عناصره.`,
        `✅ ارتباط الوقائع بالمستندات المؤيدة (${corrCurrentState.extractedData.length} بيان موثق).`,
        `${draft.length > 50 ? '✅' : '⚠️'} سلامة الصياغة النهائية والتزامها بقرار المستخدم وتوجيهاته.`
    ];
    document.getElementById("req-checklist-ul").innerHTML = items.map(i => `<li>${i}</li>`).join("");
}

const btnReqFinalize = document.getElementById("btn-req-finalize");
if (btnReqFinalize) {
    btnReqFinalize.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        const fd = new FormData();
        fd.append("final_text", document.getElementById("req-draft-editor").value);
        const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/finalize`, { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            corrWorkspaceStatus.textContent = "محرر طلب معتمد نهائياً";
            if (typeof loadAllSavedFiles === "function") loadAllSavedFiles();
            alert(data.message);
        }
    });
}

const btnReqExportWord = document.getElementById("btn-req-export-word");
if (btnReqExportWord) {
    btnReqExportWord.addEventListener("click", async () => {
        if (!activeCorrWorkspaceId) return;
        const fd = new FormData();
        fd.append("final_text", document.getElementById("req-draft-editor").value);
        const res = await fetch(`/api/correspondence/workspaces/${activeCorrWorkspaceId}/export-word`, { method: "POST", body: fd });
        if (!res.ok) {
            alert("تعذر تصدير ملف Word.");
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = safeName(`محرر_طلب_${document.getElementById("req-subject").value.trim() || 'فحص'}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}

// --- ثالثاً: سجل المكاتبات والطلبات السابقة ---
async function loadCorrArchiveList() {
    const q = document.getElementById("corr-archive-search-input")?.value || "";
    const kind = document.getElementById("corr-archive-type-filter")?.value || "";
    const st = document.getElementById("corr-archive-status-filter")?.value || "";

    const res = await fetch(`/api/correspondence/workspaces?q=${encodeURIComponent(q)}&work_kind=${encodeURIComponent(kind)}&status=${encodeURIComponent(st)}`);
    if (!res.ok) { showApiError(res); return; }
    const data = await res.json();
    const container = document.getElementById("corr-archive-list-container");

    if (!data.items || data.items.length === 0) {
        container.innerHTML = `<div class="empty-files-msg">لا توجد مكاتبات أو طلبات مطابقة في السجل.</div>`;
        return;
    }

    container.innerHTML = data.items.map(it => {
        const pillClass = it.status === "معتمد نهائياً" ? "status-approved" : (it.status === "يحتاج مراجعة" ? "status-review" : "status-draft");
        return `
            <div style="border:1px solid #cbd5d8; border-right:5px solid #136872; border-radius:10px; padding:14px 18px; margin-bottom:10px; background:#f9fbfb; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                <div>
                    <div style="display:flex; gap:8px; align-items:center; margin-bottom:5px;">
                        <span style="background:#16323c; color:#c59b27; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:bold;">${escapeHtml(it.work_kind)}</span>
                        <span class="status-pill ${pillClass}">${escapeHtml(it.status)}</span>
                        ${it.ref_no ? `<span style="font-size:12px; color:#4a6b78;">قيد/رقم: ${escapeHtml(it.ref_no)}</span>` : ''}
                    </div>
                    <h4 style="color:#16323c; margin-bottom:4px;">${escapeHtml(it.subject)}</h4>
                    <span style="font-size:13px; color:#556368;">الجهة/مقدم الطلب: ${escapeHtml(it.party_name)} ${it.linked_item ? `| مرتبط بـ: ${escapeHtml(it.linked_item)}` : ''}</span>
                </div>
                <button type="button" class="btn-search-action" onclick="openSavedCorrWorkspace(${it.id})">
                    📂 فتح مساحة العمل واستكمالها
                </button>
            </div>
        `;
    }).join("");
}

window.openSavedCorrWorkspace = async function(id) {
    const res = await fetch(`/api/correspondence/workspaces/${id}`);
    if (!res.ok) return;
    const ws = await res.json();

    activeCorrWorkspaceId = ws.id;
    activeCorrKind = ws.work_kind;
    corrCurrentState.extractedData = ws.extracted_data || [];
    corrCurrentState.conflicts = ws.conflicts || [];
    corrCurrentState.analysis = ws.analysis || {};

    await loadCorrTemplatesAndLinks();
    corrWorkspaceStatus.textContent = `مساحة عمل مفتوحة (${ws.work_kind}): ${ws.subject} [${ws.status}]`;

    if (ws.work_kind === "مكاتبة") {
        document.getElementById("ltr-target-entity").value = ws.party_name;
        document.getElementById("ltr-type").value = ws.sub_entity || "طلب بيانات";
        document.getElementById("ltr-subject").value = ws.subject;
        document.getElementById("ltr-incoming-ref").value = ws.ref_no;
        if (document.getElementById("ltr-out-no")) document.getElementById("ltr-out-no").value = ws.out_no || "";
        if (document.getElementById("ltr-out-date")) document.getElementById("ltr-out-date").value = ws.out_date || "";
        document.getElementById("ltr-linked-item").value = ws.linked_item;
        document.getElementById("ltr-goal").value = ws.goal_or_demands;
        document.getElementById("ltr-draft-editor").value = ws.draft_text;
        renderExtractedRecordsTable("ltr-extracted-data-box", "ltr-extracted-table-container", "ltr-conflicts-box", "ltr-conflicts-list");
        showCorrView("letter");
        switchLetterTab(ws.draft_text ? "ltab-4" : "ltab-1");
    } else {
        document.getElementById("req-applicant-name").value = ws.party_name;
        document.getElementById("req-applicant-entity").value = ws.sub_entity;
        document.getElementById("req-date").value = ws.ref_date;
        document.getElementById("req-reg-no").value = ws.ref_no;
        document.getElementById("req-subject").value = ws.subject;
        document.getElementById("req-linked-item").value = ws.linked_item;
        document.getElementById("req-demands").value = ws.goal_or_demands;
        document.getElementById("req-draft-editor").value = ws.draft_text;
        renderExtractedRecordsTable("req-extracted-box", "req-extracted-table", "req-conflicts-box", "req-conflicts-list");
        showCorrView("request");
        switchReqTab(ws.draft_text ? "rtab-5" : "rtab-1");
    }
};

document.getElementById("corr-archive-search-input")?.addEventListener("input", loadCorrArchiveList);
document.getElementById("corr-archive-type-filter")?.addEventListener("change", loadCorrArchiveList);
document.getElementById("corr-archive-status-filter")?.addEventListener("change", loadCorrArchiveList);

// تفاعل أزرار تبويب المذكرات
const memoTabButtons = document.querySelectorAll(".memo-tab-btn");
memoTabButtons.forEach(btn => {
    btn.addEventListener("click", () => {
        memoTabButtons.forEach(b => b.classList.remove("active-memo-tab"));
        btn.classList.add("active-memo-tab");
    });
});



// طباعة المكاتبة من داخل المنظومة
(function bindLetterPrint(){
    const btn = document.getElementById("btn-ltr-print");
    if (!btn) return;
    btn.addEventListener("click", () => {
        const editor = document.getElementById("ltr-draft-editor");
        const text = (editor ? editor.value : "").trim();
        const box = document.getElementById("ltr-print-output");
        if (!text) {
            if (box) box.textContent = "لا يوجد نص للمكاتبة بعد. حرّر مشروع المكاتبة أولًا ثم اطبعها.";
            else alert("لا يوجد نص للمكاتبة بعد. حرّر مشروع المكاتبة أولًا ثم اطبعها.");
            return;
        }
        const subject = (document.getElementById("ltr-subject") || {}).value || "مكاتبة";
        const outNo = (document.getElementById("ltr-out-no") || {}).value || "";
        const outDate = (document.getElementById("ltr-out-date") || {}).value || "";
        let html = `<h1>${window.printEsc(subject)}</h1>`;
        if (outNo || outDate) html += `<p class="meta">${window.printEsc(outNo)}${outNo && outDate ? " — " : ""}${window.printEsc(outDate)}</p>`;
        text.split("\n").forEach(line => { if (line.trim()) html += `<p>${window.printEsc(line)}</p>`; });
        window.printDocument(subject, html);
    });
})();
