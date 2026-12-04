import json, os, tempfile, unittest
import model_selector as ms
GPU = {}
def fake(speeds=None, bad_quote=(), fail=()):
    def gen(model, prompt):
        if model in fail: raise TimeoutError("x")
        text = next(s for s in ms.SAMPLES if s in prompt)
        q = "نص غير موجود" if model in bad_quote else text[:40]
        return json.dumps({"quote": q, "summary": "s"}, ensure_ascii=False), (speeds or {}).get(model, 10.0)
    return gen
ALL = {"qwen2.5:7b", "qwen2.5:3b", "qwen2.5:1.5b"}
class T(unittest.TestCase):
    def test_candidates(self):
        self.assertEqual(ms.candidates(8, GPU), ["qwen2.5:3b", "qwen2.5:1.5b"])
        self.assertEqual(ms.candidates(16, GPU)[0], "qwen2.5:7b")
        self.assertEqual(ms.candidates(8, {"vram_gb": 8})[0], "qwen2.5:7b")
        self.assertEqual(ms.candidates(2, GPU), ["qwen2.5:1.5b"])
    def test_strongest_ok(self):
        r = ms.select(16, GPU, ALL, fake()); self.assertEqual(r["model"], "qwen2.5:7b")
    def test_slow_falls_back(self):
        r = ms.select(16, GPU, ALL, fake(speeds={"qwen2.5:7b": 0.8})); self.assertEqual(r["model"], "qwen2.5:3b")
        self.assertIn("بطيء", r["reason_ar"])
    def test_failing_falls_back_twice(self):
        r = ms.select(16, GPU, ALL, fake(fail={"qwen2.5:7b"}, bad_quote={"qwen2.5:3b"})); self.assertEqual(r["model"], "qwen2.5:1.5b")
    def test_not_installed_skipped(self):
        r = ms.select(16, GPU, {"qwen2.5:3b"}, fake()); self.assertEqual(r["model"], "qwen2.5:3b")
        self.assertTrue(any("ollama pull qwen2.5:7b" in n for n in r["notes"]))
    def test_nothing_works(self):
        r = ms.select(8, GPU, {"qwen2.5:3b"}, fake(fail={"qwen2.5:3b"})); self.assertEqual(r["model"], "qwen2.5:3b")
        self.assertIn("لم ينجح", r["reason_ar"])
    def test_recheck_on_change_and_manual(self):
        st = ms.select(8, GPU, ALL, fake()); self.assertFalse(ms.needs_recheck(st, 8, GPU))
        self.assertTrue(ms.needs_recheck(st, 16, GPU)); self.assertTrue(ms.needs_recheck(None, 8, GPU))
        self.assertTrue(ms.needs_recheck({**st, "ts": 0}, 8, GPU))
        self.assertFalse(ms.needs_recheck(ms.manual("qwen2.5:7b"), 32, GPU))
    def test_state_roundtrip(self):
        p = os.path.join(tempfile.mkdtemp(), "s.json"); st = ms.manual("qwen2.5:3b"); ms.save_state(p, st)
        self.assertEqual(ms.load_state(p)["model"], "qwen2.5:3b")
if __name__ == "__main__": unittest.main()
