// ================= وظائف البحث وملفات العمل المحفوظة =================
const searchInput = document.getElementById("search-query-input");
const searchBtn = document.getElementById("search-btn");
const clearBtn = document.getElementById("clear-btn");
const focusSearchBtn = document.getElementById("focus-search-btn");
const searchResultsContainer = document.getElementById("search-results-container");
const savedFilesList = document.getElementById("saved-files-list");


let cachedWorkItems = {};

function escapeHtml(str) {
    return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

// دالة لتنسيق عرض كل عنصر (بطاقة عمل) بأمان ضد الرموز الخاصة في النصوص
function renderWorkItemCard(item) {
    cachedWorkItems[item.id] = item;
    // كل نوع عمل يعرض اسمه العربي، والحذف يظهر فقط حيث يوجد مسار حذف فعلي في الخادم.
    const label = (window.categoryLabelAr ? window.categoryLabelAr(item.category) : item.category) || "ملف";
    const canDelete = Boolean(item.delete_url);
    return `
        <div style="border: 1px solid #cbd5d8; border-right: 5px solid #136872; border-radius: 10px; padding: 15px 20px; margin-bottom: 12px; background: #f9fbfb; text-align: right; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
            <div style="flex: 1; min-width: 250px;">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 6px;">
                    <span style="background: #16323c; color: #c59b27; padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: bold;">${escapeHtml(label)}</span>
                    ${item.reference_no ? `<span style="background: #e2ecef; color: #16323c; padding: 3px 8px; border-radius: 6px; font-size: 12px; font-weight: bold;">رقم/تاريخ: ${escapeHtml(item.reference_no)}</span>` : ''}
                    ${item.branch ? `<span style="color: #4a6b78; font-size: 13px;">(${escapeHtml(item.branch)})</span>` : ''}
                </div>
                <h4 style="color: #16323c; font-size: 16px; margin-bottom: 5px;">${escapeHtml(item.title)}</h4>
                <p style="color: #556368; font-size: 14px; line-height: 1.5;">${escapeHtml(previewText(item.content))}</p>
            </div>
            <div style="display: flex; gap: 8px;">
                <button onclick="openCachedWorkItem('${escapeHtml(item.id)}')" style="background: #136872; color: white; border: none; padding: 8px 14px; border-radius: 6px; cursor: pointer; font-size: 13px; font-weight: bold;">فتح / معاينة</button>
                ${canDelete ? `<button onclick="deleteWorkItem('${escapeHtml(item.id)}')" style="background: #d9534f; color: white; border: none; padding: 8px 14px; border-radius: 6px; cursor: pointer; font-size: 13px;">حذف</button>` : ""}
            </div>
        </div>
    `;
}

window.openCachedWorkItem = function(id) {
    const item = cachedWorkItems[id];
    if (!item) return;
    const label = (window.categoryLabelAr ? window.categoryLabelAr(item.category) : item.category) || "ملف";
    window.viewItemDetails(label, item.title, item.reference_no, item.branch, item.content);
};

// 1. تنفيذ عملية البحث
async function performSearch() {
    const query = searchInput.value.trim();
    if (!query) {
        searchInput.focus();
        return;
    }

    searchResultsContainer.classList.remove("center-card");
    searchResultsContainer.innerHTML = `<p style="text-align:center; color:#136872; font-weight:bold;">جاري البحث في سجلات المنظومة...</p>`;

    try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
        const data = await res.json();

        if (!data.results || data.results.length === 0) {
            searchResultsContainer.classList.add("center-card");
            searchResultsContainer.innerHTML = `
                <div class="empty-search-icon">📭</div>
                <h3>لا توجد نتائج مطابقة لـ "${escapeHtml(query)}"</h3>
                <p>تأكد من كتابة رقم الفحص، اسم العضو، أو الشهر بشكل صحيح.</p>
            `;
        } else {
            searchResultsContainer.innerHTML = `
                <h3 class="section-title-right" style="margin-bottom: 15px;">نتائج البحث (${data.results.length}):</h3>
                ${data.results.map(item => renderWorkItemCard(item)).join("")}
            `;
        }
    } catch (err) {
        searchResultsContainer.innerHTML = `<p style="color:red; text-align:center;">حدث خطأ أثناء الاتصال بالسيرفر.</p>`;
    }
}

// 2. جلب وعرض جميع الملفات المحفوظة في القسم السفلي
async function loadAllSavedFiles() {
    try {
        const res = await fetch(`/api/search?q=`);
        const data = await res.json();

        if (!data.results || data.results.length === 0) {
            savedFilesList.innerHTML = `<div class="empty-files-msg">لا توجد ملفات عمل محفوظة حتى الآن.</div>`;
        } else {
            savedFilesList.innerHTML = data.results.map(item => renderWorkItemCard(item)).join("");
        }
    } catch (err) {
        savedFilesList.innerHTML = `<div class="empty-files-msg">تعذر تحميل الملفات المحفوظة.</div>`;
    }
}

async function loadSavedMemos() {
    const container = document.getElementById("memo-results");
    if (!container) return;
    const query = document.getElementById("memo-search-query")?.value.trim() || "";
    const type = document.getElementById("memo-type-select")?.value || "all";
    container.textContent = "جارٍ تحميل المذكرات المحفوظة…";
    try {
        const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
        const data = await response.json();
        if (!response.ok) throw new Error(response.__detail || "تعذر تحميل المذكرات.");
        let rows = (data.results || []).filter(item => {
            const label = (window.categoryLabelAr ? window.categoryLabelAr(item.category) : item.category) || "";
            return /مذكرة|مسودة/.test(`${label} ${item.title || ""}`);
        });
        if (type === "inspection") rows = rows.filter(item => /فحص/.test(item.category || ""));
        if (type === "report") rows = rows.filter(item => !/فحص/.test(item.category || ""));
        if (!rows.length) {
            container.innerHTML = `<p class="empty-files-msg">لا توجد مذكرات محفوظة تطابق البحث والتصفية.</p>`;
            return;
        }
        container.innerHTML = rows.map(renderWorkItemCard).join("");
    } catch (error) {
        container.textContent = error.message || "تعذر تحميل المذكرات المحفوظة.";
    }
}

document.getElementById("memo-search-btn")?.addEventListener("click", loadSavedMemos);
document.getElementById("memo-type-select")?.addEventListener("change", loadSavedMemos);
document.getElementById("memo-search-query")?.addEventListener("keydown", event => {
    if (event.key === "Enter") loadSavedMemos();
});
document.getElementById("memos-clear-btn")?.addEventListener("click", () => {
    document.getElementById("memo-search-query").value = "";
    document.getElementById("memo-type-select").value = "all";
    loadSavedMemos();
});

// 3. حذف ملف عمل
window.deleteWorkItem = async function(id) {
    const item = cachedWorkItems[id];
    const url = item && item.delete_url;
    if (!url) {
        alert("هذا العنصر لا يُحذف من هنا؛ افتح شاشته الأصلية واحذفه منها.");
        return;
    }
    if (!confirm("هل تؤكد حذف هذا الملف نهائياً من المنظومة؟")) return;

    const res = await fetch(url, { method: "DELETE" });
    if (!res.ok) { showApiError(res, "تعذر حذف الملف."); return; }
    await loadAllSavedFiles();
    if (searchInput && searchInput.value.trim()) {
        await performSearch();
    }
};

// عناصر نافذة المعاينة
const itemModal = document.getElementById("item-modal");
const closeModalBtn = document.getElementById("close-modal-btn");
const modalTitle = document.getElementById("modal-title");
const modalCategory = document.getElementById("modal-category");
const modalRef = document.getElementById("modal-ref");
const modalBranch = document.getElementById("modal-branch");
const modalContent = document.getElementById("modal-content");

// دالة فتح نافذة المعاينة بكامل التفاصيل
window.viewItemDetails = function(category, title, refNo, branch, content) {
    modalTitle.textContent = title;
    modalCategory.textContent = category;
    modalRef.textContent = refNo || "غير محدد";
    modalBranch.textContent = branch || "غير محدد";
    modalContent.textContent = content || "لا توجد تفاصيل نصية مسجلة لهذا المستند.";

    itemModal.style.display = "flex";
};

// غلق النافذة عند الضغط على زر الإغلاق (×)
if (closeModalBtn) {
    closeModalBtn.addEventListener("click", () => {
        itemModal.style.display = "none";
    });
}

// غلق النافذة عند الضغط في المساحة الخارجية المعتمة
if (itemModal) {
    itemModal.addEventListener("click", (e) => {
        if (e.target === itemModal) {
            itemModal.style.display = "none";
        }
    });
}

// ربط الأحداث بالأزرار
if (searchBtn) searchBtn.addEventListener("click", performSearch);
if (searchInput) {
    searchInput.addEventListener("keypress", (e) => {
        if (e.key === "Enter") performSearch();
    });
}
if (clearBtn) {
    clearBtn.addEventListener("click", () => {
        searchInput.value = "";
        searchResultsContainer.classList.add("center-card");
        searchResultsContainer.innerHTML = `
            <div class="empty-search-icon">🔍</div>
            <h3>لم تُجرَ عملية بحث بعد</h3>
            <p>اكتب رقم الفحص، اسم العضو، الشهر، أو نوع المستند، ثم اضغط بحث.</p>
        `;
    });
}
if (focusSearchBtn) focusSearchBtn.addEventListener("click", () => searchInput.focus());



// محرر المذكرة: حفظ بأجزائها وعرضها في القائمة
async function saveMemoDocument() {
    const box = document.getElementById("memo-save-output");
    const payload = {
        case_ref: (document.getElementById("memo-case-ref") || {}).value || "",
        subject: (document.getElementById("memo-subject") || {}).value || "",
        facts: (document.getElementById("memo-facts") || {}).value || "",
        legal_basis: (document.getElementById("memo-legal-basis") || {}).value || "",
        request: (document.getElementById("memo-request") || {}).value || "",
        signature: (document.getElementById("memo-signature") || {}).value || ""
    };
    if (!payload.subject.trim()) {
        if (box) box.textContent = "موضوع المذكرة مطلوب قبل الحفظ.";
        return;
    }
    try {
        const res = await fetch("/api/memos", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (!res.ok) { if (box) box.textContent = apiError(data) || "تعذر حفظ المذكرة."; return; }
        if (box) box.textContent = data.message || "حُفظت المذكرة.";
        ["memo-case-ref", "memo-subject", "memo-facts", "memo-legal-basis", "memo-request", "memo-signature"]
            .forEach(id => { const el = document.getElementById(id); if (el) el.value = ""; });
        if (box) box.textContent = (data.message || "حُفظت المذكرة.") + " أرفق الصور من بطاقة المذكرة في القائمة أدناه لتُدرج في ملف Word.";
        if (typeof loadMemoDocuments === "function") loadMemoDocuments();
    } catch (e) { if (box) box.textContent = "تعذر الاتصال بالسيرفر لحفظ المذكرة."; }
}

async function loadMemoDocuments() {
    const box = document.getElementById("memo-results");
    if (!box) return;
    try {
        const res = await fetch("/api/memos");
        const data = await res.json();
        if (!res.ok) { box.textContent = apiError(data) || "تعذر تحميل المذكرات."; return; }
        const memos = data.memos || [];
        if (!memos.length) { box.textContent = "لا توجد مذكرة محفوظة بعد. حرّر مذكرة أعلى الصفحة واضغط حفظ."; return; }
        box.innerHTML = "";
        memos.forEach(m => {
            const card = document.createElement("div");
            card.className = "memo-item";
            const head = document.createElement("div");
            head.className = "memo-item-head";
            const title = document.createElement("strong");
            title.textContent = m.subject + (m.case_ref ? " — " + m.case_ref : "");
            head.appendChild(title);
            const when = document.createElement("small");
            when.textContent = m.created_at || "";
            head.appendChild(when);
            card.appendChild(head);
            const parts = [["الوقائع", m.facts], ["السند", m.legal_basis], ["الطلب", m.request], ["التوقيع", m.signature]];
            parts.forEach(([label, value]) => {
                if (!value) return;
                const p = document.createElement("p");
                p.className = "memo-part";
                const b = document.createElement("span");
                b.className = "memo-part-label";
                b.textContent = label + ": ";
                p.append(b, document.createTextNode(value.length > 220 ? value.slice(0, 220) + "…" : value));
                card.appendChild(p);
            });
            const actions = document.createElement("div");
            actions.className = "memo-item-actions";
            const wordBtn = document.createElement("button");
            wordBtn.type = "button";
            wordBtn.className = "btn-secondary-outline";
            wordBtn.textContent = "تصدير Word";
            wordBtn.addEventListener("click", () => void downloadMemoWord(m.id));
            actions.appendChild(wordBtn);
            const printBtn = document.createElement("button");
            printBtn.type = "button";
            printBtn.className = "btn-secondary-outline";
            printBtn.textContent = "طباعة";
            printBtn.addEventListener("click", () => printMemoDocument(m));
            actions.appendChild(printBtn);
            const imagesBtn = document.createElement("button");
            imagesBtn.type = "button";
            imagesBtn.className = "btn-secondary-outline";
            imagesBtn.textContent = "📎 الصور";
            imagesBtn.addEventListener("click", () => {
                const panel = document.getElementById(`memo-images-${m.id}`);
                if (!panel) return;
                panel.hidden = !panel.hidden;
                if (!panel.hidden) void loadMemoImages(m.id);
            });
            actions.appendChild(imagesBtn);
            card.appendChild(actions);
            const imagePanel = document.createElement("div");
            imagePanel.className = "memo-images";
            imagePanel.id = `memo-images-${m.id}`;
            imagePanel.hidden = true;
            card.appendChild(imagePanel);
            box.appendChild(card);
        });
    } catch (e) { box.textContent = "تعذر الاتصال بالسيرفر لتحميل المذكرات."; }
}

(function initMemoComposer() {
    const saveBtn = document.getElementById("memo-save-btn");
    if (saveBtn) saveBtn.addEventListener("click", () => void saveMemoDocument());
    const refresh = document.getElementById("memo-refresh-btn");
    if (refresh) refresh.addEventListener("click", () => void loadMemoDocuments());
})();


async function loadMemoImages(memoId) {
    const box = document.getElementById(`memo-images-${memoId}`);
    if (!box) return;
    box.innerHTML = `<div class="empty-files-msg">جارٍ تحميل صور المذكرة…</div>`;
    try {
        const res = await fetch(`/api/memos/${memoId}/images`);
        const data = await res.json();
        if (!res.ok) throw new Error(apiError(data) || "تعذر تحميل صور المذكرة.");
        const images = data.images || [];
        box.innerHTML = `
            <div class="memo-image-actions">
                <label class="memo-image-add">📎 أرفق صوراً بهذه المذكرة
                    <input type="file" accept="image/*" multiple data-memo-image-input="${memoId}">
                </label>
                <small>${images.length === 0
                    ? "لا صور بعد. الصور المرفقة تُطبع داخل ملف Word بالترتيب."
                    : images.length === 1
                        ? "صورة واحدة مرفقة — تُدرج داخل ملف Word عند التصدير."
                        : images.length === 2
                            ? "صورتان مرفقتان — تُدرجان داخل ملف Word عند التصدير."
                            : `${images.length} صور مرفقة — تُدرج داخل ملف Word عند التصدير.`}</small>
            </div>
            <div class="memo-image-grid">${images.map(img => `
                <figure class="memo-image-thumb">
                    <img src="/api/memo-images/${img.id}/raw" alt="${escapeHtml(img.caption || img.filename)}" loading="lazy">
                    <figcaption>${escapeHtml(img.caption || img.filename)}</figcaption>
                    <button type="button" class="memo-image-delete" onclick="deleteMemoImage(${img.id}, ${memoId})">حذف</button>
                </figure>`).join("")}</div>`;
        const input = box.querySelector("[data-memo-image-input]");
        if (input) input.addEventListener("change", () => void uploadMemoImages(memoId, input));
    } catch (error) {
        box.innerHTML = `<div class="empty-files-msg">${escapeHtml(error.message || "تعذر تحميل صور المذكرة.")}</div>`;
    }
}

async function uploadMemoImages(memoId, input) {
    if (!input.files || !input.files.length) return;
    const formData = new FormData();
    Array.from(input.files).forEach(file => formData.append("files", file));
    try {
        const res = await fetch(`/api/memos/${memoId}/images`, { method: "POST", body: formData });
        const data = await res.json();
        if (!res.ok) { alert(apiError(data) || "تعذر إرفاق الصور بالمذكرة."); return; }
        await loadMemoImages(memoId);
    } catch (error) {
        alert("تعذر الاتصال بالسيرفر لإرفاق الصور.");
    }
}

window.deleteMemoImage = async function (imageId, memoId) {
    if (!confirm("حذف هذه الصورة من المذكرة؟")) return;
    try {
        const res = await fetch(`/api/memo-images/${imageId}`, { method: "DELETE" });
        if (!res.ok) { const data = await res.json().catch(() => ({})); alert(apiError(data) || "تعذر حذف الصورة."); return; }
        await loadMemoImages(memoId);
    } catch (error) {
        alert("تعذر الاتصال بالسيرفر لحذف الصورة.");
    }
};

async function downloadMemoWord(id) {
    try {
        const res = await fetch(`/api/memos/${id}/export-docx`);
        if (!res.ok) { const data = await res.json().catch(() => ({})); alert(apiError(data) || "تعذر تصدير المذكرة."); return; }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `مذكرة_${id}.docx`;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
    } catch (e) { alert("تعذر الاتصال بالسيرفر لتصدير المذكرة."); }
}


function printMemoDocument(memo) {
    const parts = [["الوقائع", memo.facts], ["السند القانوني", memo.legal_basis],
                   ["الطلب / التوصية", memo.request]];
    let html = `<h1>${window.printEsc(memo.subject)}</h1>`;
    if (memo.case_ref) html += `<p class="meta">رقم القضية / الفحص: ${window.printEsc(memo.case_ref)}</p>`;
    parts.forEach(([label, value]) => {
        if (!value) return;
        html += `<h2>${label}</h2>`;
        value.split("\n").forEach(line => { if (line.trim()) html += `<p>${window.printEsc(line)}</p>`; });
    });
    if (memo.signature) html += `<p class="sig">التوقيع: ${window.printEsc(memo.signature)}</p>`;
    window.printDocument(memo.subject, html);
}
