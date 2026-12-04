"""Create or restore a SQLCipher and DPAPI protected JIAS vault backup."""
from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

import secure_database


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_data = Path(os.environ.get("JIAS_DATA_DIR", Path.home() / "AppData/Local/JIAS/vault"))
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="إنشاء نسخة احتياطية مشفرة وفحصها")
    backup.add_argument("--output", type=Path)
    rexp = commands.add_parser("recovery-export", help="إنشاء ملف استرجاع بعبارة سرية (لفتح الخزنة على جهاز آخر)")
    rexp.add_argument("--output", type=Path)
    rimp = commands.add_parser("recovery-import", help="استرجاع مفتاح الخزنة من ملف الاسترجاع على هذا الجهاز")
    rimp.add_argument("file", type=Path)
    restore = commands.add_parser("restore", help="التحقق من النسخة واستعادتها بعد إغلاق JIAS")
    restore.add_argument("archive", type=Path)
    args = parser.parse_args()

    database = default_data / "database.db"
    if args.command in ("recovery-export", "recovery-import"):
        import getpass
        phrase = getpass.getpass("عبارة الاسترجاع (12 حرفًا على الأقل): ")
        if args.command == "recovery-export":
            if phrase != getpass.getpass("أعد كتابتها للتأكيد: "):
                print("العبارتان غير متطابقتين. لم يُنشأ شيء."); return 2
            out = args.output or (default_data / "backups" / f"JIAS_recovery_{datetime.now():%Y%m%d_%H%M%S}.jiasrecovery")
            print(f"تم إنشاء ملف الاسترجاع: {secure_database.export_recovery_file(database, out, phrase)}")
            print("احفظ الملف والعبارة في مكانين مختلفين وآمنين. بدونهما لا يمكن استرجاع الخزنة إن تعطل الجهاز.")
        else:
            print(f"تم استرجاع المفتاح على هذا الجهاز: {secure_database.import_recovery_file(database, args.file, phrase)}")
        return 0

    if args.command == "backup":
        output = args.output or (default_data / "backups" / f"JIAS_vault_{datetime.now():%Y%m%d_%H%M%S}.zip")
        result = secure_database.create_encrypted_backup(database, output)
        print(f"تم إنشاء النسخة المشفرة والتحقق منها: {result}")
        print("انقل الملف إلى وسيط خارجي مشفر واحتفظ به في مكان منفصل.")
        print("يمكن فك مفتاح النسخة على حساب Windows نفسه فقط.")
        return 0

    print("ستحل النسخة المختارة محل الخزنة الحالية. يجب إغلاق JIAS بالكامل.")
    print("سيُحفظ قبل الاستبدال ملف استعادة مشفر من الحالة الحالية.")
    print("اكتب RESTORE للمتابعة:")
    if input().strip() != "RESTORE":
        print("أُلغي الطلب دون تغيير الخزنة.")
        return 2
    result = secure_database.restore_encrypted_backup(args.archive, database)
    print(f"تمت استعادة الخزنة والتحقق منها: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
