import os
if os.name != 'nt':
    # macOS/Linux test runs use the explicit file-key mode (see secure_database.py).
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')
import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import secure_database


class SecureDatabaseTests(unittest.TestCase):
    def test_new_database_is_encrypted_and_keyed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "database.db"
            with closing(secure_database.connect(path)) as db, db:
                db.execute("CREATE TABLE sample (value TEXT NOT NULL)")
                db.execute("INSERT INTO sample VALUES (?)", ("private",))
            self.assertNotEqual(path.read_bytes()[:16], b"SQLite format 3\x00")
            with closing(sqlite3.connect(path)) as plain_reader:
                with self.assertRaises(sqlite3.DatabaseError):
                    plain_reader.execute("SELECT * FROM sample").fetchall()
            with closing(secure_database.connect(path)) as db:
                self.assertEqual(db.execute("SELECT value FROM sample").fetchone()[0], "private")

    def test_plaintext_database_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE sample (value TEXT)")
                db.execute("INSERT INTO sample VALUES ('legacy')")
            before = hashlib.sha256(path.read_bytes()).digest()
            with self.assertRaises(secure_database.VaultEncryptionError):
                secure_database.connect(path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_migration_exports_encrypted_copy_without_touching_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "legacy.db"
            target = Path(folder) / "encrypted.db"
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("CREATE TABLE sample (value TEXT)")
                db.execute("INSERT INTO sample VALUES ('legacy')")
            before = hashlib.sha256(source.read_bytes()).digest()
            key = secure_database.load_or_create_key(target)
            secure_database.migrate_plaintext_database(source, target, key)
            self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)
            self.assertTrue(secure_database.check_encrypted_file(target, key))
            with closing(secure_database.connect(target)) as db:
                self.assertEqual(db.execute("SELECT value FROM sample").fetchone()[0], "legacy")

    def test_encrypted_backup_restore_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "database.db"
            backup = root / "external" / "vault.zip"
            with closing(secure_database.connect(path)) as db, db:
                db.execute("CREATE TABLE sample (value TEXT)")
                db.execute("INSERT INTO sample VALUES ('before')")
            secure_database.create_encrypted_backup(path, backup)
            with closing(secure_database.connect(path)) as db, db:
                db.execute("UPDATE sample SET value='after'")
            secure_database.restore_encrypted_backup(backup, path)
            with closing(secure_database.connect(path)) as db:
                self.assertEqual(db.execute("SELECT value FROM sample").fetchone()[0], "before")
            self.assertTrue(list(root.glob('database.before_restore_*.zip')))


if __name__ == "__main__":
    unittest.main()


class RecoveryFileTests(unittest.TestCase):
    def test_recovery_roundtrip_wrong_phrase_and_short_phrase(self):
        import os, tempfile
        os.environ.setdefault("JIAS_KEY_STORAGE", "file")
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "database.db"
            key = secure_database.load_or_create_key(db)
            conn = secure_database.connect(db); conn.execute("CREATE TABLE t(x)"); conn.commit(); conn.close()
            rec = Path(d) / "r.jiasrecovery"
            with self.assertRaises(secure_database.VaultEncryptionError):
                secure_database.export_recovery_file(db, rec, "short")
            secure_database.export_recovery_file(db, rec, "a long recovery phrase 2026")
            self.assertNotIn(key, rec.read_bytes())
            secure_database.key_path_for(db).unlink()      # simulate a new computer without the key
            with self.assertRaises(secure_database.VaultEncryptionError):
                secure_database.import_recovery_file(db, rec, "wrong phrase wrong phrase")
            secure_database.import_recovery_file(db, rec, "a long recovery phrase 2026")
            self.assertEqual(secure_database.load_or_create_key(db), key)
