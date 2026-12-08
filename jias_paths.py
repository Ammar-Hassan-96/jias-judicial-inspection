# -*- coding: utf-8 -*-
"""مكان واحد يقرر مجلد البيانات ومجلد البرنامج وقت التشغيل.

سبب وجود هذا الملف: كانت قاعدة مكان البيانات مكررة في ثلاثة أماكن — p01، وrun.bat،
وReset_Vault_Password.cmd — فأمكن أن تختلف. run.bat ينقل البيانات إلى D:\\JIAS\\vault
إن وُجد القرص D، والنسخة المبنية (JIAS.exe) لم تكن تعرف هذه القاعدة فتنشئ خزنة جديدة
في AppData؛ يفتح العميل برنامجه فلا يجد قضاياه ويظن أنها ضاعت. القاعدة الآن هنا وحدها.

وفي النسخة المبنية يصبح `__file__` داخل مجلد مؤقت (ملف واحد) أو مجلد _internal، لا
مجلد JIAS.exe. فمن يبحث عن Tesseract-OCR أو voice_engine أو ollama يحتاج app_dir()
أو resource_dirs()، لا BASE_DIR.
"""
from __future__ import annotations

import os
import sys

DATA_ENV = "JIAS_DATA_DIR"
DB_NAME = "database.db"
_D_ROOT = "D:" + os.sep


def app_dir() -> str:
    """مجلد البرنامج وقت التشغيل: مجلد JIAS.exe في النسخة المبنية، ومجلد المشروع في المصدر."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def package_dir() -> str:
    """مجلد ملفات البرنامج المضمّنة: مجلد الحزمة في النسخة المبنية، ومجلد المشروع في المصدر."""
    return os.path.dirname(os.path.abspath(__file__))


def resource_dirs() -> list[str]:
    """مجلدات البحث عن ملف يأتي مع البرنامج أو بجواره: مجلد الحزمة أولًا، ثم مجلد التشغيل."""
    dirs = [package_dir()]
    if os.path.abspath(app_dir()) != os.path.abspath(dirs[0]):
        dirs.append(app_dir())
    return dirs


def _local_appdata_vault() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "JIAS", "vault")


def data_dir_candidates() -> list[str]:
    """مسارات مجلد البيانات بالأولوية. الأول هو المختار دائمًا إن كان قابلًا للكتابة."""
    explicit = (os.environ.get(DATA_ENV) or "").strip()
    if explicit:
        return [os.path.abspath(explicit)]
    local = _local_appdata_vault()
    # القرص D إن وُجد: نفس قاعدة run.bat القديمة، فلا تظهر خزنة فارغة لمن كانت بياناته هناك.
    if os.path.isdir(_D_ROOT):
        on_d = os.path.join(_D_ROOT, "JIAS", "vault")
        if os.path.abspath(on_d) != os.path.abspath(local):
            return [on_d, local]
    return [local]


def _usable(folder: str) -> bool:
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".jias-write-test")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def _warn_about_other_vault(chosen: str, candidates: list[str]) -> None:
    """خزنة موجودة في المسار الآخر وليست في المختار: تحذير صريح بدل أن تبدو القضايا ضائعة."""
    if os.path.isfile(os.path.join(chosen, DB_NAME)):
        return
    for folder in candidates:
        if os.path.abspath(folder) != os.path.abspath(chosen) and os.path.isfile(os.path.join(folder, DB_NAME)):
            print("[IMPORTANT] A vault exists in %s and is not the one in use." % folder)
            print("[IMPORTANT] This run uses %s" % chosen)
            print("[IMPORTANT] If that is your vault, close JIAS and set %s to that folder." % DATA_ENV)
            return


def data_dir() -> str:
    """مجلد البيانات: D:\\JIAS\\vault إن وُجد القرص D وقبل الكتابة، وإلا مجلد بيانات المستخدم."""
    candidates = data_dir_candidates()
    for index, folder in enumerate(candidates):
        if not _usable(folder):
            continue
        if index:
            # الأول غير قابل للكتابة: يُقال بصوت عالٍ، ولا يُبدَّل مكان البيانات في صمت.
            print("[IMPORTANT] Could not use %s; data will be kept in %s" % (candidates[0], folder))
        _warn_about_other_vault(folder, candidates)
        return folder
    raise SystemExit("Could not prepare the data folder. Try another path in %s" % DATA_ENV)
