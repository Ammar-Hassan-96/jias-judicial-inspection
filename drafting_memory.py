# -*- coding: utf-8 -*-
"""الذاكرة الصياغية المحلية: أسلوب وتصحيحات عبارات فقط.

- لا تُحفظ وقائع قضية ولا أسماء ولا أرقام ولا تواريخ (ترفضها check_entry).
- لا تدريب للنموذج: تُستعمل نصًا في تعليمات الصياغة وفي الاستبدال المباشر فقط.
"""
import re, difflib
import jias_verification_gate as gate

MAX_WORDS, MAX_CHARS, MAX_RULES_IN_PROMPT = 14, 200, 15
_DIGITS = re.compile(r"[0-9٠-٩۰-۹]")
_TITLE_NAME = re.compile(r"(?:السيد|السيدة|المهندس|المهندسة|الأستاذ|الاستاذ|الأستاذة|الدكتور|الدكتورة|الشيخ|الحاج)\s+[\u0621-\u064a]{3,}")
_LATIN = re.compile(r"[A-Za-z]{2,}|@|https?:|www\.")

def _words(t): return re.findall(r"[\u0621-\u064a]+", t or "")

def check_entry(text_a: str, text_b: str = "", source_text: str = ""):
    """Return (rejections, warnings). Rejections block saving; warnings need an explicit confirmation."""
    reject, warn = [], []
    for label, t in (("قبل", text_a), ("بعد", text_b)):
        t = t or ""
        if len(t) > MAX_CHARS or len(t.split()) > MAX_WORDS:
            reject.append(f"نص «{label}» أطول من المسموح ({MAX_WORDS} كلمة): الذاكرة لعبارات الأسلوب لا للفقرات.")
        if _DIGITS.search(t):
            reject.append(f"نص «{label}» فيه أرقام أو تواريخ: لا تُحفظ أرقام القضايا ولا التواريخ.")
        if "«" in t or "»" in t or '"' in t:
            reject.append(f"نص «{label}» فيه اقتباس بين علامات تنصيص: قد يكون كلام شاهد أو واقعة.")
        if _TITLE_NAME.search(t):
            reject.append(f"نص «{label}» فيه اسم شخص بعد لقب.")
        if _LATIN.search(t):
            reject.append(f"نص «{label}» فيه حروف لاتينية أو بريد أو رابط.")
    if source_text.strip():
        src = gate.normalize(source_text)
        for t in (text_a, text_b):
            w = [gate.normalize(x) for x in _words(t)]
            for i in range(len(w) - 2):
                if " ".join(w[i:i + 3]) in src:
                    warn.append("العبارة تتطابق حرفيًا (3 كلمات متتالية) مع نص القضية المفتوحة؛ تأكد أنها عبارة أسلوب عامة لا واقعة ولا اسم.")
                    return reject, list(dict.fromkeys(warn))
    return reject, list(dict.fromkeys(warn))

def apply_rules(text: str, rules):
    applied, out = [], text or ""
    for r in rules:
        if not r.get("enabled", True) or r.get("kind") != "replace" or not r.get("before"):
            continue
        n = out.count(r["before"])
        if n:
            out = out.replace(r["before"], r["after"])
            applied.append({"id": r["id"], "before": r["before"], "after": r["after"], "count": n})
    return out, applied

def prompt_text(rules) -> str:
    live = [r for r in rules if r.get("enabled", True)][:MAX_RULES_IN_PROMPT]
    if not live:
        return ""
    lines = []
    for r in live:
        if r["kind"] == "replace":
            lines.append(f"- استعمل «{r['after']}» بدل «{r['before']}».")
        else:
            lines.append("- " + r["note"])
    return ("\nتفضيلات صياغة اعتمدها المستخدم (أسلوب فقط؛ ليست وقائع ولا مصدرًا للمعلومات، ولا تنقل منها أي واقعة):\n"
            + "\n".join(lines))

def memory_flags(memo: str, rules):
    """Phrases the user corrected before that appear again in this memo."""
    return [r for r in rules if r.get("enabled", True) and r.get("kind") == "replace" and r.get("before") and r["before"] in (memo or "")]

def suggest_from_edit(original: str, edited: str, source_text: str = ""):
    """Word-level replacements between the generated draft and the user's edited version."""
    a, b = (original or "").split(), (edited or "").split()
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    good, rejected = [], 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "replace":
            continue
        before, after = " ".join(a[i1:i2]), " ".join(b[j1:j2])
        if not before or not after or (i2 - i1) > 8 or (j2 - j1) > 8:
            rejected += 1
            continue
        rej, warn = check_entry(before, after, source_text)
        if rej:
            rejected += 1
            continue
        good.append({"before": before, "after": after, "warnings": warn})
    return good[:20], rejected
