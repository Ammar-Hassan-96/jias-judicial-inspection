// البحث الصوتي المحلي: يسجّل في المتصفح نفسه ويرسل WAV إلى هذا الجهاز فقط.
// القاعدة: الصوت لا يعدّل شيئًا. يُعرض ما فُهم، ويُطلب التأكيد قبل أي إضافة أو تعديل.
(function () {
    const MAX_SECONDS = 30;
    let rec = null;

    function toast(msg) { window.jiasToast ? window.jiasToast(msg) : console.log(msg); }

    function encodeWav(samples, rate) {
        const buffer = new ArrayBuffer(44 + samples.length * 2);
        const view = new DataView(buffer);
        const str = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
        str(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE");
        str(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
        view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true);
        view.setUint16(34, 16, true); str(36, "data"); view.setUint32(40, samples.length * 2, true);
        let off = 44;
        for (let i = 0; i < samples.length; i++, off += 2) {
            const s = Math.max(-1, Math.min(1, samples[i]));
            view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
        }
        return new Blob([view], { type: "audio/wav" });
    }

    function b64(blob) {
        return new Promise((res, rej) => {
            const fr = new FileReader();
            fr.onload = () => res(String(fr.result).split(",")[1]);
            fr.onerror = rej;
            fr.readAsDataURL(blob);
        });
    }

    // أي ملف صوتي (m4a من الموبايل، mp3، ogg، wav): يُفكّ ويُحوَّل إلى WAV 16k أحادي في المتصفح،
    // فلا يحتاج الجهاز إلى ffmpeg، ويعمل المسار نفسه الذي يعمل به الميكروفون.
    async function fileToWav(file) {
        const buf = await file.arrayBuffer();
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const decoded = await ctx.decodeAudioData(buf);
        const rate = 16000;
        const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * rate), rate);
        const src = offline.createBufferSource();
        src.buffer = decoded; src.connect(offline.destination); src.start();
        const rendered = await offline.startRendering();
        await ctx.close();
        return b64(encodeWav(rendered.getChannelData(0), rate));
    }

    async function start(onDone, onState, maxSeconds) {
        if (rec) return;
        let stream;
        try {
            stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
        } catch (e) { toast("المتصفح لم يسمح باستخدام الميكروفون."); return; }
        const ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
        const src = ctx.createMediaStreamSource(stream);
        const proc = ctx.createScriptProcessor(4096, 1, 1);
        const chunks = [];
        proc.onaudioprocess = (e) => { if (rec) chunks.push(new Float32Array(e.inputBuffer.getChannelData(0))); };
        src.connect(proc); proc.connect(ctx.destination);
        rec = { ctx, proc, src, stream, chunks, started: Date.now() };
        onState && onState(true);
        // حد المدة يأتي من المستدعي: البحث الصوتي 30 ثانية، والإملاء 60 (جملة كاملة).
        const limit = Math.max(5, Math.min(120, Number(maxSeconds) || MAX_SECONDS));
        rec.timer = setTimeout(() => stop(onDone, onState), limit * 1000);
    }

    async function stop(onDone, onState) {
        if (!rec) return;
        const { ctx, proc, src, stream, chunks, timer } = rec;
        clearTimeout(timer); rec = null;
        try { proc.disconnect(); src.disconnect(); stream.getTracks().forEach(t => t.stop()); await ctx.close(); } catch (e) {}
        onState && onState(false);
        const total = chunks.reduce((n, c) => n + c.length, 0);
        if (total < 4000) { toast("التسجيل قصير جدًا."); return; }
        const merged = new Float32Array(total);
        let off = 0;
        chunks.forEach(c => { merged.set(c, off); off += c.length; });
        const blob = encodeWav(merged, 16000);
        onDone && onDone(await b64(blob));
    }

    async function sendAudio(audioB64, show, ask) {
        show("جارٍ التفريغ على هذا الجهاز...");
        try {
            const r = await fetch("/api/voice/transcribe", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ audio: audioB64 }) });
            const d = await r.json();
            if (!r.ok) { show(d.detail || "تعذر تفريغ التسجيل."); return; }
            show(d.describe + " — " + d.seconds + "ث");
            const p = d.parsed || {};
            if (p.action === "search" || p.action === "open" || p.action === "ask") {
                ask(p.action === "ask" ? (d.transcript || "") : (p.query || d.transcript || ""), p);
            } else if (p.needs_confirm) {
                confirmSheet(p, d.transcript, show, ask);
            }
        } catch (e) { show("تعذر الاتصال بمحرك الصوت المحلي."); }
    }

    // أي إضافة أو تعديل: يُعرض النص كما فُهم، ويُعدّل قبل التنفيذ، ولا يُحفظ شيء تلقائيًا.
    function confirmSheet(parsed, transcript, show, ask) {
        const box = document.createElement("div");
        box.className = "voice-confirm";
        box.style.cssText = "border:1px solid #f0c36d;background:#fffaf0;border-radius:10px;padding:8px;margin:6px 0;font-size:.9em";
        const head = document.createElement("div");
        head.textContent = "فهمت: " + (parsed.label_ar || "") + " — راجع النص قبل أي تنفيذ:";
        head.style.fontWeight = "bold";
        const ta = document.createElement("textarea");
        ta.value = parsed.query || transcript || "";
        ta.style.cssText = "width:100%;min-height:56px;margin:4px 0;box-sizing:border-box";
        const row = document.createElement("div");
        const go = document.createElement("button"); go.type = "button"; go.textContent = "نفّذ بعد المراجعة";
        const no = document.createElement("button"); no.type = "button"; no.textContent = "إلغاء";
        no.style.marginInlineStart = "6px";
        const note = document.createElement("div");
        note.style.cssText = "font-size:.8em;color:#8a6d1a;margin-top:4px";
        note.textContent = "لن يُحفظ شيء من الصوت نفسه. التنفيذ يفتح الحقل المطلوب بالنص المصحح لتراجعه وتحفظه بنفسك.";
        go.onclick = () => { box.remove(); ask(ta.value.trim(), parsed, true); };
        no.onclick = () => { box.remove(); show("أُلغي."); };
        row.appendChild(go); row.appendChild(no);
        box.appendChild(head); box.appendChild(ta); box.appendChild(row); box.appendChild(note);
        const out = document.getElementById("jias-assistant-output");
        (out || document.body).prepend(box);
    }

    window.jiasVoice = { start, stop, sendAudio, isRecording: () => !!rec };

    // زر الميكروفون داخل لوحة المساعد
    function build() {
        const panel = document.getElementById("jias-assistant-panel");
        const input = document.getElementById("jias-assistant-input");
        if (!panel || !input || document.getElementById("jias-voice-btn")) return;

        const status = document.createElement("p");
        status.id = "jias-voice-status";
        status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
        status.style.cssText = "font-size:.8em;margin:2px 0;color:#555";
        const show = (m) => { status.textContent = m; };

        const mic = document.createElement("button");
        mic.id = "jias-voice-btn"; mic.type = "button"; mic.textContent = "اسأل بصوتك";
        mic.style.cssText = "margin:0 4px 6px 0;padding:8px 12px;border-radius:10px;border:1px solid #0f766e;background:#fff;color:#0f766e;font:inherit;cursor:pointer";

        const pick = document.createElement("button");
        pick.id = "jias-voice-file"; pick.type = "button"; pick.textContent = "من ملف صوتي";
        pick.style.cssText = mic.style.cssText;
        const fileInput = document.createElement("input");
        fileInput.type = "file"; fileInput.accept = "audio/*,.wav,.mp3,.m4a,.ogg,.webm,.aac";
        fileInput.hidden = true;

        input.parentNode.insertBefore(mic, input);
        input.parentNode.insertBefore(pick, input);
        input.parentNode.insertBefore(status, input);
        input.parentNode.appendChild(fileInput);

        const ask = (text, parsed, confirmed) => {
            if (!text) return;
            input.value = text;
            if (confirmed) {
                show("النص جاهز في الخانة — راجعه واحفظه بنفسك.");
                input.focus();
                return;
            }
            document.getElementById("jias-assistant-send")?.click();
        };

        let active = false;
        const paint = (on) => {
            active = on;
            mic.textContent = on ? "إيقاف وإرسال" : "اسأل بصوتك";
            mic.style.background = on ? "#0f766e" : "#fff";
            mic.style.color = on ? "#fff" : "#0f766e";
        };
        mic.onclick = async () => {
            if (!active) {
                await start((audio) => sendAudio(audio, show, ask), paint);
            } else {
                await stop((audio) => sendAudio(audio, show, ask), paint);
            }
        };
        pick.onclick = () => fileInput.click();
        fileInput.onchange = async () => {
            const f = fileInput.files && fileInput.files[0];
            if (!f) return;
            show("جارٍ قراءة الملف على هذا الجهاز...");
            try {
                const audio = await fileToWav(f);
                await sendAudio(audio, show, ask);
            } catch (e) {
                show("تعذر قراءة هذا الملف الصوتي. جرّب WAV أو MP3.");
            }
            fileInput.value = "";
        };

        // لا يظهر شيء حيًّا قبل أن يجيب المحرك أنه جاهز.
        // ثلاث حالات فقط: ok، أو locked (401: الخزنة مقفلة)، أو error (شبكة).
        // 401 لا تُعالَج بمؤقت: ننتظر تغيّر الجلسة فعلًا، وإلا صار الطلب حلقة بلا فائدة
        // تضرب سيرفر المستخدم عشرات المرات. وانقطاع الشبكة وحده له انتظار متضاعف.
        let stopped = false;
        function paintDisabled(reason) {
            [mic, pick].forEach(b => {
                b.disabled = true;
                b.style.opacity = ".5";
                b.style.cursor = "not-allowed";
                b.style.borderColor = "#9aa";
                b.style.color = "#667";
            });
            show(reason || "البحث الصوتي غير متاح على هذا الجهاز.");
        }
        function paintEnabled() {
            [mic, pick].forEach(b => {
                b.disabled = false;
                b.style.opacity = "";
                b.style.cursor = "pointer";
                b.style.borderColor = "#0f766e";
                b.style.color = "#0f766e";
            });
        }
        function refreshStatus() {
            return fetch("/api/voice/status")
                .then(r => r.json().then(d => ({ status: r.status, d })).catch(() => ({ status: r.status, d: {} })))
                .then(({ status, d }) => {
                    if (status === 401) return "locked";
                    if (status < 200 || status >= 300) return "error";
                    stopped = true;
                    if (d.available) {
                        // اسم المحرك والنموذج معًا: بدونه لا يمكن لأحد أن يعرف أي نموذج يعمل فعلًا.
                        paintEnabled(); show(d.engine ? "المحرك: " + d.engine : ""); return "ok";
                    }
                    paintDisabled(d.reason);
                    return "ok";
                })
                .catch(() => "error");
        }
        let tries = 0;          // محاولات الشبكة فقط، لا محاولات الجلسة
        let pending = null;     // طلب واحد في المرة: لا حلقات متوازية
        let armed = false;      // مشترك واحد مع تغيّر الجلسة
        function backoff() {
            if (stopped || tries >= 5) return;
            const wait = Math.min(30000, 2000 * Math.pow(2, tries));
            tries += 1;
            setTimeout(check, wait);
        }
        function armOnSession() {
            if (armed || typeof window.onSessionChange !== "function") return;
            armed = true;
            window.onSessionChange(function (token) {
                armed = false;
                if (!token || stopped) return;      // ما زالت مقفلة: ننتظر الفتح
                tries = 0;
                check();
            });
        }
        function check() {
            if (pending) return pending;
            pending = refreshStatus().then((state) => {
                pending = null;
                if (state === "locked") { armOnSession(); return false; }
                if (state === "error") { backoff(); return false; }
                return true;
            });
            return pending;
        }
        check();
        const panelBtn = document.getElementById("jias-assistant-btn");
        if (panelBtn) panelBtn.addEventListener("click", () => { if (!stopped) check(); });
    }
    document.addEventListener("DOMContentLoaded", build);
    setTimeout(build, 1500);
})();
