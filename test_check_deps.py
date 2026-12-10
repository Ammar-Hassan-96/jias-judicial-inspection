# -*- coding: utf-8 -*-
"""يثبت أن تقرير المكتبة الناقصة يسمّيها ويعطي أمر pip الصحيح.

سبب وجود هذا الاختبار: توقف build_exe.bat مرتين عند صاحب المشروع برسالة
«A library is missing on this computer» بلا اسم، فلم يعرف ما يثبّت. الاختبار
يثبّت ثلاث نقاط: أن الاسم يظهر، وأن اسم حزمة pip يظهر لا اسم الاستيراد وحده،
وأن الأمر المطبوع يثبّت كل الناقص لا الأول فقط.
"""
import unittest

import check_deps


class NamesTheMissingLibrary(unittest.TestCase):
    def test_a_missing_module_is_named_with_its_pip_package(self):
        bad = check_deps.missing([("numpy", "numpy"), ("jias_no_such_module", "jias-no-such-package")])
        self.assertEqual(["jias_no_such_module"], [module for module, _, _ in bad])
        self.assertEqual("jias-no-such-package", bad[0][1])
        self.assertIn("ModuleNotFoundError", bad[0][2])

    def test_a_present_library_is_not_reported(self):
        self.assertEqual([], check_deps.missing([("json", "json")]))

    def test_the_pip_command_lists_every_missing_package(self):
        command = check_deps.pip_command(["PyMuPDF", "numpy"])
        self.assertIn("-m pip install PyMuPDF numpy", command)
        self.assertTrue(command.startswith('"'))

    def test_the_required_list_covers_the_modules_the_build_imports(self):
        self.assertEqual(11, len(check_deps.REQUIRED))
        for module, package in check_deps.REQUIRED:
            self.assertTrue(module, package)
            self.assertTrue(package, module)
        # الاسم في pip ليس اسم الاستيراد: هذه الأربعة هي التي كانت ستُطبع خطأ.
        self.assertIn(("fitz", "PyMuPDF"), check_deps.REQUIRED)
        self.assertIn(("docx", "python-docx"), check_deps.REQUIRED)
        self.assertIn(("PIL", "Pillow"), check_deps.REQUIRED)
        self.assertIn(("rank_bm25", "rank-bm25"), check_deps.REQUIRED)


if __name__ == "__main__":
    unittest.main()
