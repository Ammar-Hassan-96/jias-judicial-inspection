# -*- coding: utf-8 -*-
"""Find every JIAS vault on this computer and say which one holds the password and the work.
It only reads; it changes nothing. Close JIAS before running it."""
import glob
import os
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import secure_database

TABLES = ["work_items", "reference_docs", "drafting_memory", "promotion_workspaces", "correspondence_workspaces"]


def candidates():
    seen, out = set(), []

    def add(p):
        if not p:
            return
        p = os.path.abspath(os.path.expandvars(p))
        if p not in seen and os.path.isfile(os.path.join(p, "database.db")):
            seen.add(p)
            out.append(p)

    add(r"D:\JIAS\vault")
    add(os.path.join(os.environ.get("LOCALAPPDATA", ""), "JIAS", "vault"))
    add(os.path.join(os.environ.get("APPDATA", ""), "JIAS", "vault"))
    add(os.path.join(os.environ.get("JIAS_DATA_DIR", "")))
    patterns = [
        r"D:\*\vault",
        r"D:\JIAS*",
        r"C:\Users\*\AppData\Local\JIAS\vault",
        r"C:\Users\*\AppData\Roaming\JIAS\vault",
    ]
    for pat in patterns:
        for p in glob.glob(pat):
            if os.path.basename(p).lower() == "vault":
                add(p)
            else:
                add(os.path.join(p, "vault"))
    return out


def main():
    found = candidates()
    if not found:
        print("لم أجد أي قاعدة بيانات JIAS في الأماكن المعتادة على هذا الجهاز.")
        return 1
    print("عدد قواعد JIAS التي وجدتها: %d" % len(found))
    for folder in found:
        db = os.path.join(folder, "database.db")
        print("=" * 55)
        print("المجلد:", folder)
        print("آخر تعديل:", datetime.fromtimestamp(os.path.getmtime(db)).strftime("%Y-%m-%d %H:%M"))
        print("الحجم: %.1f كيلوبايت" % (os.path.getsize(db) / 1024))
        try:
            with closing(secure_database.connect(db)) as conn:
                has_pass = conn.execute("SELECT COUNT(*) FROM vault").fetchone()[0]
                print("كلمة مرور محفوظة:", "نعم" if has_pass else "لا")
                for table in TABLES:
                    try:
                        n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                        if n:
                            print(f"  {table}: {n}")
                    except Exception:
                        pass
        except Exception as exc:
            print("تعذر الفتح:", type(exc).__name__)
    print("=" * 55)
    print("القاعدة التي فيها «كلمة مرور محفوظة: نعم» وفيها أعداد في السطور تحتها هي خزنتك الحقيقية.")
    print("أرسل صورة هذه النافذة.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
