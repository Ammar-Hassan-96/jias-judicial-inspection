# -*- coding: utf-8 -*-
"""Reset the JIAS login password. Saved cases, drafts and library are kept.

Why this is possible: the data is encrypted with a separate random key protected by this
Windows account, not by the login password. The login password is only a gate (a hash stored
inside the vault). This tool makes an encrypted backup first, then removes only that hash.
It works only for the same Windows user on the same computer (the key is tied to it).
Close JIAS before running it.
"""
from __future__ import annotations
import os, sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
import secure_database

def main(argv=None) -> int:
    default_appdata = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    data_dir = Path(os.path.abspath(os.environ.get("JIAS_DATA_DIR") or os.path.join(default_appdata, "JIAS", "vault")))
    database = data_dir / "database.db"
    if not database.is_file():
        print("لم أجد خزنة JIAS على هذا الحاسوب في:", data_dir); return 2
    print("إعادة تعيين كلمة مرور JIAS")
    print("- حالاتك ومسوداتك ومكتبتك تبقى كما هي. تتغير كلمة المرور فقط.")
    print("- يجب إغلاق JIAS الآن.")
    print("- تعمل هذه الأداة فقط من نفس حساب Windows على نفس الحاسوب.")
    answer = input("للمتابعة اكتب YES ثم Enter: ").strip()
    if answer != "YES":
        print("لم يتغير شيء."); return 1
    backups = data_dir / "backups"; backups.mkdir(parents=True, exist_ok=True)
    out = backups / f"JIAS_before_password_reset_{datetime.now():%Y%m%d_%H%M%S}.zip"
    try:
        secure_database.create_encrypted_backup(database, out)
    except Exception as exc:
        print("تعذر إنشاء النسخة الاحتياطية، فلم أغير شيئًا:", exc); return 3
    print("نسخة احتياطية مشفرة:", out)
    try:
        with closing(secure_database.connect(str(database))) as conn, conn:
            before = conn.execute("SELECT COUNT(*) FROM vault").fetchone()[0]
            conn.execute("DELETE FROM vault")
    except Exception as exc:
        print("تعذر فتح الخزنة (هل JIAS مغلق؟ وهل هذا نفس حساب Windows؟):", exc); return 4
    print("تم حذف كلمة المرور القديمة." if before else "لم تكن هناك كلمة مرور محفوظة.")
    print("افتح JIAS الآن: سيطلب منك إنشاء كلمة مرور جديدة (10 أحرف على الأقل).")
    return 0

if __name__ == "__main__":
    sys.exit(main())
