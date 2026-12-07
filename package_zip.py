import os, sys, zipfile
root, target = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {"__pycache__", ".git", "voice_models"}]  # نموذج الصوت حزمة منفصلة
        for name in files:
            full = os.path.join(base, name)
            archive.write(full, os.path.relpath(full, root))

