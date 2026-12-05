# -*- coding: utf-8 -*-
"""حذف طبقة قانون الترقيات: يمسّ سجلات البرنامج الخمسة فقط، مرة واحدة، ولا يمس أي مرجع أودعه المستخدم."""
import os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = "قانون السلطة القضائية 46 لسنة 1972"
FAKE_TITLE = "المادة التجريبية 49 من قانون السلطة القضائية 46 لسنة 1972"
FAKE_TEXT = "نص المادة كما ودّعه البرنامج"
USER_TITLE = "مرجع أودعه المستخدم بنفس التصنيف"

LIST = """
import os, sys
sys.path.insert(0, __HERE__)
import main, secure_database as sd
conn = sd.connect(main.DB_NAME)
for r in conn.execute("SELECT id, title, content FROM reference_docs ORDER BY id"):
    print("%d|%s|%s" % (r[0], r[1], (r[2] or "")[:20].replace(chr(10), " ")))
conn.close()
""".replace("__HERE__", repr(HERE))

# ينشئ سجلات: (1) سجل مطابق تمامًا لسجل البرنامج، (2) مرجع مستخدم بنفس النوع والتصنيف،
# (3) نفس عنوان سجل البرنامج لكن النص مختلف (عدّله المستخدم). ثم يزيل العلامة ويشغّل التنظيف.
SEED_AND_CLEAN = """
import os, sys, hashlib
sys.path.insert(0, __HERE__)
import main, secure_database as sd
conn = sd.connect(main.DB_NAME)
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("نص قانوني", __SUB__, __FAKE_TITLE__, __FAKE_TEXT__))
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("نص قانوني", __SUB__, __USER_TITLE__, "نص من مكتبة المستخدم لا علاقة له بالطبقة"))
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("نص قانوني", __SUB__, __FAKE_TITLE__, "نص مختلف عدّله المستخدم"))
conn.execute("CREATE TABLE IF NOT EXISTS promotion_law_records (id INTEGER PRIMARY KEY, member_name TEXT)")
conn.execute("DELETE FROM app_seed_state WHERE seed_key=?", (main._REMOVED_LAW_LAYER_MARK,))
conn.commit()
conn.close()
# نستخدم نفس دالة البرنامج، مع تعريف السجل المطابق لهذا الاختبار (بدل النصوص القانونية الحقيقية)
main._REMOVED_LAW_LAYER_SEED = [(__FAKE_TITLE__, hashlib.sha256(__FAKE_TEXT__.encode("utf-8")).hexdigest())]
main._remove_promotion_law_layer()
print("CLEANUP_DONE")
""".replace("__HERE__", repr(HERE)).replace("__SUB__", repr(SUB)) \
   .replace("__FAKE_TITLE__", repr(FAKE_TITLE)).replace("__FAKE_TEXT__", repr(FAKE_TEXT)) \
   .replace("__USER_TITLE__", repr(USER_TITLE))

INSERT_MATCHING = """
import os, sys
sys.path.insert(0, __HERE__)
import main, secure_database as sd
conn = sd.connect(main.DB_NAME)
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("نص قانوني", __SUB__, __FAKE_TITLE__, __FAKE_TEXT__))
conn.commit(); conn.close()
""".replace("__HERE__", repr(HERE)).replace("__SUB__", repr(SUB)) \
   .replace("__FAKE_TITLE__", repr(FAKE_TITLE)).replace("__FAKE_TEXT__", repr(FAKE_TEXT))


class LawLayerRemoval(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="jias-lawrm-")
        self.env = dict(os.environ, JIAS_DATA_DIR=self.data, JIAS_KEY_STORAGE="file")

    def tearDown(self):
        shutil.rmtree(self.data, ignore_errors=True)

    def _run(self, script):
        r = subprocess.run([sys.executable, "-c", script], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-1200:])
        return r.stdout

    def _rows(self):
        out = self._run(LIST)
        return [l for l in out.split("\n") if re.match(r"^\d+\|", l)]

    def test_only_exact_seeded_rows_are_removed_once(self):
        self._rows()                      # أول تشغيل: المخطط والعلامة
        self._run(SEED_AND_CLEAN)         # إزالة العلامة + التنظيف
        rows = self._rows()
        titles = [r.split("|")[1] for r in rows]
        self.assertEqual(titles.count(FAKE_TITLE), 1, rows)          # نسخة النص المعدّل بقيت، والمطابقة حُذفت
        self.assertIn(USER_TITLE, titles, rows)                      # مرجع المستخدم بنفس النوع والتصنيف بقي
        kept = [r for r in rows if r.split("|")[1] == FAKE_TITLE][0]
        self.assertIn("نص مختلف عدّله المست", kept)

        # إعادة تشغيل: العلامة تمنع أي حذف جديد، حتى لسجل مطابق
        self._run(INSERT_MATCHING)
        titles2 = [r.split("|")[1] for r in self._rows()]
        self.assertEqual(titles2.count(FAKE_TITLE), 2, titles2)
        self.assertIn(USER_TITLE, titles2)

    def test_user_reference_in_same_type_and_category_survives_restart(self):
        self._rows()
        self._run(SEED_AND_CLEAN)
        for _ in range(2):
            titles = [r.split("|")[1] for r in self._rows()]
            self.assertIn(USER_TITLE, titles, titles)


if __name__ == "__main__":
    unittest.main()
