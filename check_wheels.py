# -*- coding: utf-8 -*-
"""يشرح لماذا لا يجد pip نسخة من حزمة مثبّتة: الـwheel الموجود لنسخة بايثون أو عمارة أخرى.

سبب وجود هذا الملف: توقف تركيب numpy==2.2.6 عند صاحب المشروع بهذين السطرين:
    ERROR: Could not find a version that satisfies the requirement numpy==2.2.6 (from versions: none)
    ERROR: No matching distribution found for numpy==2.2.6
وبقية الحزم طُبعت لها «Requirement already satisfied». الرسالة لا تقول السبب: الملف
الموجود في offline_wheels هو numpy-2.2.6-cp313-cp313-win_amd64.whl، أي لبايثون 3.13
ويندوز 64 بت، وpip لا يرى أي مرشح إن كان .venv على نسخة أخرى. هنا نقارن كل حزمة
مطلوبة بما هو مثبّت فعلًا وما هو موجود كـwheel، ونقول الفرق في سطر واحد بلا تخمين.

الخرج إنجليزي ASCII لأن cmd.exe يقرأه بترميز وحدة التحكم.

الاستخدام:
    python check_wheels.py --dir offline_wheels --requirements requirements.txt

رموز الخروج (يقرأها Install_Requirements.cmd):
    0  كل ما تحتاجه requirements مثبّت أو له wheel مطابق: التركيب بلا إنترنت يكفي
    2  حزم لا يوجد لها wheel هنا: تحتاج الإنترنت
    3  يوجد wheel لكنه لنسخة بايثون أو عمارة أخرى: القرار للمستخدم
"""
import glob
import os
import platform
import sys
import sysconfig


def interpreter_line():
    bits = 64 if sys.maxsize > 2 ** 32 else 32
    return "[ENV] Python %d.%d.%d | %d-bit | %s | %s" % (
        sys.version_info[0], sys.version_info[1], sys.version_info[2],
        bits, platform.system() or os.name, sys.executable)


def platform_text():
    """«64-bit Windows» من المفسّر نفسه، لا من وسم sysconfig."""
    bits = 64 if sys.maxsize > 2 ** 32 else 32
    return "%d-bit %s" % (bits, platform.system() or os.name)


def current_tags():
    """(وسم بايثون الحالي، وسم النظام) كما تُكتب في أسماء الـwheel."""
    cp = "cp%d%d" % sys.version_info[:2]
    plat = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    return cp, plat


def parse_wheel(path):
    """اسم wheel -> أجزاؤه، أو None لملف لا يشبه wheel."""
    name = os.path.basename(path)
    if not name.endswith(".whl"):
        return None
    parts = name[:-4].split("-")
    if len(parts) < 5:
        return None
    return {
        "file": name,
        "package": parts[0].lower(),
        "version": parts[1],
        "python": parts[-3].split("."),
        "abi": parts[-2].split("."),
        "platform": parts[-1].split("."),
    }


def _same_package(a, b):
    return a.lower().replace("_", "-") == b.lower().replace("_", "-")


def compatible(wheel, cp, plat):
    """هل يقبل هذا الـwheel مفسّر بايثون الحالي؟ (وسم py3 يعني ملفًا نقيًا يعمل في أي نسخة)"""
    python_ok = cp in wheel["python"] or "py3" in wheel["python"] or "py2.py3" in wheel["python"]
    if not python_ok:
        return False
    for tag in wheel["platform"]:
        if tag == "any" or tag == plat:
            return True
        if tag.startswith("manylinux") and plat.startswith("linux"):
            return True
        if tag.startswith("win") and plat.startswith("win"):
            return True
        if tag.startswith("macosx") and plat.startswith("macosx"):
            return True
    return False


def read_requirements(path):
    """أسطر requirements بلا تعليقات وبلا فراغات."""
    out = []
    with open(path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.split("#")[0].strip()
            if line:
                out.append(line)
    return out


def _requirement(text):
    """Requirement من packaging (المرفق مع pip أو المثبّت)، وإلا None."""
    for module in ("pip._vendor.packaging.requirements", "packaging.requirements"):
        try:
            mod = __import__(module, fromlist=["Requirement"])
            return mod.Requirement(text)
        except Exception:
            continue
    return None


def name_of(text):
    req = _requirement(text)
    if req is not None:
        return req.name.lower().replace("_", "-")
    return text.split("=")[0].split(">")[0].split("<")[0].split("[")[0].strip().lower().replace("_", "-")


def installed_ok(text):
    """True: مثبّت ويحقق الشرط. False: غير مثبّت أو لا يحققه. None: تعذّر الفحص."""
    req = _requirement(text)
    if req is None:
        return None
    try:
        from importlib.metadata import version
        found = version(req.name)
    except Exception:
        return False
    try:
        return bool(req.specifier.contains(found, prereleases=True))
    except Exception:
        return True


def inspect(dir_path, requirements_path):
    """يجمع الحالة: (مثبّت، له wheel مطابق، wheel لغير هذه النسخة، بلا wheel)."""
    cp, plat = current_tags()
    wheels = [w for w in (parse_wheel(p) for p in glob.glob(os.path.join(dir_path, "*.whl"))) if w]
    already, ready, wrong_python, absent = [], [], [], []
    for text in read_requirements(requirements_path):
        name = name_of(text)
        if installed_ok(text):
            already.append(name)
            continue
        here = [w for w in wheels if _same_package(w["package"], name)]
        matching = [w for w in here if compatible(w, cp, plat)]
        if matching:
            ready.append(name)
        elif here:
            wrong_python.append((name, here[0]))
        else:
            absent.append(name)
    return {"cp": cp, "plat": plat, "wheels": wheels, "already": already,
            "ready": ready, "wrong_python": wrong_python, "absent": absent}


def _needs(wheel):
    """"Python 3.13, 64-bit Windows" من وسم الـwheel، للقول لا للتخمين."""
    python_tags = [t for t in wheel["python"] if t.startswith("cp") and len(t) >= 5]
    if python_tags:
        tag = python_tags[0]
        python_text = "Python %s.%s" % (tag[2], tag[3:])
    else:
        python_text = "any Python 3"
    platform_tag = wheel["platform"][0] if wheel["platform"] else "any platform"
    if platform_tag.startswith("win"):
        platform_text = "64-bit Windows" if "amd64" in platform_tag or "win_amd64" in platform_tag else "32-bit Windows"
    elif platform_tag == "any":
        platform_text = "any platform"
    else:
        platform_text = platform_tag
    return "%s, %s" % (python_text, platform_text)


SUPPORTED = "Python 3.10 to 3.14, 64-bit Windows"


def diagnose():
    """بعد فشل pip: يقول أي مفسّر عنده، وما الذي يدعمه المشروع، بلا لوم ولا تخمين."""
    bits = 64 if sys.maxsize > 2 ** 32 else 32
    print(interpreter_line())
    print("[STOP] pip could not get a prebuilt wheel for this interpreter.")
    print("       This project needs %s. This interpreter is Python %d.%d.%d, %s."
          % (SUPPORTED, sys.version_info[0], sys.version_info[1], sys.version_info[2], platform_text()))
    if bits == 32:
        print("       32-bit Python has no prebuilt numpy 2 wheel at all: that alone is the cause.")
    elif sys.version_info[:2] < (3, 10) or sys.version_info[:2] > (3, 14):
        print("       That version is outside the range, so numpy has no prebuilt wheel for it.")
    else:
        print("       The version is inside the range, so the cause is the download, not the Python:")
        print("       check the internet, or a proxy or antivirus that blocks pypi.org.")
    print("       Nothing was compiled and nothing was installed.")
    return 1


def main(argv):
    if "--diagnose" in argv:
        return diagnose()
    if "--env" in argv:
        # يُستدعى وحده في أول كل سكربت: نسخة بايثون والمعمارية من المفسّر نفسه.
        print(interpreter_line())
        return 0
    dir_path = "offline_wheels"
    requirements_path = "requirements.txt"
    for i, arg in enumerate(argv):
        if arg == "--dir" and i + 1 < len(argv):
            dir_path = argv[i + 1]
        elif arg == "--requirements" and i + 1 < len(argv):
            requirements_path = argv[i + 1]

    print(interpreter_line())
    if not os.path.isdir(dir_path):
        print("[WHEELS] there is no %s folder here: every package has to come from the internet." % dir_path)
        return 2
    if not os.path.isfile(requirements_path):
        print("[STOP] %s is missing, so nothing can be checked." % requirements_path)
        return 2

    state = inspect(dir_path, requirements_path)
    total = len(state["already"]) + len(state["ready"]) + len(state["wrong_python"]) + len(state["absent"])
    print("[WHEELS] %s holds %d wheel(s); %d of %d requirements need something installed"
          % (dir_path, len(state["wheels"]), total - len(state["already"]), total))

    for name, wheel in state["wrong_python"]:
        print("[WHEELS] %s: the only wheel here is %s, which needs %s."
              % (name, wheel["file"], _needs(wheel)))
        print("         This interpreter is Python %d.%d.%d, %s, so pip sees no candidate at all."
              % (sys.version_info[0], sys.version_info[1], sys.version_info[2], platform_text()))
    if state["absent"]:
        print("[WHEELS] no wheel here at all for: %s" % ", ".join(state["absent"]))
    if state["ready"]:
        print("[WHEELS] ready to install from %s: %s" % (dir_path, ", ".join(state["ready"])))

    if state["wrong_python"]:
        print("")
        print("[STOP] The offline wheels were built for another Python than this one.")
        print("       Two ways forward:")
        print("       1. install the missing package(s) from the internet into this .venv now (keeps what is installed);")
        print("       2. rebuild the .venv with Python 3.13, which is what the offline wheels are built for.")
        print("       Option 1 is tried next and works when pypi.org has a prebuilt wheel for this Python.")
        return 3
    if state["absent"]:
        print("[WHEELS] %d package(s) have to come from the internet." % len(state["absent"]))
        return 2
    print("[WHEELS] everything needed is already installed or here as a matching wheel.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
