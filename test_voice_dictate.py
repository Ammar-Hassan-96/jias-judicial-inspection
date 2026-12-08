# -*- coding: utf-8 -*-
"""وضع الإملاء: النص يُكتب كما سُمع، ولا يُفسَّر كأمر، ولا تُصحَّح مصطلحاته، ولا يُحفظ شيء."""
import base64
import io
import math
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
if os.name != "nt":
    os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp(prefix="jias-dictate-"))
os.environ.setdefault("JIAS_AUTO_MODEL", "0")


def tone_wav_b64(seconds, amplitude=8000, rate=16000):
    """صوت مسموع (نغمة) للاختبارات التي يجب أن تمر من حارس الصمت."""
    buf = io.BytesIO()
    n = int(rate * seconds)
    frames = bytearray()
    for i in range(n):
        v = int(amplitude * math.sin(2 * math.pi * 440 * i / rate))
        frames += int(v).to_bytes(2, "little", signed=True)
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return base64.b64encode(buf.getvalue()).decode("ascii")


def silent_wav_b64(seconds):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seconds))
    return base64.b64encode(buf.getvalue()).decode("ascii")


class DictateMode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import secure_database
        # صندوق المعاينة على لينكس لا يملك SQLCipher: البديل يفتح sqlite عاديًا،
        # وحارس «ملف غير مشفر» يرفضه بعد أول إنشاء، فيُعطَّل هنا للاختبار فقط.
        if os.environ.get("JIAS_PREVIEW_SHIM") == "1":
            secure_database._is_plaintext_sqlite = lambda path: False
        import main
        cls.main = main
        cls.client = TestClient(main.app)
        login = cls.client.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"X-Vault-Token": login.json()["token"]}

    def setUp(self):
        m = self.main
        self._orig = (m.voice_available, m.voice_cli, m._transcribe_with_cli, m.voice_commands.parse)
        m.voice_available = lambda: (True, "")
        m.voice_cli = lambda: ("/bin/echo", "/tmp/model.bin")
        m._transcribe_with_cli = lambda *a, **k: "عدل تاريخ المكاتبة"
        self.parse_calls = 0
        original_parse = self._orig[3]

        def counting_parse(*a, **k):
            self.parse_calls += 1
            return original_parse(*a, **k)

        m.voice_commands.parse = counting_parse

    def tearDown(self):
        m = self.main
        (m.voice_available, m.voice_cli, m._transcribe_with_cli, m.voice_commands.parse) = self._orig

    def post(self, payload):
        return self.client.post("/api/voice/transcribe", json=payload, headers=self.headers)

    def test_dictate_returns_literal_text_and_never_parses(self):
        r = self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["transcript"], "عدل تاريخ المكاتبة")
        self.assertEqual(body["mode"], "dictate")
        self.assertTrue(body["read_only"])
        self.assertNotIn("parsed", body)
        self.assertNotIn("needs_confirm", body)
        self.assertEqual(self.parse_calls, 0, "الإملاء لا يمر على مفسّر الأوامر إطلاقًا")

    def test_command_mode_still_parses_and_asks_for_confirmation(self):
        r = self.post({"audio": tone_wav_b64(1.0)})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["parsed"]["action"], "edit")
        self.assertTrue(body["needs_confirm"])
        self.assertEqual(self.parse_calls, 1)

    def test_dictate_allows_a_longer_clip_than_the_command_cap(self):
        self.assertEqual(self.post({"audio": tone_wav_b64(3.0), "mode": "dictate"}).status_code, 200)

    def test_dictate_rejects_beyond_sixty_seconds(self):
        self.assertEqual(self.post({"audio": tone_wav_b64(61.0), "mode": "dictate"}).status_code, 422)

    def test_command_mode_keeps_the_thirty_second_cap(self):
        self.assertEqual(self.post({"audio": tone_wav_b64(35.0)}).status_code, 422)

    def test_status_reports_both_caps(self):
        r = self.client.get("/api/voice/status", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["max_seconds"], 30)
        self.assertEqual(body["dictate_max_seconds"], 60)


class EncodingAndNoSpeech(unittest.TestCase):
    """عيبان حقيقيان على جهازه: العربية تعود «؟؟؟»، والنموذج يعيد صدى البرومبت عند الصمت."""

    ARABIC = "تقرير الفحص: تبين أن الأعمال المنسوبة إلى المذكور تمت تحت إشراف مباشر."

    @classmethod
    def setUpClass(cls):
        DictateMode.setUpClass.__func__(cls)

    def setUp(self):
        m = self.main
        self._orig = (m.voice_available, m.voice_cli, m.voice_commands.parse)
        m.voice_available = lambda: (True, "")
        m.voice_cli = lambda: ("/bin/echo", "/tmp/model.bin")
        self.argv = []
        self.real_run = m.subprocess.run
        self.text = self.ARABIC

        class Done:
            returncode = 0
            stdout = b""
            stderr = b""

        def fake_run(cmd, **kw):
            self.argv.append(list(cmd))
            wav = cmd[cmd.index("-f") + 1]
            with open(os.path.splitext(wav)[0] + ".txt", "w", encoding="utf-8") as fh:
                fh.write(self.text + "\n")
            return Done()

        m.subprocess.run = fake_run

    def tearDown(self):
        m = self.main
        m.subprocess.run = self.real_run
        (m.voice_available, m.voice_cli, m.voice_commands.parse) = self._orig

    def post(self, payload):
        return self.client.post("/api/voice/transcribe", json=payload, headers=self.headers)

    def test_arabic_survives_the_whole_function_byte_for_byte(self):
        r = self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["transcript"], self.ARABIC)
        self.assertEqual(r.json()["transcript"].encode("utf-8"), self.ARABIC.encode("utf-8"))

    def test_no_arabic_ever_reaches_the_command_line(self):
        self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
        cmd = self.argv[-1]
        self.assertNotIn("--prompt", cmd)
        for part in cmd:
            part.encode("ascii")          # يرفع استثناءً لو بقي أي حرف غير ASCII

    def test_output_is_read_from_the_otxt_file(self):
        self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
        self.assertIn("-otxt", self.argv[-1])

    def test_silence_is_refused_and_writes_nothing(self):
        r = self.post({"audio": silent_wav_b64(1.0), "mode": "dictate"})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("لم أسمع", r.json()["detail"])
        self.assertEqual(self.argv, [], "لا يُشغَّل المحرك أصلًا على صمت")

    def test_prompt_echo_and_filenames_are_refused(self):
        for junk in ("??????.docx? ??????.docx? ??????.docx?", "الفحص الفني.docx", "؟؟؟؟ ؟؟؟"):
            with self.subTest(junk=junk):
                self.text = junk
                r = self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
                self.assertEqual(r.status_code, 422, r.text)
                self.assertIn("لم أسمع", r.json()["detail"])

    def test_real_sentence_still_passes_after_the_guards(self):
        self.text = "وقائع الشكوى تتلخص في أن المذكور لم يلتزم بمواعيد العمل."
        r = self.post({"audio": tone_wav_b64(1.0), "mode": "dictate"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["transcript"], self.text)


if __name__ == "__main__":
    unittest.main()
