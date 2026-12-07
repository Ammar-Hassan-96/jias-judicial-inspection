// أزرار اختيار نموذج الذكاء الاصطناعي المحلي: إعادة الفحص التلقائي + اختيار يدوي. كل الاتصالات مع هذا الجهاز فقط.
(function () {
    const MODELS = [["qwen2.5:7b", "qwen2.5:7b (الأقوى، يحتاج جهازًا قويًا)"], ["qwen2.5:3b", "qwen2.5:3b (متوازن، مناسب لذاكرة 8 جيجا)"], ["qwen2.5:1.5b", "qwen2.5:1.5b (الأخف)"]];
    function build() {
        const host = document.getElementById("system-health-status");
        if (!host || document.getElementById("model-controls")) return;
        const box = document.createElement("div"); box.id = "model-controls"; box.className = "model-controls";
        box.innerHTML = '<h3>نموذج الذكاء الاصطناعي</h3><p id="model-controls-state" role="status" aria-live="polite">جارٍ قراءة الحالة…</p>' +
            '<div class="model-controls-row"><button type="button" id="model-recheck" class="btn-secondary-outline">إعادة فحص الجهاز واختيار النموذج تلقائيًا</button></div>' +
            '<div class="model-controls-row"><label for="model-pick">اختيار يدوي:</label><select id="model-pick">' +
            MODELS.map(([v, t]) => `<option value="${v}">${t}</option>`).join("") +
            '</select><button type="button" id="model-apply" class="btn-secondary-outline">اعتمد هذا النموذج</button></div>' +
            '<p class="model-controls-note">الفحص التلقائي قد يستغرق دقائق. الاختيار اليدوي يوقف التلقائي حتى تعيد الفحص. يعمل هذا الزر من شاشة الحاسوب نفسه فقط.</p>';
        host.parentNode.insertBefore(box, host.nextSibling);
        document.getElementById("model-recheck").addEventListener("click", () => act("/api/model/auto", null, "جارٍ فحص الجهاز وتجربة النماذج… قد يستغرق دقائق."));
        document.getElementById("model-apply").addEventListener("click", () => act("/api/model/override", { model: document.getElementById("model-pick").value }, "جارٍ الاعتماد…"));
        refresh();
    }
    async function refresh() {
        const el = document.getElementById("model-controls-state"); if (!el) return;
        try {
            const r = await fetch("/api/model/status"); const d = await r.json();
            if (!r.ok) throw new Error(d.detail || "");
            el.textContent = (d.engine_note ? d.engine_note + " " : "") +
                `النموذج الحالي: ${d.model} (${d.mode === "manual" ? "يدوي" : d.mode === "auto" ? "تلقائي" : "افتراضي"}). ${d.reason_ar || ""} | ذاكرة الجهاز: ${d.ram_gb} جيجا. الموصى به: ${d.recommended}.`;
            el.style.color = d.ollama_online && d.model_installed ? "" : "#a33";
            const sel = document.getElementById("model-pick"); if (sel && [...sel.options].some(o => o.value === d.model)) sel.value = d.model;
        } catch (e) { el.textContent = "تعذر قراءة حالة النموذج (افتح الخزنة أولًا)."; }
    }
    async function act(url, body, wait) {
        const el = document.getElementById("model-controls-state"); const btns = document.querySelectorAll("#model-controls button");
        btns.forEach(b => b.disabled = true); if (el) el.textContent = wait;
        try {
            const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
            const d = await r.json();
            if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "تعذر تنفيذ الطلب.");
            window.jiasToast && window.jiasToast("تم: النموذج الحالي " + d.model);
        } catch (e) { window.jiasToast && window.jiasToast("تعذر: " + (e.message || "فشل الطلب")); }
        btns.forEach(b => b.disabled = false); refresh();
        document.getElementById("refresh-system-status")?.click();
    }
    window.jiasModelControls = { build, refresh };
    document.addEventListener("DOMContentLoaded", build);
    document.addEventListener("click", (e) => { if (e.target && e.target.id === "refresh-system-status") setTimeout(refresh, 800); });
})();

// المساعد القضائي الموحد: زر عائم في كل الأقسام. للقراءة والاقتراح فقط، ومحلي بالكامل.
(function(){
    if(document.getElementById("jias-assistant-btn")) return;
    const CASE_KEY="jias_assistant_case";
    const mk=(t,x,par,id)=>{const e=document.createElement(t);if(x)e.textContent=x;if(id)e.id=id;if(par)par.appendChild(e);return e;};
    const btn=mk("button","المساعد",document.body,"jias-assistant-btn");btn.type="button";
    btn.style.cssText="position:fixed;bottom:16px;left:16px;z-index:9999;padding:10px 16px;border-radius:24px;border:0;background:#17404d;color:#fff;font:inherit;cursor:pointer";
    const box=mk("div","",document.body,"jias-assistant-panel");box.hidden=true;box.setAttribute("role","dialog");box.setAttribute("aria-label","المساعد القضائي");
    box.style.cssText="position:fixed;bottom:64px;left:16px;z-index:9999;width:min(460px,92vw);max-height:74vh;overflow:auto;background:#fff;color:#111;border:1px solid #9bb;border-radius:12px;padding:12px;box-shadow:0 4px 20px rgba(0,0,0,.25);direction:rtl";
    mk("strong","المساعد القضائي المحلي",box);
    mk("p","يقرأ الملف المفتوح ويقترح. لا يحفظ ولا يعتمد ولا يرسل شيئًا. كل جواب معه مصدره.",box).style.fontSize=".85em";
    const stateLine=mk("p","",box,"jias-assistant-state");stateLine.setAttribute("role","status");stateLine.setAttribute("aria-live","polite");stateLine.style.cssText="font-size:.8em;margin:4px 0;color:#555";
    const caseRow=mk("div","",box);caseRow.style.cssText="display:flex;gap:6px;align-items:center;margin:4px 0;font-size:.85em";
    mk("label","الملف:",caseRow).setAttribute("for","jias-assistant-case");
    const caseSelect=mk("select","",caseRow,"jias-assistant-case");caseSelect.style.cssText="flex:1;min-width:0";
    const caseReload=mk("button","تحديث",caseRow,"jias-assistant-case-reload");caseReload.type="button";
    const caseNote=mk("p","",box,"jias-assistant-case-note");caseNote.hidden=true;
    caseNote.style.cssText="font-size:.8em;margin:2px 0 6px;color:#8a6d1a";
    const input=mk("input","",box,"jias-assistant-input");input.type="text";input.maxLength=1500;input.placeholder="اكتب سؤالًا أو أمرًا بالعربية";input.style.cssText="width:100%;box-sizing:border-box;margin:6px 0";
    const send=mk("button","إرسال",box,"jias-assistant-send");send.type="button";
    const out=mk("div","",box,"jias-assistant-output");out.setAttribute("aria-live","polite");
    btn.addEventListener("click",()=>{box.hidden=!box.hidden;if(!box.hidden){refreshState();loadCases();input.focus();}});
    function section(){const s=[...document.querySelectorAll(".app-section")].find(e=>e.style.display!=="none");return s?s.id:"";}

    async function refreshState(){
        try{
            const r=await fetch("/api/model/status");const d=await r.json();
            if(!r.ok){stateLine.textContent="حالة المحرك المحلي غير معروفة الآن.";return;}
            if(!d.ollama_online){stateLine.textContent="المحرك المحلي غير مثبت على هذا الجهاز، فالمساعد يعرض مقاطع بحث فقط ولا يكتب جوابًا.";stateLine.style.color="#a33";}
            else if(!d.model_installed){stateLine.textContent="المحرك يعمل لكن النموذج غير مسطّب، فالمساعد يعرض مقاطع بحث فقط.";stateLine.style.color="#a33";}
            else{stateLine.textContent="المحرك المحلي جاهز ("+d.model+").";stateLine.style.color="#2a6";}
        }catch(e){stateLine.textContent="تعذر قراءة حالة المحرك المحلي.";}
    }

    async function loadCases(){
        const saved=localStorage.getItem(CASE_KEY)||window.__lastCaseRef||"";
        caseSelect.textContent="";
        const none=mk("option","بدون ملف محدد",caseSelect);none.value="";
        const seen=new Set();
        const addCase=(ref,title)=>{ref=(ref||"").trim();if(!ref||seen.has(ref))return;seen.add(ref);
            const o=mk("option",[ref,title].filter(Boolean).join(" — "),caseSelect);o.value=ref;};
        try{
            const r=await fetch("/api/inspections/records");const d=await r.json();
            (d.records||[]).forEach(rec=>addCase(rec.reference_no,rec.title));
        }catch(e){/* القائمة اختيارية */}
        // ملفات محفوظة في «ملفات العمل»: البحث فيها يعتمد على رقم الملف نفسه، لا على وجود فحص محفوظ.
        try{
            const r2=await fetch("/api/search?q=");const d2=await r2.json();
            (d2.results||[]).slice(0,300).forEach(item=>addCase(item.reference_no,item.title));
        }catch(e){/* اختياري */}
        caseNote.hidden=seen.size>0;
        caseNote.textContent=seen.size?"":"مفيش ملف محفوظ لسه. شغّل الفحص على الملف، وبعدين احفظ المسودة من شاشة الفحص، ويظهر الملف هنا. لحد ساعتها المساعد بيقرأ الملف المفتوح والمكتبة القانونية بس.";
        if(saved&&![...caseSelect.options].some(o=>o.value===saved)){
            const o=mk("option",saved+" (محفوظ)",caseSelect);o.value=saved;
        }
        if([...caseSelect.options].some(o=>o.value===saved))caseSelect.value=saved;else caseSelect.value="";
        applyCase(caseSelect.value);
    }

    function applyCase(ref){
        if(ref){window.__lastCaseRef=ref;localStorage.setItem(CASE_KEY,ref);}
        else{window.__lastCaseRef="";localStorage.removeItem(CASE_KEY);}
    }

    caseSelect.addEventListener("change",()=>applyCase(caseSelect.value));
    caseReload.addEventListener("click",loadCases);

    async function ask(){
        const q=input.value.trim();if(!q)return;
        send.disabled=true;out.textContent="جارٍ التفكير محليًا...";
        try{
            const ctx=window.__lastInspection||{};
            const ed=document.getElementById("final-memo-editor");
            const context=Object.assign({},ctx,ed&&ed.value?{draft_memo:ed.value}:{});
            const caseRef=caseSelect.value||window.__lastCaseRef||context.reference_no||context.case_ref||"";
            if(caseRef)context.case_ref=caseRef;
            const r=await fetch("/api/assistant",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:q,section:section(),context})});
            const d=await r.json();out.textContent="";
            if(!r.ok){mk("p",d.detail||"تعذر الجواب.",out);return;}
            if(d.kind==="search_only"){
                const head=mk("p","مقاطع بحث فقط، ليست جوابًا",out);
                head.style.cssText="font-weight:bold;color:#a33;margin:4px 0";
                if(d.model_note){const why=mk("p",d.model_note,out);why.style.cssText="font-size:.85em;color:#8a6d1a";}
            }else{
                mk("p",d.answer,out).style.fontWeight="bold";
                (d.quotes||[]).forEach(x=>{const b=mk("blockquote","«"+x+"»",out);b.style.margin="4px 0";});
                if(d.model_note)mk("p",d.model_note,out).style.fontSize=".8em";
            }
            (d.notes||[]).forEach(n=>{mk("p",n,out).style.cssText="font-size:.8em;color:#8a6d1a";});
            (d.sources||[]).forEach(s=>{const e=mk("div","",out);e.style.cssText="border-top:1px solid #ddd;padding:4px 0;font-size:.9em";mk("div","المصدر: "+s.source,e).style.color="#555";if(s.article)mk("div","الاستشهاد: "+s.article,e).style.color="#17404d";if(s.warning)mk("div","تنبيه: "+s.warning,e).style.color="#a33";mk("div",s.text,e);});
            if(d.kind==="proposal"&&d.proposed_text&&ed){
                const ok=mk("button","نفّذ التعديل في المسودة",out);ok.type="button";
                ok.onclick=()=>{ed.value=d.proposed_text;ok.disabled=true;ok.textContent="نُفّذ بموافقتك";};
            }
        }catch(e){out.textContent="تعذر الاتصال بالمحرك المحلي.";}
        finally{send.disabled=false;}
    }
    send.addEventListener("click",ask);
    input.addEventListener("keydown",e=>{if(e.key==="Enter")ask();});
})();
