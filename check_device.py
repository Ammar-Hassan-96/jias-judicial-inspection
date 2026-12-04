"""Checks this computer (RAM, graphics card) and recommends a free local AI model. Standard library only.
Run at install time: python check_device.py   (add --json for machine-readable output)"""
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys


def ram_gb() -> float:
    try:
        if os.name == "nt":
            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
            ms = MS(); ms.l = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)); return ms.total / 2**30
        if sys.platform == "darwin":
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)) / 2**30
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 2**20
    except Exception:
        pass
    return 0.0


def gpu_info() -> dict:
    """Returns {'name':..., 'vram_gb':...} for an NVIDIA card, or Apple silicon (shared memory), else {}."""
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], text=True, timeout=10).splitlines()[0]
            name, mem = [x.strip() for x in out.split(",")]
            return {"name": name, "vram_gb": int(mem) / 1024}
        except Exception:
            pass
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return {"name": "Apple silicon (shared memory)", "vram_gb": 0.0, "apple_silicon": True}
    return {}


def recommend(ram: float, gpu: dict) -> dict:
    vram = gpu.get("vram_gb", 0.0)
    if vram >= 8 or (gpu.get("apple_silicon") and ram >= 16):
        model, why = "qwen2.5:7b", "رسومات كافية لتشغيل نموذج 7B بسرعة جيدة."
    elif ram >= 16:
        model, why = "qwen2.5:7b", "ذاكرة 16 جيجا أو أكثر تكفي لنموذج 7B على المعالج، لكنه أبطأ (دقائق للمهمة الواحدة)."
    elif ram >= 8:
        model, why = "qwen2.5:3b", "ذاكرة 8 جيجا: النموذج 3B هو الخيار الآمن. 7B قد يبطئ الجهاز أو يتوقف. أغلق البرامج الأخرى أثناء التحليل."
    else:
        model, why = "qwen2.5:1.5b", "ذاكرة أقل من 8 جيجا: لا يوصى بنموذج أكبر. استخدم OCR والبحث بدون الذكاء الاصطناعي أو رقِّ الذاكرة."
    return {"ram_gb": round(ram, 1), "gpu": gpu or None, "recommended_model": model, "reason": why,
            "ollama_command": f"ollama pull {model}", "set_model": f"OLLAMA_MODEL={model}"}


def main() -> int:
    info = recommend(ram_gb(), gpu_info())
    if "--json" in sys.argv:
        print(json.dumps(info, ensure_ascii=False)); return 0
    print(f"ذاكرة الجهاز: {info['ram_gb']} جيجا | كرت الرسومات: {(info['gpu'] or {}).get('name', 'لا يوجد/غير معروف')}")
    print(f"النموذج الموصى به: {info['recommended_model']}")
    print(f"السبب: {info['reason']}")
    print(f"للتثبيت (مرة واحدة، يحتاج إنترنت): {info['ollama_command']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
