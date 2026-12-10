# -*- coding: utf-8 -*-
"""يثبت أن طلب حالة الصوت لا يتحول إلى حلقة طلبات على سيرفر المستخدم.

سبب وجود هذا الاختبار: سجل الخادم عند صاحب المشروع أظهر /api/voice/status يُطلب
401 نحو ثمانية وعشرين مرة في ثوانٍ، بعد أن صارت الجلسة قائمة، لأن كود الواجهة كان
يعيد السؤال كل 1500 مللي ثانية حتى 120 مرة عند كل 401. 401 تعني «الخزنة مقفلة»،
وهي حالة لا تتغيّر بالمؤقت: تتغيّر بفتح الخزنة. الاختبار يثبّت القاعدة: انتظار
تغيّر الجلسة، وانتظار متضاعف لأخطاء الشبكة، ولا حلقة قديمة تعود.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POLLERS = ("js/voice.js", "js/dictate.js")


class NoRetryStorm(unittest.TestCase):
    def _text(self, name):
        return (ROOT / name).read_text(encoding="utf-8")

    def test_the_pollers_rearm_on_a_session_change(self):
        for name in POLLERS:
            text = self._text(name)
            self.assertIn("onSessionChange", text, name)
            self.assertIn("armOnSession", text, name)

    def test_the_old_120_try_loop_is_gone(self):
        for name in POLLERS:
            self.assertNotIn("tries < 120", self._text(name), name)

    def test_network_errors_back_off_and_stop(self):
        for name in POLLERS:
            text = self._text(name)
            self.assertIn("Math.pow(2, tries)", text, name)
            self.assertIn("tries >= 5", text, name)

    def test_401_is_not_answered_with_a_timer(self):
        """لا مؤقت في مسار 401: الحالة تنتظر تغيّر الجلسة لا مرور الوقت."""
        for name in POLLERS:
            lines = self._text(name).splitlines()
            for index, line in enumerate(lines):
                if "401" in line and "===" in line:
                    window = " ".join(lines[index:index + 8])
                    self.assertNotIn("setTimeout", window, "%s:%d" % (name, index + 1))

    def test_only_one_request_is_in_flight(self):
        for name in POLLERS:
            text = self._text(name)
            self.assertIn("if (pending) return pending;", text, name)

    def test_the_session_channel_exists(self):
        shared = self._text("js/shared.js")
        self.assertIn("window.onSessionChange", shared)
        self.assertIn("window.__notifySession", shared)


if __name__ == "__main__":
    unittest.main()
