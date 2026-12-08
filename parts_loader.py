# -*- coding: utf-8 -*-
"""فتح أجزاء البرنامج (jias_parts) جزءًا جزءًا بدل فتحها كلها في سطر واحد.

السبب: وصلت عميلًا نسخة فيها main.py يطلب jias_parts/p23_voice.py والمجلد لا يحويه،
فتوقف البرنامج كله عند الإقلاع (FileNotFoundError) وتعطّل العمل لا الصوت وحده.
هنا يُفتح كل جزء وحده: الملف الناقص أو التالف يُسجَّل باسمه وسببه، ويستمر الباقي.
"""


def load(parts, parts_dir, namespace):
    """ينفّذ كل جزء في namespace نفسه بترتيبه، ويعيد {اسم الجزء: سبب تعذّر تحميله}."""
    import os
    errors = {}
    for name in parts:
        path = os.path.join(parts_dir, name + ".py")
        try:
            with open(path, encoding="utf-8") as handle:
                source = handle.read()
        except FileNotFoundError:
            errors[name] = "الملف غير موجود: " + path
            continue
        except OSError as exc:
            errors[name] = "تعذّرت قراءته (%s): %s" % (type(exc).__name__, exc)
            continue
        try:
            exec(compile(source, path, "exec"), namespace)
        except Exception as exc:  # جزء تالف لا يُسقط الباقي
            if type(exc).__name__ == "ConfigRefused":  # إعداد يخالف وعد العزل: يُوقف الإقلاع
                raise
            errors[name] = "خطأ عند التحميل (%s): %s" % (type(exc).__name__, exc)
    if errors:
        print("=" * 70)
        print("نسخة ناقصة: %d من أجزاء البرنامج لم يُحمَّل، وما يعتمد عليه غير متاح:" % len(errors))
        for name in errors:
            print("  - %s: %s" % (name, errors[name]))
        print("البرنامج يعمل ببقية الأجزاء. للإصلاح: انسخ مجلد jias_parts كاملًا من النسخة الأصلية، ولا تستبدل ملفات فردية.")
        print("=" * 70)
    return errors


def require_app(namespace, errors):
    """بلا كائن التطبيق لا معنى للاستمرار: رسالة واحدة واضحة بدل أثر بايثون."""
    if "app" in namespace:
        return
    raise SystemExit(
        "تعذّر تشغيل البرنامج: الأجزاء الأساسية ناقصة (%s). انسخ مجلد النسخة كاملًا من جديد."
        % (", ".join(sorted(errors)) or "سبب غير معروف")
    )
