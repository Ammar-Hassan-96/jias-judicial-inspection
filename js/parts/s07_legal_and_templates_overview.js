// ================= إدارة المكتبة القانونية والنماذج الاسترشادية =================
function uploadResultMessage(data) {
    const lines = [data && data.message ? data.message : "تمت المعالجة."];
    if (Array.isArray(data && data.failures) && data.failures.length) {
        lines.push("\nملفات تحتاج إعادة المحاولة أو نسخة أوضح:");
        lines.push(...data.failures.map((item, index) => `${index + 1}. ${item}`));
    }
    return lines.join("\n");
}

const toggleManualLegalBtn = document.getElementById("toggle-manual-legal-btn");
const manualLegalFormCard = document.getElementById("manual-legal-form-card");
if (toggleManualLegalBtn && manualLegalFormCard) {
    toggleManualLegalBtn.addEventListener("click", () => {
        manualLegalFormCard.style.display = (manualLegalFormCard.style.display === "none") ? "block" : "none";
    });
}

// حفظ نص قانوني يدوي
const saveManualLegalBtn = document.getElementById("save-manual-legal-btn");
if (saveManualLegalBtn) {
    saveManualLegalBtn.addEventListener("click", async () => {
        const docType = document.getElementById("manual-legal-type").value;
        const title = document.getElementById("manual-legal-title").value.trim();
        const content = document.getElementById("manual-legal-content").value.trim();

        if (!title || !content) {
            alert("يرجى إدخال عنوان المادة ونصها.");
            return;
        }

        const formData = new FormData();
        formData.append("doc_type", docType);
        formData.append("title", title);
        formData.append("raw_text", content);

        const res = await fetch("/api/references/upload-batch", { method: "POST", body: formData });
        const data = await res.json();
        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            alert(uploadResultMessage(data));
            document.getElementById("manual-legal-title").value = "";
            document.getElementById("manual-legal-content").value = "";
            manualLegalFormCard.style.display = "none";
            await loadAllReferences();
        } else {
            alert(apiError(data));
        }
    });
}

// رفع ملفات المراجع (التعليمات القضائية / كتاب المآخذ)
const uploadLegalRefBtn = document.getElementById("upload-legal-ref-btn");
const legalRefFileInput = document.getElementById("legal-ref-file-input");
if (uploadLegalRefBtn && legalRefFileInput) {
    uploadLegalRefBtn.addEventListener("click", () => legalRefFileInput.click());
    legalRefFileInput.addEventListener("change", async () => {
        if (!legalRefFileInput.files.length) return;
        const docType = document.getElementById("upload-legal-category").value;
        const formData = new FormData();
        formData.append("doc_type", docType);
        formData.append("file", legalRefFileInput.files[0]);

        uploadLegalRefBtn.textContent = "⏳ جاري الرفع واستخراج النصوص...";
        const res = await fetch("/api/references/upload-batch", { method: "POST", body: formData });
        const data = await res.json();
        uploadLegalRefBtn.textContent = "📤 رفع ملف مرجع (PDF / Word / ZIP)";
        legalRefFileInput.value = "";

        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            alert(uploadResultMessage(data));
            await loadAllReferences();
        } else {
            alert(apiError(data));
        }
    });
}

// رفع النماذج الاسترشادية
const uploadGuidelineBtn = document.getElementById("upload-guideline-btn");
const guidelineFileInput = document.getElementById("guideline-file-input");
if (uploadGuidelineBtn && guidelineFileInput) {
    uploadGuidelineBtn.addEventListener("click", () => guidelineFileInput.click());
    guidelineFileInput.addEventListener("change", async () => {
        if (!guidelineFileInput.files.length) return;
        const subCat = document.getElementById("guideline-subcat-select").value;
        const formData = new FormData();
        formData.append("doc_type", "نموذج استرشادي");
        formData.append("sub_category", subCat);
        formData.append("file", guidelineFileInput.files[0]);

        uploadGuidelineBtn.textContent = "⏳ جاري الفرز والحفظ...";
        const res = await fetch("/api/references/upload-batch", { method: "POST", body: formData });
        const data = await res.json();
        uploadGuidelineBtn.textContent = "📤 رفع نموذج استرشادي (PDF / Word / ZIP)";
        guidelineFileInput.value = "";

        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            alert(uploadResultMessage(data));
            await loadAllReferences();
        } else {
            alert(apiError(data));
        }
    });
}

// الزر يتبع حالة السجل نفسه: معتمد ⇒ لا زر اعتماد، مجرد «مراجعة النص» للاطلاع
function referenceReviewButton(ref) {
    const id = Number(ref.id);
    const asIs = ref.import_mode === "as-is";
    // قائمة النماذج ترجع «category» بدل «doc_type»، ففحص النوع وحده لا يكفي لتمييز النموذج
    const isTemplate = isTemplateDoc(ref) || ref.category !== undefined;
    const derivedFailed = ["failed", "no_text", "unsupported", "no_file"].includes(String(ref.derived_status || ""));
    let status;
    if (ref.experimental) status = "مستبعد كتدريبي/تجريبي";
    else if (ref.approved) status = asIs ? "متاح للاستخدام عند الرفع — الملف هو المرجع"
        : (isTemplate ? "متاح للاستخدام عند الرفع — يظهر باسم «النماذج الاسترشادية» ولا يُستشهد به كقانون" : "اعتماد بشري مسجل");
    else if (derivedFailed) status = "لم يُستخرج نص من الملف — غير معتمد وغير قابل للاستشهاد";
    else if (asIs) status = "مستورد كما هو — بانتظار استخراج النص";
    else status = "بانتظار مراجعة الأصل";
    const badge = `<small style="background:${ref.experimental ? "#fff0d8" : ref.approved ? "#e8f2ed" : "#f4f0e3"};color:${ref.experimental ? "#805b08" : ref.approved ? "#285b43" : "#765e22"};padding:4px 8px;border-radius:6px;font-weight:600;">${escapeHtml(status)}</small>`;
    const action = ref.approved
        ? `<a href="#" onclick="window.reviewReference(${id});return false;" style="color:#176c70;font-size:.9em;text-decoration:underline;">مراجعة النص</a>`
        : `<button type="button" onclick="window.reviewReference(${id})" style="background:#e7eff1;color:#16323c;border:1px solid #cbd5d8;padding:5px 10px;border-radius:6px;cursor:pointer;">مراجعة النص والاعتماد</button>`;
    return `<span style="display:inline-flex;align-items:center;gap:7px;flex-wrap:wrap;">${badge}${action}</span>`;
}

function referenceReviewState(item) {
    if (item.experimental) return "experimental";
    if (item.is_active === false) return "inactive";
    return item.approved ? "approved" : "pending";
}

function updateReviewSummary(elementId, items, visibleCount) {
    const box = document.getElementById(elementId);
    if (!box) return;
    const counts = { pending: 0, approved: 0, experimental: 0, inactive: 0 };
    items.forEach(item => { counts[referenceReviewState(item)] += 1; });
    box.textContent = `المعروض ${visibleCount} من ${items.length}؛ بانتظار مراجعة الأصل: ${counts.pending}؛ معتمد: ${counts.approved}؛ مستبعد كتدريبي/تجريبي: ${counts.experimental}؛ غير نشط: ${counts.inactive}.`;
}

window.reviewReference = async function(id) {
    try {
        const res = await fetch(`/api/references/${Number(id)}/review`);
        const item = await res.json();
        if (!res.ok) throw new Error(apiError(item) || "تعذر تحميل نص الملف للمراجعة.");
        const dialog = document.createElement("dialog");
        dialog.dir = "rtl";
        dialog.style.cssText = "width:min(900px,94vw);max-height:90vh;border:1px solid #b9cbd0;border-radius:12px;padding:20px;color:#16323c;box-shadow:0 12px 50px #0005";
        const heading = document.createElement("h3"); heading.textContent = item.title || "مراجعة الملف";
        // ملف لم يُستخرج نصه: النافذة كانت تقول «قارن النص المستخرج بالأصل» أمام صندوق فارغ،
        // فيبدو كأن البرنامج فقد الملف بدل أن يرفض قراءته. تُقال هنا حالته وسببه بكلمات.
        const derived = await fetch(`/api/references/${Number(id)}/derived-text`)
            .then(r => (r.ok ? r.json() : null)).catch(() => null);
        const failedNotes = (Array.isArray(derived?.items) ? derived.items : [])
            .filter(x => ["failed", "no_text", "unsupported", "no_file"].includes(String(x?.status || "")))
            .map(x => String(x?.note || "").trim()).filter(Boolean);
        const noText = !String(item.content || "").trim();
        const note = document.createElement("p");
        note.textContent = item.experimental
            ? "هذا ملف تدريبي أو تجريبي؛ سيظل مستبعدًا من التحليل والتوليد."
            : (noText && failedNotes.length)
                ? `لم يُستخرج نص من هذا الملف، فهو غير معتمد وغير قابل للاستشهاد. ${failedNotes.join(" ")} الملف الأصلي محفوظ كما رُفع، ويمكنك تنزيله من الأسفل.`
                : item.approved
                    ? "هذا السجل متاح للاستخدام منذ رفع الملف؛ الملف نفسه هو المرجع، و«إلغاء الاعتماد» متاح لو أردت استبعاده. يبقى عليك التحقق من المصدر والسريان."
                    : "قارن النص المستخرج بالأصل، وتحقق من الجهة والمصدر والسريان قبل تسجيل الاعتماد البشري. الاعتماد لا يثبت بذاته صحة القانون أو انطباقه.";
        const textarea = document.createElement("textarea");
        textarea.readOnly = true; textarea.value = item.content || ""; textarea.dir = "auto";
        textarea.style.cssText = "width:100%;height:min(55vh,520px);box-sizing:border-box;white-space:pre-wrap;font:15px/1.8 system-ui;padding:12px;border:1px solid #cbd5d8;border-radius:8px";
        const sourcePanel = document.createElement("section");
        sourcePanel.style.cssText = "margin:10px 0;padding:10px 12px;border:1px solid #d8e2e4;border-radius:8px;background:#f7faf9";
        const sourceHeading = document.createElement("strong"); sourceHeading.textContent = "الملفات الأصلية المحفوظة";
        sourcePanel.appendChild(sourceHeading);
        if (Array.isArray(item.sources) && item.sources.length) {
            const sourceButtons = document.createElement("div");
            sourceButtons.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin-top:8px";
            item.sources.forEach(source => {
                const button = document.createElement("button"); button.type = "button";
                button.textContent = `${source.mime_type === "application/pdf" ? "فتح PDF" : "تنزيل الأصل"}: ${source.filename}`;
                button.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:7px 10px;background:#eaf1f2;color:#16323c;cursor:pointer";
                button.addEventListener("click", () => window.openReferenceSource(id, source));
                sourceButtons.appendChild(button);
            });
            sourcePanel.appendChild(sourceButtons);
        } else {
            const sourceEmpty = document.createElement("span");
            sourceEmpty.textContent = "الأصل غير محفوظ لهذا السجل القديم؛ أعد إيداع الملف الأصلي لربطه به.";
            sourceEmpty.style.cssText = "display:block;margin-top:5px;color:#6c7a80;font-size:13px";
            sourcePanel.appendChild(sourceEmpty);
        }
        const attachRow = document.createElement("div");
        attachRow.style.cssText = "display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:8px";
        const attachInput = document.createElement("input"); attachInput.type = "file";
        attachInput.accept = ".pdf,.doc,.docx,.zip,.png,.jpg,.jpeg,.tif,.tiff";
        const attachButton = document.createElement("button"); attachButton.type = "button";
        attachButton.textContent = "ربط أصل بهذا السجل دون تكراره";
        attachButton.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:7px 10px;background:#eaf1f2;color:#16323c;cursor:pointer";
        const attachStatus = document.createElement("span"); attachStatus.setAttribute("role", "status");
        attachButton.onclick = async () => {
            const file = attachInput.files?.[0];
            if (!file) { attachStatus.textContent = "اختر الملف الأصلي أولًا."; return; }
            attachButton.disabled = true; attachStatus.textContent = "جارٍ حفظ الأصل داخل الخزنة المشفرة…";
            try {
                const form = new FormData(); form.append("file", file);
                const response = await fetch(`/api/references/${Number(id)}/sources`, {method:"POST", body:form});
                const result = await response.json();
                if (!response.ok) throw new Error(apiError(result) || "تعذر ربط الملف الأصلي.");
                dialog.close(); dialog.remove();
                await window.reviewReference(id);
            } catch (error) { attachStatus.textContent = error.message; attachButton.disabled = false; }
        };
        attachRow.append(attachInput, attachButton, attachStatus); sourcePanel.appendChild(attachRow);
        const controls = document.createElement("div"); controls.style.cssText = "display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px";
        const checkLabel = document.createElement("label"); checkLabel.style.cssText = "display:flex;gap:8px;align-items:center;flex:1;min-width:280px";
        const checkbox = document.createElement("input"); checkbox.type = "checkbox";
        const checkText = document.createElement("span"); checkText.textContent = "قابلت النص بأصل الملف وتحققت من مصدره وسريانه وملاءمته.";
        checkLabel.append(checkbox, checkText);
        let editing = false;
        const edit = document.createElement("button"); edit.type = "button"; edit.textContent = "تعديل النص";
        edit.disabled = !item.is_active;
        edit.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:9px 14px;background:#f4f7f7;color:#16323c;cursor:pointer";
        const saveEdit = document.createElement("button"); saveEdit.type = "button"; saveEdit.textContent = "حفظ التصحيح وإعادة الملف للمراجعة";
        saveEdit.hidden = true; saveEdit.disabled = true;
        saveEdit.style.cssText = "border:0;border-radius:7px;padding:9px 14px;background:#c59b27;color:#16323c;cursor:pointer";
        const save = document.createElement("button"); save.type = "button"; save.textContent = item.approved ? "إلغاء الاعتماد" : "تسجيل الاعتماد البشري";
        save.disabled = Boolean(item.experimental || !item.is_active);
        save.style.cssText = "border:0;border-radius:7px;padding:9px 14px;background:#176c70;color:#fff;cursor:pointer";
        const close = document.createElement("button"); close.type = "button"; close.textContent = "إغلاق";
        close.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:9px 14px;background:#f4f7f7;color:#16323c;cursor:pointer";
        const message = document.createElement("span"); message.setAttribute("role", "status");
        controls.append(checkLabel, edit, saveEdit, save, close, message); dialog.append(heading, note, sourcePanel, textarea, controls); document.body.appendChild(dialog);
        close.onclick = () => { dialog.close(); dialog.remove(); };
        edit.onclick = () => {
            editing = true; textarea.readOnly = false; checkbox.checked = false;
            checkText.textContent = "قابلت النص المصحح بالصورة أو أصل المستند؛ سيُلغى الاعتماد الحالي وتعود الحالة للمراجعة.";
            save.disabled = true; edit.disabled = true; saveEdit.hidden = false; saveEdit.disabled = true;
            message.textContent = "صحح النص فقط، واترك علامات [ملف المصدر] و[صفحة رقم] كما هي.";
            textarea.focus();
        };
        textarea.addEventListener("input", () => { if (editing) saveEdit.disabled = !checkbox.checked || !textarea.value.trim(); });
        checkbox.onchange = () => {
            if (editing) saveEdit.disabled = !checkbox.checked || !textarea.value.trim();
            else save.disabled = Boolean(item.experimental || !item.is_active) || !checkbox.checked;
        };
        save.disabled = Boolean(item.experimental || !item.is_active) || !checkbox.checked;
        saveEdit.onclick = async () => {
            if (!editing || !checkbox.checked) return;
            saveEdit.disabled = true; message.textContent = "جارٍ حفظ النص المصحح…";
            try {
                const update = await fetch(`/api/references/${Number(id)}/content`, {
                    method: "PUT", headers: {"Content-Type":"application/json"},
                    body: JSON.stringify({content: textarea.value, confirm_source_reviewed: true})
                });
                const result = await update.json();
                if (!update.ok) throw new Error(apiError(result) || "تعذر حفظ التصحيح.");
                dialog.close(); dialog.remove();
                await Promise.all([loadAllReferences(), loadLegalReferencesList(), loadTemplatesList(), window.refreshSystemHealth?.()]);
                alert("تم حفظ النص المصحح وإعادة الملف إلى قائمة المراجعة. لن يستخدم تلقائيًا قبل اعتماده بشريًا.");
            } catch (error) { message.textContent = error.message; saveEdit.disabled = false; }
        };
        save.onclick = async () => {
            if (!checkbox.checked || editing) return;
            save.disabled = true; message.textContent = "جارٍ الحفظ…";
            try {
                const update = await fetch(`/api/references/${Number(id)}/approval`, {
                    method: "POST", headers: {"Content-Type":"application/json"},
                    body: JSON.stringify({approved: !item.approved, confirm_reviewed: true})
                });
                const result = await update.json();
                if (!update.ok) throw new Error(apiError(result) || "تعذر حفظ حالة الاعتماد.");
                dialog.close(); dialog.remove();
                await Promise.all([loadAllReferences(), loadLegalReferencesList(), loadTemplatesList(), window.refreshSystemHealth?.()]);
            } catch (error) { message.textContent = error.message; save.disabled = false; }
        };
        dialog.addEventListener("click", ev => { if (ev.target === dialog) { dialog.close(); dialog.remove(); } });
        dialog.showModal();
    } catch (error) { alert(error.message || "تعذر فتح الملف للمراجعة."); }
};

window.openReferenceSource = async function(referenceId, source) {
    let objectUrl = "";
    try {
        const response = await fetch(`/api/references/${Number(referenceId)}/sources/${Number(source.id)}`);
        if (!response.ok) throw new Error((await response.json()).detail || "تعذر فتح الملف الأصلي.");
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        const canPreview = source.mime_type === "application/pdf" || String(source.mime_type || "").startsWith("image/");
        if (!canPreview) {
            const link = document.createElement("a"); link.href = objectUrl; link.download = safeName(source.filename);
            document.body.appendChild(link); link.click(); link.remove();
            setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
            return;
        }
        const viewer = document.createElement("dialog"); viewer.dir = "rtl";
        viewer.style.cssText = "width:min(1100px,96vw);height:88vh;border:1px solid #b9cbd0;border-radius:12px;padding:12px;color:#16323c;box-shadow:0 12px 50px #0005";
        const header = document.createElement("div"); header.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px";
        const title = document.createElement("strong"); title.textContent = source.filename;
        const actions = document.createElement("div"); actions.style.cssText = "display:flex;gap:8px";
        const download = document.createElement("a"); download.href = objectUrl; download.download = safeName(source.filename);
        download.textContent = "تنزيل الأصل"; download.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:7px 10px;background:#eaf1f2;color:#16323c;text-decoration:none";
        const closeViewer = document.createElement("button"); closeViewer.type = "button"; closeViewer.textContent = "إغلاق";
        closeViewer.style.cssText = "border:1px solid #cbd5d8;border-radius:7px;padding:7px 10px;background:#f4f7f7;color:#16323c";
        const frame = document.createElement("iframe"); frame.src = objectUrl; frame.title = source.filename;
        frame.style.cssText = "width:100%;height:calc(100% - 48px);border:1px solid #d8e2e4;border-radius:7px";
        const cleanup = () => { viewer.close(); viewer.remove(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
        closeViewer.onclick = cleanup; viewer.addEventListener("click", event => { if (event.target === viewer) cleanup(); });
        actions.append(download, closeViewer); header.append(title, actions); viewer.append(header, frame); document.body.appendChild(viewer); viewer.showModal();
    } catch (error) {
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        alert(error.message || "تعذر فتح الملف الأصلي.");
    }
};

let allLoadedRefs = [];

async function loadAllReferences() {
    try {
        const res = await fetch("/api/references/list");
        const data = await res.json();
        allLoadedRefs = data.references || [];

        // 1. عرض المراجع القانونية (التعليمات وكتاب المآخذ)
        const legalList = document.getElementById("legal-refs-list");
        const legalDocs = allLoadedRefs.filter(r => !isTemplateDoc(r));
        if (legalList) {
            legalList.innerHTML = legalDocs.length === 0
                ? "لا توجد ملفات مراجع مرفوعة بعد."
                : legalDocs.map(r => `
                    <div style="border:1px solid #cbd5d8; border-right:4px solid #c59b27; padding:12px; border-radius:8px; margin-bottom:10px; background:#f9fbfb; display:flex; justify-content:space-between; align-items:center;">
                        <div>
                            <span style="background:#16323c; color:#c59b27; padding:2px 8px; border-radius:4px; font-size:12px;">${escapeHtml(r.folder_path || r.doc_type)}</span>
                            <strong style="color:#16323c; margin-right:8px; overflow-wrap:anywhere;">${escapeHtml(r.title)}</strong>
                            ${referenceReviewButton(r)}
                            <p class="legal-ref-snippet" style="color:#6c7a80; font-size:13px; margin-top:5px;">${escapeHtml(r.snippet)}…</p>
                            <button type="button" class="legal-ref-expand" data-expand-target="${Number(r.id)}" onclick="toggleReferenceText(${Number(r.id)})">📖 عرض النص كاملاً (${r.text_read_failed ? "تعذّرت قراءة النص الآن" : `${Number(r.content_length || String(r.snippet || "").length)} حرف`})</button>
                            <pre class="legal-ref-fulltext" id="legal-ref-full-${Number(r.id)}" hidden dir="auto"></pre>
                        </div>
                        <button onclick="deleteReferenceAndRefresh(${r.id})" style="background:#d9534f; color:white; border:none; padding:6px 12px; border-radius:6px; cursor:pointer;">حذف</button>
                    </div>
                `).join("");
        }

        // 2. تحديث عدادات النماذج الاسترشادية
        const categories = ["نماذج الفحوص", "نماذج الإحصائيات", "نماذج التقارير", "نماذج المكاتبات"];
        categories.forEach(cat => {
            const countEl = document.getElementById(`count-${cat}`);
            if (countEl) {
                const count = allLoadedRefs.filter(r => isTemplateDoc(r) && r.sub_category === cat).length;
                countEl.textContent = `عدد الملفات: ${count}`;
            }
        });
    } catch (e) {
        console.error("خطأ في تحميل المراجع", e);
    }
}

window.filterGuidelines = function(subCat) {
    const listEl = document.getElementById("guidelines-files-list");
    if (!listEl) return;
    const filtered = allLoadedRefs.filter(r => isTemplateDoc(r) && r.sub_category === subCat);
    listEl.innerHTML = `<h4 style="color:#16323c; margin-bottom:10px;">ملفات (${escapeHtml(subCat)}):</h4>` + (
        filtered.length === 0
            ? `<p style="color:#6c7a80;">لا توجد نماذج مرفوعة في هذا التصنيف بعد.</p>`
            : filtered.map(r => `
                <div style="border:1px solid #cbd5d8; padding:12px; border-radius:8px; margin-bottom:8px; display:flex; justify-content:space-between; align-items:center; background:#f9fbfb;">
                    <span>📄 <strong>${escapeHtml(r.title)}</strong> ${referenceReviewButton(r)}</span>
                    <button onclick="deleteReferenceAndRefresh(${r.id}, '${escapeHtml(subCat)}')" style="background:#d9534f; color:white; border:none; padding:5px 10px; border-radius:6px; cursor:pointer;">حذف</button>
                </div>
            `).join("")
    );
};

window.deleteReference = async function(id) {
    if (!confirm("هل تؤكد حذف هذا المرجع؟")) return false;
    const res = await fetch(`/api/references/${id}`, { method: "DELETE" });
    if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
        await loadAllReferences();
        return true;
    }
    return false;
};

window.deleteReferenceAndRefresh = async function(id, subCat = null) {
    const deleted = await window.deleteReference(id);
    if (!deleted) return;
    if (subCat) {
        window.filterGuidelines(subCat);
    }
    if (typeof loadLegalReferencesList === "function") {
        await loadLegalReferencesList();
    }
    if (typeof loadTemplatesList === "function") {
        await loadTemplatesList();
    }
    if (typeof refreshPromoLists === "function") {
        refreshPromoLists();
    }
};

// قائمة السنوات تتبع السنة الحالية: السنة القادمة ثم عشر سنوات إلى الوراء، وربطها بالشهر
const statMonthSelect = document.getElementById("stat-month-select");
const statYearSelect = document.getElementById("stat-year-select");
const statHiddenMonth = document.getElementById("stat-month");
const clearMonthYearBtn = document.getElementById("clear-month-year-btn");

if (statYearSelect) {
    const thisYear = new Date().getFullYear();
    for (let y = thisYear + 1; y >= thisYear - 10; y--) {
        const opt = document.createElement("option");
        opt.value = y;
        opt.textContent = y;
        statYearSelect.appendChild(opt);
    }
}

function updateCombinedStatMonth() {
    if (statYearSelect.value && statMonthSelect.value) {
        statHiddenMonth.value = `${statYearSelect.value}-${statMonthSelect.value}`;
    } else {
        statHiddenMonth.value = "";
    }
}

if (statMonthSelect && statYearSelect) {
    statMonthSelect.addEventListener("change", updateCombinedStatMonth);
    statYearSelect.addEventListener("change", updateCombinedStatMonth);
}

if (clearMonthYearBtn) {
    clearMonthYearBtn.addEventListener("click", () => {
        statMonthSelect.value = "";
        statYearSelect.value = "";
        statHiddenMonth.value = "";
    });
}

// تحميل المراجع تلقائياً عند فتح المنظومة
loadAllReferences();
