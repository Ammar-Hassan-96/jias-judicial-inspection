// ================= إدارة مساحة عمل تقارير الترقيات السنوية =================
let activePromoWorkspaceId = null;
let promoScopeDirty = false;
let promoCaseAnalysisRunning = false;
let promoReportRevision = "";
let promoProjectEditVersion = 0;
let promoFinalized = false;
let currentPromoState = {
    sheetsData: [],
    sheetsConflicts: [],
    cases: [],
    observations: [],
    auditLog: []
};

const promoWorkspaceStatus = document.getElementById("promo-workspace-status");
const promoWorkspaceNav = document.getElementById("promo-workspace-nav");
const promoEmptyBox = document.getElementById("promo-empty-workspace-box");
const promoExistingSelect = document.getElementById("promo-existing-select");
const promoStepButtons = document.querySelectorAll(".promo-step-btn");
const promoStepPanes = document.querySelectorAll(".promo-step-pane");
const promoHumanReview = document.getElementById("promo-human-review");
document.getElementById("promo-full-report-editor").addEventListener("input", () => {
    promoHumanReview.checked = false;
});
document.getElementById("promo-preamble-editor").addEventListener("input", () => {
    if (!promoFinalized) invalidatePromoProject();
});

function invalidatePromoProject(clearEditor = true) {
    promoProjectEditVersion += 1;
    promoReportRevision = "";
    promoHumanReview.checked = false;
    if (clearEditor) document.getElementById("promo-full-report-editor").value = "";
}

function requireSavedPromoScope() {
    if (!requireOpenPromoWorkspace()) return false;
    if (promoScopeDirty || promoCaseAnalysisRunning) {
        alert("احفظ نطاق القضايا من شاشة الفحص وانتظر نتيجة المعالجة.");
        return false;
    }
    return true;
}

function switchPromoStep(stepId) {
    promoStepButtons.forEach(btn => {
        btn.classList.toggle("active-promo-tab", btn.getAttribute("data-step") === stepId);
    });
    promoStepPanes.forEach(pane => {
        pane.style.display = (pane.id === stepId) ? "block" : "none";
    });
}

promoStepButtons.forEach(btn => {
    btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-step");
        if (target === "promo-step-7") renderFinalChecklistAndAudit();
        switchPromoStep(target);
    });
});

function requireOpenPromoWorkspace() {
    if (!activePromoWorkspaceId) {
        alert("لا توجد مساحة عمل تقرير مفتوحة حالياً.\nيرجى الضغط على «تقرير جديد» لإنشاء مساحة عمل أو اختيار تقرير قائم من القائمة.");
        return false;
    }
    return true;
}

// تحميل قائمة التقارير القائمة والنماذج المعتمدة
async function refreshPromoLists() {
    try {
        const resWs = await fetch("/api/promotions/workspaces");
        const dataWs = await resWs.json();
        if (promoExistingSelect) {
            promoExistingSelect.innerHTML = `<option value="">-- فتح تقرير ترقية قائم (${dataWs.workspaces.length}) --</option>` +
                dataWs.workspaces.map(w => `<option value="${w.id}">${escapeHtml(w.member_name)} (${escapeHtml(w.period_start)} إلى ${escapeHtml(w.period_end)}) - [${escapeHtml(w.status)}]</option>`).join("");
            if (activePromoWorkspaceId) promoExistingSelect.value = activePromoWorkspaceId;
        }

        const resRefs = await fetch("/api/references/list");
        const dataRefs = await resRefs.json();
        const reportModels = (dataRefs.references || []).filter(r => isTemplateDoc(r) && r.eligible_for_generation !== false && /تقارير/.test(r.sub_category || ""));
        const tplSelect = document.getElementById("promo-template-select");
        if (tplSelect) {
            tplSelect.innerHTML = reportModels.length === 0
                ? `<option value="0">هيكل عام للمراجعة (لا يوجد نموذج مؤهل مودع)</option>`
                : reportModels.map((m, i) => `<option value="${m.id}">${escapeHtml(m.title)} ${i === 0 ? '(المقترح تلقائياً)' : ''}</option>`).join("");
        }
    } catch (e) {
        console.error("تعذر تحميل قائمة تقارير الترقيات", e);
    }
}

// 1. زر «تقرير جديد»
const btnPromoNew = document.getElementById("btn-promo-new");
if (btnPromoNew) {
    btnPromoNew.addEventListener("click", () => {
        activePromoWorkspaceId = null;
        promoScopeDirty = false;
        promoFinalized = false;
        invalidatePromoProject();
        currentPromoState = { sheetsData: [], sheetsConflicts: [], cases: [], observations: [], auditLog: [] };
        promoWorkspaceStatus.textContent = "مساحة عمل جديدة (قيد التهيئة)";
        promoEmptyBox.style.display = "none";
        promoWorkspaceNav.style.display = "flex";

        document.getElementById("promo-member-name").value = "";
        document.getElementById("promo-member-rank").value = "";
        document.getElementById("promo-member-prosecution").value = "";
        document.getElementById("promo-period-start").value = "";
        document.getElementById("promo-period-end").value = "";
        document.getElementById("promo-cases-quota").value = "6";
        document.getElementById("promo-preamble-editor").value = "";
        document.getElementById("promo-full-report-editor").value = "";
        document.getElementById("promo-sheets-data-box").style.display = "none";
        document.getElementById("promo-preamble-draft-box").style.display = "none";
        document.getElementById("promo-cases-registry-container").innerHTML = "";
        document.getElementById("promo-cases-analysis-cards").innerHTML = "";
        document.getElementById("promo-observations-list").innerHTML = "";

        refreshPromoLists();
        switchPromoStep("promo-step-1");
    });
}

// 2. زر «إيداع الكشوف»
const btnPromoDepositSheets = document.getElementById("btn-promo-deposit-sheets");
if (btnPromoDepositSheets) {
    btnPromoDepositSheets.addEventListener("click", () => {
        if (!requireOpenPromoWorkspace()) return;
        switchPromoStep("promo-step-2");
    });
}

// 3. زر «ملفات القضايا محل الفحص»
const btnPromoDepositCases = document.getElementById("btn-promo-deposit-cases");
if (btnPromoDepositCases) {
    btnPromoDepositCases.addEventListener("click", () => {
        if (!requireOpenPromoWorkspace()) return;
        switchPromoStep("promo-step-3");
    });
}

// فتح تقرير قائم من القائمة
if (promoExistingSelect) {
    promoExistingSelect.addEventListener("change", async () => {
        const id = promoExistingSelect.value;
        if (!id) return;
        const res = await fetch(`/api/promotions/workspaces/${id}`);
        if (!res.ok) return;
        const ws = await res.json();

        activePromoWorkspaceId = ws.id;
        promoScopeDirty = false;
        promoFinalized = ws.status === "معتمد نهائياً";
        promoReportRevision = ws.report_revision || "";
        promoHumanReview.checked = false;
        currentPromoState.sheetsData = ws.sheets_data || [];
        currentPromoState.sheetsConflicts = ws.sheets_conflicts || [];
        currentPromoState.cases = ws.cases || [];
        currentPromoState.observations = ws.observations || [];
        currentPromoState.auditLog = ws.audit_log || [];

        promoWorkspaceStatus.textContent = `مساحة العمل المفتوحة: ${ws.member_name} (${ws.status})`;
        promoEmptyBox.style.display = "none";
        promoWorkspaceNav.style.display = "flex";

        document.getElementById("promo-member-name").value = ws.member_name;
        document.getElementById("promo-member-rank").value = ws.member_rank;
        document.getElementById("promo-member-prosecution").value = ws.prosecution_name;
        document.getElementById("promo-period-start").value = ws.period_start;
        document.getElementById("promo-period-end").value = ws.period_end;
        document.getElementById("promo-cases-quota").value = ws.cases_quota;
        document.getElementById("promo-cases-quota-inline").value = ws.cases_quota;
        document.getElementById("promo-preamble-editor").value = ws.preamble_draft;
        document.getElementById("promo-preamble-draft-box").style.display = ws.preamble_draft ? "block" : "none";
        if (ws.selected_template_id) document.getElementById("promo-template-select").value = ws.selected_template_id;
        document.getElementById("promo-full-report-editor").value =
            promoReportRevision || promoFinalized ? ws.full_report_draft : "";

        renderPromoSheetsUI();
        renderPromoCasesRegistry();
        renderPromoCasesAnalysisCards();
        renderPromoObservationsList();
        switchPromoStep("promo-step-1");
    });
}

// حفظ بيانات العضو وإنشاء مساحة العمل
const btnSavePromoWorkspace = document.getElementById("btn-save-promo-workspace");
if (btnSavePromoWorkspace) {
    btnSavePromoWorkspace.addEventListener("click", async () => {
        const name = document.getElementById("promo-member-name").value.trim();
        const rank = document.getElementById("promo-member-rank").value.trim();
        const pros = document.getElementById("promo-member-prosecution").value.trim();
        const start = document.getElementById("promo-period-start").value;
        const end = document.getElementById("promo-period-end").value;
        const quota = document.getElementById("promo-cases-quota").value || "6";
        const tplId = document.getElementById("promo-template-select").value || "0";

        if (!name || !rank || !pros || !start || !end) {
            alert("يرجى استكمال كافة بيانات العضو وبداية ونهاية فترة الفحص.");
            return;
        }

        const fd = new FormData();
        fd.append("ws_id", activePromoWorkspaceId || 0);
        fd.append("member_name", name);
        fd.append("member_rank", rank);
        fd.append("prosecution_name", pros);
        fd.append("period_start", start);
        fd.append("period_end", end);
        fd.append("cases_quota", quota);
        fd.append("selected_template_id", tplId);

        const res = await fetch("/api/promotions/workspaces", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            activePromoWorkspaceId = data.workspace_id;
            invalidatePromoProject();
            document.getElementById("promo-cases-quota-inline").value = quota;
            promoWorkspaceStatus.textContent = `مساحة العمل المفتوحة: ${name}`;
            refreshPromoLists();
            alert("تم إنشاء وتهيئة مساحة عمل التقرير بنجاح. انتقل الآن لإيداع الكشوف.");
            switchPromoStep("promo-step-2");
        }
    });
}

// المرحلة 2: اختيار وتفريغ الكشوف
const promoSheetsInput = document.getElementById("promo-sheets-input");
const btnBrowsePromoSheets = document.getElementById("btn-browse-promo-sheets");
if (btnBrowsePromoSheets && promoSheetsInput) {
    btnBrowsePromoSheets.addEventListener("click", () => promoSheetsInput.click());
    promoSheetsInput.addEventListener("change", () => {
        const count = promoSheetsInput.files.length;
        document.getElementById("promo-sheets-count-badge").textContent = count > 0
            ? `تم اختيار (${count}) كشف جاهز للتفريغ`
            : "لم يتم إيداع كشوف بعد";
    });
}

function renderPromoSheetsUI() {
    const conflictsBox = document.getElementById("promo-sheets-conflicts-box");
    const conflictsList = document.getElementById("promo-sheets-conflicts-list");
    if (currentPromoState.sheetsConflicts.length > 0) {
        conflictsBox.style.display = "block";
        conflictsList.innerHTML = currentPromoState.sheetsConflicts.map(c =>
            `<div style="margin-bottom:8px;">• <strong>${esc(c.issue)}:</strong> ${esc(c.details)}</div>`
        ).join("");
    } else {
        conflictsBox.style.display = "none";
    }

    const dataBox = document.getElementById("promo-sheets-data-box");
    const tableContainer = document.getElementById("promo-sheets-table-container");
    if (currentPromoState.sheetsData.length > 0) {
        dataBox.style.display = "block";
        tableContainer.innerHTML = `
            <table class="data-table">
                <thead>
                    <tr>
                        <th>البيان</th>
                        <th>القيمة المعتمدة (قابلة للتعديل والمراجعة)</th>
                        <th>المصادر ومواضع الورود في الكشوف</th>
                    </tr>
                </thead>
                <tbody>
                    ${currentPromoState.sheetsData.map((row, idx) => `
                        <tr>
                            <td><strong>${esc(row.field)}</strong></td>
                            <td><input type="text" class="sheet-val-edit" data-idx="${idx}" value="${escapeHtml(txt(row.value))}" style="width:100%; padding:6px; border:1px solid #cbd5d8; border-radius:6px;"></td>
                            <td style="font-size:13px; color:#4a6b78;">${esc(row.sources)}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        `;
    }
    if (document.getElementById("promo-preamble-editor").value.trim()) {
        document.getElementById("promo-preamble-draft-box").style.display = "block";
    }
}

const btnProcessPromoSheets = document.getElementById("btn-process-promo-sheets");
if (btnProcessPromoSheets) {
    btnProcessPromoSheets.addEventListener("click", async () => {
        if (!requireOpenPromoWorkspace()) return;
        if (!promoSheetsInput.files.length) {
            alert("يرجى اختيار ملفات الكشوف أولاً (من 1 إلى 15 كشفاً).");
            return;
        }
        if (promoSheetsInput.files.length > 15) {
            alert("الحد الأقصى هو 15 كشفاً.");
            return;
        }
        const reviewedUploads=getReviewedUploads(promoSheetsInput);if(reviewedUploads===null)return;

        btnProcessPromoSheets.disabled = true;
        btnProcessPromoSheets.textContent = "⏳ جاري تفريغ الكشوف ودمج المكرر وفحص التعارضات...";

        const fd = new FormData();
        for (const file of promoSheetsInput.files) {
            fd.append("files", file);
        }
        fd.append("reviewed_texts_json",JSON.stringify(reviewedUploads));fd.append("review_confirmed","true");

        try {
            const res = await fetch(`/api/promotions/workspaces/${activePromoWorkspaceId}/process-sheets`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
                alert(apiError(data) || "حدث خطأ أثناء تفريغ الكشوف.");
                return;
            }
            currentPromoState.sheetsData = data.unified_records || [];
            currentPromoState.sheetsConflicts = data.conflicts || [];
            invalidatePromoProject();
            renderPromoSheetsUI();
        } finally {
            btnProcessPromoSheets.disabled = false;
            btnProcessPromoSheets.textContent = "⚙️ تفريغ الكشوف ودمج البيانات المكررة وكشف التعارضات";
        }
    });
}

// اعتماد الكشوف وتوليد مسودة صدر التقرير فقط
const btnApproveSheetsPreamble = document.getElementById("btn-approve-sheets-preamble");
if (btnApproveSheetsPreamble) {
    btnApproveSheetsPreamble.addEventListener("click", async () => {
        if (!requireOpenPromoWorkspace()) return;
        document.querySelectorAll(".sheet-val-edit").forEach(inp => {
            const idx = parseInt(inp.getAttribute("data-idx"));
            if (currentPromoState.sheetsData[idx]) {
                currentPromoState.sheetsData[idx].value = inp.value;
            }
        });

        btnApproveSheetsPreamble.disabled = true;
        btnApproveSheetsPreamble.textContent = "⏳ جاري إعداد المسودة الأولية لصدر التقرير...";

        const fd = new FormData();
        fd.append("approved_records_json", JSON.stringify(currentPromoState.sheetsData));

        try {
            const res = await fetch(`/api/promotions/workspaces/${activePromoWorkspaceId}/generate-preamble`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
                invalidatePromoProject();
                document.getElementById("promo-preamble-editor").value = data.preamble_draft;
                document.getElementById("promo-preamble-draft-box").style.display = "block";
                alert("تم اعتماد بيانات الكشوف وإعداد مسودة صدر التقرير بنجاح.");
            }
        } finally {
            btnApproveSheetsPreamble.disabled = false;
            btnApproveSheetsPreamble.textContent = "✅ اعتماد بيانات الكشوف وإنشاء مسودة أولية لصدر التقرير فقط";
        }
    });
}

// المرحلة 3: إيداع القضايا محل الفحص والتحقق منها
const promoCasesInput = document.getElementById("promo-cases-input");
const btnBrowsePromoCases = document.getElementById("btn-browse-promo-cases");
if (btnBrowsePromoCases && promoCasesInput) {
    btnBrowsePromoCases.addEventListener("click", () => promoCasesInput.click());
    promoCasesInput.addEventListener("change", () => {
        document.getElementById("promo-cases-count-badge").textContent = `ملفات محددة للإيداع: ${promoCasesInput.files.length}`;
    });
}

function renderPromoCasesRegistry() {
    const container = document.getElementById("promo-cases-registry-container");
    const quota = parseInt(document.getElementById("promo-cases-quota-inline").value || "6");
    if (currentPromoState.cases.length === 0) {
        container.innerHTML = "";
        return;
    }

    const quotaNotice = currentPromoState.cases.length !== quota
        ? `<div class="analysis-block warning-block">⚠️ تنبيه النصاب: عدد القضايا المودعة (${currentPromoState.cases.length}) يختلف عن النصاب المحدد (${quota}). يمكنك زيادة العدد أو إنقاصه أو استبعاد أي قضية يدوياً.</div>`
        : "";

    container.innerHTML = quotaNotice + currentPromoState.cases.map((c, idx) => `
        <div class="case-card-item">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; flex-wrap:wrap; gap:10px;">
                <h4 style="color:#16323c;">قضية (${idx + 1}): ${esc(c.case_number)} — ${esc(c.subject || c.filename)}</h4>
                <label style="display:flex; align-items:center; gap:6px; font-weight:bold; color:#136872; cursor:pointer;">
                    <input type="checkbox" class="case-approve-chk" data-idx="${idx}" ${c.approved_for_inspection ? 'checked' : ''} ${promoCaseAnalysisRunning || promoFinalized ? 'disabled' : ''}>
                    اختيار القضية ضمن نطاق الفحص
                </label>
            </div>
            <div style="font-size:13px; color:#4a6b78; margin-bottom:8px;">
                <strong>النيابة:</strong> ${esc(c.prosecution) || '-'} | 
                <strong>تاريخ الإسناد:</strong> ${esc(c.assigned_date) || '-'} | 
                <strong>تاريخ الانتهاء:</strong> ${esc(c.closed_date) || '-'}
            </div>
            <label>تاريخ الواقعة إن كان معلومًا من الأصل
                <input type="date" class="promo-incident-date" data-idx="${idx}"
                    value="${escapeHtml(c.incident_date || '')}" ${promoCaseAnalysisRunning || promoFinalized ? 'disabled' : ''}>
            </label>
            ${(c.validation_alerts && c.validation_alerts.length > 0) ? `
                <div style="background:#fdfbf4; border:1px solid #e0c982; padding:8px 12px; border-radius:6px; font-size:13px; color:#8a6d1b;">
                    ⚠️ <strong>تنبيهات الفحص الأولي:</strong> ${esc(c.validation_alerts)}
                </div>
            ` : ""}
            ${c.identification_preview_truncated ? '<p>بيانات التعريف الأولية مستخلصة من بداية الملف. يقرأ الفحص كامل النص المودع.</p>' : ""}
        </div>
    `).join("");

    document.querySelectorAll(".case-approve-chk").forEach(chk => {
        chk.addEventListener("change", () => {
            const idx = parseInt(chk.getAttribute("data-idx"));
            currentPromoState.cases[idx].approved_for_inspection = chk.checked;
            promoScopeDirty = true;
            invalidatePromoProject();
            renderPromoCasesAnalysisCards();
        });
    });
    container.querySelectorAll(".promo-incident-date").forEach(input => {
        input.addEventListener("change", () => {
            currentPromoState.cases[Number(input.dataset.idx)].incident_date = input.value;
            promoScopeDirty = true;
            invalidatePromoProject();
            renderPromoCasesAnalysisCards();
        });
    });
}

const btnRegisterPromoCases = document.getElementById("btn-register-promo-cases");
if (btnRegisterPromoCases) {
    btnRegisterPromoCases.addEventListener("click", async () => {
        if (!requireOpenPromoWorkspace()) return;
        if (!promoCasesInput.files.length) {
            alert("يرجى اختيار ملفات القضايا المراد إيداعها أولاً.");
            return;
        }
        const reviewedUploads=getReviewedUploads(promoCasesInput);if(reviewedUploads===null)return;

        btnRegisterPromoCases.disabled = true;
        const workspaceId = activePromoWorkspaceId;
        btnRegisterPromoCases.textContent = "⏳ جاري تسجيل القضايا والتحقق من التواريخ والانتهاء...";

        const fd = new FormData();
        fd.append("cases_quota", document.getElementById("promo-cases-quota-inline").value || "6");
        for (const file of promoCasesInput.files) {
            fd.append("files", file);
        }
        fd.append("reviewed_texts_json",JSON.stringify(reviewedUploads));fd.append("review_confirmed","true");

        try {
            const res = await fetch(`/api/promotions/workspaces/${workspaceId}/register-cases`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (workspaceId === activePromoWorkspaceId) {
                const localScope = new Map(currentPromoState.cases.map(c => [c.case_id, c]));
                currentPromoState.cases = data.cases || [];
                if (promoScopeDirty) {
                    for (const item of currentPromoState.cases) {
                        const previous = localScope.get(item.case_id);
                        if (previous) {
                            item.approved_for_inspection = previous.approved_for_inspection;
                            item.incident_date = previous.incident_date;
                        }
                    }
                }
                currentPromoState.observations = [];
                invalidatePromoProject();
                promoCasesInput.value = "";
                document.getElementById("promo-cases-count-badge").textContent = `القضايا المسجلة: ${currentPromoState.cases.length}`;
                renderPromoCasesRegistry();
                renderPromoCasesAnalysisCards();
                renderPromoObservationsList();
            }
        } finally {
            btnRegisterPromoCases.disabled = false;
            btnRegisterPromoCases.textContent = "🔍 فحص بيانات القضايا والتحقق من انطباق الفترة وثبوت الانتهاء";
        }
    });
}

// المرحلة 4: بطاقات الفحص الإجرائي والموضوعي للقضايا
function renderPromoCasesAnalysisCards() {
    const container = document.getElementById("promo-cases-analysis-cards");
    const approvedCases = currentPromoState.cases.filter(c => c.approved_for_inspection);
    if (promoScopeDirty) {
        container.innerHTML = '<p class="empty-files-msg">تغير نطاق القضايا. احفظ النطاق وشغّل الفحص لعرض النتائج.</p>';
        return;
    }
    if (approvedCases.length === 0) {
        container.innerHTML = `<p class="empty-files-msg">لا توجد قضايا معتمدة للفحص حالياً.</p>`;
        return;
    }

    container.innerHTML = approvedCases.map((c, idx) => {
        const a = c.analysis;
        const assessment = a?.judicial_assessment;
        const ready = a?.draft_ready === true && a?.verification_gate_blocked === false;
        const sources = (assessment?.extraction_rows || []).map(row => `
            <li>${esc(row.summary)} — ${esc(row.source)}، صفحة ${esc(row.page ?? "غير محددة")}</li>`).join("");
        const sourceDates = (assessment?.source_date_rows || []).map(row => `
            <li>${esc(row.date)} — ${esc((row.excerpts || []).join(" / "))} — ${esc(row.source)}، صفحة
                ${esc(row.page ?? "غير محددة")}</li>`).join("");
        const notes = (assessment?.review_notes || []).map(note => `<li>${esc(note)}</li>`).join("");
        const coverage = [...(assessment?.coverage_audit_issues || []), ...(assessment?.source_review_flags || [])]
            .map(issue => `<li>${esc(issue.source || issue.chunk_id || c.filename)}، صفحة
                ${esc(issue.page ?? "غير محددة")} — ${esc(issue.code)}</li>`).join("");
        return `
            <div class="case-card-item">
                <h4 style="color:#16323c; margin-bottom:12px; border-bottom:1px solid #e1e8eb; padding-bottom:8px;">
                    بطاقة فحص القضية (${idx + 1}): ${esc(c.case_number)} — ${esc(c.subject)}
                </h4>
                ${!assessment ? `<p>لم تُفحص القضية بالمحرك الموحد بعد.</p>` : `
                    <div style="display:grid; gap:10px; font-size:14px; line-height:1.7;">
                        <p class="analysis-block ${ready ? '' : 'warning-block'}">
                            <strong>${ready ? 'نتيجة أولية بانتظار المراجعة البشرية' : 'المسودة محجوبة إلى حين استيفاء الفحص'}</strong>
                        </p>
                        ${notes || coverage ? `<details open><summary>ملاحظات التحقق وتغطية المستندات</summary><ul>${notes}${coverage}</ul></details>` : ''}
                        ${sources ? `<details><summary>الوقائع المستخلصة وإحالاتها للمصدر</summary><ol>${sources}</ol></details>` : ''}
                        ${sourceDates ? `<details><summary>تواريخ وردت في الأصل ولم تربط بإجراء</summary><ul>${sourceDates}</ul></details>` : ''}
                        <div><strong>1. التسلسل الزمني للإجراءات والمصادر:</strong><br>${esc(a.chronology)}</div>
                        <div><strong>2. التمييز بين الإجراءات الموضوعية والإدارية:</strong><br>${esc(a.procedural_vs_substantive)}</div>
                        <div><strong>3. الأدلة وأقوال الشهود والتحريات والمواجهات والدفوع:</strong><br>${esc(a.evidence_and_defenses)}</div>
                        <div><strong>4. ما انتهى إليه التحقيق ومذكرة التصرف:</strong><br>${esc(a.disposition_memo)}</div>
                        <div><strong>5. القرارات والتوصيات ومتابعة التنفيذ:</strong><br>${esc(a.decisions_and_followup)}</div>
                        ${a.date_conflicts ? `<div style="background:#fdfbf4; padding:8px; border-radius:6px; color:#8a6d1b;"><strong>⚠️ تواريخ أو بيانات متعارضة للمراجعة:</strong> ${esc(a.date_conflicts)}</div>` : ''}
                        <div style="background:#f4f9fa; padding:10px; border-radius:6px; border-right:3px solid #136872;">
                            <strong>نتيجة فحص القضية:</strong> ${esc(a.case_summary_result)}
                        </div>
                    </div>
                `}
            </div>
        `;
    }).join("");
}

const btnAnalyzeAllPromoCases = document.getElementById("btn-analyze-all-promo-cases");
if (btnAnalyzeAllPromoCases) {
    btnAnalyzeAllPromoCases.addEventListener("click", async () => {
        if (!requireOpenPromoWorkspace()) return;
        if (promoFinalized || promoCaseAnalysisRunning) return;
        const workspaceId = activePromoWorkspaceId;
        promoCaseAnalysisRunning = true;
        invalidatePromoProject();
        renderPromoCasesRegistry();
        btnAnalyzeAllPromoCases.disabled = true;
        btnAnalyzeAllPromoCases.textContent = "⏳ جاري تحليل أوراق القضايا إجرائياً وموضوعياً...";

        const fd = new FormData();
        fd.append("cases_json_updated", JSON.stringify(currentPromoState.cases.map(c => ({
            case_id: c.case_id,
            approved_for_inspection: Boolean(c.approved_for_inspection),
            incident_date: c.incident_date || ""
        }))));

        try {
            const res = await fetch(`/api/promotions/workspaces/${workspaceId}/analyze-cases`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (workspaceId === activePromoWorkspaceId) {
                currentPromoState.cases = data.cases || [];
                currentPromoState.observations = [];
                promoScopeDirty = false;
                renderPromoCasesAnalysisCards();
                renderPromoObservationsList();
                alert(data.blocked_count
                    ? `حُجبت مسودة ${data.blocked_count} من ${data.selected_count} قضية. راجع النواقص في البطاقات.`
                    : data.selected_count ? "معالجة القضايا المختارة انتهت. راجع النتائج والمصادر."
                    : "حُفظ نطاق الفحص دون قضايا مختارة.");
            }
        } finally {
            promoCaseAnalysisRunning = false;
            renderPromoCasesRegistry();
            btnAnalyzeAllPromoCases.disabled = false;
            btnAnalyzeAllPromoCases.textContent = "حفظ نطاق الفحص وتحليل القضايا المختارة";
        }
    });
}

// المرحلة 5: استخراج المآخذ ومراجعتها
function renderPromoObservationsList() {
    const container = document.getElementById("promo-observations-list");
    if (currentPromoState.observations.length === 0) {
        container.innerHTML = `<p class="empty-files-msg">لا توجد مسائل مرشحة معروضة للمراجعة.</p>`;
        return;
    }

    container.innerHTML = currentPromoState.observations.map((o, idx) => {
        const statusClass = o.status === "approved" ? "obs-approved" : (o.status === "rejected" ? "obs-rejected" : "");
        return `
            <div class="obs-card-item ${statusClass}">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; flex-wrap:wrap; gap:8px;">
                    <strong style="color:#16323c;">مأخذ محتمل بالقضية (${esc(o.case_number)})</strong>
                    <span class="badge-guide">${o.status === 'approved' ? '✅ معتمد' : (o.status === 'rejected' ? '❌ مستبعد' : '⏳ بانتظار المراجعة')}</span>
                </div>
                <p style="font-size:14px; margin-bottom:6px;"><strong>إحالات المسألة للمصدر:</strong> ${esc(o.fact_and_source)}</p>
                <p style="font-size:14px; margin-bottom:6px;"><strong>وجه القصور / الإجراء المغفل:</strong> ${esc(o.deficiency)}</p>
                <p style="font-size:14px; margin-bottom:6px;"><strong>أثره في التحقيق أو التصرف:</strong> ${esc(o.impact)}</p>
                <label>السند القانوني بعد مراجعته
                    <textarea rows="2" class="obs-article-edit" data-idx="${idx}">${escapeHtml(txt(o.applicable_article))}</textarea>
                </label>

                <label style="font-size:13px; font-weight:bold; color:#16323c; display:block; margin-bottom:5px;">الصياغة المقترحة للمأخذ (قابلة للتعديل):</label>
                <textarea rows="3" class="obs-phrasing-edit" data-idx="${idx}" style="margin-bottom:10px;">${escapeHtml(txt(o.suggested_phrasing))}</textarea>

                <div style="display:flex; gap:10px;">
                    <button type="button" class="btn-search-action" onclick="setPromoObsStatus(${idx}, 'approved')">✅ اعتماد المأخذ</button>
                    <button type="button" class="btn-clear-action" style="background:#d9534f;" onclick="setPromoObsStatus(${idx}, 'rejected')">❌ استبعاد المأخذ</button>
                </div>
            </div>
        `;
    }).join("");

    container.querySelectorAll(".obs-phrasing-edit, .obs-article-edit").forEach(ta => {
        ta.addEventListener("input", () => {
            const key = ta.classList.contains("obs-article-edit") ? "applicable_article" : "suggested_phrasing";
            currentPromoState.observations[Number(ta.dataset.idx)][key] = ta.value;
            invalidatePromoProject();
        });
    });
}

window.setPromoObsStatus = function(idx, status) {
    if (promoFinalized) return;
    currentPromoState.observations[idx].status = status;
    invalidatePromoProject();
    renderPromoObservationsList();
};

const btnExtractPromoObservations = document.getElementById("btn-extract-promo-observations");
if (btnExtractPromoObservations) {
    btnExtractPromoObservations.addEventListener("click", async () => {
        if (!requireSavedPromoScope() || promoFinalized) return;
        btnExtractPromoObservations.disabled = true;
        btnExtractPromoObservations.textContent = "جاري تحميل مسائل محرك الفحص للمراجعة...";
        const workspaceId = activePromoWorkspaceId;

        try {
            const res = await fetch(`/api/promotions/workspaces/${workspaceId}/extract-observations`, {
                method: "POST"
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (workspaceId === activePromoWorkspaceId) {
                currentPromoState.observations = data.observations || [];
                renderPromoObservationsList();
            }
        } finally {
            btnExtractPromoObservations.disabled = false;
            btnExtractPromoObservations.textContent = "عرض مسائل الفحص وإحالاتها للمراجعة";
        }
    });
}

// المرحلة 6: تجميع مشروع التقرير الكامل
const btnBuildFullPromoReport = document.getElementById("btn-build-full-promo-report");
if (btnBuildFullPromoReport) {
    btnBuildFullPromoReport.addEventListener("click", async () => {
        if (!requireSavedPromoScope() || promoFinalized) return;
        const workspaceId = activePromoWorkspaceId;
        const editVersion = promoProjectEditVersion;
        btnBuildFullPromoReport.disabled = true;
        btnBuildFullPromoReport.textContent = "⏳ جاري إعداد النتيجة وضم أركان مشروع التقرير الكامل...";

        const fd = new FormData();
        fd.append("preamble_draft", document.getElementById("promo-preamble-editor").value);
        fd.append("observations_json", JSON.stringify(currentPromoState.observations.map(o => ({
            obs_id: o.obs_id,
            status: o.status,
            suggested_phrasing: o.suggested_phrasing,
            applicable_article: o.applicable_article
        }))));

        try {
            const res = await fetch(`/api/promotions/workspaces/${workspaceId}/build-project-report`, {
                method: "POST", body: fd
            });
            const data = await res.json();
            if (!res.ok) {
            showApiError(res);
        } else if (workspaceId === activePromoWorkspaceId && editVersion === promoProjectEditVersion && !promoScopeDirty) {
                promoReportRevision = data.report_revision;
                promoHumanReview.checked = false;
                document.getElementById("promo-full-report-editor").value = data.full_report_draft;
                alert("أُعد مشروع تقرير للمراجعة البشرية.");
            }
        } finally {
            btnBuildFullPromoReport.disabled = false;
            btnBuildFullPromoReport.textContent = "📑 تجميع مشروع التقرير وفق النموذج المختار إن توفر";
        }
    });
}

const btnProceedFinalReview = document.getElementById("btn-proceed-final-review");
if (btnProceedFinalReview) {
    btnProceedFinalReview.addEventListener("click", () => {
        renderFinalChecklistAndAudit();
        switchPromoStep("promo-step-7");
    });
}

// المرحلة 7: قائمة التحقق النهائية والاعتماد والتصدير بصيغة Word
function renderFinalChecklistAndAudit() {
    const memberName = document.getElementById("promo-member-name").value.trim();
    const periodStart = document.getElementById("promo-period-start").value;
    const periodEnd = document.getElementById("promo-period-end").value;
    const preamble = document.getElementById("promo-preamble-editor").value.trim();
    const fullReport = document.getElementById("promo-full-report-editor").value.trim();
    const approvedCasesCount = currentPromoState.cases.filter(c => c.approved_for_inspection).length;

    const checks = [
        { ok: Boolean(memberName && periodStart && periodEnd), text: "إدراج بيانات العضو وفترة الفحص في صدر التقرير." },
        { ok: Boolean(preamble || currentPromoState.sheetsData.length > 0), text: `ظهور مضمون الكشوف المودعة (${currentPromoState.sheetsData.length} بيان موحد) في صدر التقرير.` },
        { ok: !promoScopeDirty && approvedCasesCount > 0 && currentPromoState.cases
            .filter(c => c.approved_for_inspection).every(c => c.analysis?.draft_ready === true &&
                c.analysis?.verification_gate_blocked === false && c.analysis.judicial_assessment),
          text: `استيفاء فحص القضايا المختارة (${approvedCasesCount} قضية) بالمحرك الموحد.` },
        { ok: currentPromoState.sheetsConflicts.length === 0, text: "اتساق الأرقام والتواريخ وخلوها من تعارضات غير محلولة." },
        { ok: !currentPromoState.observations.some(o => o.status === "pending"), text: "مراجعة المسائل المرشحة قبل الاعتماد." },
        { ok: Boolean(fullReport && (promoReportRevision || promoFinalized)), text: "توفر مشروع تقرير مرتبط بنتائج الفحص الحالية." }
    ];

    document.getElementById("promo-checklist-items").innerHTML = checks.map(ch =>
        `<li>${ch.ok ? '✅' : '⚠️'} ${ch.text}</li>`
    ).join("");

    const sourcesLines = currentPromoState.sheetsData.map(s => `• [كشوف] ${s.field}: ${s.sources}`).join("\n");
    const casesLines = currentPromoState.cases.filter(c => c.approved_for_inspection)
        .map(c => `• [قضية] ${c.case_number} — الملف: ${c.filename}\n${c.analysis?.chronology || ""}`).join("\n");

    document.getElementById("promo-audit-trail-box").textContent =
        `--- مصادر الكشوف ---\n${sourcesLines || 'لا يوجد'}\n\n--- ملفات القضايا ---\n${casesLines || 'لا يوجد'}`;
}

const btnFinalApprovePromo = document.getElementById("btn-final-approve-promo");
if (btnFinalApprovePromo) {
    btnFinalApprovePromo.addEventListener("click", async () => {
        if (!requireSavedPromoScope() || promoFinalized) return;
        if (!promoHumanReview.checked || !promoReportRevision) {
            alert("أعد بناء مشروع التقرير وأكّد مراجعة الأصول والمآخذ والمشروع قبل الاعتماد.");
            return;
        }
        const workspaceId = activePromoWorkspaceId;
        const finalReportText = document.getElementById("promo-full-report-editor").value.trim();
        if (!finalReportText) {
            alert("لا يوجد نص تقرير نهائي لاعتماده.");
            return;
        }

        const fd = new FormData();
        fd.append("final_report_text", finalReportText);
        fd.append("human_review_confirmed", "true");
        fd.append("report_revision", promoReportRevision);

        const res = await fetch(`/api/promotions/workspaces/${workspaceId}/finalize`, {
            method: "POST", body: fd
        });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (workspaceId === activePromoWorkspaceId) {
            promoFinalized = true;
            promoReportRevision = "";
            promoHumanReview.checked = false;
            document.getElementById("promo-full-report-editor").value = data.final_report_text;
            promoWorkspaceStatus.textContent = `مساحة العمل: معتمد نهائياً`;
            renderPromoCasesRegistry();
            refreshPromoLists();
            if (typeof loadAllSavedFiles === "function") loadAllSavedFiles();
            alert(data.message);
        }
    });
}

const btnExportPromoWord = document.getElementById("btn-export-promo-word");
if (btnExportPromoWord) {
    btnExportPromoWord.addEventListener("click", async () => {
        if (!requireSavedPromoScope()) return;
        const finalReportText = document.getElementById("promo-full-report-editor").value.trim();
        if (!finalReportText || (!promoFinalized && !promoReportRevision)) {
            alert("يرجى إعداد مشروع التقرير أولاً قبل التصدير.");
            return;
        }

        const fd = new FormData();
        fd.append("final_report_text", finalReportText);
        fd.append("report_revision", promoReportRevision);

        const res = await fetch(`/api/promotions/workspaces/${activePromoWorkspaceId}/export-word`, {
            method: "POST", body: fd
        });
        if (!res.ok) {
            showApiError(res, "تعذر تصدير ملف Word.");
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        const memberName = document.getElementById("promo-member-name").value.trim() || "عضو_النيابة";
        a.download = safeName(`تقرير_ترقية_سنوي_${memberName}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}

// تحميل قوائم تقارير الترقيات والنماذج عند بدء التشغيل
refreshPromoLists();



// ===== طبقة القانون في الترقيات: م49 الكفاية الممتازة، م79 التخطي، م78-81 المهل =====
let promoLawReference = null;
const LAW_GRADE_SELECTS = ["law-grade-oldest", "law-grade-prev", "law-grade-last"];

function lawArticleTag(article) {
    const tag = document.createElement("span");
    tag.className = "law-article-tag";
    tag.textContent = article || "";
    return tag;
}

async function loadPromoLawReference() {
    try {
        const res = await fetch("/api/promotions/law/reference");
        const data = await res.json();
        if (!res.ok) return;
        promoLawReference = data;
        renderPromoLawDeadlines();
    } catch (e) { /* تبقى القائمة فارغة بهدوء */ }
}

function lawAddDays(iso, days) {
    const d = new Date(iso + "T00:00:00");
    if (isNaN(d.getTime())) return "";
    d.setDate(d.getDate() + days);
    return d.toISOString().slice(0, 10);
}

function renderPromoLawDeadlines() {
    const box = document.getElementById("law-deadlines-list");
    if (!box || !promoLawReference) return;
    const endInput = document.getElementById("law-inspection-end");
    const end = endInput ? endInput.value : "";
    box.innerHTML = "";
    const list = document.createElement("div");
    list.className = "law-deadline-list";
    (promoLawReference.deadlines || []).forEach(item => {
        const row = document.createElement("div");
        row.className = "law-deadline-row";
        const label = document.createElement("span");
        label.textContent = item.label;
        row.appendChild(label);
        row.appendChild(lawArticleTag(item.article));
        const days = document.createElement("small");
        days.textContent = item.days + " يومًا";
        row.appendChild(days);
        if (end && (item.key === "report_filing" || item.key === "inspection_period")) {
            const due = document.createElement("strong");
            due.className = "law-due-date";
            due.textContent = "تاريخ الاستحقاق: " + lawAddDays(end, item.days);
            row.appendChild(due);
        }
        list.appendChild(row);
    });
    box.appendChild(list);
}

function renderLawEligibility(data) {
    const box = document.getElementById("law-eligibility-output");
    if (!box) return;
    box.innerHTML = "";
    const verdict = document.createElement("p");
    verdict.className = "law-verdict" + (/غير مستوفٍ/.test(data.verdict || "") ? " is-fail" : (/لم يُحسم/.test(data.verdict || "") ? " is-open" : " is-pass"));
    verdict.textContent = data.verdict || "";
    box.appendChild(verdict);
    const cite = document.createElement("p");
    cite.className = "law-citation";
    cite.textContent = "السند: " + (data.citation || "");
    box.appendChild(cite);
    const renderRows = (items, kind) => {
        if (!items || !items.length) return;
        const wrap = document.createElement("div");
        wrap.className = "law-check-list " + kind;
        items.forEach(item => {
            const row = document.createElement("div");
            row.className = "law-check-row";
            const head = document.createElement("div");
            head.className = "law-check-head";
            const title = document.createElement("span");
            title.textContent = (kind === "law-undetermined" ? "يحتاج تحديدًا: " : (item.passed ? "✔ " : "✘ ")) + item.check;
            head.appendChild(title);
            head.appendChild(lawArticleTag(item.article));
            row.appendChild(head);
            const detail = document.createElement("small");
            detail.textContent = item.detail || "";
            row.appendChild(detail);
            wrap.appendChild(row);
        });
        box.appendChild(wrap);
    };
    renderRows(data.checks, "law-checks");
    renderRows(data.undetermined, "law-undetermined");
    renderRows(data.blockers, "law-blockers");
}

async function checkPromoEligibility() {
    const ratings = LAW_GRADE_SELECTS
        .map(id => document.getElementById(id))
        .filter(el => el && el.value)
        .map(el => el.value);
    const yearsEl = document.getElementById("law-years-in-grade");
    const payload = { member_name: (document.getElementById("promo-member-name") || {}).value || "", ratings };
    if (yearsEl && yearsEl.value !== "") payload.years_in_grade = Number(yearsEl.value);
    const box = document.getElementById("law-eligibility-output");
    try {
        const res = await fetch("/api/promotions/law/eligibility", {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) { if (box) box.textContent = apiError(data) || "تعذر فحص الأهلية."; return; }
        renderLawEligibility(data);
    } catch (e) {
        if (box) box.textContent = "تعذر الاتصال بالسيرفر لفحص الأهلية.";
    }
}

async function savePromoSkipReason() {
    const input = document.getElementById("law-skip-reason");
    const box = document.getElementById("law-skip-output");
    const reason = (input ? input.value : "").trim();
    try {
        const res = await fetch("/api/promotions/law/skip-notice", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ member_name: (document.getElementById("promo-member-name") || {}).value || "", skip_reason: reason })
        });
        const data = await res.json();
        if (!res.ok) {
            if (box) box.textContent = apiError(data) || "تعذر تسجيل سبب التخطي.";
            return;
        }
        if (box) {
            box.innerHTML = "";
            const p = document.createElement("p");
            p.textContent = "سُجّل السبب: " + data.skip_reason;
            const note = document.createElement("p");
            note.className = "law-citation";
            note.textContent = "السند: " + data.citation + " — إخطار قبل الحركة بـ" + data.notice_days_before_movement +
                " يومًا، وتظلم خلال " + data.objection_days + " يومًا، بكتاب مسجل بعلم الوصول.";
            const open = document.createElement("p");
            open.className = "law-open-note";
            open.textContent = (data.undetermined && data.undetermined[0] ? data.undetermined[0].detail : "");
            box.append(p, note, open);
        }
    } catch (e) {
        if (box) box.textContent = "تعذر الاتصال بالسيرفر لتسجيل سبب التخطي.";
    }
}

(function initPromoLawLayer() {
    const btn = document.getElementById("law-check-eligibility");
    if (btn) btn.addEventListener("click", () => void checkPromoEligibility());
    const skipBtn = document.getElementById("law-save-skip");
    if (skipBtn) skipBtn.addEventListener("click", () => void savePromoSkipReason());
    const endInput = document.getElementById("law-inspection-end");
    if (endInput) endInput.addEventListener("change", renderPromoLawDeadlines);
    // الخزنة مقفلة عند تحميل الصفحة، فطلب المرجع يفشل بـ401؛ نعيده عند فتح القسم وعند كل فحص
    const ensureReference = () => { if (!promoLawReference) void loadPromoLawReference(); };
    const navLink = document.querySelector('[data-target="section-annual-promotions"]');
    if (navLink) navLink.addEventListener("click", () => setTimeout(ensureReference, 300));
    const checkBtn = document.getElementById("law-check-eligibility");
    if (checkBtn) checkBtn.addEventListener("click", () => setTimeout(ensureReference, 200));
    setTimeout(ensureReference, 1200);
})();

// ===== حفظ سجل الكفاية وتنبيهات المهل المستحقة =====
const LAW_STATUS_LABELS = { overdue: "متأخر", due_soon: "قريب الاستحقاق", open: "مفتوح", undetermined: "يحتاج تحديدًا" };

async function savePromotionLawRecord() {
    const box = document.getElementById("law-save-output");
    const ratings = LAW_GRADE_SELECTS.map(id => document.getElementById(id)).filter(el => el && el.value).map(el => el.value);
    const yearsEl = document.getElementById("law-years-in-grade");
    const payload = {
        member_name: (document.getElementById("promo-member-name") || {}).value || "",
        ratings,
        inspection_end: (document.getElementById("law-inspection-end") || {}).value || "",
        notice_date: (document.getElementById("law-notice-date") || {}).value || "",
        skip_reason: (document.getElementById("law-skip-reason") || {}).value || ""
    };
    if (yearsEl && yearsEl.value !== "") payload.years_in_grade = Number(yearsEl.value);
    try {
        const res = await fetch("/api/promotions/law/records", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (box) box.textContent = res.ok ? (data.message || "حُفظ السجل.") : (apiError(data) || "تعذر حفظ السجل.");
        if (res.ok) { await loadPromotionLawAlerts(); void refreshLawAlertBadge(); }
    } catch (e) { if (box) box.textContent = "تعذر الاتصال بالسيرفر لحفظ السجل."; }
}

async function loadPromotionLawAlerts() {
    const box = document.getElementById("law-alerts-list");
    if (!box) return;
    try {
        const res = await fetch("/api/promotions/law/alerts");
        const data = await res.json();
        if (!res.ok) { box.textContent = apiError(data) || "تعذر تحميل التنبيهات."; return; }
        box.innerHTML = "";
        if (!data.alerts || !data.alerts.length) {
            box.textContent = "لا توجد سجلات كفاية محفوظة بعد. احفظ سجل العضو أعلاه لتُحسب عليه المهل.";
            return;
        }
        const list = document.createElement("div");
        list.className = "law-deadline-list";
        data.alerts.forEach(a => {
            const row = document.createElement("div");
            row.className = "law-deadline-row law-alert-" + a.status;
            const who = document.createElement("span");
            who.textContent = a.member_name + " — " + a.label;
            row.appendChild(who);
            row.appendChild(lawArticleTag(a.article));
            const state = document.createElement("small");
            state.className = "law-alert-state";
            state.textContent = LAW_STATUS_LABELS[a.status] || a.status;
            row.appendChild(state);
            const due = document.createElement("strong");
            due.className = "law-due-date";
            due.textContent = a.due ? ("الاستحقاق: " + a.due) : (a.needs || "");
            row.appendChild(due);
            list.appendChild(row);
        });
        box.appendChild(list);
        const note = document.createElement("small");
        note.className = "law-citation";
        note.textContent = "السند: " + (data.citation || "") + " — المهل محسوبة على التواريخ المسجلة فقط.";
        box.appendChild(note);
    } catch (e) { box.textContent = "تعذر الاتصال بالسيرفر لتحميل التنبيهات."; }
}

(function initPromoLawAlerts() {
    const saveBtn = document.getElementById("law-save-record");
    if (saveBtn) saveBtn.addEventListener("click", () => void savePromotionLawRecord());
    const refreshBtn = document.getElementById("law-alerts-refresh");
    if (refreshBtn) refreshBtn.addEventListener("click", () => void loadPromotionLawAlerts());
    const navLink = document.querySelector('[data-target="section-annual-promotions"]');
    if (navLink) navLink.addEventListener("click", () => setTimeout(() => void loadPromotionLawAlerts(), 400));
})();

// عدّاد المهل المستحقة في الشريط العلوي: متأخر أولًا ثم قريب الاستحقاق
async function refreshLawAlertBadge() {
    const badge = document.getElementById("law-alert-badge");
    if (!badge) return;
    try {
        const res = await fetch("/api/promotions/law/alerts");
        if (!res.ok) { badge.hidden = true; return; }
        const data = await res.json();
        const overdue = (data.counts && data.counts.overdue) || 0;
        const soon = (data.counts && data.counts.due_soon) || 0;
        if (!overdue && !soon) { badge.hidden = true; return; }
        badge.hidden = false;
        badge.classList.toggle("is-soon", !overdue);
        badge.textContent = overdue
            ? ("تنبيهات متأخرة: " + overdue + (soon ? " · قريب: " + soon : ""))
            : ("تنبيهات قريب الاستحقاق: " + soon);
        badge.setAttribute("aria-label", badge.textContent);
    } catch (e) { badge.hidden = true; }
}

(function initLawAlertBadge() {
    const badge = document.getElementById("law-alert-badge");
    if (badge) badge.addEventListener("click", () => {
        const link = document.querySelector('[data-target="section-annual-promotions"]');
        if (link) link.click();
        setTimeout(() => {
            const card = document.getElementById("promo-law-card");
            if (card) card.scrollIntoView({ block: "start" });
            void loadPromotionLawAlerts();
        }, 400);
    });
    // تقدير الكفاية الأخير في نموذج العضو يغذّي آخر تقدير في بطاقة القانون
    const memberGrade = document.getElementById("promo-member-grade");
    const lastGrade = document.getElementById("law-grade-last");
    if (memberGrade && lastGrade) {
        memberGrade.addEventListener("change", () => {
            if (memberGrade.value) lastGrade.value = memberGrade.value;
        });
    }
    const refresh = () => void refreshLawAlertBadge();
    setTimeout(refresh, 2000);
    const mainScreen = document.getElementById("main-screen");
    if (mainScreen) {
        new MutationObserver(() => { if (mainScreen.style.display !== "none") refresh(); })
            .observe(mainScreen, { attributes: true, attributeFilter: ["style"] });
    }
})();
