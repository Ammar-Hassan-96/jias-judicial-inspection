# -*- coding: utf-8 -*-
"""اختيار نموذج الذكاء الاصطناعي المحلي تلقائيًا (محلي بالكامل، بلا إنترنت).
1) يقرأ ذاكرة الجهاز وكرت الرسومات  2) يرتّب النماذج المناسبة من الأقوى إلى الأخف
3) يجرّب كل نموذج بقياس سريع على نص تجريبي (سرعة، استقرار، اقتباس حرفي)
4) إن كان بطيئًا أو غير مستقر ينتقل تلقائيًا للأخف  5) يعيد الفحص إذا تغيّر الجهاز.
generate_fn(model, prompt) -> (response_text, tokens_per_second)  (تُمرَّر للاختبار بنماذج وهمية)."""
import json, os, re, time

# من الأقوى إلى الأخف. كل عنصر: (الاسم, أقل ذاكرة بالجيجا بدون كرت رسومات, أقل VRAM مع كرت)
LADDER = [("qwen2.5:7b", 12.0, 8.0), ("qwen2.5:3b", 6.0, 4.0), ("qwen2.5:1.5b", 0.0, 0.0)]
MIN_TOKENS_PER_SEC = 2.0     # أبطأ من هذا غير عملي للمراجعة
MIN_QUOTE_PASS = 2 / 3        # نسبة الاقتباس الحرفي الصحيح على النص التجريبي
SAMPLES = [
    "المادة (5): يلتزم المقاول بتسليم الأعمال خلال ستين يومًا من تاريخ استلام الموقع، وفي حال التأخير تُخصم غرامة قدرها واحد في المئة عن كل أسبوع.",
    "دفع المدعى عليه بأن الدين سقط بالتقادم، وطلب رفض الدعوى مع إلزام المدعي بالمصروفات.",
    "تعاقد الطرفان بتاريخ 2024/03/10 على توريد مائة طن من الحديد بسعر ثابت للطن، ويُسدَّد الثمن على ثلاث دفعات متساوية.",
]
PROMPT = 'استخرج من النص التالي بندًا واحدًا مهمًا. أجب بصيغة JSON فقط: {"quote": "<اقتباس حرفي من النص>", "summary": "<ملخص قصير>"}\n\nالنص:\n'


def fingerprint(ram_gb: float, gpu: dict) -> str:
    return f"ram={round(ram_gb)}|gpu={(gpu or {}).get('name','none')}|vram={round((gpu or {}).get('vram_gb',0))}"


def candidates(ram_gb: float, gpu: dict) -> list:
    vram = (gpu or {}).get("vram_gb", 0) or 0
    out = [m for m, need_ram, need_vram in LADDER
           if (need_vram > 0 and vram >= need_vram) or ram_gb >= need_ram]
    return out or [LADDER[-1][0]]


def _norm(s): return re.sub(r"\s+", " ", s or "").strip()


def benchmark(model, generate_fn) -> dict:
    ok = n = 0; speeds = []; error = None
    for text in SAMPLES:
        n += 1
        try:
            resp, tps = generate_fn(model, PROMPT + text)
            q = json.loads(resp).get("quote", "")
            if q and _norm(q) in _norm(text): ok += 1
            speeds.append(float(tps))
        except Exception as e:  # فشل أو انتهاء مهلة أو JSON تالف = عدم استقرار
            error = type(e).__name__; break
    speed = sum(speeds) / len(speeds) if speeds else 0.0
    return {"model": model, "speed": round(speed, 1), "quote_pass": ok, "quote_total": n, "error": error}


def judge(b) -> tuple:
    """(مقبول؟, سبب بالعربية)"""
    if b["error"]: return False, f"غير مستقر ({b['error']})"
    if b["speed"] < MIN_TOKENS_PER_SEC: return False, f"بطيء جدًا ({b['speed']} رمز/ثانية)"
    if b["quote_pass"] / max(1, b["quote_total"]) < MIN_QUOTE_PASS:
        return False, f"اقتباساته الحرفية ضعيفة ({b['quote_pass']} من {b['quote_total']})"
    return True, f"سريع بما يكفي ({b['speed']} رمز/ثانية) واقتباسه الحرفي سليم ({b['quote_pass']} من {b['quote_total']})"


def select(ram_gb, gpu, installed, generate_fn) -> dict:
    """يجرّب من الأقوى إلى الأخف. النموذج غير المثبّت يُتخطى مع ذكر الأمر لتثبيته."""
    tried, notes = [], []
    for m in candidates(ram_gb, gpu):
        if m not in installed:
            notes.append(f"{m}: غير مثبّت (للتثبيت مرة واحدة: ollama pull {m})"); continue
        b = benchmark(m, generate_fn); good, why = judge(b); b["why"] = why; tried.append(b)
        if good:
            skipped = [t for t in tried[:-1]]
            extra = ("؛ تم تخطي الأقوى: " + "، ".join(f"{t['model']} ({t['why']})" for t in skipped)) if skipped else ""
            return {"model": m, "mode": "auto", "fingerprint": fingerprint(ram_gb, gpu),
                    "reason_ar": f"اختير {m} لأنه {why}{extra}", "tried": tried, "notes": notes, "ts": time.time()}
        notes.append(f"{m}: {why}")
    if not tried:
        pool = [m for m, _, _ in reversed(LADDER) if m in installed]
        fb = pool[0] if pool else candidates(ram_gb, gpu)[-1]
        return {"model": fb, "mode": "auto", "fingerprint": fingerprint(ram_gb, gpu), "tried": [], "notes": notes, "ts": time.time(),
                "reason_ar": f"لا يوجد نموذج مثبّت مناسب لهذا الجهاز؛ استُخدم {fb} مؤقتًا بلا قياس. " + " | ".join(notes)}
    # لا نموذج صالح: أخف مثبّت إن وُجد، وإلا الأخف عمومًا
    pool = [m for m, _, _ in reversed(LADDER) if m in installed]
    fb = pool[0] if pool else LADDER[-1][0]
    return {"model": fb, "mode": "auto", "fingerprint": fingerprint(ram_gb, gpu), "tried": tried, "notes": notes,
            "reason_ar": f"لم ينجح أي نموذج في القياس؛ استُخدم الأخف المتاح ({fb}). التفاصيل: " + " | ".join(notes), "ts": time.time()}


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except Exception: return None


def save_state(path, st):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, path)


def needs_recheck(state, ram_gb, gpu, max_age_days=30) -> bool:
    if not state or state.get("mode") == "manual": return False if state else True
    if state.get("fingerprint") != fingerprint(ram_gb, gpu): return True
    return time.time() - state.get("ts", 0) > max_age_days * 86400


def manual(model: str) -> dict:
    return {"model": model, "mode": "manual", "ts": time.time(),
            "reason_ar": f"اختيار يدوي: {model}. الفحص التلقائي متوقف حتى تعيده."}


def ollama_generate(model, prompt, base="http://127.0.0.1:11434", timeout=300):
    import urllib.request
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0, "num_ctx": 2048}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request(base + "/api/generate", body,
                                         {"Content-Type": "application/json"}), timeout=timeout))
    return r["response"], r["eval_count"] / (r["eval_duration"] / 1e9)


def ollama_installed(base="http://127.0.0.1:11434") -> set:
    import urllib.request
    tags = json.load(urllib.request.urlopen(base + "/api/tags", timeout=3)).get("models", [])
    return {t.get("name", "") for t in tags}
