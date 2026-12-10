# -*- coding: utf-8 -*-
"""install_vX.bat: مدخل التثبيت والتحديث الذي سمّاه العميل، ولا يكرر منطق التثبيت.

سبب الاختبار: كان المشروع يعرض خطوات التثبيت في START_HERE.cmd وحده، فلم يكن لاسم
install_vX.bat وجود في الشجرة أصلًا. هذا الاختبار يثبت ثلاثة أشياء: أنه موجود ويعمل على
ويندوز (ASCII وCRLF)، وأنه يستدعي ملفات التثبيت القائمة بدل أن يعيد كتابة خطواتها،
وأن شيئًا في الشجرة يشير إليه فلا يختفي في صمت.
"""
import io
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INSTALL = ROOT / "install_vX.bat"

# الخطوات التي يقوم بها التثبيت اليوم. install_vX.bat يستدعيها ولا يعيد كتابتها.
DELEGATED = ("Install_Requirements.cmd", "Setup_OCR_Arabic.cmd",
             "Setup_AI_Offline.cmd", "Check_Setup.cmd")

# ما لا يجوز أن يظهر في مدخل التثبيت: منطق مثبَّت بخط اليد بدل استدعاء الخطوة القائمة.
FORBIDDEN = ("pip install", "curl", "xcopy", "robocopy", "powershell")


class InstallEntryPoint(unittest.TestCase):
    def test_install_bat_exists_and_is_windows_safe(self):
        self.assertTrue(INSTALL.is_file(), INSTALL)
        raw = INSTALL.read_bytes()
        bad = [i + 1 for i, line in enumerate(raw.split(b"\n")) if any(b > 127 for b in line)]
        self.assertEqual([], bad, "install_vX.bat فيه أحرف غير ASCII في الأسطر %s" % bad[:5])
        lines = raw.split(b"\n")
        if lines and lines[-1] == b"":
            lines = lines[:-1]
        self.assertEqual([], [i + 1 for i, line in enumerate(lines) if not line.endswith(b"\r")],
                         "install_vX.bat فيه أسطر LF لا CRLF")

    def test_it_calls_the_existing_installers(self):
        text = INSTALL.read_text(encoding="ascii")
        for name in DELEGATED:
            self.assertTrue((ROOT / name).is_file(), name)
            self.assertIn('call "%%~dp0%s"' % name, text, "لا يستدعي %s" % name)
        self.assertIn('call "%~dp0Check_Setup.cmd"', text)

    def test_it_does_not_repeat_the_install_logic(self):
        lowered = INSTALL.read_text(encoding="ascii").lower()
        for word in FORBIDDEN:
            self.assertNotIn(word, lowered, "install_vX.bat يعيد كتابة خطوة بدل استدعائها: %s" % word)

    def test_modes_are_not_switched_unconditionally(self):
        # في cmd السطر «if cond set A=1 & set B=1» يشغّل set B=1 دائمًا، لأن & تفصل الأمرين
        # قبل تقييم الشرط. لذلك لا يُسمح بـ & هنا، وكل مفتاح وضع يُضبط داخل if صريح.
        text = INSTALL.read_text(encoding="ascii")
        self.assertNotIn("&", text, "install_vX.bat فيه & تجعل جزءًا من السطر يعمل دائمًا")
        for line in text.splitlines():
            low = line.strip().lower()
            if 'set "want_' in low and not low.startswith("if "):
                self.assertRegex(low, r'^set "want_(ocr|ai)="$',
                                 "سطر يضبط مفتاح وضع بلا شرط: %s" % line.strip())

    def test_something_in_the_tree_points_at_it(self):
        referenced = []
        for name in ("START_HERE.cmd", "دليل_المستخدم_USER_GUIDE.txt", "بناء_النسخة_الواحدة.txt"):
            path = ROOT / name
            if path.is_file() and "install_vX.bat" in io.open(path, encoding="utf-8", errors="ignore").read():
                referenced.append(name)
        self.assertTrue(referenced, "لا شيء في الشجرة يشير إلى install_vX.bat")
        self.assertIn("START_HERE.cmd", referenced, "قائمة البداية لا تعرض install_vX.bat")


if __name__ == "__main__":
    unittest.main()
