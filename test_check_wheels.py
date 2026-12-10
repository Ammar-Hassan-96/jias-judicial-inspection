# -*- coding: utf-8 -*-
"""يثبت أن سبب «from versions: none» يُقال بالاسم، لا يُترك لرسالة pip.

سبب وجود هذا الاختبار: فشل numpy==2.2.6 عند صاحب المشروع لأن الـwheel في
offline_wheels مبني لبايثون 3.13 وهو على نسخة أخرى، فطُبع «No matching distribution»
بلا سبب. الاختبار يثبّت ثلاث نقاط: أن الـwheel يُقرأ صحيحًا، وأن نسخة بايثون الأخرى
تُكشف، وأن رمز الخروج الذي يقرأه Install_Requirements.cmd هو 3 في هذه الحالة.
"""
import contextlib
import io
import os
import tempfile
import unittest

import check_wheels


class WheelNames(unittest.TestCase):
    def test_a_wheel_name_is_read_into_its_parts(self):
        wheel = check_wheels.parse_wheel("numpy-2.2.6-cp313-cp313-win_amd64.whl")
        self.assertEqual("numpy", wheel["package"])
        self.assertEqual("2.2.6", wheel["version"])
        self.assertEqual(["cp313"], wheel["python"])
        self.assertEqual(["win_amd64"], wheel["platform"])

    def test_a_file_that_is_not_a_wheel_is_ignored(self):
        self.assertIsNone(check_wheels.parse_wheel("numpy-2.2.6.tar.gz"))

    def test_a_pure_python_wheel_fits_any_interpreter(self):
        wheel = check_wheels.parse_wheel("rank_bm25-0.2.2-py3-none-any.whl")
        self.assertTrue(check_wheels.compatible(wheel, "cp310", "win_amd64"))

    def test_a_313_wheel_does_not_fit_a_312_interpreter(self):
        wheel = check_wheels.parse_wheel("numpy-2.2.6-cp313-cp313-win_amd64.whl")
        self.assertFalse(check_wheels.compatible(wheel, "cp312", "win_amd64"))
        self.assertTrue(check_wheels.compatible(wheel, "cp313", "win_amd64"))

    def test_the_needed_interpreter_is_named_from_the_wheel(self):
        wheel = check_wheels.parse_wheel("numpy-2.2.6-cp313-cp313-win_amd64.whl")
        self.assertEqual("Python 3.13, 64-bit Windows", check_wheels._needs(wheel))


class ReportsTheRealCause(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # حزمة ليست مثبّتة في أي مكان، وwheelها لبايثون 3.13 ويندوز فقط.
        open(os.path.join(self.tmp, "jias_ghost_pkg-1.0-cp313-cp313-win_amd64.whl"), "wb").close()
        open(os.path.join(self.tmp, "rank_bm25-0.2.2-py3-none-any.whl"), "wb").close()
        self.req = os.path.join(self.tmp, "requirements.txt")
        with open(self.req, "w", encoding="utf-8") as handle:
            handle.write("# تعليق لا يُحسب\njias-ghost-pkg==1.0\nrank-bm25==0.2.2\njias-no-wheel-at-all==2.0\n")

    def test_the_other_python_is_reported_and_the_missing_wheel_too(self):
        state = check_wheels.inspect(self.tmp, self.req)
        self.assertEqual(["jias-ghost-pkg"], [name for name, _ in state["wrong_python"]])
        self.assertEqual(["jias-no-wheel-at-all"], state["absent"])

    def test_exit_code_three_is_the_one_the_installer_reads(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_wheels.main(["--dir", self.tmp, "--requirements", self.req])
        printed = out.getvalue()
        self.assertEqual(3, code)
        self.assertIn("jias_ghost_pkg-1.0-cp313-cp313-win_amd64.whl", printed)
        self.assertIn("needs Python 3.13", printed)
        self.assertIn("This interpreter is Python", printed)
        self.assertIn("rebuild the .venv with Python 3.13", printed)

    def test_the_interpreter_line_names_version_bits_and_path(self):
        line = check_wheels.interpreter_line()
        self.assertTrue(line.startswith("[ENV] Python "))
        self.assertIn("-bit", line)


if __name__ == "__main__":
    unittest.main()


class TheScriptsNameTheCause(unittest.TestCase):
    """السكربتان يقولان نسخة بايثون أولًا، ويسمّيان المكتبة، ولا يعودان للسطر الواحد.

    سبب هذا الاختبار: build_exe.bat كان يستورد إحدى عشرة مكتبة في سطر واحد ويطبع
    «A library is missing» بلا اسم، وInstall_Requirements.cmd كان ينتهي بـ
    «Offline installation failed» بلا سبب. أي عودة إلى ذلك تُسقط هذا الاختبار.
    """

    def _read(self, name):
        import io as _io
        import os as _os
        return _io.open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), name),
                        encoding="utf-8", newline="").read()

    def test_both_scripts_print_the_interpreter_first(self):
        self.assertIn("check_wheels.py --env", self._read("build_exe.bat"))
        self.assertIn("check_wheels.py --env", self._read("Install_Requirements.cmd"))

    def test_both_scripts_ask_for_the_library_names(self):
        self.assertIn("check_deps.py", self._read("build_exe.bat"))
        self.assertIn("check_deps.py", self._read("Install_Requirements.cmd"))

    def test_the_one_line_import_is_gone(self):
        for name in ("build_exe.bat", "Install_Requirements.cmd"):
            self.assertNotIn("import fastapi", self._read(name), name)

    def test_the_installer_offers_the_python_313_rebuild(self):
        installer = self._read("Install_Requirements.cmd")
        self.assertIn("choice /c 12", installer)
        self.assertIn("runtime\\Python313", installer)
        self.assertIn("rebuild the .venv with Python 3.13", installer)

    def test_the_build_runs_the_installer_itself_and_retries_once(self):
        build = self._read("build_exe.bat")
        self.assertIn("call Install_Requirements.cmd /quiet", build)
        self.assertEqual(2, build.count('"%JIAS_PYTHON%" check_deps.py'))

    def test_every_pip_install_line_forbids_a_source_build(self):
        """لا سطر pip في المثبّت يسمح ببناء نواة مترجمة: الجهاز المستهدف بلا مترجم.

        سبب هذا الاختبار: pip بنى numpy من المصدر عند صاحب المشروع وفشل بـ
        «Could not find cmake / no C compiler». أي سطر تركيب بلا --only-binary
        يعيد ذلك الاحتمال، ولو كانت النسخة توجد لها wheel اليوم.
        """
        lines = [line for line in self._read("Install_Requirements.cmd").splitlines()
                 if "-m pip install" in line]
        self.assertTrue(lines)
        for line in lines:
            self.assertIn("--only-binary", line, line)
