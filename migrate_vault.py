"""Explicit, fail-safe conversion of the active plaintext vault to SQLCipher."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

import secure_database


def migrate(source: Path, *, replace: bool = False) -> tuple[Path, Path | None]:
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"لم أعثر على قاعدة البيانات: {source}")
    if source.with_name(source.name + "-wal").exists() or source.with_name(source.name + "-shm").exists():
        raise RuntimeError("أغلق المنظومة وتأكد من اختفاء ملفات WAL/SHM قبل الترحيل.")

    key = secure_database.load_or_create_key(source)
    fd, temp_name = tempfile.mkstemp(prefix=".jias-encrypted-", suffix=".db", dir=str(source.parent))
    os.close(fd)
    os.remove(temp_name)
    temp_path = Path(temp_name)
    backup_path: Path | None = None
    try:
        secure_database.migrate_plaintext_database(source, temp_path, key)
        if not replace:
            return temp_path, None

        # Preserve a verified, encrypted rollback copy before replacing the plaintext DB.
        backup_path = source.with_name(source.name + ".encrypted-backup")
        if backup_path.exists():
            raise FileExistsError(f"لن أستبدل نسخة سابقة: {backup_path}")
        shutil.copy2(temp_path, backup_path)
        if not secure_database.check_encrypted_file(backup_path, key):
            backup_path.unlink(missing_ok=True)
            raise RuntimeError("تعذر التحقق من النسخة الاحتياطية المشفرة.")
        os.replace(temp_path, source)
        if not secure_database.check_encrypted_file(source, key):
            raise RuntimeError("فشل التحقق بعد الاستبدال. احتفظ بالنسخة المشفرة ولا تستخدم قاعدة غير متحققة.")
        return source, backup_path
    finally:
        temp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_data = Path(os.environ.get("JIAS_DATA_DIR", Path.home() / "AppData/Local/JIAS/vault"))
    parser.add_argument("--source", type=Path, default=default_data / "database.db")
    parser.add_argument("--replace", action="store_true", help="استبدال ملف المصدر بعد التصدير والتحقق؛ يتطلب تأكيداً كتابياً.")
    args = parser.parse_args()
    try:
        if args.replace:
            print("سيتم استبدال قاعدة SQLite غير المشفرة بنسخة SQLCipher بعد حفظ نسخة مشفرة والتحقق منها.")
            print("يجب إغلاق JIAS بالكامل. اكتب ENCRYPT لتأكيد هذا الإجراء:")
            if input().strip() != "ENCRYPT":
                print("أُلغي الترحيل. لم تتغير قاعدة البيانات.")
                return 2
        output, backup = migrate(args.source, replace=args.replace)
        if backup:
            print(f"تم التحقق من قاعدة مشفرة ونسخة احتياطية مشفرة: {output}\n{backup}")
        else:
            print(f"اكتمل تصدير قاعدة مشفرة دون تغيير المصدر: {output}")
        return 0
    except Exception as exc:
        print(f"فشل الترحيل: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
