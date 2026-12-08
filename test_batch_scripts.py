# -*- coding: utf-8 -*-
"""يتأكد أن كل ملف دفعي في المشروع يعمل على ويندوز: أسطر CRLF، وبلا أي حرف غير ASCII.

سبب وجود هذا الاختبار: Setup_Voice_Arabic.cmd شُحن مرة واحدة بأسطر LF ونص عربي،
فقرأه cmd.exe أوامر وطبع شاشة أخطاء عند العميل. cmd.exe يقرأ الملف الدفعي بترميز
وحدة التحكم، فأي حرف فوق 127 قد يُفهم خطأً، وتغيير chcp داخل الملف قد يُفقد cmd
مكانه في الملف فيقرأ بقية الأسطر خطأً. القاعدة: أي .cmd أو .bat = ASCII خالص وCRLF.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "build", "dist", "voice_models", "node_modules"}


def batch_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".cmd", ".bat"):
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts[:-1]):
            continue
        yield path


class BatchFilesAreWindowsSafe(unittest.TestCase):
    def test_batch_files_exist(self):
        self.assertTrue(list(batch_files()), "لا يوجد أي ملف .cmd أو .bat — الاختبار لا يحمي شيئًا.")

    def test_ascii_only(self):
        problems = []
        for path in batch_files():
            data = path.read_bytes()
            bad = [i + 1 for i, line in enumerate(data.split(b"\n")) if any(byte > 127 for byte in line)]
            if bad:
                problems.append("%s: أحرف غير ASCII في الأسطر %s" % (path.name, bad[:5]))
        self.assertEqual([], problems, "\n".join(problems))

    def test_crlf_line_endings(self):
        problems = []
        for path in batch_files():
            lines = path.read_bytes().split(b"\n")
            if lines and lines[-1] == b"":
                lines = lines[:-1]
            bad = [i + 1 for i, line in enumerate(lines) if not line.endswith(b"\r")]
            if bad:
                problems.append("%s: أسطر LF في %s" % (path.name, bad[:5]))
        self.assertEqual([], problems, "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
