// ================= تفاعل قسم الفحوص والتحليل القضائي =================
const tabButtons = document.querySelectorAll("#section-inspections .tab-btn");
const tabPanes = document.querySelectorAll("#section-inspections .tab-pane");

function switchInspectionTab(targetPaneId) {
    tabButtons.forEach(b => {
        if (b.getAttribute("data-tab") === targetPaneId) {
            b.classList.add("active-tab");
        } else {
            b.classList.remove("active-tab");
        }
    });
    tabPanes.forEach(pane => {
        pane.style.display = (pane.id === targetPaneId) ? "block" : "none";
    });
}

tabButtons.forEach(btn => {
    btn.addEventListener("click", () => {
        const targetPane = btn.getAttribute("data-tab");
        if (targetPane) switchInspectionTab(targetPane);
    });
});

// أزرار الإرشاد داخل التبويبات الفارغة: تنقل إلى تبويب الإيداع
document.querySelectorAll("#section-inspections [data-go-tab]").forEach(btn => {
    btn.addEventListener("click", () => switchInspectionTab(btn.getAttribute("data-go-tab")));
});

function showTabBanner(id, show) {
    const el = document.getElementById(id);
    if (el) el.hidden = !show;
}

// تنبيه داخل الصفحة بدل نافذة تغطي النتائج، ويمكن إغلاقه
function renderNotice(containerId, title, text, kind) {
    const box = document.getElementById(containerId);
    if (!box) return;
    const item = document.createElement("div");
    item.className = "inspection-notice" + (kind ? " is-" + kind : "");
    const head = document.createElement("strong"); head.textContent = title;
    const body = document.createElement("div"); body.className = "inspection-notice-body"; body.textContent = text;
    const close = document.createElement("button");
    close.type = "button"; close.className = "inspection-notice-close"; close.textContent = "إغلاق";
    close.setAttribute("aria-label", "إغلاق التنبيه");
    close.addEventListener("click", () => item.remove());
    item.append(head, body, close);
    box.prepend(item);
}
function showInspectionNotice(title, text, kind) { renderNotice("inspection-notices", title, text, kind); }
function showStatsNotice(title, text, kind) { renderNotice("stats-notices", title, text, kind); }

// سجل الفحوص المحفوظة: قائمة القضايا التي تحفظ نتيجتها كاملة
async function loadInspectionRecords() {
    const box = document.getElementById("inspection-records-list");
    if (!box) return;
    try {
        const res = await fetch("/api/inspections/records");
        const data = await res.json();
        if (!res.ok) { box.textContent = apiError(data) || "تعذر تحميل الفحوص المحفوظة."; return; }
        renderInspectionRecords(data.records || []);
    } catch (e) {
        box.textContent = "تعذر الاتصال بالسيرفر لتحميل الفحوص المحفوظة.";
    }
}

function renderInspectionRecords(records) {
    const box = document.getElementById("inspection-records-list");
    if (!box) return;
    if (!records.length) {
        box.textContent = "لا يوجد فحص محفوظ بعد. بعد إجراء الفحص اضغط «حفظ مسودة الفحص» ليظهر هنا بكامل تبويباته.";
        return;
    }
    box.replaceChildren();
    for (const rec of records) {
        const item = document.createElement("div"); item.className = "record-item";
        const left = document.createElement("div");
        const title = document.createElement("h4"); title.textContent = rec.title || rec.reference_no || `فحص رقم ${rec.id}`;
        const meta = document.createElement("div"); meta.className = "record-meta";
        const ref = document.createElement("span"); ref.textContent = rec.reference_no ? `رقم: ${rec.reference_no}` : "بلا رقم";
        const type = document.createElement("span"); type.textContent = rec.inspection_type || "بلا نوع";
        const when = document.createElement("span"); when.textContent = rec.created_at || "";
        const status = document.createElement("span"); status.className = "record-status" + (rec.draft_ready ? "" : " blocked");
        status.textContent = rec.draft_ready ? "مسودة متاحة" : "مسودة محجوبة (مصدر ناقص)";
        meta.append(ref, type, status, when);
        left.append(title, meta);
        const actions = document.createElement("div"); actions.className = "record-actions";
        const open = document.createElement("button"); open.type = "button"; open.className = "btn-primary-action"; open.textContent = "فتح";
        open.addEventListener("click", () => void openInspectionRecord(rec.id));
        const del = document.createElement("button"); del.type = "button"; del.className = "btn-clear-action"; del.textContent = "حذف";
        del.addEventListener("click", async () => {
            if (!confirm("حذف هذا الفحص المحفوظ؟ لا يمكن التراجع.")) return;
            const res = await fetch(`/api/inspections/records/${rec.id}`, { method: "DELETE" });
            if (res.ok) void loadInspectionRecords(); else alert("تعذر حذف الفحص المحفوظ.");
        });
        actions.append(open, del);
        item.append(left, actions);
        box.appendChild(item);
    }
}

async function openInspectionRecord(id) {
    try {
        const res = await fetch(`/api/inspections/records/${id}`);
        const data = await res.json();
        if (!res.ok) { alert(apiError(data) || "تعذر فتح الفحص المحفوظ."); return; }
        const result = data.result || {};
        window.__lastInspection = result;
        if (data.reference_no) {
            window.__lastCaseRef = data.reference_no;
            try { localStorage.setItem("jias_assistant_case", data.reference_no); } catch (e) {}
            const refEl = document.getElementById("insp-ref-no"); if (refEl) refEl.value = data.reference_no;
        }
        const titleEl = document.getElementById("insp-title"); if (titleEl) titleEl.value = data.title || "";
        const typeEl = document.getElementById("branch-select"); if (typeEl && data.inspection_type) typeEl.value = data.inspection_type;
        document.getElementById("extracted-doc-preview").textContent = result.extracted_text || "";
        document.getElementById("procedural-analysis-output").textContent = result.procedural || "";
        document.getElementById("substantive-analysis-output").textContent = result.substantive || "";
        document.getElementById("observations-output").textContent = result.observations || "";
        document.getElementById("final-memo-editor").value = result.draft_memo || "";
        if (typeof renderInspectionLedger === "function") renderInspectionLedger(result);
        showTabBanner("analysis-empty-banner", false);
        showTabBanner("preview-empty-banner", false);
        showTabBanner("draft-empty-banner", false);
        const saveBtn = document.getElementById("save-insp-memo-btn"); if (saveBtn) saveBtn.disabled = !result.draft_ready;
        switchInspectionTab("tab-analysis");
    } catch (e) {
        alert("تعذر الاتصال بالسيرفر لفتح الفحص المحفوظ.");
    }
}

const recordsRefresh = document.getElementById("inspection-records-refresh");
if (recordsRefresh) recordsRefresh.addEventListener("click", () => void loadInspectionRecords());

// اختيار الملف من الجهاز
const inspFileInput = document.getElementById("insp-file-input");
const browseInspBtn = document.getElementById("browse-insp-file");
const selectedFileBadge = document.getElementById("selected-file-name");

if (browseInspBtn && inspFileInput) {
    browseInspBtn.addEventListener("click", () => inspFileInput.click());
    inspFileInput.addEventListener("change", () => {
        if (inspFileInput.files.length > 0) {
            selectedFileBadge.textContent = `تم اختيار: ${inspFileInput.files[0].name}`;
            if (/\.pdf$/i.test(inspFileInput.files[0].name)) void startPdfReview(inspFileInput.files[0]);
            else resetPdfReview("معالجة الصفحات المتعثرة تعمل مع PDF فقط.");
        } else {
            resetPdfReview("اختر ملف PDF لعرض الصفحات المرشحة.");
        }
    });
}

// PDF review: rendered pages stay local; OCR/corrections enter analysis only after per-page approval.
let pdfReviewState = null;
let pdfReviewBitmap = null;
let pdfReviewImageUrl = "";
let pdfReviewTransforms = {rotate:0,deskew:0,contrast:100,zoom:1,crop:null,cropMode:false,drag:null};
const pdfReviewPanel = document.getElementById("pdf-review-panel");
const pdfReviewPanelHome = pdfReviewPanel?.parentElement || null;
const pdfReviewStatus = document.getElementById("pdf-review-status");
const pdfReviewCandidates = document.getElementById("pdf-review-candidates");
const pdfReviewPageSelect = document.getElementById("pdf-review-page-select");
const pdfReviewDpi = document.getElementById("pdf-review-dpi");
const pdfReviewCanvas = document.getElementById("pdf-page-canvas");
const pdfCropCanvas = document.getElementById("pdf-crop-canvas");
const pdfImageStage = document.getElementById("pdf-image-stage");
const pdfImagePlaceholder = document.getElementById("pdf-image-placeholder");
const pdfReviewText = document.getElementById("pdf-review-text");
const pdfReviewButtons = ["pdf-review-zoom-in","pdf-review-zoom-out","pdf-review-rotate","pdf-review-crop-toggle","pdf-review-crop-reset","pdf-review-reset","pdf-review-contrast","pdf-review-deskew","pdf-review-ocr","pdf-review-vision","pdf-review-confirm-native","pdf-review-approve","pdf-review-dismiss-marks","pdf-review-reset-decision","pdf-review-skip"]
    .map(id=>document.getElementById(id)).filter(Boolean);
function pdfPageNumber(){return Number(pdfReviewPageSelect?.value||0);}
function pdfReviewMarkBoxes(){
    // مواضع الخانات المعلَّمة تأتي من القراءة نفسها (مستطيلات ببكسلات الصورة)، لا من محرف
    // في النص: النص يُخزَّن ويُصدَّر، فعلامة فيه تسافر معه. العرض وحده يرسمها.
    const page=pdfPageNumber();
    const boxes=(pdfReviewState&&page&&pdfReviewState.ocrResults?.[page]?.marked_boxes)||[];
    return Array.isArray(boxes)?boxes:[];
}
function updateMarkDismissButton(){const btn=document.getElementById("pdf-review-dismiss-marks");if(!btn)return;const legacy=((pdfReviewText&&pdfReviewText.value)||"").match(/؟/g)||[];btn.disabled=!(pdfReviewMarkBoxes().length||legacy.length);}
function pdfReviewBoxMapper(){
    // المستطيلات ببكسلات الصورة التي قُرئت. القراءة التلقائية تُصيَّر بـ180 نقطة/بوصة
    // والصفحة المعروضة بـ300، ثم قد يدوّر المستخدم الصفحة، فتُحوَّل الزوايا إلى فضاء
    // اللوحة الحالي قبل الرسم بدل رسمها كما هي فيظهر التحديد في غير مكانه.
    const page=pdfPageNumber();
    const space=(pdfReviewState&&page&&pdfReviewState.ocrResults?.[page]?.__box_space)||null;
    if(!space||!pdfReviewBitmap||!pdfCropCanvas||!space.w||!space.h)return null;
    const bw=pdfReviewBitmap.naturalWidth,bh=pdfReviewBitmap.naturalHeight;
    const a=(Number(space.angle)||0)*Math.PI/180;
    const b=(pdfReviewTransforms.rotate+pdfReviewTransforms.deskew)*Math.PI/180;
    const cw=pdfCropCanvas.width,ch=pdfCropCanvas.height;
    if(Math.abs(a-b)<1e-9&&space.w===cw&&space.h===ch)return null;   // نفس الفضاء تمامًا
    const quarter=Math.round(a/(Math.PI/2))%2!==0;                   // 90 أو 270 درجة تبدّل العرض والارتفاع
    const pageW=quarter?space.h:space.w,pageH=quarter?space.w:space.h;
    const sx=bw/pageW,sy=bh/pageH;
    return (x,y)=>{
        const dx=x-space.w/2,dy=y-space.h/2;
        const ux=Math.cos(a)*dx+Math.sin(a)*dy;      // ارجع إلى إحداثيات الصفحة غير المدوّرة
        const uy=-Math.sin(a)*dx+Math.cos(a)*dy;
        const px=ux*sx,py=uy*sy;                      // إلى مقاس صورة الصفحة المعروضة
        return [Math.cos(b)*px-Math.sin(b)*py+cw/2, Math.sin(b)*px+Math.cos(b)*py+ch/2];
    };
}
function drawPdfMarkOverlay(){
    if(!pdfCropCanvas)return;
    const boxes=pdfReviewMarkBoxes();if(!boxes.length)return;
    const map=pdfReviewBoxMapper();
    const ctx=pdfCropCanvas.getContext("2d");
    const lw=Math.max(3,Math.round(pdfCropCanvas.width/700));
    const fs=Math.round(Math.max(16,pdfCropCanvas.width/32));
    ctx.save();ctx.lineWidth=lw;ctx.strokeStyle="#b3261e";
    for(const b of boxes){
        let x0=Number(b[0]),y0=Number(b[1]),x1=Number(b[2]),y1=Number(b[3]);
        if(![x0,y0,x1,y1].every(Number.isFinite))continue;
        if(map){
            const pts=[map(x0,y0),map(x1,y0),map(x0,y1),map(x1,y1)];
            x0=Math.min(...pts.map(p=>p[0]));x1=Math.max(...pts.map(p=>p[0]));
            y0=Math.min(...pts.map(p=>p[1]));y1=Math.max(...pts.map(p=>p[1]));
        }
        ctx.strokeRect(x0,y0,Math.max(6,x1-x0),Math.max(6,y1-y0));
        ctx.fillStyle="rgba(179,38,30,.92)";
        ctx.font=`bold ${fs}px "IBM Plex Sans Arabic",system-ui,sans-serif`;
        ctx.fillText("؟",x0+Math.round(lw*1.5),y0+fs);
    }
    ctx.restore();
}
function pdfReviewMessage(text,kind=""){if(!pdfReviewStatus)return;pdfReviewStatus.textContent=text;pdfReviewStatus.className=`pdf-review-status${kind?` is-${kind}`:""}`;}
function resetPdfReview(message="اختر ملف PDF لعرض الصفحات المرشحة."){
    const autoGreenSw=document.getElementById("pdf-review-auto-green");
    if(autoGreenSw)autoGreenSw.checked=AUTO_APPROVE_GREEN_DEFAULT;
    pdfReviewState=null;pdfReviewBitmap=null;pdfReviewTransforms={rotate:0,deskew:0,contrast:100,zoom:1,crop:null,cropMode:false,drag:null};
    if(pdfReviewPanel)pdfReviewPanel.hidden=true;
    if(pdfReviewStatus){pdfReviewStatus.textContent=message;pdfReviewStatus.className="pdf-review-status";}
    if(pdfReviewCandidates)pdfReviewCandidates.replaceChildren();
    if(pdfReviewPageSelect){pdfReviewPageSelect.replaceChildren();pdfReviewPageSelect.disabled=true;}
    if(pdfReviewDpi)pdfReviewDpi.disabled=true;
    if(pdfReviewText){pdfReviewText.value="";pdfReviewText.disabled=true;}
    pdfReviewButtons.forEach(b=>b.disabled=true);
    if(pdfReviewImageUrl){URL.revokeObjectURL(pdfReviewImageUrl);pdfReviewImageUrl="";}
    if(pdfImageStage)pdfImageStage.hidden=true;
    if(pdfImagePlaceholder){pdfImagePlaceholder.hidden=false;pdfImagePlaceholder.textContent="اختر صفحة لعرضها كصورة محلية.";}
}
let pdfReviewSessionToken=0;
async function startPdfReview(file, mountTarget=null){
    const sessionToken=++pdfReviewSessionToken;
    pdfAutoOcrCancelled=true;
    resetPdfReview("جارٍ فحص صفحات PDF على الجهاز...");
    if(!pdfReviewPanel)return;
    if(mountTarget)mountTarget.appendChild(pdfReviewPanel);
    else if(pdfReviewPanelHome)pdfReviewPanelHome.appendChild(pdfReviewPanel);
    pdfReviewPanel.hidden=false;
    const fd=new FormData();fd.append("file",file);
    try{
        const res=await fetch("/api/pdf-review/sessions",{method:"POST",body:fd});
        const body=await res.json();
        if(!res.ok)throw new Error(res.__detail||body.detail||"تعذر فحص صفحات PDF.");
        if(sessionToken!==pdfReviewSessionToken)return;
        pdfReviewState={sessionId:body.session_id,source:body.source,totalPages:body.total_pages,
            candidates:body.candidates||[],decisions:body.decisions||{},selectedPages:new Set(),fileName:file.name,
            fragmentPages:body.fragment_pages||[],ocrResults:{}};
        document.getElementById("pdf-review-file-badge").textContent=`${body.source} — ${body.total_pages} صفحة`;
        if(!window.__lastCaseRef&&file.name)window.__lastCaseRef=file.name.replace(/\.[^.]+$/,"");
        document.getElementById("pdf-review-source-label").textContent=`${body.source} — صفحة لم تُحدد`;
        pdfReviewPageSelect.replaceChildren();
        for(let n=1;n<=body.total_pages;n++){const option=document.createElement("option");option.value=String(n);option.textContent=`صفحة ${n}`;pdfReviewPageSelect.appendChild(option);}
        pdfReviewPageSelect.disabled=false;pdfReviewDpi.disabled=false;
        renderPdfReviewCandidates();updateApproveGreenButton();
        const savedCount=Object.keys(pdfReviewState.decisions).length;
        pdfReviewUpdateBulkEstimate();
        if(pdfReviewState.fragmentPages.length)pdfReviewMessage(`${pdfReviewState.fragmentPages.length} صفحة طبقتها النصية مقطّعة إلى كلمات من حرف أو حرفين، وستُقرأ من صورتها عند فتح كل منها. `,"warning");
        pdfReviewMessage((body.candidates?.length?`${body.notice} الصفحات المقترحة للمراجعة: ${body.candidates.map(x=>x.page).join("، ")}. احسم كل ترشيح قبل بدء الفحص.`:`${body.notice} لم تظهر صفحات مرشحة آليًا؛ يمكنك معاينة أي صفحة يدويًا.`)+(savedCount?` استُعيدت قرارات مراجعة سابقة لنفس الملف (${savedCount} صفحة).`:""),body.candidates?.length?"warning":"success");
        const visionRes=await fetch("/api/pdf-review/vision-capability");const vision=await visionRes.json();
        const visionButton=document.getElementById("pdf-review-vision");
        if(visionButton){visionButton.disabled=!vision.supported;visionButton.title=vision.reason||"";}
        if(vision.supported)pdfReviewMessage(`${pdfReviewStatus.textContent} دعم الصور مؤكد للنموذج المحلي ${vision.model}. ناتجه يظل مقترحًا للمراجعة.`);
        if(body.candidates?.length)void startAutoOcrReview();
        await loadPdfReviewPage(body.candidates?.[0]?.page||1);
    }catch(error){
        pdfReviewMessage(error.message||"تعذر فحص PDF محليًا.","error");
        document.getElementById("pdf-review-file-badge").textContent="تعذر إعداد جلسة مراجعة PDF";
    }
}

async function loadWordDepositPreview(file, key){
    const box=document.getElementById(`${key}-word-review-box`);
    const text=document.getElementById(`${key}-word-review-text`);
    const confirmBox=document.getElementById(`${key}-word-review-confirm`);
    const status=document.getElementById(`${key}-word-review-status`);
    if(!box||!text||!confirmBox)return;
    box.hidden=false;text.disabled=true;text.value="";confirmBox.checked=false;confirmBox.disabled=true;
    if(status)status.textContent="جارٍ استخراج نص Word محليًا للمعاينة...";
    try{
        const fd=new FormData();fd.append("file",file);
        const response=await fetch("/api/document-review/word-preview",{method:"POST",body:fd});
        const data=await response.json();
        if(!response.ok)throw new Error(response.__detail||data.detail||"تعذر استخراج نص Word.");
        text.value=data.text||"";text.disabled=false;confirmBox.disabled=false;
        if(status)status.textContent=`${data.notice||"راجع النص قبل الإيداع."} المصدر: ${data.source}.`;
    }catch(error){if(status)status.textContent=error.message||"تعذر استخراج نص Word؛ لن يُقبل نص تخميني.";}
}

const zipDepositReviewState = new WeakMap();
function depositFileSignature(file){return `${file.name}|${file.size}|${file.lastModified}`;}
async function loadZipDepositPreview(file,key,slot){
    if(!slot)return;
    const old=slot.querySelector("[data-zip-deposit-review]");if(old)old.remove();
    zipDepositReviewState.delete(document.getElementById(`${key}-file-input`));
    const panel=document.createElement("section");panel.dataset.zipDepositReview="true";
    panel.style.cssText="margin:12px 0;padding:14px;border:1px solid #cbd5d8;border-radius:9px;background:#f8fbfb";
    const heading=document.createElement("h4");heading.textContent="مراجعة مستندات ZIP قبل الإيداع";
    const status=document.createElement("p");status.setAttribute("role","status");status.textContent="جارٍ استخراج النصوص محليًا...";
    const content=document.createElement("div");panel.append(heading,status,content);slot.appendChild(panel);
    try{
        const fd=new FormData();fd.append("file",file);
        const res=await fetch("/api/document-review/zip-preview",{method:"POST",body:fd});
        const data=await res.json();if(!res.ok)throw new Error(data.detail||"تعذرت معاينة مستندات ZIP.");
        const input=document.getElementById(`${key}-file-input`);
        if(!input?.files?.[0]||depositFileSignature(input.files[0])!==depositFileSignature(file))return;
        const docs=data.documents||[];if(!docs.length)throw new Error("لم يُعثر على مستندات قابلة للمراجعة داخل ZIP.");
        const textareas=[],checks=[];
        docs.forEach((doc,index)=>{
            const card=document.createElement("div");card.style.cssText="margin-top:10px;padding:10px;background:#fff;border:1px solid #d7e0e2;border-radius:7px";
            const label=document.createElement("label");label.textContent=`${index+1}. ${(doc.source||doc.filename).replace(/\.[^.\/]+$/,"")} — قابل النص بالأصل وصحح الأخطاء:`;label.style.fontWeight="bold";label.style.overflowWrap="anywhere";
            const area=document.createElement("textarea");area.rows=8;area.value=doc.text||"";area.dir="auto";area.style.cssText="display:block;width:100%;box-sizing:border-box;margin:8px 0;padding:9px;line-height:1.7;white-space:pre-wrap";
            const confirmLabel=document.createElement("label");confirmLabel.style.cssText="display:flex;gap:8px;align-items:center";
            const check=document.createElement("input");check.type="checkbox";const checkText=document.createElement("span");checkText.textContent="قابلت هذا النص بأصل المستند داخل ZIP وصححت ما يلزم.";confirmLabel.append(check,checkText);
            card.append(label,area,confirmLabel);content.appendChild(card);textareas.push(area);checks.push(check);
        });
        status.textContent="راجع نص كل مستند داخل الملف المضغوط. لن يتم الإيداع قبل تأكيد مقابلة كل نص بأصله.";
        zipDepositReviewState.set(input,{signature:depositFileSignature(file),docs,textareas,checks});
    }catch(error){status.textContent=error.message||"تعذرت معاينة مستندات ZIP.";status.style.color="#a33";}
}

function getReviewedZipDocuments(input){
    const state=zipDepositReviewState.get(input),file=input?.files?.[0];
    if(!state||!file||state.signature!==depositFileSignature(file)){alert("انتظر ظهور معاينة مستندات ZIP أولًا.");return null;}
    if(state.textareas.some((area,index)=>!area.value.trim()||!state.checks[index].checked)){
        alert("راجع نص كل مستند داخل ZIP وقابله بالأصل، ثم أكد ذلك بجواره.");return null;
    }
    return state.docs.map((doc,index)=>({source:doc.source,text:state.textareas[index].value}));
}

// ---------- مراجعة أرشيف المكتبة: رفع واحد، ملخص مرقّم، ورسالة صريحة عند الفشل ----------
const legalZipReviewState = new WeakMap();

async function legalZipLimits(){
    try{
        const res=await fetch("/api/upload-limits");
        if(!res.ok)return null;
        return await res.json();
    }catch(error){return null;}
}

function legalZipLimitsText(limits){
    if(!limits)return "";
    const mb=(v)=> (v>=1024 && v%1024===0) ? `${v/1024} جيجابايت` : `${v} ميجابايت`;
    return `الحدود الفعلية الآن: حجم الملف ${mb(limits.max_upload_mb)}، عدد ملفات الأرشيف ${limits.zip_max_entries}، وإجمالي ما بعد فك الضغط ${mb(limits.zip_max_total_mb)}.`;
}

async function loadLegalZipReview(file,slot){
    if(!slot)return;
    slot.querySelector("[data-legal-zip-review]")?.remove();
    const input=document.getElementById("legal-file-input");
    legalZipReviewState.delete(input);
    const panel=document.createElement("section");
    panel.dataset.legalZipReview="true";
    panel.className="legal-zip-review";
    const heading=document.createElement("h4");heading.textContent="مراجعة مستندات ZIP قبل الإيداع";
    const status=document.createElement("p");status.className="legal-zip-status";status.setAttribute("role","status");
    status.textContent="جارٍ فحص الأرشيف واستخراج نص كل مستند… الملف يُرفع مرة واحدة فقط، ثم يُودع من النسخة المحفوظة.";
    const list=document.createElement("div");list.className="legal-zip-list";
    const pager=document.createElement("div");pager.className="legal-zip-pager";pager.hidden=true;
    const confirmWrap=document.createElement("label");confirmWrap.className="legal-zip-confirm";confirmWrap.hidden=true;
    const confirmBox=document.createElement("input");confirmBox.type="checkbox";
    const confirmText=document.createElement("span");
    confirmText.textContent="راجعت قائمة المستندات ومقتطفاتها وقابلتها بأصل الأرشيف؛ وكل سجل يبقى بانتظار مراجعة الأصل قبل الاعتماد.";
    confirmWrap.append(confirmBox,confirmText);
    panel.append(heading,status,list,pager,confirmWrap);slot.appendChild(panel);
    try{
        const fd=new FormData();fd.append("file",file);
        const res=await fetch("/api/document-review/zip-review",{method:"POST",body:fd});
        const data=await res.json().catch(()=>({}));
        if(!res.ok)throw new Error(data.detail||"تعذرت مراجعة الأرشيف.");
        if(!input?.files?.[0]||depositFileSignature(input.files[0])!==depositFileSignature(file))return;
        legalZipReviewState.set(input,{token:data.token,signature:depositFileSignature(file),
            total:data.total,page:data.page,pages:data.pages,confirmed:false});
        renderLegalZipPage(panel,data,input);
    }catch(error){
        await showLegalZipFailure(panel,status,error);
    }
}

async function showLegalZipFailure(panel,status,error){
    const limits=await legalZipLimits();
    const networkFailure=error instanceof TypeError;
    if(status)status.classList.add("is-error");
    if(status)status.textContent=networkFailure
        ? `انقطع الاتصال بالسيرفر قبل انتهاء مراجعة الأرشيف، فلم يُحفظ شيء. غالبًا الملف أكبر من طاقة الجهاز. ${legalZipLimitsText(limits)} قسّم المكتبة إلى أرشيفات أصغر (نحو 200 ملف أو 300 ميجابايت لكل أرشيف) وارفعها واحدًا بعد الآخر؛ الملفات المرفوعة سابقًا تُتخطى تلقائيًا فلن يتكرر شيء.`
        : `${error.message||"تعذرت مراجعة الأرشيف."} ${legalZipLimitsText(limits)}`;
    const confirmWrap=panel.querySelector(".legal-zip-confirm");if(confirmWrap)confirmWrap.hidden=true;
}

function renderLegalZipPage(panel,data,input){
    const status=panel.querySelector(".legal-zip-status");
    if(status){
        status.classList.remove("is-error");
        const failed=(data.failures||[]).length;
        status.textContent=`الأرشيف «${data.filename}» يحتوي ${data.total} ملفًا. تُعرض الآن ${data.files.length} ملفًا (صفحة ${data.page} من ${data.pages}). يُستورد كل ملف كما هو بلا تعديل، وأي ملف مطابق لموجود يُضاف أيضًا.`;
    }
    const list=panel.querySelector(".legal-zip-list");
    if(list){
        list.innerHTML=data.files.map((f,index)=>`
            <article class="legal-zip-item">
                <div class="legal-zip-item-head">
                    <strong>${data.start_index+index}. ${escapeHtml(f.name)}</strong>
                    <span class="legal-zip-meta">${escapeHtml(f.type)} · ${Math.max(1,Math.round((f.size||0)/1024))} كيلوبايت · ${escapeHtml(f.folder||"جذر المكتبة")}</span>
                </div>
                ${f.duplicate_matches?`<p class="legal-zip-excerpt">مطابق لملف موجود مسبقًا (${f.duplicate_matches}) — سيُضاف أيضًا.</p>`:""}
            </article>`).join("");
    }
    const pager=panel.querySelector(".legal-zip-pager");
    if(pager){
        pager.hidden=data.pages<=1;
        pager.innerHTML=`<button type="button" data-page="${data.page-1}"${data.page<=1?" disabled":""}>السابق</button>
            <span>صفحة ${data.page} من ${data.pages}</span>
            <button type="button" data-page="${data.page+1}"${data.page>=data.pages?" disabled":""}>التالي</button>`;
        pager.querySelectorAll("button[data-page]").forEach(button=>{
            button.addEventListener("click",()=>void goLegalZipPage(panel,input,Number(button.dataset.page)));
        });
    }
    const confirmWrap=panel.querySelector(".legal-zip-confirm");
    if(confirmWrap){
        confirmWrap.hidden=false;
        const box=confirmWrap.querySelector("input");
        const state=legalZipReviewState.get(input);
        box.checked=Boolean(state?.confirmed);
        box.onchange=()=>{const current=legalZipReviewState.get(input);if(current)current.confirmed=box.checked;};
    }
}

async function goLegalZipPage(panel,input,page){
    const state=legalZipReviewState.get(input);
    if(!state)return;
    const status=panel.querySelector(".legal-zip-status");
    if(status)status.textContent="جارٍ تحميل صفحة أخرى من قائمة المستندات…";
    try{
        const res=await fetch(`/api/document-review/zip-review/${state.token}?page=${page}`);
        const data=await res.json().catch(()=>({}));
        if(!res.ok)throw new Error(data.detail||"تعذر تحميل صفحة المراجعة.");
        state.page=data.page;state.pages=data.pages;
        renderLegalZipPage(panel,data,input);
    }catch(error){
        await showLegalZipFailure(panel,status,error);
    }
}

function legalZipSession(input){
    const file=input?.files?.[0];
    const state=legalZipReviewState.get(input);
    if(!file||!state||state.signature!==depositFileSignature(file))return null;
    return state;
}

function bindDepositFileReview(inputId,key,slotId){
    const input=document.getElementById(inputId),slot=document.getElementById(slotId);
    if(!input)return;
    input.addEventListener("change",()=>{
        const file=input.files?.[0];
        const box=document.getElementById(`${key}-word-review-box`);
        const text=document.getElementById(`${key}-word-review-text`);
        const confirmBox=document.getElementById(`${key}-word-review-confirm`);
        zipDepositReviewState.delete(input);
        slot?.querySelector("[data-zip-deposit-review]")?.remove();
        if(box)box.hidden=true;if(text){text.value="";text.disabled=true;}if(confirmBox){confirmBox.checked=false;confirmBox.disabled=true;}
        if(!file){resetPdfReview();return;}
        if(/\.pdf$/i.test(file.name)){
            void startPdfReview(file,slot);
        }else if(/\.zip$/i.test(file.name)){
            resetPdfReview("ملف ZIP سيُراجع مستندًا مستندًا قبل الإيداع.");
            if(key==="legal"){void loadLegalZipReview(file,slot);}else{void loadZipDepositPreview(file,key,slot);}
        }else{
            resetPdfReview("معاينة صفحة PDF لا تنطبق على هذا الملف.");
            if(/\.docx$/i.test(file.name))void loadWordDepositPreview(file,key);
        }
    });
}

bindDepositFileReview("legal-file-input","legal","legal-pdf-review-slot");
bindDepositFileReview("tmpl-file-input","tmpl","tmpl-pdf-review-slot");

// Review extracted text before it is used in analysis, for every non-library workflow.
const uploadReviewState = new WeakMap();
function uploadSignature(file){return `${file.name}|${file.size}|${file.lastModified}`;}
async function prepareUploadReview(input){
    const files=Array.from(input.files||[]);
    const old=document.querySelector(`[data-upload-review="${input.id}"]`);
    if(old)old.remove();
    uploadReviewState.delete(input);
    if(!files.length)return;
    if((input.id==="insp-file-input"||input.id==="stat-file-input") && /\.pdf$/i.test(files[0].name)){
        const box=input.closest(".upload-box")||input.parentElement;
        let slot=document.getElementById(`pdf-review-mount-${input.id}`);
        if(!slot){slot=document.createElement("div");slot.id=`pdf-review-mount-${input.id}`;slot.className="pdf-review-mount";box.insertAdjacentElement("afterend",slot);}
        slot.hidden=false;
        const savedId=input.id;
        void startPdfReview(files[0],slot).then(()=>{if(savedId==="stat-file-input")window.__statPdfReviewed=true;});
        return;
    }
    const host=input.closest(".upload-box")||input.parentElement;
    const panel=document.createElement("section");panel.dataset.uploadReview=input.id;
    panel.style.cssText="margin:12px 0;padding:14px;border:1px solid #cbd5d8;border-radius:9px;background:#f8fbfb";
    const heading=document.createElement("h4");heading.textContent="مراجعة النص المستخرج قبل التحليل";
    const status=document.createElement("p");status.setAttribute("role","status");status.textContent="جارٍ استخراج النصوص محليًا للمعاينة...";
    const content=document.createElement("div");panel.append(heading,status,content);host.insertAdjacentElement("afterend",panel);
    try{
        const fd=new FormData();files.forEach(f=>fd.append("files",f));
        const res=await fetch("/api/document-review/preview",{method:"POST",body:fd});
        const data=await res.json();if(!res.ok)throw new Error(data.detail||"تعذرت معاينة النصوص.");
        if(files.map(uploadSignature).join("\n")!==Array.from(input.files||[]).map(uploadSignature).join("\n"))return;
        const docs=data.documents||[];
        if(docs.length!==files.length)throw new Error("عدد النصوص المستخرجة لا يطابق عدد الملفات.");
        const textareas=[],checks=[];
        if(docs.some(d=>d.needs_page_review)){
            status.textContent="";
            docs.filter(d=>d.needs_page_review).forEach(doc=>{
                const box=document.createElement("div");box.className="page-review-required";
                const t=document.createElement("p");t.textContent=doc.notice||"راجع صفحات الملف واحدة واحدة.";
                box.appendChild(t);content.appendChild(box);
            });
            return;
        }
        docs.forEach((doc,index)=>{
            const card=document.createElement("div");card.style.cssText="margin-top:10px;padding:10px;background:white;border:1px solid #d7e0e2;border-radius:7px";
            const label=document.createElement("label");label.textContent=`${index+1}. ${(doc.source||doc.filename).replace(/\.[^.\/]+$/,"")} — قابل النص بالأصل وصحح الأخطاء:`;label.style.fontWeight="bold";label.style.overflowWrap="anywhere";
            const area=document.createElement("textarea");area.rows=8;area.value=doc.text||"";area.dir="auto";area.style.cssText="display:block;width:100%;box-sizing:border-box;margin:8px 0;padding:9px;line-height:1.7;white-space:pre-wrap";
            const confirmLabel=document.createElement("label");confirmLabel.style.cssText="display:flex;gap:8px;align-items:center";
            const check=document.createElement("input");check.type="checkbox";const checkText=document.createElement("span");checkText.textContent="قابلت هذا النص بأصل الملف وصححت ما يلزم.";confirmLabel.append(check,checkText);
            card.append(label,area,confirmLabel);content.appendChild(card);textareas.push(area);checks.push(check);
        });
        status.textContent="راجع كل ملف على حدة. لن يُستخدم النص في التحليل حتى تؤكد مقابلة كل ملف بأصله.";
        uploadReviewState.set(input,{signatures:files.map(uploadSignature),docs,textareas,checks});
    }catch(error){status.textContent=error.message||"تعذرت معاينة الملف.";status.style.color="#a33";}
}
function getReviewedUploads(input){
    const files=Array.from(input?.files||[]);if(!files.length)return [];
    const state=uploadReviewState.get(input);
    if(!state||state.signatures.join("\n")!==files.map(uploadSignature).join("\n")){
        alert("انتظر ظهور معاينة النص المستخرج للملفات أولًا.");return null;
    }
    if(state.textareas.some((area,index)=>!area.value.trim()||!state.checks[index].checked)){
        alert("راجع نص كل ملف وقابله بالأصل، ثم ضع علامة التأكيد بجواره.");return null;
    }
    return state.docs.map((doc,index)=>({filename:doc.filename,text:state.textareas[index].value}));
}
function bindGeneralUploadReview(inputId){
    const input=document.getElementById(inputId);if(!input)return;
    input.addEventListener("change",()=>void prepareUploadReview(input));
}
[
    "insp-file-input","stat-file-input","promo-sheets-input","promo-cases-input",
    "ltr-files-input","req-files-input"
].forEach(bindGeneralUploadReview);

let pdfAutoOcrCancelled=false, pdfAutoOcrRunning=false;
// مفتاح الاعتماد التلقائي للصفحات الخضراء: الافتراضي يُحسم برأي المستخدم (on/off) قبل الشحن.
const AUTO_APPROVE_GREEN_DEFAULT = true;
function autoApproveGreenOn(){
    const sw=document.getElementById("pdf-review-auto-green");
    return !!(sw&&sw.checked);
}
(function(){const sw=document.getElementById("pdf-review-auto-green");if(sw)sw.checked=AUTO_APPROVE_GREEN_DEFAULT;})();
function updateApproveGreenButton(){
    const btn=document.getElementById("pdf-review-approve-green");
    if(!btn||!pdfReviewState){if(btn)btn.disabled=true;}
    else{
        const green=(pdfReviewState.candidates||[]).some(r=>pdfReviewState.ocrResults?.[r.page]?.color==="green"&&!pdfReviewState.decisions[r.page]);
        btn.disabled=!green;
    }
    const ybtn=document.getElementById("pdf-review-approve-yellow");
    if(ybtn){
        const yellow=!!pdfReviewState&&(pdfReviewState.candidates||[]).some(r=>pdfReviewState.ocrResults?.[r.page]?.color==="yellow"&&!pdfReviewState.decisions[r.page]&&(pdfReviewState.ocrResults[r.page].text||"").trim());
        ybtn.disabled=!yellow;
    }
}
async function startAutoOcrReview(){
    if(!pdfReviewState||!pdfReviewState.candidates.length)return;
    if(pdfAutoOcrRunning){
        // A newer file superseded the session the running loop serves: stop it and wait.
        pdfAutoOcrCancelled=true;
        const waitStart=Date.now();
        while(pdfAutoOcrRunning&&Date.now()-waitStart<20000)await new Promise(r=>setTimeout(r,150));
    }
    if(!pdfReviewState||!pdfReviewState.candidates.length||pdfAutoOcrRunning)return;
    pdfAutoOcrRunning=true;pdfAutoOcrCancelled=false;
    const autoSessionId=pdfReviewState.sessionId;
    pdfReviewState.ocrResults=pdfReviewState.ocrResults||{};
    const pages=pdfReviewState.candidates.map(r=>r.page);
    const cancelBtn=document.getElementById("pdf-review-auto-cancel");
    if(cancelBtn)cancelBtn.disabled=false;
    let done=0;
    for(const page of pages){
        if(pdfAutoOcrCancelled||!pdfReviewState||pdfReviewState.sessionId!==autoSessionId)break;
        if(pdfReviewState.decisions[page]){done++;continue;}
        pdfReviewMessage(`جاري القراءة التلقائية للصفحات: ${done+1} من ${pages.length} (صفحة ${page})…`,"warning");
        try{
            const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${page}/ocr-auto`,{method:"POST"});
            const data=await res.json();
            if(res.ok){data.__box_space={w:(data.image_size||[])[0]||0,h:(data.image_size||[])[1]||0,angle:0};pdfReviewState.ocrResults[page]=data;
                if(pdfPageNumber()===page&&pdfReviewText&&!pdfReviewText.value.trim())pdfReviewText.value=data.text||"";
            }else{pdfReviewState.ocrResults[page]={color:"red",text:""};}
        }catch(e){pdfReviewState.ocrResults[page]={color:"red",text:""};}
        done++;
        if(autoApproveGreenOn()&&pdfReviewState.ocrResults[page]?.color==="green"&&!pdfReviewState.decisions[page]){
            try{
                const gres=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/approve-green`,{method:"POST"});
                const gdata=await gres.json();
                if(gres.ok)for(const gp of gdata.approved||[]){const gtext=pdfReviewState.ocrResults?.[gp]?.text||"";pdfReviewState.decisions[gp]={decision:"approved",text:gtext};}
            }catch(e){/* يبقى الاعتماد اليدوي متاحًا عند تعذر التلقائي */}
        }
        renderPdfReviewCandidates();updateApproveGreenButton();
    }
    pdfAutoOcrRunning=false;
    if(cancelBtn)cancelBtn.disabled=true;
    updateApproveGreenButton();
    if(pdfReviewState&&pdfReviewState.sessionId===autoSessionId){
        const greens=pages.filter(pg=>pdfReviewState.ocrResults[pg]?.color==="green"&&!pdfReviewState.decisions[pg]).length;
        const autoNote=autoApproveGreenOn()?"الصفحات الخضراء اعتُمدت تلقائيًا فور قراءتها (يمكنك إعادة أي صفحة للمراجعة). ":(greens?`${greens} صفحة خضراء جاهزة لاعتمادها بزر واحد. `:"");
        pdfReviewMessage(pdfAutoOcrCancelled?"توقفت القراءة التلقائية. يمكنك متابعة الصفحات يدويًا.":`اكتملت القراءة التلقائية لـ ${done} صفحة. ${autoNote}راجع الصفحات الصفراء (أرقام/جداول) والحمراء (كتابة يدوية).`,pdfAutoOcrCancelled?"warning":"success");
    }
}
function ocrBadgeText(ocr){
    const chars=Number(ocr?.characters??(ocr?.text||"").trim().length)||0;
    const table=!!ocr?.confidence?.table_detected;
    const disagree=Number(ocr?.numeric_check?.disagree||0);
    if(ocr?.color==="green")return `قراءة واثقة: قُرئ ${chars} محرفًا، بلا جداول وبلا أرقام مختلفة — جاهزة لاعتماد تلقائي`;
    if(ocr?.color==="yellow"){
        const why=[];
        if(table)why.push("بها جدول");
        if(disagree>0)why.push(`${disagree} من الأرقام تحتاج مطابقة`);
        return `قُرئ ${chars} محرفًا، لكن ${why.join(" و")||"القراءة تحتاج نظرة"} — طابقها بالصورة`;
    }
    return `لم تُقرأ بثقة كافية (قُرئ ${chars} محرفًا فقط) — تُكتب يدويًا من الصورة`;
}
// معاينة المستند من جلسة قراءة الصفحات: تظهر فور القراءة، لا تنتظر التحليل
function updatePreviewFromReview(){
    if(!pdfReviewState||!pdfReviewState.totalPages)return;
    if(window.__lastInspection&&window.__lastInspection.extracted_text)return;
    const lines=[];
    lines.push(`النص كما قرأه البرنامج من «${pdfReviewState.source||pdfReviewState.fileName}» — ${pdfReviewState.totalPages} صفحة. لم يجرَ تحليل بعد؛ هذه معاينة قراءة فقط.`);
    for(let n=1;n<=pdfReviewState.totalPages;n++){
        const decision=pdfReviewState.decisions?.[n];
        const ocr=pdfReviewState.ocrResults?.[n];
        const text=(decision&&decision.decision==="approved")?(decision.text||""):((ocr&&ocr.text)||"");
        let label;
        if(decision&&decision.decision==="approved")label="نص معتمد بعد المراجعة";
        else if(decision&&decision.decision==="ignored")label="صفحة استُبعدت بقرارك";
        else if(ocr&&ocr.color==="green")label="قراءة آلية واثقة — لم تُعتمد يدويًا";
        else if(ocr&&ocr.text)label="قراءة آلية تحتاج مطابقة بالصورة";
        else label="لم يُقرأ نصها بعد";
        lines.push("");
        lines.push(`[صفحة ${n}] — ${label}`);
        lines.push(text.trim()?text.trim():"[لا يوجد نص محفوظ لهذه الصفحة]");
    }
    const box=document.getElementById("extracted-doc-preview");
    if(box)box.textContent=lines.join("\n");
    showTabBanner("preview-empty-banner",false);
}

function renderPdfReviewCandidates(){
    if(!pdfReviewCandidates||!pdfReviewState)return;
    pdfReviewCandidates.replaceChildren();
    if(!pdfReviewState.candidates.length){const p=document.createElement("p");p.textContent="لم يرشح الفحص الآلي صفحات متعثرة. يمكنك اختيار أي صفحة من القائمة ومعاينتها.";pdfReviewCandidates.appendChild(p);return;}
    for(const row of pdfReviewState.candidates){
        const card=document.createElement("label");card.className="pdf-candidate-card";
        const checkbox=document.createElement("input");checkbox.type="checkbox";checkbox.checked=pdfReviewState.selectedPages.has(row.page);checkbox.setAttribute("aria-label",`تحديد الصفحة ${row.page}`);
        const text=document.createElement("span");const title=document.createElement("strong");title.textContent=`الصفحة ${row.page} — مرشحة للمراجعة`;
        const reason=document.createElement("small");reason.textContent=`سبب الترشيح قبل القراءة: ${row.reasons.join("؛ ")} — النص المضمّن داخل الملف نفسه: ${row.native_chars} محرفًا`;
        const status=document.createElement("small");const d=pdfReviewState.decisions[row.page]?.decision;status.textContent=d==="approved"?"تمت مراجعة النص واعتماده":d==="marks_dismissed"?"تجاوزتَ علاماتها بعد المراجعة":d==="ignored"?"استُبعدت الصفحة؛ المسودة الشاملة محجوبة":"بانتظار مراجعة الصفحة";
        card.dataset.decision=d||"pending";
        const ocr=pdfReviewState.ocrResults?.[row.page];
        if(ocr&&!d){card.dataset.ocrColor=ocr.color||"red";const badge=document.createElement("small");badge.className="ocr-badge";
            badge.textContent=ocrBadgeText(ocr);
            text.append(title,reason,status,badge);}else{text.append(title,reason,status);}
        card.append(checkbox,text);pdfReviewCandidates.appendChild(card);
        checkbox.addEventListener("change",()=>{
            if(checkbox.checked)pdfReviewState.selectedPages.add(row.page);else pdfReviewState.selectedPages.delete(row.page);
            pdfReviewMessage(checkbox.checked?`حُددت الصفحة ${row.page} لإجراء جماعي. الاختيار وحده لا يعتمد نصًا ولا يستبعد الصفحة.`:`أُلغي تحديد الصفحة ${row.page}. لم يتغير قرار مراجعتها.`);
        });
        card.addEventListener("click",ev=>{if(ev.target===checkbox)return;pdfReviewPageSelect.value=String(row.page);void loadPdfReviewPage(row.page);});
    }
    updatePreviewFromReview();
}
let pdfReviewBulkStop=false, pdfReviewBulkRunning=false;
function pdfReviewUnreadFragments(){
    if(!pdfReviewState)return [];
    return (pdfReviewState.fragmentPages||[]).filter(p=>!pdfReviewState.ocrResults?.[p]);
}
function pdfReviewUpdateBulkEstimate(){
    const btn=document.getElementById("pdf-review-ocr-all"),est=document.getElementById("pdf-review-ocr-all-estimate");
    if(!btn||!est)return;
    const left=pdfReviewUnreadFragments();
    btn.disabled=pdfReviewBulkRunning||!left.length;
    if(!left.length){est.textContent="لا صفحات مقطّعة متبقية";return;}
    // 17 ثانية للصفحة مقيسة على هذا المسح (84 ثانية لخمس صفحات)
    const mins=Math.max(1,Math.round(left.length*17/60));
    est.textContent=`${left.length} صفحة متبقية، نحو ${mins} دقيقة، ويمكن إيقافها في أي وقت`;
}
async function startPdfReviewBulkOcr(){
    if(pdfReviewBulkRunning||!pdfReviewState)return;
    const todo=pdfReviewUnreadFragments();
    if(!todo.length)return;
    pdfReviewBulkRunning=true;pdfReviewBulkStop=false;
    const stopBtn=document.getElementById("pdf-review-ocr-all-stop");
    if(stopBtn)stopBtn.disabled=false;
    pdfReviewUpdateBulkEstimate();
    let done=0;
    for(const page of todo){
        if(pdfReviewBulkStop)break;
        pdfReviewMessage(`قراءة الصور: ${done+1} من ${todo.length} (صفحة ${page})…`,"warning");
        try{
            const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${page}/ocr-auto`,{method:"POST"});
            const data=await res.json();
            if(res.ok&&data&&data.page){
                data.__box_space={w:(data.image_size||[])[0]||0,h:(data.image_size||[])[1]||0,angle:0};
                pdfReviewState.ocrResults[page]=data;
                done+=1;
                if(pdfPageNumber()===page&&pdfReviewText&&!pdfReviewText.value.trim()){pdfReviewText.value=data.text||"";updateMarkDismissButton();drawPdfMarkOverlay();}
            }
        }catch(e){/* صفحة تعذّرت تبقى كما هي، وتُقرأ عند فتحها */}
        renderPdfReviewCandidates();pdfReviewUpdateBulkEstimate();
    }
    pdfReviewBulkRunning=false;
    if(stopBtn)stopBtn.disabled=true;
    pdfReviewUpdateBulkEstimate();
    const left=pdfReviewUnreadFragments().length;
    pdfReviewMessage(pdfReviewBulkStop
        ? `أُوقفت القراءة بعد ${done} صفحة. الصفحات المقروءة محفوظة كما هي، والمتبقي ${left} صفحة تُقرأ عند فتح كل منها.`
        : `انتهت قراءة ${done} صفحة من الصور. المتبقي ${left}.`,pdfReviewBulkStop?"warning":"success");
}
function pdfReviewReadFragmentOnOpen(page){
    // صفحة طبقتها مقطّعة: تُقرأ من صورتها حين يفتحها المراجع، لا كل الصفحات سلفًا
    if(!pdfReviewState||!page)return;
    if(!(pdfReviewState.fragmentPages||[]).includes(page))return;
    if(pdfReviewState.ocrResults?.[page])return;
    const btn=document.getElementById("pdf-review-ocr");
    if(btn&&!btn.disabled)btn.click();
}
async function loadPdfReviewPage(page){
    if(!pdfReviewState||!page)return;
    pdfReviewMessage(`جارٍ تحويل الصفحة ${page} محليًا إلى صورة...`);
    const dpi=Number(pdfReviewDpi.value||240);
    try{
        const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${page}/image?dpi=${dpi}`);
        if(!res.ok){const data=await res.json();throw new Error(res.__detail||data.detail||"تعذر تحويل الصفحة.");}
        const blob=await res.blob();if(pdfReviewImageUrl)URL.revokeObjectURL(pdfReviewImageUrl);pdfReviewImageUrl=URL.createObjectURL(blob);
        const img=new Image();img.onload=async()=>{pdfReviewBitmap=img;pdfReviewTransforms={rotate:0,deskew:0,contrast:100,zoom:1,crop:null,cropMode:false,drag:null};drawPdfReviewCanvas();
            pdfImageStage.hidden=false;pdfImagePlaceholder.hidden=true;pdfReviewText.disabled=false;pdfReviewPageSelect.disabled=false;
            pdfReviewButtons.forEach(b=>{if(b.id!=="pdf-review-vision")b.disabled=false;});
            document.getElementById("pdf-review-source-label").textContent=`${pdfReviewState.source} — صفحة ${page}`;
            try{const textRes=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${page}/text`);const native=await textRes.json();if(!textRes.ok)throw new Error(native.detail||"تعذر استخراج النص الرقمي للمعاينة.");
                pdfReviewText.value=(pdfReviewState.decisions[page]?.decision==="approved"||pdfReviewState.decisions[page]?.decision==="marks_dismissed")?pdfReviewState.decisions[page].text:(pdfReviewState.ocrResults?.[page]?.text||native.text||"");updateMarkDismissButton();
                const nativeButton=document.getElementById("pdf-review-confirm-native");if(nativeButton)nativeButton.disabled=!native.native_usable||pdfReviewState.decisions[page]?.decision==="approved";
                const resetDecisionButton=document.getElementById("pdf-review-reset-decision");if(resetDecisionButton)resetDecisionButton.disabled=!pdfReviewState.decisions[page];
                pdfReviewMessage(native.native_usable?`الصورة والنص الرقمي للصفحة ${page} معروضان جنبًا إلى جنب. طابقهما قبل تأكيد النص؛ لم يدخل التحليل بعد.`:`الصورة معروضة. النص الرقمي غير موجود أو مشتبه به؛ استخدم OCR المحلي أو صحح النص يدويًا بعد مقابلة الصورة.` ,native.native_usable?"":"warning");
            }catch(error){document.getElementById("pdf-review-confirm-native").disabled=true;pdfReviewText.value="";pdfReviewMessage(error.message||"تعذر عرض النص الرقمي.","error");}
            pdfReviewReadFragmentOnOpen(page);
        };img.onerror=()=>{throw new Error("تعذر تحميل صورة الصفحة محليًا.");};img.src=pdfReviewImageUrl;
    }catch(error){pdfReviewMessage(error.message||"تعذر عرض صورة الصفحة.","error");}
}
function drawPdfReviewCanvas(){
    if(!pdfReviewBitmap)return;
    const source=pdfReviewBitmap,w=source.naturalWidth,h=source.naturalHeight;
    const angle=(pdfReviewTransforms.rotate+pdfReviewTransforms.deskew)*Math.PI/180;
    const outW=Math.ceil(Math.abs(w*Math.cos(angle))+Math.abs(h*Math.sin(angle)));
    const outH=Math.ceil(Math.abs(h*Math.cos(angle))+Math.abs(w*Math.sin(angle)));
    pdfReviewCanvas.width=outW;pdfReviewCanvas.height=outH;
    const ctx=pdfReviewCanvas.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,outW,outH);ctx.filter=`contrast(${pdfReviewTransforms.contrast}%)`;
    ctx.translate(outW/2,outH/2);ctx.rotate(angle);ctx.drawImage(source,-w/2,-h/2);ctx.filter="none";
    pdfCropCanvas.width=outW;pdfCropCanvas.height=outH;
    const cssW=Math.round(outW*pdfReviewTransforms.zoom),cssH=Math.round(outH*pdfReviewTransforms.zoom);
    pdfImageStage.style.width=`${cssW}px`;pdfImageStage.style.height=`${cssH}px`;
    for(const canvas of [pdfReviewCanvas,pdfCropCanvas]){canvas.style.width=`${cssW}px`;canvas.style.height=`${cssH}px`;}
    drawPdfCropOverlay();
}
function drawPdfCropOverlay(){
    if(!pdfCropCanvas)return;const ctx=pdfCropCanvas.getContext("2d");ctx.clearRect(0,0,pdfCropCanvas.width,pdfCropCanvas.height);
    if(pdfReviewTransforms.crop){const r=pdfReviewTransforms.crop;ctx.fillStyle="rgba(18,52,62,.18)";ctx.fillRect(0,0,pdfCropCanvas.width,pdfCropCanvas.height);ctx.clearRect(r.x,r.y,r.w,r.h);ctx.strokeStyle="#c89318";ctx.lineWidth=Math.max(3,pdfCropCanvas.width/700);ctx.strokeRect(r.x,r.y,r.w,r.h);}
    drawPdfMarkOverlay();
}
async function savePdfPageDecision(page,decision,text){
    const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${page}/decision`,{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({decision,text})});
    const body=await res.json();if(!res.ok)throw new Error(res.__detail||body.detail||"تعذر حفظ قرار الصفحة.");return body;
}
async function pdfCanvasBlob(){
    if(!pdfReviewCanvas?.width)throw new Error("اعرض صفحة PDF أولاً.");
    const crop=pdfReviewTransforms.crop;
    const out=document.createElement("canvas");
    if(crop&&crop.w>12&&crop.h>12){out.width=Math.round(crop.w);out.height=Math.round(crop.h);out.getContext("2d").drawImage(pdfReviewCanvas,crop.x,crop.y,crop.w,crop.h,0,0,out.width,out.height);}
    else {out.width=pdfReviewCanvas.width;out.height=pdfReviewCanvas.height;out.getContext("2d").drawImage(pdfReviewCanvas,0,0);}
    return await new Promise((resolve,reject)=>out.toBlob(b=>b?resolve(b):reject(new Error("تعذر تجهيز الصورة المحلية.")),"image/png"));
}
if(pdfReviewPageSelect)pdfReviewPageSelect.addEventListener("change",()=>void loadPdfReviewPage(pdfPageNumber()));
if(pdfReviewDpi)pdfReviewDpi.addEventListener("change",()=>void loadPdfReviewPage(pdfPageNumber()));
document.getElementById("pdf-review-zoom-in")?.addEventListener("click",()=>{pdfReviewTransforms.zoom=Math.min(3,pdfReviewTransforms.zoom+.2);drawPdfReviewCanvas();});
document.getElementById("pdf-review-zoom-out")?.addEventListener("click",()=>{pdfReviewTransforms.zoom=Math.max(.5,pdfReviewTransforms.zoom-.2);drawPdfReviewCanvas();});
document.getElementById("pdf-review-rotate")?.addEventListener("click",()=>{pdfReviewTransforms.rotate=(pdfReviewTransforms.rotate+90)%360;pdfReviewTransforms.crop=null;drawPdfReviewCanvas();});
document.getElementById("pdf-review-contrast")?.addEventListener("input",ev=>{pdfReviewTransforms.contrast=Number(ev.target.value);document.getElementById("pdf-review-contrast-value").value=`${ev.target.value}%`;pdfReviewTransforms.crop=null;drawPdfReviewCanvas();});
document.getElementById("pdf-review-deskew")?.addEventListener("input",ev=>{pdfReviewTransforms.deskew=Number(ev.target.value);document.getElementById("pdf-review-deskew-value").value=`${ev.target.value}°`;pdfReviewTransforms.crop=null;drawPdfReviewCanvas();});
document.getElementById("pdf-review-crop-toggle")?.addEventListener("click",ev=>{pdfReviewTransforms.cropMode=!pdfReviewTransforms.cropMode;pdfCropCanvas.classList.toggle("crop-active",pdfReviewTransforms.cropMode);ev.currentTarget.textContent=pdfReviewTransforms.cropMode?"إيقاف تحديد القص":"تحديد قص";});
document.getElementById("pdf-review-crop-reset")?.addEventListener("click",()=>{pdfReviewTransforms.crop=null;drawPdfCropOverlay();});
document.getElementById("pdf-review-reset")?.addEventListener("click",()=>{pdfReviewTransforms.rotate=0;pdfReviewTransforms.deskew=0;pdfReviewTransforms.contrast=100;pdfReviewTransforms.crop=null;pdfReviewTransforms.zoom=1;document.getElementById("pdf-review-contrast").value="100";document.getElementById("pdf-review-contrast-value").value="100%";document.getElementById("pdf-review-deskew").value="0";document.getElementById("pdf-review-deskew-value").value="0°";drawPdfReviewCanvas();});
pdfCropCanvas?.addEventListener("pointerdown",ev=>{if(!pdfReviewTransforms.cropMode)return;const r=pdfCropCanvas.getBoundingClientRect();const x=(ev.clientX-r.left)*pdfCropCanvas.width/r.width,y=(ev.clientY-r.top)*pdfCropCanvas.height/r.height;pdfReviewTransforms.drag={x,y};pdfReviewTransforms.crop={x,y,w:0,h:0};pdfCropCanvas.setPointerCapture(ev.pointerId);drawPdfCropOverlay();});
pdfCropCanvas?.addEventListener("pointermove",ev=>{if(!pdfReviewTransforms.drag)return;const r=pdfCropCanvas.getBoundingClientRect();const x=(ev.clientX-r.left)*pdfCropCanvas.width/r.width,y=(ev.clientY-r.top)*pdfCropCanvas.height/r.height,a=pdfReviewTransforms.drag;pdfReviewTransforms.crop={x:Math.min(a.x,x),y:Math.min(a.y,y),w:Math.abs(x-a.x),h:Math.abs(y-a.y)};drawPdfCropOverlay();});
pdfCropCanvas?.addEventListener("pointerup",()=>{pdfReviewTransforms.drag=null;});
document.getElementById("pdf-review-ocr")?.addEventListener("click",async ev=>{
    const btn=ev.currentTarget;btn.disabled=true;pdfReviewMessage("جارٍ تشغيل OCR العربي على الصورة المحلية...");
    try{const blob=await pdfCanvasBlob(),fd=new FormData();fd.append("image",blob,"page.png");fd.append("dpi",pdfReviewDpi.value);const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${pdfPageNumber()}/ocr`,{method:"POST",body:fd});const data=await res.json();if(!res.ok)throw new Error(res.__detail||data.detail||"تعذر OCR المحلي.");pdfReviewText.value=data.text||"";data.__box_space={w:(data.image_size||[])[0]||0,h:(data.image_size||[])[1]||0,angle:0};pdfReviewState.ocrResults[data.page]=data;updateMarkDismissButton();drawPdfMarkOverlay();pdfReviewUpdateBulkEstimate();renderPdfReviewCandidates();updateApproveGreenButton();const score=data.confidence?.mean_confidence;const scoreNote=Number.isFinite(score)?` تقدير ثقة Tesseract: ${score}/100، وهو مؤشر آلي لا يضمن صحة الكلمات.`:"";const numCheck=data.numeric_check;const numNote=numCheck&&numCheck.count?` الصفحة فيها ${numCheck.count} رقم/تاريخ (${numCheck.disagree||0} منها اختلفت فيه القراءتان): طابق كل رقم بالصورة قبل الاعتماد.`:"";const tableNote=data.confidence&&data.confidence.table_detected?" الصفحة تحتوي جدولًا: راجع كل خانة فيه يدويًا، فقراءة الجداول غير مضمونة.":"";pdfReviewMessage(data.text?(data.confidence_gate_passed?`نتيجة OCR محلية مقترحة للصفحة ${data.page}.${scoreNote}${numNote}${tableNote} طابقها بالصورة وصححها قبل الاعتماد.`:`أنتج OCR نصًا منخفض الثقة للصفحة ${data.page}.${scoreNote}${numNote}${tableNote} لا تعتمده قبل تصحيحه كاملًا بمقابلة الصورة.`):"لم يستخرج OCR نصًا واضحًا. اكتب ما تقرأه يدويًا، أو اترك الجزء غير المقروء دون تخمين.",data.text?"warning":"error");}
    catch(error){pdfReviewMessage(error.message||"تعذر تشغيل OCR المحلي.","error");}finally{btn.disabled=false;}
});
document.getElementById("pdf-review-vision")?.addEventListener("click",async ev=>{
    const btn=ev.currentTarget;btn.disabled=true;pdfReviewMessage("جارٍ التحقق من دعم الصور محليًا قبل الإرسال...");
    try{const capability=await (await fetch("/api/pdf-review/vision-capability")).json();if(!capability.supported)throw new Error(capability.reason||"النموذج المحلي لا يدعم الصور.");const blob=await pdfCanvasBlob(),fd=new FormData();fd.append("image",blob,"page.png");const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/pages/${pdfPageNumber()}/vision`,{method:"POST",body:fd});const data=await res.json();if(!res.ok)throw new Error(res.__detail||data.detail||"تعذرت القراءة البصرية المحلية.");pdfReviewText.value=data.text||"";pdfReviewMessage("القراءة البصرية المحلية اقتراح غير معتمد؛ صححها بمقابلة الصورة ثم اعتمدها يدويًا.","warning");}
    catch(error){pdfReviewMessage(error.message||"لم تتم القراءة البصرية.","error");}finally{ev.currentTarget.disabled=false;}
});
document.getElementById("pdf-review-approve")?.addEventListener("click",async ev=>{
    const page=pdfPageNumber(),text=pdfReviewText.value.trim();if(!pdfReviewState||!page)return;
    if(!text){alert("لا يوجد نص لاعتماده. شغّل OCR المحلي أو اكتب النص بعد مراجعة صورة الصفحة.");return;}
    ev.currentTarget.disabled=true;
    try{await savePdfPageDecision(page,"approved",text);pdfReviewState.decisions[page]={decision:"approved",text};renderPdfReviewCandidates();document.getElementById("pdf-review-confirm-native").disabled=true;document.getElementById("pdf-review-reset-decision").disabled=false;pdfReviewMessage(`اعتمدتَ نص الصفحة ${page} للمراجعة اللاحقة. المصدر محفوظ: ${pdfReviewState.source}، الصفحة ${page}. لم يبدأ التحليل بعد.` ,"success");}
    catch(error){pdfReviewMessage(error.message||"تعذر اعتماد الصفحة.","error");}finally{ev.currentTarget.disabled=false;}
});
document.getElementById("pdf-review-confirm-native")?.addEventListener("click",async ev=>{
    const page=pdfPageNumber();if(!pdfReviewState||!page)return;
    if(!pdfReviewText.value.trim()){alert("لا يوجد نص رقمي ظاهر لهذه الصفحة لتأكيده.");return;}
    ev.currentTarget.disabled=true;
    try{await savePdfPageDecision(page,"native","");pdfReviewState.decisions[page]={decision:"approved",text:pdfReviewText.value};renderPdfReviewCandidates();document.getElementById("pdf-review-confirm-native").disabled=true;document.getElementById("pdf-review-reset-decision").disabled=false;pdfReviewMessage(`أكدتَ النص الرقمي الظاهر بعد مراجعته مقابل صورة الصفحة ${page}. النص مرتبط بالمصدر ولم يُعتمد في التحليل حتى بدء الفحص.`,"success");}
    catch(error){pdfReviewMessage(error.message||"تعذر تأكيد النص الرقمي.","error");ev.currentTarget.disabled=false;}
});
document.getElementById("pdf-review-reset-decision")?.addEventListener("click",async ev=>{
    const page=pdfPageNumber();if(!pdfReviewState||!pdfReviewState.decisions[page])return;
    ev.currentTarget.disabled=true;
    try{await savePdfPageDecision(page,"pending","");delete pdfReviewState.decisions[page];renderPdfReviewCandidates();pdfReviewText.value="";document.getElementById("pdf-review-confirm-native").disabled=true;pdfReviewMessage(`أُعيدت الصفحة ${page} إلى قائمة المراجعة؛ يلزم قرار جديد قبل الفحص.` ,"warning");}
    catch(error){pdfReviewMessage(error.message||"تعذر إعادة الصفحة للمراجعة.","error");ev.currentTarget.disabled=false;}
});
// التجاوز نقرة واحدة، والتراجع بجانبها ثوانٍ: نافذة تأكيد منبثقة يُقرأ سطرها الأول
// ويُضغط «موافق» بلا قراءة، ثم لا يبقى للمستخدم طريق رجوع.
function showMarkUndo(page){
    const box=document.getElementById("pdf-review-status");if(!box)return;
    const undo=document.createElement("button");undo.type="button";undo.textContent="تراجع";
    undo.style.cssText="margin-inline-start:8px;background:#e7eff1;color:#16323c;border:1px solid #cbd5d8;padding:3px 10px;border-radius:6px;cursor:pointer;font-size:.9em";
    const clear=()=>{undo.remove();};
    undo.addEventListener("click",async()=>{
        undo.disabled=true;
        try{await savePdfPageDecision(page,"pending","");delete pdfReviewState.decisions[page];renderPdfReviewCandidates();
            document.getElementById("pdf-review-reset-decision").disabled=true;
            pdfReviewMessage(`أُعيدت الصفحة ${page} إلى المراجعة، وتجاوز العلامات لم يُحفظ.`,"warning");}
        catch(error){pdfReviewMessage(error.message||"تعذر التراجع عن تجاوز العلامات.","error");undo.disabled=false;}
    });
    box.appendChild(undo);
    setTimeout(clear,12000);
}
document.getElementById("pdf-review-ocr-all")?.addEventListener("click",()=>{void startPdfReviewBulkOcr();});
document.getElementById("pdf-review-ocr-all-stop")?.addEventListener("click",ev=>{
    // الإيقاف يُقبل فورًا ويظهر أثره، لكن الصفحة التي تُقرأ الآن تُترك تكتمل فلا يُفقد عملها
    pdfReviewBulkStop=true;
    ev.currentTarget.disabled=true;
    pdfReviewMessage("سأتوقف بعد إنهاء الصفحة التي تُقرأ الآن؛ ما قُرئ يبقى محفوظًا.","warning");
});
document.getElementById("pdf-review-dismiss-marks")?.addEventListener("click",async ev=>{
    const page=pdfPageNumber(),text=pdfReviewText.value.trim();if(!pdfReviewState||!page)return;
    const marks=(text.match(/؟/g)||[]).length;
    if(!marks){pdfReviewMessage("لا توجد خانات معلّمة في نص هذه الصفحة؛ لا شيء يُتجاوَز.","warning");return;}
    ev.currentTarget.disabled=true;
    try{await savePdfPageDecision(page,"marks_dismissed",text);pdfReviewState.decisions[page]={decision:"marks_dismissed",text};renderPdfReviewCandidates();document.getElementById("pdf-review-reset-decision").disabled=false;pdfReviewMessage(`تجاوزتَ علامات الصفحة ${page} بعد المراجعة: ${marks} خانة. النص يُستخدم كما هو، والتجاوز محفوظ لهذه الصفحة فلا يُسأل عنه مرة أخرى.`,"warning");showMarkUndo(page);}
    catch(error){pdfReviewMessage(error.message||"تعذر حفظ تجاوز العلامات.","error");ev.currentTarget.disabled=false;}
});
document.getElementById("pdf-review-skip")?.addEventListener("click",async ev=>{
    if(!pdfReviewState)return;let pages=[...pdfReviewState.selectedPages];
    if(!pages.length&&pdfReviewState.candidates.some(x=>x.page===pdfPageNumber()))pages=[pdfPageNumber()];
    if(!pages.length){alert("حدد مرشحًا واحدًا أو أكثر من القائمة أولاً.");return;}
    if(!confirm(`سيُستبعد نص الصفحات ${pages.join("، ")} من التحليل، وستظل المسودة الشاملة محجوبة بسبب نقص المصدر. هل تؤكد التخطي؟`))return;
    ev.currentTarget.disabled=true;
    try{for(const page of pages){await savePdfPageDecision(page,"ignored","");pdfReviewState.decisions[page]={decision:"ignored"};}pdfReviewState.selectedPages.clear();renderPdfReviewCandidates();if(pages.includes(pdfPageNumber()))document.getElementById("pdf-review-reset-decision").disabled=false;pdfReviewMessage(`تم تخطي الصفحات ${pages.join("، ")} بناءً على اختيارك؛ لم يُدمج نصها، ولن تُتاح مسودة شاملة مع هذا النقص.`,"warning");}
    catch(error){pdfReviewMessage(error.message||"تعذر حفظ قرار التخطي.","error");}finally{ev.currentTarget.disabled=false;}
});

// Phase 2: render the source ledger as text nodes, never executable HTML.
function resetInspectionLedger() {
    const box=document.getElementById("inspection-phase2-details");
    const ledger=document.getElementById("inspection-phase2-ledger");
    if(ledger) ledger.replaceChildren();
    if(box) box.hidden=true;
}
function renderInspectionLedger(data) {
    resetInspectionLedger();
    const ledger=document.getElementById("inspection-phase2-ledger");
    const hasDateTables = data.engine_version !== "phase2" && (
        (Array.isArray(data.timeline_rows) && Array.isArray(data.other_date_rows)) ||
        ["phase3","phase3.1","phase3.2","phase3.3-longdoc"].includes(data.engine_version)
    );
    if(!ledger || (!hasDateTables && data.engine_version !== "phase2")) return;
    function add(tag, text, parent=ledger) {
        const e=document.createElement(tag); e.textContent=text ?? ""; parent.appendChild(e); return e;
    }
    function table(title, headers, rows) {
        add("h4", title);
        if(!rows.length){add("p","لا توجد بيانات مستخرجة لهذا المحور.");return;}
        const t=add("table", ""); t.style.cssText="border-collapse:collapse;width:100%;font-size:inherit;text-align:right;";
        const head=add("thead","",t);const tr=add("tr","",head);
        headers.forEach(x=>{const c=add("th",x,tr);c.scope="col";c.style.cssText="border:1px solid #cbd5d9;padding:8px;background:#edf3f4";});
        const body=add("tbody","",t);
        rows.forEach(row=>{const tr=add("tr","",body);row.forEach(x=>{const c=add("td",x,tr);c.style.cssText="border:1px solid #cbd5d9;padding:8px;vertical-align:top;white-space:pre-wrap;";});});
    }
    if(hasDateTables) {
        const span=data.investigation_span;
        const verification = row => row.date_verified === true ? "متحقق منه" : "غير متحقق منه";
        add("p",span?`الفاصل التقويمي المحسوب ${span.days} يوم (${span.start} — ${span.end}). يخضع تقدير دلالته لمراجعة الملف.`:"يتطلب حساب مدة التحقيق تاريخًا متحققًا لتسلّم الأوراق وآخر للتصرف النهائي.");
        table("التواريخ المصنفة مبدئيًا كإجراءات تحقيق",["التاريخ","حالة التحقق","نوع التاريخ","البيان","الفاصل التقويمي","المصدر"],
            (data.timeline_rows||[]).map(r=>[r.date,verification(r),r.role,r.event,r.gap==null?"—":`${r.gap} يوم`,r.source]));
        table("تواريخ الوقائع والفترات الأخرى وغير المصنفة (خارج مدة التحقيق)",["التاريخ","حالة التحقق","نوع التاريخ","البيان","المصدر"],
            (data.other_date_rows||[]).map(r=>[r.date,verification(r),r.role,r.event,r.source]));
        table("تصنيف الإجراءات والأدلة والدفوع — اقتباسات للمراجعة",["المقطع","نوع الإجراء","دور الدليل","الاقتباس الحرفي","المصدر"],(data.fact_rows||[]).map(r=>[r.id,r.kind,r.position,r.quote,r.source]));
    } else {
        table("الجدول الزمني والفواصل التقويمية (لا تعني مدد تقصير)", ["التاريخ","البيان المستخرج","الفاصل منذ التاريخ السابق","المصدر"], (data.timeline_rows||[]).map(r=>[r.date,r.event,r.gap===null?"—":`${r.gap} يوم`,r.source]));
    }
    if(data.engine_version==="phase3.2") {
        table("خريطة الأدلة والدفوع المرشحة",["المقطع","دوره","المقاطع المرتبطة","الملاحظة"],(data.evidence_map||[]).map(r=>[r.id,r.role,r.related_ids.join(", "),r.note]));
        if(data.raw_diagnostics?.length) {
            const details=add("details", "");add("summary","تشخيص مؤقت للردود الخام (بيانات اختبار فقط)",details);
            data.raw_diagnostics.forEach(r=>{add("p",`${r.stage} / ${r.attempt} / ${r.reason}`,details);const pre=add("pre",r.raw,details);pre.style.whiteSpace="pre-wrap";});
        }
    }
    if(data.longdoc_map) {
        const details=data.longdoc_map||{};
        add("h4","تغطية معالجة المستند الطويل — ليست شهادة باكتمال الاستخلاص");
        add("p",`المقاطع: ${details.chunks_completed||0} تمت معالجتها من ${details.chunks_total||0}؛ فشل ${details.chunks_failed||0}؛ الوقائع/الدفوع المرشحة: ${details.events||0}؛ المربوطة بمسائل الفحص: ${details.issues_covered_events||0}.`);
        table("المعلومات المستخرجة آليًا — يلزم مقابلة الأصل",["المعرف","النوع","موجز غير معتمد","المصدر والصفحة والمقطع"],
              (data.extraction_rows||[]).map(r=>[r.id,r.kind,r.summary,`${r.source} — صفحة ${r.page ?? "غير محددة"} — ${r.chunk_id}`]));
        table("تواريخ النص الأصلي التي لم تربط بإجراء — راجع سياق كل تاريخ",["التاريخ","العبارة المحيطة به","المصدر والصفحة"],
              (data.source_date_rows||[]).map(r=>[r.date,(r.excerpts||[]).join("\n"),`${r.source} — صفحة ${r.page ?? "غير محددة"}`]));
        table("المقاطع التي فشلت أو لم تقدم معلومات",["المقطع","الصفحة","نوع الخلل"],
              (data.longdoc_failures||[]).map(r=>[r.chunk_id||r.stage||"—",r.page??"—",r.reason||"—"]));
        table("ملاحظات التحقق من المصدر",["المقطع أو المستند","الصفحة","الملاحظة"],
              [...(data.source_review_flags||[]), ...(data.coverage_audit_issues||[])]
                  .map(r=>[r.source||r.chunk_id||"—",r.page??"—",r.code]));
    }
    if((data.numeric_checks||[]).length){
        const ns=data.numeric_check_summary||{};
        add("h4",`أرقام وتواريخ ومبالغ تحتاج تأكيدك (${ns.pending_check??0} من ${ns.total??0} لم تؤكد بعد)`);
        add("p","كل رقم مقروء بالـ OCR يبقى «يحتاج فحصًا» حتى تؤكده من صورة الصفحة. اكتب القيمة كما تراها ثم اضغط تأكيد.");
        const box=add("div","");
        data.numeric_checks.forEach(it=>{
            const row=add("div","",box);row.className="numeric-check-row";
            const info=add("span",`صفحة ${it.page}: ${it.used}  (قراءة OCR: ${it.first_read} | قراءة ثانية: ${it.second_read||"—"} | ${it.reason})  `,row);
            const inp=document.createElement("input");inp.type="text";inp.maxLength=60;inp.dir="ltr";inp.value=it.confirmed_value||it.used||"";inp.setAttribute("aria-label","القيمة المؤكدة");row.appendChild(inp);
            const btn=document.createElement("button");btn.type="button";btn.textContent=it.confirmed?"مؤكد ✓":"تأكيد";row.appendChild(btn);
            btn.addEventListener("click",async()=>{
                const r=await fetch("/api/numeric-checks/confirm",{method:"POST",headers:{"Content-Type":"application/json"},
                    body:JSON.stringify({sha256:data.numeric_source_sha256,id:it.id,page:it.page,value:inp.value})});
                btn.textContent=r.ok?"مؤكد ✓":"تعذر التأكيد";
            });
        });
    }
    table("مسائل الفحص المترابطة — مقترحات للتحقق",["المسألة ومقاطعها","لفظ ملف القضية حرفيًا ومصدره","الإجراء المطلوب فحصه","الأدلة والدفوع المحتملة","المراجع المرشحة ومصدر الربط"],(data.issue_rows||[]).map(r=>[r.heading+"\n"+r.evidence_ids.join(", "),(r.source_quotes||[]).map(q=>`«${q.quote}» — ${q.source}، صفحة ${q.page??"غير محددة"}`).join("\n"),r.procedural,r.review+"\n"+r.counterpoint,r.reference_ids.join(", ")+"\n"+r.origin]));
    table("المراجع المسترجعة (ليست معتمدة تلقائيًا)",["المعرف والمرجع","موضع النص وحالته","النص المسترجع"],(data.reference_rows||[]).map(r=>[r.id+" — "+r.title,r.locator+"\n"+r.status,r.text]));
    add("h4","النموذج الاسترشادي المرشح");add("p",data.template_candidate||"لا يوجد نموذج مطابق.");
    add("h4","التنبيهات وحدود الفحص");const ul=add("ul","");(data.review_notes||[]).forEach(x=>add("li",x,ul));
    document.getElementById("inspection-phase2-details").hidden=false;
}

// زر مسح حقول الفحص
const inspClearBtn = document.getElementById("inspection-clear-btn");
if (inspClearBtn) {
    inspClearBtn.addEventListener("click", () => {
        if (document.getElementById("run-analysis-btn")?.disabled) { alert("انتظر انتهاء الفحص الجاري قبل المسح."); return; }
        resetInspectionLedger();
        document.getElementById("inspection-progress").hidden=true;
        document.getElementById("save-insp-memo-btn").disabled=true;
        document.getElementById("final-memo-editor").value="";
        for(const id of ["procedural-analysis-output","substantive-analysis-output","observations-output","extracted-doc-preview"]) document.getElementById(id).textContent="لم يتم إجراء التحليل بعد.";
        document.getElementById("insp-ref-no").value = "";
        document.getElementById("insp-title").value = "";
        const incDateEl = document.getElementById("insp-incident-date");
        if (incDateEl) incDateEl.value = "";
        document.getElementById("insp-raw-text").value = "";
        if (inspFileInput) inspFileInput.value = "";
        resetPdfReview();
        if (selectedFileBadge) selectedFileBadge.textContent = "لم يتم اختيار ملف بعد";
        switchInspectionTab("tab-deposit");
    });
}

// تشغيل الفحص والتحليل
const runAnalysisBtn = document.getElementById("run-analysis-btn");
if (runAnalysisBtn) {
    runAnalysisBtn.addEventListener("click", async () => {
        const inspectionType = document.getElementById("branch-select").value;
        const refNo = document.getElementById("insp-ref-no").value.trim();
        const title = document.getElementById("insp-title").value.trim();
        const incidentDate = document.getElementById("insp-incident-date")?.value || "";
        const rawText = document.getElementById("insp-raw-text").value.trim();
        const file = inspFileInput?.files?.[0];

        if (!rawText && !file) {
            alert("يرجى إيداع ملف الشكوى/القضية أو كتابة الوقائع أولاً.");
            return;
        }
        if(file && /\.pdf$/i.test(file.name)){
            if(!pdfReviewState||pdfReviewState.fileName!==file.name){alert("أكمل فحص PDF المحلي أولاً حتى تظهر الصفحات المرشحة وقرارات المراجعة.");return;}
            const pending=(pdfReviewState.candidates||[]).filter(row=>!pdfReviewState.decisions[row.page]);
            if(pending.length){
                const blocker=document.getElementById("inspection-run-blocker");
                if(blocker){
                    blocker.replaceChildren();
                    const head=document.createElement("strong");
                    head.textContent=`لم يبدأ الفحص: بقيت ${pending.length} صفحة بلا قرار (${pending.map(x=>x.page).join("، ")}).`;
                    const body=document.createElement("p");
                    body.textContent="الفحص لا يبدأ على مصدر نصف مقروء. في لوحة «معالجة الصفحات المتعثرة» أعلى الصفحة: اعرض كل صفحة، وطابق النص بالصورة واعتمده، أو استبعدها صراحةً إن كانت غير مقروءة.";
                    const go=document.createElement("button");
                    go.type="button";go.className="btn-primary-action";go.textContent=`افتح الصفحة ${pending[0].page}`;
                    go.addEventListener("click",()=>{pdfReviewPageSelect.value=String(pending[0].page);void loadPdfReviewPage(pending[0].page);});
                    blocker.append(head,body,go);blocker.hidden=false;
                    blocker.scrollIntoView({block:"center"});
                }
                pdfReviewMessage(`بقيت ${pending.length} صفحة بلا قرار: ${pending.map(x=>x.page).join("، ")}. اعتمد نصها أو استبعدها قبل بدء الفحص.`,"warning");
                pdfReviewPageSelect.value=String(pending[0].page);void loadPdfReviewPage(pending[0].page);
                return;
            }
        }
        const reviewedUploads=file&&!/\.pdf$/i.test(file.name)?getReviewedUploads(inspFileInput):[];
        if(reviewedUploads===null)return;

        runAnalysisBtn.disabled = true;
        document.getElementById("save-insp-memo-btn").disabled=true;
        resetInspectionLedger();
        document.getElementById("final-memo-editor").value = "";
        for (const id of ["procedural-analysis-output", "substantive-analysis-output", "observations-output", "extracted-doc-preview"]) {
            document.getElementById(id).textContent = "النتيجة قيد الإعداد؛ لم تُعتمد نتيجة بعد.";
        }
        runAnalysisBtn.textContent = "⏳ جاري فحص الأوراق وتحليلها وفق التعليمات القضائية...";

        const formData = new FormData();
        formData.append("inspection_type", inspectionType);
        formData.append("reference_no", refNo);
        formData.append("title", title);
        formData.append("incident_date", incidentDate);
        formData.append("raw_text", rawText);
        if (file) {
            formData.append("file", file);
            if(/\.pdf$/i.test(file.name))formData.append("pdf_review_session_id",pdfReviewState.sessionId);
            else {formData.append("reviewed_text",reviewedUploads[0]?.text||"");formData.append("review_confirmed","true");}
        }

        const jobId=crypto.randomUUID();
        const rawDiagnostic=document.getElementById("inspection-diagnostic-raw");
        const diagnostic=Boolean(rawDiagnostic?.checked);
        if(rawDiagnostic) rawDiagnostic.checked=false;
        if(diagnostic && (file || !confirm("أؤكد أن النص اصطناعي ولا يحتوي على بيانات قضائية أو شخصية حقيقية. هل تريد عرض الردود المرفوضة مؤقتًا؟"))) {
            runAnalysisBtn.disabled=false;runAnalysisBtn.textContent="بدء الفحص والتحليل";return;
        }
        formData.append("job_id",jobId);formData.append("diagnostic_raw",String(diagnostic));
        const panel=document.getElementById("inspection-progress"),bar=document.getElementById("inspection-progress-bar"),label=document.getElementById("inspection-progress-label");
        panel.hidden=false;bar.value=0;label.textContent="بدء الفحص";
        const controller=new AbortController();
        async function followProgress(){
            try {
                let res;
                // POST may still be parsing the document; wait for its progress entry.
                while(!controller.signal.aborted){
                    res=await fetch(`/api/inspections/progress/${jobId}`,{signal:controller.signal});
                    if(res.ok)break;if(res.status!==404)return;
                    await new Promise(r=>setTimeout(r,600));
                }
                if(!res?.ok)return;
                const reader=res.body.getReader(),decoder=new TextDecoder();let buffer="";
                while(true){const {done,value}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let pos;
                    while((pos=buffer.indexOf("\n\n"))>=0){const event=buffer.slice(0,pos);buffer=buffer.slice(pos+2);if(!event.startsWith("data: "))continue;
                        const state=JSON.parse(event.slice(6));bar.value=state.completed;bar.max=state.total;label.textContent=`${state.stage} — ${state.completed}/${state.total} مرحلة معالجة`;
                    }
                }
            }catch(e){if(!controller.signal.aborted)label.textContent="تعذر متابعة التقدم؛ طلب الفحص مستقل.";}
        }
        try {
            const pending=fetch("/api/inspections/analyze", {
                method: "POST",
                body: formData
            });
            void followProgress();
            const response=await pending;
            const data = await response.json();

            if (!response.ok) {
                label.textContent="توقف الفحص؛ لم تكتمل المعالجة.";
                alert(apiError(data) || "حدث خطأ أثناء الفحص.");
                return;
            }

            if (data.temporal_alerts) {
                showInspectionNotice("تنبيه السريان الزمني", data.temporal_alerts, "warning");
            }
            if (data.input_truncated) {
                showInspectionNotice("تنبيه: النص أطول من سعة التحليل المحلي", "تمت قراءة جزء من الأوراق فقط؛ لا تعتمد المآخذ أو النتيجة قبل تحليل بقية الملف.", "warning");
            }

            // تعبئة التبويبات بالنتائج
            document.getElementById("extracted-doc-preview").textContent = data.extracted_text;
            document.getElementById("procedural-analysis-output").textContent = data.procedural;
            document.getElementById("substantive-analysis-output").textContent = data.substantive;
            document.getElementById("observations-output").textContent = data.observations;
            document.getElementById("final-memo-editor").value = data.draft_memo;
            window.__lastInspection = data;
            showTabBanner("analysis-empty-banner", false);
            showTabBanner("preview-empty-banner", false);
            showTabBanner("draft-empty-banner", false);
            const blockerEl = document.getElementById("inspection-run-blocker");
            if (blockerEl) blockerEl.hidden = true;
            if(data.reference_no){window.__lastCaseRef=data.reference_no;try{localStorage.setItem("jias_assistant_case",data.reference_no);}catch(e){}}
            renderInspectionLedger(data);
            bar.value=bar.max;label.textContent=data.draft_ready?"انتهت المعالجة؛ المسودة للمراجعة":"انتهت المعالجة مع نواقص؛ راجع البيان الفني";
            document.getElementById("save-insp-memo-btn").disabled=!data.draft_ready;
            if (data.analysis_status === "preliminary") {
                showInspectionNotice("النتائج تجريبية للمراجعة فقط", "راجع البيان الفني وحدود الفحص قبل أي استخدام.", "");
            }

            // الانتقال تلقائياً لتبويب التحليل الموضوعي والإجرائي
            switchInspectionTab("tab-analysis");
        } catch (err) {
            alert("تعذر الاتصال بالسيرفر.");
        } finally {
            controller.abort();
            runAnalysisBtn.disabled = false;
            runAnalysisBtn.textContent = "⚙️ بدء الفحص والتحليل وفق التعليمات القضائية";
        }
    });
}

// اعتماد وحفظ المذكرة المعدلة في المنظومة (لتظهر في البحث والملفات المحفوظة)
const saveInspMemoBtn = document.getElementById("save-insp-memo-btn");
if (saveInspMemoBtn) {
    saveInspMemoBtn.addEventListener("click", async () => {
        const branch = document.getElementById("branch-select").value;
        const refNo = document.getElementById("insp-ref-no").value.trim();
        const title = document.getElementById("insp-title").value.trim() || `مذكرة ${branch}`;
        const finalContent = document.getElementById("final-memo-editor").value.trim();

        if (!finalContent) {
            alert("لا يوجد محتوى مذكرة لحفظه.");
            return;
        }

        const res = await fetch("/api/items", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                category: "مسودة فحص تجريبية",
                reference_no: refNo,
                title: title,
                branch: branch,
                content: finalContent
            })
        });

        if (!res.ok) {
            showApiError(res);
        } else if (res.ok) {
            let recordNote = "";
            const lastResult = window.__lastInspection;
            if (lastResult) {
                try {
                    const recordRes = await fetch("/api/inspections/records", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            reference_no: refNo,
                            title: title,
                            inspection_type: branch,
                            source_name: lastResult.source_name || lastResult.pdf_review_summary?.source || "",
                            result: Object.assign({}, lastResult, { draft_memo: finalContent })
                        })
                    });
                    recordNote = recordRes.ok
                        ? "\nحُفظ الفحص بكامل تبويباته في «الفحوص المحفوظة»."
                        : "\nلكن تعذر حفظ نسخة الفحص الكاملة؛ المسودة محفوظة في ملفات العمل.";
                } catch (e) {
                    recordNote = "\nلكن تعذر حفظ نسخة الفحص الكاملة؛ المسودة محفوظة في ملفات العمل.";
                }
            }
            alert("تم حفظ مسودة الفحص التجريبية؛ ليست اعتمادًا قضائيًا." + recordNote);
            if (typeof loadAllSavedFiles === "function") loadAllSavedFiles();
            if (typeof loadInspectionRecords === "function") loadInspectionRecords();
        }
    });
}

// تصدير المذكرة المعدلة إلى ملف Word
const exportWordBtn = document.getElementById("export-word-btn");
if (exportWordBtn) {
    exportWordBtn.addEventListener("click", async () => {
        const title = document.getElementById("insp-title").value.trim() || "مذكرة_فحص_قضائي";
        const content = document.getElementById("final-memo-editor").value;

        const formData = new FormData();
        formData.append("title", title);
        formData.append("content", content);
        const imageInput = document.getElementById("export-word-images");
        if (imageInput && imageInput.files) {
            Array.from(imageInput.files).forEach(file => formData.append("images", file));
        }

        const res = await fetch("/api/inspections/export-docx", {
            method: "POST",
            body: formData
        });
        if (!res.ok) {
            alert("تعذر تصدير ملف Word.");
            return;
        }
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = safeName(`${title}.docx`);
        a.click();
        setTimeout(() => window.URL.revokeObjectURL(url), 1500);
    });
}


// زر «مراجعة المشروع بالذكاء الاصطناعي»: ملاحظات قبل الاعتماد (فحوص كود + نموذج محلي إن وُجد)
(function(){
    const btn=document.getElementById("project-review-btn"), out=document.getElementById("project-review-output");
    if(!btn||!out) return;
    btn.addEventListener("click",async()=>{
        const base=window.__lastInspection;
        if(!base){alert("شغّل الفحص أولًا ثم راجع المشروع.");return;}
        const result=Object.assign({},base,{draft_memo:document.getElementById("final-memo-editor").value});
        btn.disabled=true;out.textContent="جارٍ مراجعة المشروع محليًا...";
        try{
            const r=await fetch("/api/project-review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({result,use_ai:true})});
            const rep=await r.json();
            if(!r.ok){out.textContent=rep.detail||"تعذرت المراجعة.";return;}
            out.textContent="";
            const mk=(t,x,par=out)=>{const e=document.createElement(t);e.textContent=x;par.appendChild(e);return e;};
            mk("h4",`ملاحظات المراجعة: ${rep.total} ملاحظة (${rep.high} عالية)`);
            mk("p",rep.notice);
            mk("p","طبقة النموذج المحلي: "+(rep.ai.ran?`عملت (${rep.ai.kept} مقبولة، ${rep.ai.dropped_unverifiable} مرفوضة لعدم وجود اقتباسها)`:"لم تعمل: "+rep.ai.reason));
            const sum=mk("ul","");Object.entries(rep.by_category).forEach(([c,v])=>mk("li",`${c}: ${v.count?v.count+" ملاحظة":"لا ملاحظات من الفحوص"}${v.high?` (${v.high} عالية)`:""}`,sum));
            rep.notes.forEach(n=>{const d=mk("div","");d.className="project-review-note";mk("strong",`[${n.severity}] ${n.category}: `,d);mk("span",n.note,d);if(n.excerpt){mk("blockquote",n.excerpt,d);}});
        }catch(e){out.textContent="تعذر الاتصال بالمحرك المحلي.";}
        finally{btn.disabled=false;}
    });
})();

// الذاكرة الصياغية المحلية (أسلوب فقط): حفظ/تطبيق/اقتراح من تعديلات المستخدم
(function(){
    const panel=document.getElementById("drafting-memory-panel"); if(!panel) return;
    const $=id=>document.getElementById(id), msg=$("dm-message"), list=$("dm-list"), sug=$("dm-suggestions");
    const mk=(t,x,par)=>{const e=document.createElement(t);e.textContent=x;par.appendChild(e);return e;};
    const src=()=>(window.__lastInspection&&window.__lastInspection.extracted_text)||"";
    async function call(path,method,body){
        const r=await fetch(path,{method,headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});
        const d=await r.json().catch(()=>({})); return {ok:r.ok,status:r.status,d};
    }
    async function refresh(){
        const {ok,d}=await call("/api/drafting-memory","GET"); list.textContent=""; if(!ok) return;
        if(!d.rules.length){mk("p","لا توجد تفضيلات محفوظة بعد.",list);return;}
        d.rules.forEach(r=>{
            const row=mk("div","",list);
            mk("span",(r.kind==="replace"?`«${r.before}» ← «${r.after}»`:r.note)+(r.enabled?"  ":"  (موقوفة)  "),row);
            const t=mk("button",r.enabled?"إيقاف":"تشغيل",row); t.type="button";
            t.onclick=async()=>{await call(`/api/drafting-memory/${r.id}/toggle`,"POST",{enabled:!r.enabled});refresh();};
            const x=mk("button","حذف",row); x.type="button";
            x.onclick=async()=>{await call(`/api/drafting-memory/${r.id}`,"DELETE");refresh();};
        });
    }
    async function save(body){
        let res=await call("/api/drafting-memory","POST",Object.assign({source_text:src()},body));
        if(res.status===409 && confirm(res.d.detail||"أكد أن العبارة عامة.")) res=await call("/api/drafting-memory","POST",Object.assign({source_text:src(),confirm_general:true},body));
        msg.textContent=res.ok?"تم الحفظ.":(res.d.detail||"تعذر الحفظ."); if(res.ok) refresh();
        return res.ok;
    }
    $("dm-add-replace").onclick=async()=>{if(await save({kind:"replace",before:$("dm-before").value,after:$("dm-after").value})){$("dm-before").value="";$("dm-after").value="";}};
    $("dm-add-style").onclick=async()=>{if(await save({kind:"style",note:$("dm-style").value})) $("dm-style").value="";};
    $("dm-apply").onclick=async()=>{
        const ed=$("final-memo-editor"); const {ok,d}=await call("/api/drafting-memory/apply","POST",{text:ed.value});
        if(!ok){msg.textContent=d.detail||"تعذر التطبيق.";return;}
        ed.value=d.text; msg.textContent=d.applied.length?("طُبّق: "+d.applied.map(a=>`«${a.before}» ← «${a.after}» ×${a.count}`).join("، ")):"لا توجد عبارات مطابقة في المسودة.";
    };
    $("dm-suggest").onclick=async()=>{
        const orig=(window.__lastInspection&&window.__lastInspection.draft_memo)||"";
        const {ok,d}=await call("/api/drafting-memory/suggest","POST",{original:orig,edited:$("final-memo-editor").value,source_text:src()});
        sug.textContent=""; if(!ok){msg.textContent=d.detail||"تعذر الاقتراح.";return;}
        msg.textContent=`${d.suggestions.length} اقتراح. استُبعد ${d.rejected_private_or_long} تعديلًا لأنه طويل أو فيه أرقام أو أسماء.`;
        d.suggestions.forEach(s=>{
            const row=mk("div","",sug); mk("span",`«${s.before}» ← «${s.after}»  `,row);
            const b=mk("button","احفظ هذا التصحيح",row); b.type="button";
            b.onclick=async()=>{if(await save({kind:"replace",before:s.before,after:s.after})) row.remove();};
        });
    };
    panel.addEventListener("toggle",()=>{if(panel.open) refresh();});
})();

document.getElementById("pdf-review-approve-green")?.addEventListener("click",async()=>{
    if(!pdfReviewState)return;
    try{
        const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/approve-green`,{method:"POST"});
        const data=await res.json();
        if(!res.ok)throw new Error(data.detail||"تعذر الاعتماد التلقائي.");
        for(const page of data.approved||[]){const text=pdfReviewState.ocrResults?.[page]?.text||"";pdfReviewState.decisions[page]={decision:"approved",text};}
        renderPdfReviewCandidates();updateApproveGreenButton();
        if(data.kept_for_review?.length){pdfReviewMessage(`بقيت الصفحات ${data.kept_for_review.join("، ")} للمراجعة: فيها خانات معلّمة بعلامة «؟» لا يعتمدها الاعتماد الجماعي، افتح كل صفحة وصحّح خاناتها أو تجاوزها بعد المراجعة.`,"warning");return;}
        pdfReviewMessage(data.count?`اعتُمدت ${data.count} صفحة خضراء تلقائيًا (قراءة واثقة بلا جداول وبلا أرقام مختلفة). الصفحات الصفراء والحمراء باقية لمراجعة يدوية.`:"لا توجد صفحات خضراء جاهزة حاليًا.",data.count?"success":"warning");
    }catch(err){pdfReviewMessage(err.message||"تعذر الاعتماد التلقائي.","error");}
});
document.getElementById("pdf-review-approve-yellow")?.addEventListener("click",async()=>{
    if(!pdfReviewState)return;
    const yellow=(pdfReviewState.candidates||[]).filter(r=>pdfReviewState.ocrResults?.[r.page]?.color==="yellow"&&!pdfReviewState.decisions[r.page]&&(pdfReviewState.ocrResults[r.page].text||"").trim());
    if(!yellow.length){pdfReviewMessage("لا توجد صفحات صفراء معروضة لاعتمادها.","warning");return;}
    if(!window.confirm(`ستعتمد الآن ${yellow.length} صفحة صفراء قرأها البرنامج وعرض نصها لك (فيها جدول أو أرقام اختلفت القراءتان فيها). نقرتك هذه هي مراجعتك واعتمادك للنص كما عُرض، وتبقى الصفحات الحمراء للمراجعة اليدوية. متابعة؟`))return;
    try{
        const res=await fetch(`/api/pdf-review/sessions/${encodeURIComponent(pdfReviewState.sessionId)}/approve-yellow`,{method:"POST"});
        const data=await res.json();
        if(!res.ok)throw new Error(data.detail||"تعذر الاعتماد الجماعي.");
        for(const page of data.approved||[]){const text=pdfReviewState.ocrResults?.[page]?.text||"";pdfReviewState.decisions[page]={decision:"approved",text};}
        renderPdfReviewCandidates();updateApproveGreenButton();
        if(data.kept_for_review?.length){pdfReviewMessage(`بقيت الصفحات ${data.kept_for_review.join("، ")} للمراجعة: فيها خانات معلّمة بعلامة «؟» لا يعتمدها الاعتماد الجماعي، افتح كل صفحة وصحّح خاناتها أو تجاوزها بعد المراجعة.`,"warning");return;}
        pdfReviewMessage(data.count?`اعتُمدت ${data.count} صفحة صفراء بمراجعتك ونقرتك. الصفحات الحمراء باقية للمراجعة اليدوية.`:"لا توجد صفحات صفراء بلا قرار.",data.count?"success":"warning");
    }catch(err){pdfReviewMessage(err.message||"تعذر الاعتماد الجماعي.","error");}
});
document.getElementById("pdf-review-auto-cancel")?.addEventListener("click",()=>{
    pdfAutoOcrCancelled=true;
});


// طباعة مسودة الفحص من داخل المنظومة
(function bindInspectionPrint(){
    const btn = document.getElementById("print-memo-btn");
    if (!btn) return;
    btn.addEventListener("click", () => {
        const editor = document.getElementById("final-memo-editor");
        const text = (editor ? editor.value : "").trim();
        if (!text) { alert("لا توجد مسودة بعد. نفّذ الفحص ثم اطبع المسودة."); return; }
        const title = (document.getElementById("insp-title") || {}).value || "مسودة فحص";
        let html = `<h1>${window.printEsc(title)}</h1>`;
        text.split("\n").forEach(line => { if (line.trim()) html += `<p>${window.printEsc(line)}</p>`; });
        window.printDocument(title, html);
    });
})();
