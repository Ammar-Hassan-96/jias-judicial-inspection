# -*- coding: utf-8 -*-
"""قياس نماذج Ollama على نصوص قانونية عربية تجريبية (ليست بيانات عميل).
Usage: python bench_models.py qwen2.5:3b qwen2.5:7b gemma3:4b
يتصل فقط بـ Ollama على هذا الجهاز. يقيس: السرعة (رمز/ثانية)، والذاكرة، ونسبة الاقتباس الحرفي الصحيح."""
import json, sys, time, urllib.request, re
URL = "http://127.0.0.1:11434"
TEXTS = [
 "المادة (5): يلتزم المقاول بتسليم الأعمال خلال ستين يومًا من تاريخ استلام الموقع، وفي حال التأخير تُخصم غرامة قدرها واحد في المئة عن كل أسبوع.",
 "دفع المدعى عليه بأن الدين سقط بالتقادم، وطلب رفض الدعوى مع إلزام المدعي بالمصروفات.",
 "تعاقد الطرفان بتاريخ 2024/03/10 على توريد مائة طن من الحديد بسعر ثابت للطن، ويُسدَّد الثمن على ثلاث دفعات متساوية.",
]
PROMPT = ('استخرج من النص التالي بندًا واحدًا مهمًا. أجب بصيغة JSON فقط: {"quote": "<اقتباس حرفي من النص>", "summary": "<ملخص قصير>"}\n\nالنص:\n')
def call(model, text):
    body = json.dumps({"model": model, "prompt": PROMPT + text, "stream": False, "format": "json",
                       "options": {"temperature": 0, "num_ctx": 2048}}).encode()
    req = urllib.request.Request(URL + "/api/generate", body, {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=900))
    return r, time.time() - t
def rss_mb(model):
    try:
        ps = json.load(urllib.request.urlopen(URL + "/api/ps", timeout=10))
        for m in ps.get("models", []):
            if m.get("name", "").startswith(model.split(":")[0]):
                return round(m.get("size", 0) / 1e6)
    except Exception:
        pass
    return None
for model in sys.argv[1:] or ["qwen2.5:3b"]:
    ok = n = 0; speeds = []
    for tx in TEXTS:
        try:
            r, dt = call(model, tx)
        except Exception as e:
            print(model, "فشل:", e); break
        n += 1
        try:
            q = json.loads(r["response"]).get("quote", "")
        except Exception:
            q = ""
        norm = lambda s: re.sub(r"\s+", " ", s).strip()
        if q and norm(q) in norm(tx): ok += 1
        if r.get("eval_count") and r.get("eval_duration"):
            speeds.append(r["eval_count"] / (r["eval_duration"] / 1e9))
    if n:
        print(f"{model}: اقتباس حرفي صحيح {ok}/{n} | السرعة {sum(speeds)/max(1,len(speeds)):.1f} رمز/ث | الذاكرة {rss_mb(model)} MB")
