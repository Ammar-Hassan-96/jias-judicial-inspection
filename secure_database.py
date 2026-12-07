"""SQLCipher-backed SQLite connections with a Windows DPAPI-protected key.

The database key is random and bound to the current Windows user with DPAPI.
The vault login remains an application access gate; it is not the encryption key.
"""
from __future__ import annotations

import ctypes
import os
import secrets
import sqlite3 as _stdlib_sqlite3
import tempfile
import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone
from ctypes import wintypes
from pathlib import Path

try:
    from sqlcipher3 import dbapi2 as _sqlcipher
except ImportError as exc:  # fail closed; never silently fall back to plaintext
    raise RuntimeError(
        "SQLCipher is required for the encrypted vault. Reinstall the application dependencies."
    ) from exc


class VaultEncryptionError(RuntimeError):
    pass


_SQLITE_HEADER = b"SQLite format 3\x00"
_KEY_FILENAME = "database.key.dpapi"
_KEY_ENTROPY = b"JIAS-vault-key-v1"


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), buf


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    if os.name != "nt":
        raise VaultEncryptionError("النسخة المشفرة تتطلب Windows DPAPI على هذا الإصدار.")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    source, source_buf = _blob(data)
    entropy, entropy_buf = _blob(_KEY_ENTROPY)
    result = _DataBlob()
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_wchar_p, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ] if protect else [
        ctypes.POINTER(_DataBlob), ctypes.POINTER(ctypes.c_wchar_p), ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    fn.restype = wintypes.BOOL
    if protect:
        ok = fn(ctypes.byref(source), "JIAS encrypted vault key", ctypes.byref(entropy),
                None, None, 0x1, ctypes.byref(result))
    else:
        description = ctypes.c_wchar_p()
        ok = fn(ctypes.byref(source), ctypes.byref(description), ctypes.byref(entropy),
                None, None, 0x1, ctypes.byref(result))
        if description:
            kernel.LocalFree(description)
    # Keep input buffers live until CryptProtectData/UnprotectData has returned.
    _ = source_buf, entropy_buf
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel.LocalFree(result.pbData)


# macOS / Linux: there is no DPAPI. The key can be kept in a private file (mode 0600,
# folder 0700) ONLY if the user explicitly accepts the trade-off with JIAS_KEY_STORAGE=file.
# That protects against other OS accounts, not against someone who can read the user's own
# files; full-disk encryption (FileVault / LUKS) is required to close that gap.
_FILE_KEY_PREFIX = b"JIASFILEKEYv1\n"


def _file_key_allowed() -> bool:
    return os.name != "nt" and os.environ.get("JIAS_KEY_STORAGE", "").strip().lower() == "file"


def _require_supported_key_storage() -> None:
    if os.name == "nt" or _file_key_allowed():
        return
    raise VaultEncryptionError(
        "على macOS وLinux لا يوجد Windows DPAPI. لتشغيل الخزنة هنا اقرأ تنبيه الأمان في دليل التشغيل "
        "ثم فعّل JIAS_KEY_STORAGE=file بعد تفعيل تشفير القرص (FileVault أو LUKS)."
    )


def protect_key(key: bytes) -> bytes:
    if len(key) != 32:
        raise ValueError("SQLCipher master key must be 256 bits.")
    if os.name == "nt":
        return _dpapi(key, protect=True)
    _require_supported_key_storage()
    return _FILE_KEY_PREFIX + key


def unprotect_key(payload: bytes) -> bytes:
    if os.name != "nt" and payload.startswith(_FILE_KEY_PREFIX):
        _require_supported_key_storage()
        key = payload[len(_FILE_KEY_PREFIX):]
        if len(key) != 32:
            raise VaultEncryptionError("ملف مفتاح الخزنة تالف أو غير صالح.")
        return key
    key = _dpapi(payload, protect=False)
    if len(key) != 32:
        raise VaultEncryptionError("ملف مفتاح الخزنة تالف أو غير صالح.")
    return key


def key_path_for(database_path: str | os.PathLike[str]) -> Path:
    return Path(database_path).resolve().parent / _KEY_FILENAME


def load_or_create_key(database_path: str | os.PathLike[str]) -> bytes:
    path = key_path_for(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
    if path.exists():
        try:
            return unprotect_key(path.read_bytes())
        except Exception as exc:
            raise VaultEncryptionError(
                "تعذر فتح مفتاح الخزنة المحمي بحساب Windows الحالي. لم تُفتح قاعدة البيانات."
            ) from exc
    key = secrets.token_bytes(32)
    protected = protect_key(key)
    fd, temp_name = tempfile.mkstemp(prefix=".jias-key-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(protected)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.chmod(temp_name, 0o600)
        except OSError:
            pass
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)
    return key


def _is_plaintext_sqlite(path: str) -> bool:
    try:
        with open(path, "rb") as stream:
            return stream.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER
    except FileNotFoundError:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def connect(database: str | os.PathLike[str], *args, **kwargs):
    """Open encrypted DB, refusing legacy plaintext or unknown database files."""
    path = os.fspath(database)
    if path == ":memory:":
        # In-memory databases are used only by isolated checks and are never persisted.
        conn = _sqlcipher.connect(path, *args, **kwargs)
        conn.execute("PRAGMA key = 'in-memory-only-test-db'")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    if path.startswith("file:"):
        raise VaultEncryptionError("روابط SQLite المباشرة غير مسموح بها في خزنة JIAS.")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if _is_plaintext_sqlite(path):
        raise VaultEncryptionError(
            "قاعدة البيانات الحالية غير مشفرة. أوقف المنظومة وخذ نسخة احتياطية، ثم شغّل أداة ترحيل الخزنة المشفرة."
        )
    key = load_or_create_key(path)
    conn = _sqlcipher.connect(path, *args, **kwargs)
    try:
        conn.execute(f"PRAGMA key = \"x'{key.hex()}\"")
        conn.execute("PRAGMA cipher_memory_security = ON")
        # القيود المعلنة في المخطط (ON DELETE CASCADE) لا تعمل في SQLite إلا بتشغيل هذا العلم على كل اتصال،
        # وكان مغلقًا فتُركت صفوف يتيمة بعد كل حذف.
        conn.execute("PRAGMA foreign_keys = ON")
        version = conn.execute("PRAGMA cipher_version").fetchone()
        if not version or not version[0]:
            raise VaultEncryptionError("لم يتم تحميل SQLCipher؛ أُوقف فتح الخزنة حمايةً للبيانات.")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            # A wrong key or a non-SQLCipher file must fail before any write occurs.
            conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return conn
    except Exception:
        conn.close()
        raise


def check_encrypted_file(path: str | os.PathLike[str], key: bytes) -> bool:
    """Read-only integrity check for migration and backup verification."""
    db = _sqlcipher.connect(os.fspath(path), uri=False)
    try:
        db.execute(f"PRAGMA key = \"x'{key.hex()}\"")
        version = db.execute("PRAGMA cipher_version").fetchone()
        if not version or not version[0]:
            return False
        result = db.execute("PRAGMA integrity_check").fetchone()
        return bool(result and result[0] == "ok")
    finally:
        db.close()


def create_encrypted_backup(database_path: str | os.PathLike[str], output_path: str | os.PathLike[str]) -> Path:
    """Create an integrity-checked encrypted snapshot with its DPAPI key envelope."""
    database_path, output_path = Path(database_path).resolve(), Path(output_path).resolve()
    key_path = key_path_for(database_path)
    if not database_path.is_file() or not key_path.is_file():
        raise FileNotFoundError("قاعدة الخزنة المشفرة أو مفتاحها غير موجود.")
    key_blob = key_path.read_bytes()
    key = unprotect_key(key_blob)
    if not check_encrypted_file(database_path, key):
        raise VaultEncryptionError("فشل فحص سلامة قاعدة الخزنة قبل النسخ الاحتياطي.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".jias-backup-", dir=str(output_path.parent)) as work:
        snapshot = Path(work) / "database.db"
        source = connect(database_path)
        target = _sqlcipher.connect(str(snapshot))
        try:
            target.execute(f"PRAGMA key = \"x'{key.hex()}\"")
            source.backup(target)
        finally:
            target.close()
            source.close()
        if not check_encrypted_file(snapshot, key):
            raise VaultEncryptionError("فشل التحقق من نسخة قاعدة البيانات الاحتياطية.")
        entries = {
            "database.db": snapshot,
            _KEY_FILENAME: key_path,
        }
        manifest = {
            "format": "JIAS-SQLCipher-Backup-v1",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "files": {name: _sha256_file(path)
                      for name, path in entries.items()},
            "key_protection": "Windows DPAPI CurrentUser",
        }
        temporary_archive = Path(work) / "backup.zip"
        with zipfile.ZipFile(temporary_archive, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for name, path in entries.items():
                archive.write(path, arcname=name)
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        if output_path.exists():
            raise FileExistsError(f"لن أستبدل نسخة احتياطية موجودة: {output_path}")
        os.replace(temporary_archive, output_path)
    return output_path


def restore_encrypted_backup(archive_path: str | os.PathLike[str], database_path: str | os.PathLike[str]) -> Path:
    """Validate and restore an encrypted backup; caller must ensure the app is stopped."""
    archive_path, database_path = Path(archive_path).resolve(), Path(database_path).resolve()
    key_path = key_path_for(database_path)
    if database_path.with_name(database_path.name + "-wal").exists() or database_path.with_name(database_path.name + "-shm").exists():
        raise VaultEncryptionError("أوقف المنظومة وأغلق ملفات WAL/SHM قبل الاستعادة.")
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "r") as archive:
        names = set(archive.namelist())
        expected = {"database.db", _KEY_FILENAME, "manifest.json"}
        if names != expected:
            raise VaultEncryptionError("محتويات ملف النسخة الاحتياطية غير مطابقة للتنسيق المعتمد.")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest.get("format") != "JIAS-SQLCipher-Backup-v1":
            raise VaultEncryptionError("إصدار النسخة الاحتياطية غير مدعوم.")
        if any(archive.getinfo(name).file_size > 4 * 1024**3 for name in expected):
            raise VaultEncryptionError("حجم ملف النسخة الاحتياطية يتجاوز الحد المسموح.")
        fd, staged_db_name = tempfile.mkstemp(prefix=".jias-restore-", suffix=".db", dir=str(database_path.parent))
        os.close(fd)
        fd, staged_key_name = tempfile.mkstemp(prefix=".jias-restore-key-", dir=str(database_path.parent))
        os.close(fd)
        staged_db, staged_key = Path(staged_db_name), Path(staged_key_name)
        try:
            for archive_name, destination in (("database.db", staged_db), (_KEY_FILENAME, staged_key)):
                with archive.open(archive_name) as incoming, destination.open("wb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing, length=1024 * 1024)
                expected_hash = manifest.get("files", {}).get(archive_name, "")
                if _sha256_file(destination) != expected_hash:
                    raise VaultEncryptionError(f"فشل التحقق من سلامة {archive_name}.")
            key = unprotect_key(staged_key.read_bytes())
            if not check_encrypted_file(staged_db, key):
                raise VaultEncryptionError("تعذر فتح قاعدة النسخة الاحتياطية المشفرة أو سلامتها غير صحيحة.")

            # Preserve the current files as an encrypted recovery archive before replacement.
            recovery = None
            if database_path.exists() and key_path.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                recovery = database_path.with_name(f"{database_path.stem}.before_restore_{stamp}.zip")
                create_encrypted_backup(database_path, recovery)
            db_old = database_path.with_name(database_path.name + ".restore-old")
            key_old = key_path.with_name(key_path.name + ".restore-old")
            db_old.unlink(missing_ok=True)
            key_old.unlink(missing_ok=True)
            if database_path.exists():
                os.replace(database_path, db_old)
            if key_path.exists():
                os.replace(key_path, key_old)
            try:
                os.replace(staged_key, key_path)
                os.replace(staged_db, database_path)
                if not check_encrypted_file(database_path, key):
                    raise VaultEncryptionError("فشل التحقق من سلامة قاعدة البيانات بعد الاستعادة.")
            except Exception:
                database_path.unlink(missing_ok=True)
                key_path.unlink(missing_ok=True)
                if db_old.exists():
                    os.replace(db_old, database_path)
                if key_old.exists():
                    os.replace(key_old, key_path)
                raise
            db_old.unlink(missing_ok=True)
            key_old.unlink(missing_ok=True)
            return database_path
        finally:
            staged_db.unlink(missing_ok=True)
            staged_key.unlink(missing_ok=True)


def migrate_plaintext_database(source: str | os.PathLike[str], destination: str | os.PathLike[str], key: bytes) -> None:
    """Export a legacy SQLite DB into a new SQLCipher file; never alters source."""
    source, destination = os.path.abspath(source), os.path.abspath(destination)
    if source == destination or not os.path.isfile(source):
        raise ValueError("مصدر الترحيل غير صالح.")
    if not _is_plaintext_sqlite(source):
        raise VaultEncryptionError("المصدر ليس قاعدة SQLite قديمة غير مشفرة معروفة.")
    if os.path.exists(destination):
        raise FileExistsError("ملف الوجهة موجود؛ لن يُستبدل تلقائياً.")
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    conn = _sqlcipher.connect(destination)
    try:
        conn.execute(f"PRAGMA key = \"x'{key.hex()}\"")
        conn.execute("PRAGMA cipher_memory_security = ON")
        conn.execute("ATTACH DATABASE ? AS legacy KEY ''", (source,))
        conn.execute("SELECT sqlcipher_export('main', 'legacy')")
        conn.execute("DETACH DATABASE legacy")
        conn.execute("PRAGMA integrity_check").fetchone()
    except Exception:
        conn.close()
        try:
            os.remove(destination)
        except OSError:
            pass
        raise
    else:
        conn.close()
    if not check_encrypted_file(destination, key):
        os.remove(destination)
        raise VaultEncryptionError("فشل التحقق من سلامة قاعدة الوجهة المشفرة.")


def stdlib_sqlite_for_migration():
    """Expose stdlib SQLite only to the explicit migration utility."""
    return _stdlib_sqlite3


def __getattr__(name: str):
    """Keep the sqlite3 DB-API exception/types compatible for existing routes."""
    try:
        return getattr(_sqlcipher, name)
    except AttributeError:
        raise AttributeError(name) from None


# ---------------------------------------------------------------------------
# Recovery file (decision 6): lets the owner reopen the vault on ANOTHER computer or user account.
# The vault key is locked with a recovery passphrase chosen by the owner (scrypt + HMAC-SHA256
# stream, encrypt-then-MAC, standard library only). Without the passphrase the file is useless.
# Keep the file and the passphrase in two different safe places. This is the only recovery path:
# if the PC is lost and neither a backup nor this file exists, the data cannot be opened.
# ---------------------------------------------------------------------------
import hashlib as _hashlib
import hmac as _hmac

_RECOVERY_MAGIC = b"JIASRECOVERYv1\n"
_RECOVERY_MIN_PASSPHRASE = 12


def _recovery_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    material = _hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, maxmem=128 * 1024 * 1024, dklen=64)
    return material[:32], material[32:]


def _recovery_stream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = b""; counter = 0
    while len(out) < length:
        out += _hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), _hashlib.sha256).digest(); counter += 1
    return out[:length]


def export_recovery_file(database_path, output_path, passphrase: str) -> Path:
    if len(passphrase or "") < _RECOVERY_MIN_PASSPHRASE:
        raise VaultEncryptionError(f"عبارة الاسترجاع قصيرة. استخدم {_RECOVERY_MIN_PASSPHRASE} حرفًا على الأقل.")
    output_path = Path(output_path)
    if output_path.exists():
        raise FileExistsError(f"لن أستبدل ملف استرجاع موجودًا: {output_path}")
    key = unprotect_key(key_path_for(database_path).read_bytes())
    salt, nonce = os.urandom(16), os.urandom(16)
    enc_key, mac_key = _recovery_keys(passphrase, salt)
    ct = bytes(a ^ b for a, b in zip(key, _recovery_stream(enc_key, nonce, len(key))))
    tag = _hmac.new(mac_key, _RECOVERY_MAGIC + salt + nonce + ct, _hashlib.sha256).digest()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(_RECOVERY_MAGIC + salt + nonce + ct + tag)
    try:
        os.chmod(output_path, 0o600)
    except OSError:
        pass
    return output_path


def import_recovery_file(database_path, recovery_path, passphrase: str) -> Path:
    """Re-create this computer's protected key file from a recovery file. Verifies the key opens the database."""
    blob = Path(recovery_path).read_bytes()
    head = len(_RECOVERY_MAGIC)
    if not blob.startswith(_RECOVERY_MAGIC) or len(blob) != head + 16 + 16 + 32 + 32:
        raise VaultEncryptionError("ملف الاسترجاع غير صالح.")
    salt, nonce, ct, tag = blob[head:head+16], blob[head+16:head+32], blob[head+32:head+64], blob[head+64:]
    enc_key, mac_key = _recovery_keys(passphrase or "", salt)
    expected = _hmac.new(mac_key, _RECOVERY_MAGIC + salt + nonce + ct, _hashlib.sha256).digest()
    if not _hmac.compare_digest(tag, expected):
        raise VaultEncryptionError("عبارة الاسترجاع خاطئة أو الملف تالف.")
    key = bytes(a ^ b for a, b in zip(ct, _recovery_stream(enc_key, nonce, len(ct))))
    if not check_encrypted_file(Path(database_path), key):
        raise VaultEncryptionError("المفتاح لا يفتح قاعدة الخزنة هذه. تأكد أن الملف يخص هذه الخزنة.")
    target = key_path_for(database_path)
    if target.exists():
        backup = target.with_suffix(target.suffix + ".before-recovery")
        target.replace(backup)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(protect_key(key))
    return target
