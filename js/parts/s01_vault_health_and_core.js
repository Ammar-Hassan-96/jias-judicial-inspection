window.addEventListener("afterprint", () => document.body.classList.remove("print-modal-only"));

document.addEventListener("DOMContentLoaded", () => {
    const API_BASE = "";

    // عناصر شاشة الخزنة
    const vaultNavbar = document.querySelector("body > .navbar");
    const vaultWrapper = document.querySelector(".vault-wrapper");
    const vaultTitle = document.getElementById("vault-title");
    const vaultSubtitle = document.getElementById("vault-subtitle");
    const passLabel = document.getElementById("pass-label");
    const confirmGroup = document.getElementById("confirm-group");
    const confirmInput = document.getElementById("confirm-input");
    const passwordInput = document.getElementById("password-input");
    const vaultBtn = document.getElementById("vault-btn");
    const errorMsg = document.getElementById("error-msg");
    const vaultForm = document.getElementById("vault-form");

    // عناصر الصفحة الرئيسية والقائمة الجانبية
    const mainScreen = document.getElementById("main-screen");
    const lockBtn = document.getElementById("lock-btn");
    const menuBtn = document.getElementById("menu-btn");
    const sidebar = document.getElementById("sidebar");
    const closeSidebarBtn = document.getElementById("close-sidebar");
    const overlay = document.getElementById("overlay");

    // عناصر التنقل بين الأقسام داخل نفس الصفحة
    const navLinks = document.querySelectorAll(".sidebar-menu a");
    const appSections = document.querySelectorAll(".app-section");
    const systemHealthBox = document.getElementById("system-health-status");

    async function loadSystemHealth() {
        if (!systemHealthBox) return;
        const refreshButton = document.getElementById("refresh-system-status");
        if (refreshButton) { refreshButton.disabled = true; refreshButton.setAttribute("aria-busy", "true"); }
        systemHealthBox.setAttribute("aria-busy", "true");
        systemHealthBox.textContent = "جارٍ التحقق من مكونات التشغيل…";
        try {
            const response = await fetch(`${API_BASE}/api/system/health`);
            const data = await response.json();
            if (!response.ok) throw new Error(apiError(data) || "تعذر التحقق من حالة التشغيل.");
            const legalCount = Number(data.active_legal_reference_count || 0);
            const templateCount = Number(data.active_reference_template_count || 0);
            const excludedLegal = Number(data.excluded_training_reference_count || 0);
            const excludedTemplates = Number(data.excluded_training_template_count || 0);
            const pendingLegal = Number(data.pending_legal_reference_count || 0);
            const pendingTemplates = Number(data.pending_reference_template_count || 0);
            // عدّادات المكتبة من نفس مصدر شجرة المكتبة، فلا تتناقض جملة الحالة مع القائمة
            const libraryTotal = Number(data.library_reference_total || 0);
            const libraryEligible = Number(data.library_reference_eligible || 0);
            const libraryUnapproved = Number(data.library_reference_unapproved || 0);
            const libraryInactive = Number(data.library_reference_inactive || 0);
            const importedCount = Number(data.imported_reference_count || 0);
            const humanCount = Number(data.human_approved_reference_count || 0);
            const libraryNote = libraryEligible > 0
                ? (importedCount > 0
                    ? `${libraryEligible} متاح للاستخدام — منها ${importedCount} مستورد كما هو${humanCount > 0 ? `، و${humanCount} باعتماد بشري` : ""}؛ يلزم التحقق من المصدر والسريان`
                    : `${libraryEligible} معتمد بشريًا — يلزم التحقق من المصدر والسريان`)
                : libraryTotal > 0
                    ? `المكتبة فيها ${libraryTotal} سجل؛ ${libraryUnapproved ? `${libraryUnapproved} بانتظار الاعتماد` : ""}${libraryUnapproved && libraryInactive ? " و" : ""}${libraryInactive ? `${libraryInactive} غير نشط` : ""}`
                    : "لا يوجد سجل في المكتبة بعد";
            const modelState = data.model_status || (data.ollama_local_online ? (data.configured_model_installed ? "ready" : "model_missing") : "service_down");
            const installedModels = (data.installed_models || []).filter(Boolean);
            const checkedUrls = (data.ollama_checked_urls || []).join("، ");
            const serviceRow = modelState === "service_down"
                ? ["خدمة Ollama المحلية", false, `غير متاحة — شغّل Ollama ثم اضغط «تحديث الحالة»${checkedUrls ? " (جُرّب: " + checkedUrls + ")" : ""}`]
                : ["خدمة Ollama المحلية", true, "متصلة"];
            const modelRow = modelState === "ready"
                ? ["النموذج المحدد", true, `موجود على الجهاز: ${data.configured_model}`]
                : modelState === "model_missing"
                    ? ["النموذج المحدد", false, `غير موجود: ${data.configured_model}. الموجود على الجهاز: ${installedModels.length ? installedModels.join("، ") : "لا يوجد أي موديل"}. نفّذ الأمر: ollama pull ${data.configured_model}`]
                    : ["النموذج المحدد", false, "غير معروف — خدمة Ollama متوقفة، وهذا لا يعني أن الموديل غير مثبت"];
            const rows = [
                ["تشفير قاعدة الخزنة", data.database_encrypted, data.database_encrypted ? "مفعّل" : "غير متحقق"],
                ["الخصوصية", data.fully_local === true, data.fully_local === true ? (data.lan_mode ? "محلي بالكامل — لا إنترنت (وضع Wi-Fi المحلي مفعّل)" : "محلي بالكامل — لا يخرج أي شيء من هذا الجهاز") : "غير متحقق"],
                ["استخراج النص العربي OCR", data.ocr_arabic_ready, data.ocr_arabic_ready ? "جاهز" : "غير متاح"],
                serviceRow, modelRow,
                ["سبب اختيار النموذج", !!data.model_reason, data.model_reason ? `${data.model_mode === "manual" ? "يدوي" : "تلقائي"}: ${data.model_reason}` : "لم يُجرَ الفحص التلقائي بعد (النموذج الافتراضي)"],
                // هذان السطران يحملان التحقق في كلماتهما، فلا يُلوَّنان بلون تحذير: طابع معلوماتي محايد
                ["المراجع القانونية", "info", libraryNote],
                ["النماذج الاسترشادية", "info", templateCount > 0 ? `${templateCount} معتمد للاستخدام — يلزم التحقق من الملاءمة` : pendingTemplates > 0 ? `${pendingTemplates} بانتظار مراجعة النص ومقابلته بالأصل` : excludedTemplates > 0 ? `استُبعد ${excludedTemplates} نموذج تدريبي أو تجريبي` : "لا يوجد نموذج معتمد للتوليد"]
            ];
            // ok = true (سليم) | false (تحذير) | "info" (معلومة محايدة، التحقق في النص نفسه)
            const toneOf = ok => ok === true ? "health-ready" : ok === false ? "health-review" : "health-" + ok;
            systemHealthBox.innerHTML = rows.map(([label, ok, value]) =>
                `<div class="health-item ${toneOf(ok)}"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`
            ).join("");
            if (modelState === "service_down" && !window.__ollamaRetried) {
                window.__ollamaRetried = true;
                setTimeout(() => { if (typeof loadSystemHealth === "function") loadSystemHealth(); }, 5000);
            }
            const templateStatus = document.getElementById("templates-workspace-status");
            if (templateStatus) {
                templateStatus.textContent = templateCount > 0
                    ? `يوجد ${templateCount} نموذج معتمد للاستخدام؛ راجع ملاءمته قبل التوليد`
                    : pendingTemplates > 0
                        ? `يوجد ${pendingTemplates} نموذج بانتظار المراجعة والاعتماد البشري`
                    : excludedTemplates > 0
                        ? `النماذج التجريبية مستبعدة من التوليد (${excludedTemplates})`
                        : "لا يوجد نموذج مؤهل للتوليد";
                templateStatus.classList.remove("health-ready", "health-review");
                templateStatus.classList.add("health-info");
            }
            const legalStatus = document.getElementById("legal-workspace-status");
            if (legalStatus) {
                legalStatus.textContent = libraryNote;
                legalStatus.classList.remove("health-ready", "health-review");
                legalStatus.classList.add("health-info");
            }
        } catch (error) {
            systemHealthBox.textContent = error.message || "تعذر التحقق من حالة التشغيل.";
        } finally {
            systemHealthBox.removeAttribute("aria-busy");
            if (refreshButton) { refreshButton.disabled = false; refreshButton.removeAttribute("aria-busy"); }
        }
    }
    window.refreshSystemHealth = loadSystemHealth;
    document.getElementById("refresh-system-status")?.addEventListener("click", loadSystemHealth);

    let isVaultSetupMode = false;

    // دالة الانتقال إلى الصفحة الرئيسية (وجعل قسم البحث هو الافتراضي)
    function openMainScreen() {
        if (vaultNavbar) vaultNavbar.style.display = "none";
        if (vaultWrapper) vaultWrapper.style.display = "none";
        if (mainScreen) mainScreen.style.display = "block";

        // إخفاء كافة الأقسام وإظهار قسم البحث فقط افتراضياً
        appSections.forEach(section => {
            section.style.display = "none";
        });
        const searchSection = document.getElementById("section-search");
        if (searchSection) {
            searchSection.style.display = "flex";
        }

        // ضبط الروابط في القائمة الجانبية ليكون "بحث" هو النشط
        navLinks.forEach(l => {
            if (l.getAttribute("data-target") === "section-search") {
                l.classList.add("active-link");
            } else {
                l.classList.remove("active-link");
            }
        });

        if (typeof loadAllSavedFiles === "function") {
            loadAllSavedFiles();
        }
        // قوائم المكتبة والنماذج وتقارير الترقيات تُحمَّل بعد فتح الخزنة (المسارات محمية بالجلسة)
        if (typeof loadAllReferences === "function") loadAllReferences();
        if (typeof refreshPromoLists === "function") refreshPromoLists();
        if (typeof loadInspectionRecords === "function") loadInspectionRecords();
        if (typeof loadTemplatesList === "function") loadTemplatesList();
        loadSystemHealth();
    }

    // دالة قفل الخزنة والعودة لشاشة الباسورد
    function lockVault() {
        // إنهاء الجلسة في السيرفر ثم إعادة تحميل الصفحة لمسح أي بيانات ظاهرة من الذاكرة
        const done = () => { window.__vaultToken = ""; if (window.__notifySession) window.__notifySession(); window.location.reload(); };
        if (mainScreen) mainScreen.style.display = "none";
        try {
            fetch(`${API_BASE}/api/vault/lock`, { method: "POST" }).then(done, done);
        } catch (e) {
            done();
        }
    }
    window.__lockVault = lockVault;

    // قفل تلقائي بعد 30 دقيقة بلا نشاط
    let idleTimer = null;
    function resetIdleTimer() {
        clearTimeout(idleTimer);
        if (window.__vaultToken && mainScreen && mainScreen.style.display !== "none") {
            idleTimer = setTimeout(() => lockVault(), 30 * 60 * 1000);
        }
    }
    ["click", "keydown", "mousemove", "touchstart"].forEach(ev =>
        document.addEventListener(ev, resetIdleTimer, { passive: true })
    );

    if ("serviceWorker" in navigator) { navigator.serviceWorker.register("/sw.js").catch(() => {}); }
    // زر «تثبيت التطبيق» يظهر فقط عندما يدعم المتصفح التثبيت فعلاً
    let deferredInstallPrompt = null;
    const installButtons = Array.from(document.querySelectorAll("#install-vault-btn, #install-app-btn"));
    installButtons.forEach(btn => { btn.style.display = "none"; });
    window.addEventListener("beforeinstallprompt", (e) => {
        e.preventDefault();
        deferredInstallPrompt = e;
        installButtons.forEach(btn => { btn.style.display = ""; });
    });
    installButtons.forEach(installBtn => {
        installBtn.addEventListener("click", async () => {
            if (!deferredInstallPrompt) return;
            deferredInstallPrompt.prompt();
            await deferredInstallPrompt.userChoice;
            deferredInstallPrompt = null;
            installButtons.forEach(btn => { btn.style.display = "none"; });
        });
    });

    async function setupUI() {
        if (errorMsg) errorMsg.textContent = "";
        if (passwordInput) passwordInput.value = "";
        if (confirmInput) confirmInput.value = "";

        try {
            // اسأل السيرفر هل تم إعداد كلمة المرور من قبل؟
            const response = await fetch(`${API_BASE}/api/vault/status`);
            const data = await response.json();

            if (!data.is_configured) {
                isVaultSetupMode = true;
                if (vaultTitle) vaultTitle.textContent = "إعداد خزنة التفتيش";
                if (vaultSubtitle) vaultSubtitle.textContent = "قم بإنشاء كلمة مرور جديدة لحماية بياناتك عند الاستخدام الأول.";
                if (passLabel) passLabel.textContent = "كلمة المرور الجديدة";
                if (confirmGroup) confirmGroup.style.display = "block";
                if (confirmInput) confirmInput.required = true;
                if (vaultBtn) vaultBtn.textContent = "حفظ وفتح الخزنة";
            } else {
                isVaultSetupMode = false;
                if (vaultTitle) vaultTitle.textContent = "فتح خزنة التفتيش";
                if (vaultSubtitle) vaultSubtitle.textContent = "أدخل كلمة مرور الخزنة الخاصة بك.";
                if (passLabel) passLabel.textContent = "كلمة مرور الخزنة";
                if (confirmGroup) confirmGroup.style.display = "none";
                if (confirmInput) confirmInput.required = false;
                if (vaultBtn) vaultBtn.textContent = "فتح الخزنة";
            }
        } catch (error) {
            if (errorMsg) errorMsg.textContent = "تعذر الاتصال بالسيرفر للتحقق من حالة الخزنة.";
            console.error("تعذر الاتصال بالسيرفر للتحقق من حالة الخزنة", error);
        }
    }

    // التحقق أو إنشاء كلمة المرور عبر السيرفر الحقيقي (FastAPI)
    if (vaultForm) {
        vaultForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const enteredPass = passwordInput ? passwordInput.value.trim() : "";
            const confirmedPass = confirmInput ? confirmInput.value.trim() : "";

            if (!enteredPass) {
                if (errorMsg) errorMsg.textContent = "يرجى إدخال كلمة المرور.";
                return;
            }

            if (isVaultSetupMode) {
                if (enteredPass.length < 10) {
                    if (errorMsg) errorMsg.textContent = "يرجى إدخال كلمة مرور لا تقل عن 10 أحرف.";
                    return;
                }
                if (enteredPass !== confirmedPass) {
                    if (errorMsg) errorMsg.textContent = "كلمتا المرور غير متطابقتين. يرجى إعادة التحقق.";
                    if (confirmInput) confirmInput.focus();
                    return;
                }
            }

            try {
                const response = await fetch(`${API_BASE}/api/vault/setup-or-verify`, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({ password: enteredPass })
                });

                const data = await response.json().catch(() => ({}));

                if (response.ok) {
                    if (errorMsg) errorMsg.textContent = "";
                    if (passwordInput) passwordInput.value = "";
                    if (confirmInput) confirmInput.value = "";
                    window.__vaultToken = data.token || ""; if (window.__notifySession) window.__notifySession();
                    window.__locking = false;
                    openMainScreen();
                    resetIdleTimer();
                } else {
                    if (errorMsg) errorMsg.textContent = apiError(data) || "كلمة المرور غير صحيحة، حاول مرة أخرى.";
                }
            } catch (error) {
                if (errorMsg) errorMsg.textContent = "تعذر الاتصال بالسيرفر. تأكد من تشغيل FastAPI.";
            }
        });
    }

    // تهيئة حالة الخزنة عند فتح الصفحة
    setupUI();

    // زر قفل الخزنة
    if (lockBtn) {
        lockBtn.addEventListener("click", lockVault);
    }

    // التحكم في القائمة الجانبية (Sidebar)
    function toggleSidebar(open) {
        if (!sidebar || !overlay) return;
        if (open) {
            sidebar.classList.add("active");
            overlay.classList.add("active");
        } else {
            sidebar.classList.remove("active");
            overlay.classList.remove("active");
        }
    }

    if (menuBtn) menuBtn.addEventListener("click", () => toggleSidebar(true));
    if (closeSidebarBtn) closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
    if (overlay) overlay.addEventListener("click", () => toggleSidebar(false));

    // برمجة الانتقال بين الأقسام داخل نفس الصفحة عند الضغط من القائمة الجانبية
    navLinks.forEach(link => {
        link.addEventListener("click", (e) => {
            e.preventDefault();
            const targetId = link.getAttribute("data-target");

            // إخفاء كل الأقسام
            appSections.forEach(section => {
                section.style.display = "none";
            });

            // إظهار القسم المستهدف
            const targetSection = document.getElementById(targetId);
            if (targetSection) {
                targetSection.style.display = "flex";
            }
            if (targetId === "section-memos") loadSavedMemos();

            // تحديث التحديد النشط في القائمة
            navLinks.forEach(l => l.classList.remove("active-link"));
            link.classList.add("active-link");

            // غلق القائمة الجانبية بعد الاختيار تلقائياً
            toggleSidebar(false);
        });
    });

    // تغيير كلمة مرور الدخول: الحالية ثم الجديدة مرتين
    const changePassForm = document.getElementById("change-password-form");
    if (changePassForm) {
        const cpCurrent = document.getElementById("cp-current");
        const cpNew = document.getElementById("cp-new");
        const cpConfirm = document.getElementById("cp-confirm");
        const cpMessage = document.getElementById("cp-message");
        const cpSubmit = document.getElementById("cp-submit");
        const cpSay = (text, ok) => {
            if (!cpMessage) return;
            cpMessage.textContent = text;
            cpMessage.style.color = ok ? "#1f6b45" : "#a02622";
            cpMessage.style.fontWeight = "600";
        };
        changePassForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const current = cpCurrent ? cpCurrent.value : "";
            const fresh = cpNew ? cpNew.value : "";
            const again = cpConfirm ? cpConfirm.value : "";
            if (!current) { cpSay("اكتب كلمة المرور الحالية أولًا.", false); return; }
            if (fresh.length < 10) { cpSay("كلمة المرور الجديدة يجب ألا تقل عن 10 أحرف. لم يتغير شيء.", false); return; }
            if (fresh !== again) { cpSay("كلمتا المرور الجديدتان غير متطابقتين. لم يتغير شيء.", false); return; }
            if (cpSubmit) cpSubmit.disabled = true;
            cpSay("جارٍ التغيير…", true);
            try {
                const response = await fetch(`${API_BASE}/api/vault/change-password`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ current_password: current, new_password: fresh, confirm_password: again })
                });
                const data = await response.json().catch(() => ({}));
                if (!response.ok) { cpSay(apiError(data) || "تعذر تغيير كلمة المرور.", false); return; }
                if (cpCurrent) cpCurrent.value = "";
                if (cpNew) cpNew.value = "";
                if (cpConfirm) cpConfirm.value = "";
                cpSay(data.message || "تم تغيير كلمة المرور. استخدم الكلمة الجديدة في الدخول القادم.", true);
            } catch (error) {
                cpSay("تعذر الاتصال بالسيرفر. لم يتغير شيء.", false);
            } finally {
                if (cpSubmit) cpSubmit.disabled = false;
            }
        });
    }
});

