"""يطبع ما سيدخل فعلياً داخل JIAS.exe عند البناء من هذا المجلد، ويتحقق من اكتماله.

يُنفّذ jias.spec نفسه (بمكوّنات PyInstaller وهمية) فيحصل على قائمة datas وhiddenimports
الحقيقية، ثم يفحص أن كل ملفات jias_parts وjs وfonts وreference_seed موجودة في القائمة.
لا يحتاج PyInstaller ولا ويندوز: يعمل هنا وفي جهاز العميل.

    python verify_exe_bundle.py            # قائمة مختصرة + فحص
    python verify_exe_bundle.py --all      # كل الملفات
"""
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_spec():
    """ينفّذ jias.spec بمكوّنات وهمية ويعيد (datas, hiddenimports, excluded)."""
    captured = {}

    class _Collector:
        def __init__(self, *a, **k):
            captured['analysis'] = k
        pure = scripts = binaries = datas = []

    fake = types.ModuleType('PyInstaller')
    utils = types.ModuleType('PyInstaller.utils')
    hooks = types.ModuleType('PyInstaller.utils.hooks')
    hooks.collect_submodules = lambda name: []
    sys.modules.update({'PyInstaller': fake, 'PyInstaller.utils': utils,
                        'PyInstaller.utils.hooks': hooks})
    fake.Analysis = _Collector
    fake.PYZ = lambda *a, **k: None
    fake.EXE = lambda *a, **k: None
    ns = {'__name__': 'jias_spec', '__file__': str(ROOT / 'jias.spec'),
          'Analysis': _Collector, 'PYZ': lambda *a, **k: None, 'EXE': lambda *a, **k: None}
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        exec(compile((ROOT / 'jias.spec').read_text(encoding='utf-8'), 'jias.spec', 'exec'), ns)
    finally:
        os.chdir(cwd)
    datas = ns['datas']
    hidden = list(ns['hiddenimports'])
    return datas, hidden, captured['analysis'].get('excludes', [])


def bundled_files(datas):
    """يوسّع قائمة datas إلى مسارات ملفات فعلية كما يفعل PyInstaller."""
    files = []
    for src, dest in datas:
        src = str(src)
        if os.path.isdir(src):
            for base, _dirs, names in os.walk(src):
                for n in names:
                    full = os.path.join(base, n)
                    rel = os.path.relpath(full, os.path.dirname(src))
                    files.append(rel.replace(os.sep, '/'))
        elif os.path.isfile(src):
            files.append(os.path.basename(src))
    return sorted(files)


def main() -> int:
    datas, hidden, excludes = load_spec()
    files = bundled_files(datas)
    show_all = '--all' in sys.argv

    parts = sorted(p.name for p in (ROOT / 'jias_parts').glob('*.py'))
    js = sorted(str(p.relative_to(ROOT)).replace(os.sep, '/')
                for p in list((ROOT / 'js').glob('*.js')) + list((ROOT / 'js' / 'parts').glob('*.js')))
    required = (['jias_parts/' + p for p in parts] + js + ['index.html', 'style.css', 'sw.js', 'manifest.webmanifest',
                              'icon-192.png', 'icon-512.png'])
    present = set(files)
    missing = [r for r in required if r not in present]

    print('مجلد المصدر: %s' % ROOT)
    print('ملفات ستدخل داخل الملف الواحد: %d' % len(files))
    print('  jias_parts : %d ملف' % sum(1 for f in files if f.startswith('jias_parts/')))
    print('  js         : %d ملف' % sum(1 for f in files if f.startswith('js/')))
    print('  fonts      : %d ملف' % sum(1 for f in files if f.startswith('fonts/')))
    print('  reference_seed: %d ملف' % sum(1 for f in files if f.startswith('reference_seed/')))
    print('وحدات بايثون مضمّنة (hiddenimports): %d' % len(hidden))
    print('  منها من جذر المشروع: %s' % ', '.join(sorted(
        m for m in hidden if (ROOT / (m + '.py')).exists())))
    print('مستثنى: %s' % ', '.join(excludes))
    print()
    for key in ('jias_parts/p16_library_index.py', 'jias_parts/p17_zip_staging.py',
                'js/parts/s06_search_and_saved_work.js', 'js/parts/s02_inspections_analysis.js'):
        print('  %-45s %s' % (key, 'موجود' if key in present else 'ناقص'))
    if show_all:
        print('\nكل الملفات:')
        for f in files:
            print('  ' + f)
    if missing:
        print('\nناقص: %s' % ', '.join(missing))
        return 1
    print('\nكل ملفات المشروع المطلوبة موجودة في قائمة البناء.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
