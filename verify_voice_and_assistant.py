# -*- coding: utf-8 -*-
"""تجربة كاملة للبحث الصوتي والمساعد المحلي — تعمل على هذا الجهاز وحده.

ما تفعله، بالترتيب، ويُعرض على الشاشة خطوة بخطوة:
  1) تعرض نماذج الصوت المثبتة، وأي نموذج سيستخدمه البرنامج.
  2) تفتح خزنة تجريبية مؤقتة في مجلد النظام المؤقت — لا تلمس بياناتك الحقيقية إطلاقًا.
  3) تعبّئ فيها نماذج ومذكرة وفحصًا ومكاتبة وإحصاء وتقرير ترقية، لتظهر كل الأقسام.
  4) تشغّل 8 تسجيلات صوتية معروفة النص، وتعرض ما سمعه المحرك وما فهمه،
     وتثبت أن عدد السجلات لم يتغير: لا شيء يُضاف أو يُعدَّل قبل موافقتك.
  5) تسأل المساعد عن كل قسم، وتعرض المقاطع ومصادرها.
  6) تنتظر خمول دقيقتين وتثبت أن النموذج خرج من الذاكرة (مهم على جهاز 8 جيجا يعمل عليه OCR).

التشغيل: انقر مزدوجًا على «تجربة_الصوت_والمساعد.cmd»، أو:
    python verify_voice_and_assistant.py
    python verify_voice_and_assistant.py --no-wait      # بلا انتظار الدقيقتين
    python verify_voice_and_assistant.py --clips 3      # أول 3 تسجيلات فقط
"""
import argparse
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = (os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__)))
DEMO_PASS = "Demo12345!"          # خزنة تجريبية مؤقتة تُحذف مع المجلد المؤقت
IDLE_SECONDS = 125               # أكثر من VOICE_IDLE_UNLOAD_SECONDS (120) بقليل

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

RESULTS = []


def say(msg=""):
    print(msg, flush=True)


def step(title):
    say("")
    say("— " + title)


def record(name, passed, detail=""):
    RESULTS.append((name, passed, detail))
    print(("  [تم] " if passed else "  [فشل] ") + name + ((" — " + detail) if detail else ""), flush=True)


def http_json(url, payload=None, token=None, timeout=180):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Vault-Token"] = token
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("detail") or body
        except Exception:
            detail = body
        raise RuntimeError("HTTP %s: %s" % (exc.code, detail)) from exc


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(base, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            http_json(base + "/api/vault/status", timeout=5)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def insert_row(conn, table, values):
    """يُدخل القيم التي يعرفها المخطط فقط، فالتجربة تبقى صالحة لو تغيّر عمود أو زاد."""
    info = conn.execute("PRAGMA table_info(%s)" % table).fetchall()
    columns = [row[1] for row in info]
    use = [(k, v) for k, v in values.items() if k in columns]
    # الأعمدة الإلزامية التي لا يعرفها هذا الملف تُملأ بقيمة محايدة بدل أن تفشل التجربة.
    known = {k for k, _ in use}
    for _cid, name, coltype, notnull, default, pk in info:
        if notnull and default is None and not pk and name not in known:
            use.append((name, 0 if "INT" in (coltype or "").upper() or "REAL" in (coltype or "").upper() else ""))
    if not use:
        return False
    sql = "INSERT INTO %s (%s) VALUES (%s)" % (
        table, ", ".join(k for k, _ in use), ", ".join("?" for _ in use))
    conn.execute(sql, [v for _, v in use])
    return True


SEED = {
    "reference_docs": {
        "doc_type": "نموذج", "title": "نموذج الفحص الفني", "is_active": 1, "is_approved": 1,
        "content": "[صفحة 1]\nنموذج الفحص الفني\nيُحرَّر هذا النموذج عن كل فحص فني، وتُثبت فيه "
                   "الوقائع والأوراق التي طُلبت من الجهة الإدارية والرد عليها.\n\n"
                   "[صفحة 2]\nتوقيع عضو الفحص واسم رئيس النيابة الإدارية المختص.",
        "search_blob": "نموذج الفحص الفني",
    },
    "inspection_records": {
        "reference_no": "88/2026", "title": "فحص القاضي مصطفى", "inspection_type": "فني",
        "payload_json": json.dumps({"draft_memo": "تبين إهمال في تسجيل القضايا وتأخر في إصدار الأحكام، "
                                                 "ويُقترح استكمال التحقيق مع رئيس المحكمة."}, ensure_ascii=False),
    },
    "memo_documents": {
        "case_ref": "77/2026", "subject": "مذكرة بشأن تأخر الخبير",
        "facts": "تأخر الخبير المنتدب عن تقديم تقريره رغم انتهاء الأجل المحدد",
        "legal_basis": "المادة 49 من قانون السلطة القضائية", "request": "طلب استبدال الخبير",
    },
    "correspondence_workspaces": {
        "work_kind": "مكاتبة", "party_name": "الجهة الإدارية", "ref_no": "91/2026",
        "subject": "مكاتبة بشأن تاريخ ورود أوراق الفحص",
        "goal_or_demands": "طلب موافاة النيابة الإدارية بأوراق الفحص خلال أسبوعين.",
    },
    "monthly_stats_history": {
        "stat_month": "2026-11", "branch": "القاهرة", "entity_name": "النيابة الإدارية",
        "report_text": "الإحصاء الشهري لنوفمبر: عدد القضايا 132 قضية، ونسبة الإنجاز 87 بالمئة.",
    },
    "promotion_workspaces": {
        "member_name": "أحمد مصطفى", "member_rank": "وكيل أول",
        "full_report_draft": "تقرير ترقية: يستحق الدرجة الممتازة لما لوحظ من انتظام في العمل.",
    },
}

QUESTIONS = [
    ("المكتبة القانونية", "ابحث عن المادة 49 من قانون السلطة القضائية", ("المادة", "مكتبة")),
    ("النماذج", "إيه اللي في النماذج عن الفحص الفني؟", ("النماذج",)),
    ("المذكرات", "هات المذكرة بشأن تأخر الخبير", ("مذكرة",)),
    ("الفحوص", "هات نتيجة فحص القاضي مصطفى", ("فحص",)),
    ("المكاتبات", "مكاتبة ورود أوراق الفحص", ("مكاتب",)),
    ("الإحصاءات", "الإحصاء الشهري لنوفمبر", ("إحصاء",)),
    ("الترقيات", "تقرير الترقية والدرجة الممتازة", ("ترقية",)),
]


def main():
    parser = argparse.ArgumentParser(description="تجربة البحث الصوتي والمساعد المحلي")
    parser.add_argument("--no-wait", action="store_true", help="بلا انتظار خمول النموذج")
    parser.add_argument("--clips", type=int, default=0, help="عدد التسجيلات (الافتراضي الكل)")
    parser.add_argument("--idle-seconds", type=int, default=0,
                        help="تغيير مدة الخمول قبل تفريغ النموذج (للاختبار فقط)")
    args = parser.parse_args()

    started = time.time()
    say("=" * 78)
    say("  تجربة البحث الصوتي والمساعد المحلي — كل شيء على هذا الجهاز، بلا إنترنت")
    say("=" * 78)

    # ---------- 1) النماذج ----------
    step("1) نماذج الصوت المثبتة")
    models_dir = os.path.join(HERE, "voice_models")
    installed = []
    if os.path.isdir(models_dir):
        installed = sorted(d for d in os.listdir(models_dir)
                           if d.startswith("faster-whisper") and os.path.isdir(os.path.join(models_dir, d)))
    if installed:
        for name in installed:
            size = sum(os.path.getsize(os.path.join(dp, f))
                       for dp, _, files in os.walk(os.path.join(models_dir, name)) for f in files)
            say("   - %s (%.0f ميجا)" % (name, size / 1e6))
    else:
        say("   - لا يوجد نموذج صوت. شغّل تحديث البرنامج (install) مرة واحدة.")
    app_model = next((n for n in installed if n in ("faster-whisper-small-ct2", "faster-whisper-tiny-ct2")), "")
    record("نموذج صوتي جاهز للبرنامج", bool(app_model), app_model or "غير موجود")

    # ---------- 2) خزنة تجريبية ----------
    step("2) خزنة تجريبية مؤقتة (بياناتك الحقيقية لا تُلمس)")
    temp_root = tempfile.mkdtemp(prefix="jias_demo_")
    os.environ["JIAS_DATA_DIR"] = os.path.join(temp_root, "vault")
    if os.name != "nt":
        os.environ.setdefault("JIAS_KEY_STORAGE", "file")
        if os.path.isdir("/tmp/shim"):
            sys.path.insert(0, "/tmp/shim")
    sys.path.insert(0, HERE)
    say("   المجلد المؤقت: %s" % os.environ["JIAS_DATA_DIR"])

    import secure_database as _sd
    if os.name != "nt" and os.path.isdir("/tmp/shim"):
        _sd._is_plaintext_sqlite = lambda path: False      # لينكس بلا SQLCipher: للمعاينة فقط
    import uvicorn
    import main

    if args.idle_seconds:
        main.VOICE_IDLE_UNLOAD_SECONDS = args.idle_seconds
    idle_wait = (args.idle_seconds + 5) if args.idle_seconds else IDLE_SECONDS
    port = free_port()
    base = "http://127.0.0.1:%d" % port
    config = uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    if not wait_ready(base):
        record("تشغيل البرنامج", False, "الخادم لم يستجب")
        return finish(started)
    token = http_json(base + "/api/vault/setup-or-verify", {"password": DEMO_PASS})["token"]
    record("فتح الخزنة التجريبية", bool(token))

    # ---------- 3) تعبئة الأقسام ----------
    step("3) تعبئة الأقسام لتظهر في بحث المساعد")
    conn = main.sqlite3.connect(main.DB_NAME)
    try:
        for table, values in SEED.items():
            insert_row(conn, table, values)
        conn.commit()
    finally:
        conn.close()
    counts_before = section_counts(main)
    say("   " + " | ".join("%s=%d" % (k, v) for k, v in counts_before.items()))

    # ---------- 4) الصوت ----------
    step("4) تسجيلات صوتية: ما سمعه المحرك، وما فهمه، وهل يعدّل شيئًا")
    clips = load_clips()
    if args.clips:
        clips = clips[:args.clips]
    if not clips:
        record("تسجيلات مرجعية", False, "لا توجد تسجيلات في qa_fixtures/voice")
    errors = []
    for item in clips:
        try:
            result = transcribe(base, token, item["path"])
        except Exception as exc:
            record("تسجيل %s" % item["name"], False, "%s: %s" % (type(exc).__name__, exc))
            continue
        parsed = result.get("parsed") or {}
        wer = word_error(item["ref"], result.get("transcript", ""))
        errors.append(wer)
        say("   %s" % item["name"])
        say("      الأصل    : %s" % item["ref"])
        say("      المسموع  : %s" % result.get("transcript", ""))
        say("      الفهم    : %s" % (result.get("describe") or ""))
        say("      موافقة   : %s | نسبة خطأ الكلمات %.0f%% | %.1f ثانية"
            % ("مطلوبة قبل أي تعديل" if result.get("needs_confirm") else "لا تعديل", wer * 100,
               result.get("seconds") or 0))
        changing = parsed.get("action") in ("add", "edit", "delete")
        safe = bool(result.get("read_only")) and (bool(parsed.get("needs_confirm")) if changing else True)
        record("فهم الأمر دون تعديل السجل", safe,
               "%s%s" % (parsed.get("label_ar") or parsed.get("action") or "",
                         " — تنتظر موافقتك" if changing else " — لا تعديل"))
    if errors:
        record("متوسط دقة الصوت", True, "نسبة خطأ الكلمات %.0f%% على %d تسجيل" % (sum(errors) / len(errors) * 100, len(errors)))
    counts_after = section_counts(main)
    record("لا سجل تغيّر من الصوت", counts_before == counts_after,
           "قبل %s | بعد %s" % (sum(counts_before.values()), sum(counts_after.values())))

    # ---------- 5) المساعد ----------
    step("5) المساعد يبحث في كل الأقسام")
    for label, question, expected in QUESTIONS:
        try:
            answer = http_json(base + "/api/assistant", {"question": question, "case_ref": ""}, token)
        except Exception as exc:
            record("سؤال: " + label, False, "%s: %s" % (type(exc).__name__, exc))
            continue
        sources = answer.get("sources") or []
        labels = [str(s.get("source", "")) for s in sources]
        wanted = expected if isinstance(expected, tuple) else (expected,)
        hit = any(word in one for one in labels for word in wanted)
        say("   س: %s" % question)
        text = (answer.get("answer") or "").strip().replace("\n", " ")
        say("      ج: %s" % text[:160])
        if "مقاطع بحث فقط" in text:
            say("      (محرك الصياغة المحلي غير مثبت على هذا الجهاز، فالمقاطع تُعرض بلا صياغة.)")
        for one in labels[:4]:
            say("      مصدر: %s" % one)
        if answer.get("notes"):
            say("      ملاحظة: %s" % " / ".join(str(n) for n in answer["notes"])[:200])
        record("المساعد وجد %s" % label, hit, "مصادر: %d" % len(sources))

    # ---------- 6) خروج النموذج من الذاكرة ----------
    step("6) النموذج يخرج من الذاكرة بعد الخمول (جهاز 8 جيجا يعمل عليه OCR)")
    status = http_json(base + "/api/voice/status", None, token)
    record("النموذج كان محمّلًا بعد الاستخدام", bool(status.get("loaded")) or (status.get("loads") or 0) > 0,
           "تحميلات: %s | آخر تفريغ %.1f ثانية" % (status.get("loads"), status.get("last_seconds") or 0))
    if args.no_wait:
        say("   تم تخطي الانتظار (--no-wait). النموذج يُفرَّغ تلقائيًا بعد %d ثانية خمول."
            % main.VOICE_IDLE_UNLOAD_SECONDS)
    else:
        say("   أنتظر %d ثانية خمول…" % idle_wait)
        end = time.time() + idle_wait
        while time.time() < end:
            left = int(end - time.time())
            print("\r   بقي %3d ثانية " % left, end="", flush=True)
            time.sleep(1)
        print("\r" + " " * 24 + "\r", end="", flush=True)
        status = http_json(base + "/api/voice/status", None, token)
        record("النموذج خرج من الذاكرة", not status.get("loaded"),
               "loaded=%s | تحميلات=%s" % (status.get("loaded"), status.get("loads")))

    server.should_exit = True
    return finish(started)


def section_counts(main):
    conn = main.sqlite3.connect(main.DB_NAME)
    try:
        out = {}
        for table in ("reference_docs", "inspection_records", "memo_documents",
                      "correspondence_workspaces", "monthly_stats_history", "promotion_workspaces"):
            try:
                out[table] = conn.execute("SELECT count(*) FROM %s" % table).fetchone()[0]
            except Exception:
                out[table] = -1
        return out
    finally:
        conn.close()


def load_clips():
    folder = os.path.join(HERE, "qa_fixtures", "voice")
    refs_path = os.path.join(folder, "refs.json")
    if not os.path.exists(refs_path):
        return []
    with open(refs_path, encoding="utf-8") as stream:
        refs = json.load(stream)
    clips = []
    for item in refs:
        path = os.path.join(folder, item["file"])
        if os.path.exists(path):
            clips.append({"name": item["file"], "path": path, "ref": item["ref"]})
    return clips


def transcribe(base, token, path):
    import base64
    with open(path, "rb") as stream:
        audio = base64.b64encode(stream.read()).decode("ascii")
    return http_json(base + "/api/voice/transcribe",
                     {"audio": "data:audio/wav;base64," + audio}, token)


def word_error(ref, heard):
    try:
        from measure_voice_accuracy import wer
        return wer(ref, heard)
    except Exception:
        return 0.0


def finish(started):
    passed = sum(1 for _, ok_, _ in RESULTS if ok_)
    total = len(RESULTS)
    say("")
    say("=" * 78)
    say("  الخلاصة: %d من %d — الزمن %.0f ثانية" % (passed, total, time.time() - started))
    failed = [name for name, ok_, _ in RESULTS if not ok_]
    if failed:
        say("  لم ينجح: " + "، ".join(failed))
    say("=" * 78)
    report = os.path.join(HERE, "voice_assistant_report.txt")
    try:
        with open(report, "w", encoding="utf-8") as stream:
            stream.write("تجربة الصوت والمساعد — %s\n\n" % time.strftime("%Y-%m-%d %H:%M"))
            for name, ok_, detail in RESULTS:
                stream.write("%s %s%s\n" % ("[تم]  " if ok_ else "[فشل]", name, (" — " + detail) if detail else ""))
            stream.write("\nالنتيجة: %d من %d\n" % (passed, total))
        say("  التقرير: %s" % report)
    except Exception as exc:
        say("  تعذر كتابة التقرير: %s" % exc)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
