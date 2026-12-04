import importlib.util, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
HERE = Path(__file__).parent
class T(unittest.TestCase):
    def test_auto_fallback_override_and_health(self):
        from fastapi.testclient import TestClient
        import model_selector as ms
        with tempfile.TemporaryDirectory() as d:
            os.environ["JIAS_DATA_DIR"] = d; os.environ.pop("OLLAMA_MODEL", None)
            spec = importlib.util.spec_from_file_location("jias_model_app", HERE / "main.py")
            app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)
            def gen(model, prompt):   # نموذج 7b بطيء، 3b سليم
                text = next(s for s in ms.SAMPLES if s in prompt)
                return json.dumps({"quote": text[:40]}, ensure_ascii=False), (0.5 if "7b" in model else 9.0)
            c = TestClient(app.app)
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]; H = {"X-Vault-Token": tok}
            with patch.object(app.check_device, "ram_gb", return_value=16.0), \
                 patch.object(app.check_device, "gpu_info", return_value={}), \
                 patch.object(ms, "ollama_installed", return_value={"qwen2.5:7b", "qwen2.5:3b"}), \
                 patch.object(ms, "ollama_generate", gen):
                r = c.post("/api/model/auto", headers=H).json()
                self.assertEqual(r["model"], "qwen2.5:3b"); self.assertIn("بطيء", r["reason_ar"])
                self.assertEqual(app.OLLAMA_MODEL, "qwen2.5:3b")
                self.assertTrue(os.path.exists(os.path.join(d, "model_choice.json")))
                r = c.post("/api/model/override", json={"model": "qwen2.5:7b"}, headers=H).json()
                self.assertEqual((r["model"], r["mode"]), ("qwen2.5:7b", "manual"))
                self.assertEqual(c.post("/api/model/override", json={"model": "bad name;rm"}, headers=H).status_code, 400)
                h = c.get("/api/system/health", headers=H).json()
                self.assertEqual(h["model_mode"], "manual"); self.assertEqual(h["configured_model"], "qwen2.5:7b")
if __name__ == "__main__": unittest.main()
