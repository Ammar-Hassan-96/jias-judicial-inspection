"""يجمع مجلد النسخة في ملف ZIP، بعد التأكد أن كل ملف يفتحه main.py موجود فعلًا.

سبب الفحص: وصلت العميل نسخة فيها main.py يطلب jias_parts/p23_voice.py والمجلد لا
يحويه، فتوقف البرنامج عند الإقلاع وتعطّل العمل كله. النسخة التي تُسلَّم لا تُبنى
من مجلد ناقص: الأداة ترفض التغليف وتسمّي الملفات الغائبة.
"""
import ast
import os
import sys
import zipfile


def parts_listed_by_main(root):
    """أسماء الأجزاء التي يفتحها main.py، مقروءة من قائمة PARTS بلا تشغيل البرنامج."""
    path = os.path.join(root, "main.py")
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read(), path)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "PARTS" for t in node.targets):
            return list(ast.literal_eval(node.value))
    raise SystemExit("main.py: لم تُوجد قائمة PARTS، فلا يمكن التحقق من اكتمال النسخة. التغليف متوقف.")


def missing_parts(root):
    """أجزاء يطلبها main.py ولا توجد في مجلد النسخة."""
    parts_dir = os.path.join(root, "jias_parts")
    return [name for name in parts_listed_by_main(root)
            if not os.path.isfile(os.path.join(parts_dir, name + ".py"))]


def pack(root, target):
    missing = missing_parts(root)
    if missing:
        print("رفض التغليف: هذه الملفات يفتحها main.py ولا توجد في المجلد:")
        for name in missing:
            print("  - jias_parts/" + name + ".py")
        print("لا تُسلَّم نسخة ناقصة: انسخ مجلد jias_parts كاملًا ثم أعد التغليف.")
        raise SystemExit(1)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in {"__pycache__", ".git", "voice_models"}]  # نموذج الصوت حزمة منفصلة
            for name in files:
                full = os.path.join(base, name)
                archive.write(full, os.path.relpath(full, root))
    return target


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("الاستخدام: python package_zip.py <المجلد> <ملف ZIP>")
        raise SystemExit(2)
    print(pack(sys.argv[1], sys.argv[2]))
