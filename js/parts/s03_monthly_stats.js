// ================= تفاعل قسم الإحصائيات الشهرية =================
const statTabButtons = document.querySelectorAll(".stat-tab-btn");
const statTabPanes = document.querySelectorAll("#section-monthly-stats .tab-pane");

function switchStatTab(targetId) {
    statTabButtons.forEach(b => {
        b.classList.toggle("active-stat-tab", b.getAttribute("data-stat-tab") === targetId);
    });
    statTabPanes.forEach(pane => {
        pane.style.display = (pane.id === targetId) ? "block" : "none";
    });
}

statTabButtons.forEach(btn => {
    btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-stat-tab");
        if (target) switchStatTab(target);
    });
});

// اختيار ملف الإحصائية
const statFileInput = document.getElementById("stat-file-input");
const browseStatFileBtn = document.getElementById("browse-stat-file");
const statSelectedBadge = document.getElementById("stat-selected-file-name");

if (browseStatFileBtn && statFileInput) {
    browseStatFileBtn.addEventListener("click", () => statFileInput.click());
    statFileInput.addEventListener("change", () => {
        if (statFileInput.files.length > 0) {
            statSelectedBadge.textContent = `تم اختيار: ${statFileInput.files[0].name}`;
        }
    });
}

// زر مسح الكل
const statsClearAllBtn = document.getElementById("stats-clear-all-btn");
if (statsClearAllBtn) {
    statsClearAllBtn.addEventListener("click", () => {
        document.getElementById("stat-entity-name").value = "";
        document.getElementById("stat-target-rate").value = "80";
        document.getElementById("stat-raw-text").value = "";
        if (statFileInput) statFileInput.value = "";
        if (statSelectedBadge) statSelectedBadge.textContent = "لم يتم اختيار ملف بعد";
        switchStatTab("stat-pane-deposit");
    });
}

let lastAnalyzedStatData = null;

// تشغيل استخلاص البيانات وفحص الإحصائية
const runStatAnalysisBtn = document.getElementById("run-stat-analysis-btn");
if (runStatAnalysisBtn) {
    runStatAnalysisBtn.addEventListener("click", async () => {
        const statMonth = document.getElementById("stat-month").value;
        const branch = document.getElementById("stat-branch").value;
        const entityName = document.getElementById("stat-entity-name").value.trim();
        const targetRate = document.getElementById("stat-target-rate").value || "80";
        const rawText = document.getElementById("stat-raw-text").value.trim();
        const file = statFileInput?.files?.[0];
        const statsPdfSession=(file && /\.pdf$/i.test(file.name) && (typeof pdfReviewState!=="undefined") && pdfReviewState.sessionId && pdfReviewState.fileName && pdfReviewState.fileName===file.name)?pdfReviewState.sessionId:"";
        const reviewedUploads=(file && !statsPdfSession)?getReviewedUploads(statFileInput):[];
        if(reviewedUploads===null)return;

        if (!statMonth) {
            alert("يرجى اختيار شهر وسنة الإحصاء أولاً.");
            return;
        }
        if (!entityName) {
            alert("يرجى إدخال اسم الجهة / النيابة أولاً.");
            return;
        }
        if (!rawText && !file) {
            alert("يرجى إيداع ملف البيان الإحصائي أو لصق بياناته.");
            return;
        }

        runStatAnalysisBtn.disabled = true;
        runStatAnalysisBtn.textContent = "⏳ جاري استخلاص البيانات (OCR) ومطابقتها بالشهر السابق...";

        const formData = new FormData();
        formData.append("stat_month", statMonth);
        formData.append("branch", branch);
        formData.append("entity_name", entityName);
        formData.append("target_rate", targetRate);
        formData.append("raw_text", rawText);
        if (file) {
            formData.append("file", file);
            if(statsPdfSession){formData.append("pdf_review_session_id",statsPdfSession);}
            else {formData.append("reviewed_text",reviewedUploads[0]?.text||"");formData.append("review_confirmed","true");}
        }

        try {
            const res = await fetch("/api/monthly-stats/analyze", { method: "POST", body: formData });
            const data = await res.json();

            if (!res.ok) {
                const detail=data && data.detail;
                if(detail && typeof detail==="object" && detail.message){
                    showStatsNotice("تعذر تحليل ملف الإحصائية",detail.message,"warning");
                    return;
                }
                alert(apiError(data) || "حدث خطأ أثناء فحص الإحصائية.");
                return;
            }

            lastAnalyzedStatData = data;
            document.getElementById("display-target-badge").textContent = `${targetRate}%`;
            document.getElementById("stat-historical-output").textContent = txt(data.historical_comparison);
            document.getElementById("stat-matched-model-output").textContent = `✅ النموذج المختار تلقائياً: ${data.matched_model_name}`;
            document.getElementById("stat-letter-template-badge").textContent = data.matched_model_name;

            // بناء جدول الإحصاء العام
            const genRows = (data.general_stats || []).map(row => `
                <tr>
                    <td><strong>${esc(row.category)}</strong></td>
                    <td>${esc(row.prev_years)}</td>
                    <td>${esc(row.current_year)}</td>
                    <td><strong>${esc(row.total)}</strong></td>
                </tr>
            `).join("");
            document.getElementById("stat-general-table-container").innerHTML = `
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>البيان</th>
                            <th>أعوام سابقة</th>
                            <th>العام الحالي</th>
                            <th>الإجمالي العام</th>
                        </tr>
                    </thead>
                    <tbody>${genRows}</tbody>
                </table>
            `;

            // بناء جدول الأعضاء والانحرافات
            const memRows = (data.members || []).map(m => {
                let dev = parseFloat(m.deviation);
                if (Number.isNaN(dev)) dev = 0;
                const devColor = dev < 0 ? "#d9534f" : "#136872";
                return `
                    <tr>
                        <td><strong>${esc(m.name)}</strong></td>
                        <td>${esc(m.rank) || "-"}</td>
                        <td>${esc(m.join_date) || "-"}</td>
                        <td>${esc(m.pending_cases ?? "-")}</td>
                        <td><strong>${esc(m.achievement_rate)}%</strong></td>
                        <td style="color: ${devColor}; font-weight: bold;">${dev > 0 ? '+' + dev : dev}%</td>
                        <td>${esc(m.prev_status) || "-"}</td>
                        <td><span class="badge-guide">${esc(m.recommended_action)}</span></td>
                    </tr>
                `;
            }).join("");
            document.getElementById("stat-members-table-container").innerHTML = `
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>اسم العضو</th>
                            <th>الدرجة القضائية</th>
                            <th>تاريخ الالتحاق</th>
                            <th>المتداول</th>
                            <th>نسبة الإنجاز</th>
                            <th>الانحراف عن المستهدف</th>
                            <th>الموقف السابق</th>
                            <th>الإجراء المقترح</th>
                        </tr>
                    </thead>
                    <tbody>${memRows}</tbody>
                </table>
            `;

            // نتيجة التحقق البرمجي: كل رقم أُعيد حسابه برمجيًا، وأي تعارض يظهر بالأحمر
            const ver = data.verification || null;
            const verHost = document.getElementById("stat-verification-output");
            if (verHost) {
                if (ver && Array.isArray(ver.checks) && ver.checks.length) {
                    verHost.innerHTML = ver.checks.map(c =>
                        `<div style="color:${c.ok ? '#136872' : '#a33'};font-weight:${c.ok ? 'normal' : 'bold'}">${c.ok ? '✓' : '✗'} ${esc(c.detail)}</div>`
                    ).join("") + (ver.clean
                        ? '<div style="margin-top:6px;color:#136872;font-weight:bold">كل الفحوص البرمجية سليمة.</div>'
                        : `<div style="margin-top:6px;color:#a33;font-weight:bold">وُجد ${ver.contradictions.length} تعارض — راجعها قبل الاعتماد؛ اعتُمدت القيم المحسوبة برمجيًا.</div>`);
                } else {
                    verHost.textContent = "لم تصل نتيجة تحقق من الخادم.";
                }
            }

            // تعبئة التقرير والمكاتبة
            document.getElementById("stat-report-editor").value = txt(data.report_text);
            document.getElementById("stat-letter-editor").value = txt(data.official_letter);

            switchStatTab("stat-pane-preview");
        } catch (err) {
            alert("تعذر الاتصال بالسيرفر.");
        } finally {
            runStatAnalysisBtn.disabled = false;
            runStatAnalysisBtn.textContent = "⚙️ استخلاص البيانات وفحص الإحصائية ومقارنتها بالشهر السابق";
        }
    });
}

// حفظ التقرير والمكاتبة في السجل التاريخي
const saveStatReportBtn = document.getElementById("save-stat-report-btn");
if (saveStatReportBtn) {
    saveStatReportBtn.addEventListener("click", async () => {
        const statMonth = document.getElementById("stat-month").value;
        const branch = document.getElementById("stat-branch").value;
        const entityName = document.getElementById("stat-entity-name").value.trim();
        const targetRate = document.getElementById("stat-target-rate").value || "80";
        const reportText = document.getElementById("stat-report-editor").value.trim();
        const officialLetter = document.getElementById("stat-letter-editor").value.trim();

        if (!statMonth || !entityName) {
            alert("يرجى اختيار شهر وسنة الإحصاء وإدخال اسم الجهة أولاً.");
            return;
        }
        if (!reportText && !officialLetter) {
            alert("لا يوجد تقرير أو مكاتبة لحفظها.");
            return;
        }

        const formData = new FormData();
        formData.append("stat_month", statMonth);
        formData.append("branch", branch);
        formData.append("entity_name", entityName);
        formData.append("target_rate", targetRate);
        formData.append("general_stats_json", JSON.stringify(lastAnalyzedStatData?.general_stats || []));
        formData.append("members_stats_json", JSON.stringify(lastAnalyzedStatData?.members || []));
        formData.append("applied_model", lastAnalyzedStatData?.matched_model_name || "");
        formData.append("report_text", reportText);
        formData.append("official_letter", officialLetter);

        const res = await fetch("/api/monthly-stats/save", { method: "POST", body: formData });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            alert(data.message);
            if (typeof loadAllSavedFiles === "function") loadAllSavedFiles();
        }
    });
}

// تقرير الشهر كاملًا Word — من السجل المحفوظ فقط؛ بلا بيان حقيقي محفوظ يرفض الخادم ويقول ذلك
const exportStatReportWordBtn = document.getElementById("export-stat-report-word-btn");
if (exportStatReportWordBtn) {
    exportStatReportWordBtn.addEventListener("click", async () => {
        const entityName = document.getElementById("stat-entity-name").value.trim();
        const statMonth = document.getElementById("stat-month").value;
        if (!entityName || !statMonth) {
            alert("يرجى اختيار شهر وسنة الإحصاء وإدخال اسم الجهة أولاً.");
            return;
        }
        const formData = new FormData();
        formData.append("stat_month", statMonth);
        formData.append("entity_name", entityName);
        const res = await fetch("/api/monthly-stats/report-docx", { method: "POST", body: formData });
        if (!res.ok) {
            let msg = "تعذر إنشاء تقرير Word.";
            try { msg = (await res.json()).detail || msg; } catch (e) {}
            alert(msg);
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = safeName(`تقرير_إحصائية_${entityName}_${statMonth}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}

// تصدير المكاتبة الرسمية بصيغة Word (.docx)
const exportStatWordBtn = document.getElementById("export-stat-word-btn");
if (exportStatWordBtn) {
    exportStatWordBtn.addEventListener("click", async () => {
        const entityName = document.getElementById("stat-entity-name").value.trim() || "الجهة";
        const statMonth = document.getElementById("stat-month").value;
        const content = document.getElementById("stat-letter-editor").value;

        if (!content.trim()) {
            alert("لا يوجد نص مكاتبة لتصديره.");
            return;
        }

        const formData = new FormData();
        formData.append("title", `مكاتبة_فحص_إحصائية_${entityName}_${statMonth}`);
        formData.append("content", content);

        const res = await fetch("/api/inspections/export-docx", { method: "POST", body: formData });
        if (!res.ok) {
            alert("تعذر تصدير ملف Word.");
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = safeName(`مكاتبة_إحصائية_${entityName}_${statMonth}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}



// طباعة تقرير الإحصائية ومكاتبتها من داخل المنظومة
(function bindStatsPrint(){
    const btn = document.getElementById("print-stat-btn");
    if (!btn) return;
    btn.addEventListener("click", () => {
        const report = (document.getElementById("stat-report-editor") || {}).value || "";
        const letter = (document.getElementById("stat-letter-editor") || {}).value || "";
        if (!report.trim() && !letter.trim()) { alert("لا يوجد تقرير أو مكاتبة للطباعة بعد."); return; }
        const entity = (document.getElementById("stat-entity-name") || {}).value || "";
        const month = (document.getElementById("stat-month") || {}).value || "";
        let html = `<h1>تقرير الإحصاء الشهري</h1>`;
        if (entity || month) html += `<p class="meta">${window.printEsc(entity)}${entity && month ? " — " : ""}${window.printEsc(month)}</p>`;
        const add = (label, text) => {
            if (!text.trim()) return;
            html += `<h2>${label}</h2>`;
            text.split("\n").forEach(line => { if (line.trim()) html += `<p>${window.printEsc(line)}</p>`; });
        };
        add("التقرير", report);
        add("المكاتبة الرسمية", letter);
        window.printDocument("تقرير الإحصاء الشهري", html);
    });
})();
