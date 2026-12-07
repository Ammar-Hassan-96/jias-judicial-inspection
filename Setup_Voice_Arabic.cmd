@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ================================================
echo   تشغيل البحث الصوتي العربي (مرة واحدة)
echo ================================================
echo.
echo هذا الملف لا ينزّل شيئًا من الإنترنت. نموذج الصوت يأتي مع حزمة التحديث
echo داخل مجلد voice_models، وهذا الملف يتأكد من وجوده ومن تثبيت المحرك.
echo.

if not exist "voice_models" (
  echo [ناقص] مجلد voice_models غير موجود.
  echo شغّل حزمة التحديث install_vX.bat أولًا، ثم أعد تشغيل هذا الملف.
  goto :end
)

if not exist "voice_models\faster-whisper-small-ct2\model.bin" (
  echo [ناقص] ملف النموذج voice_models\faster-whisper-small-ct2\model.bin غير موجود.
  echo أعد فك حزمة التحديث كاملة داخل مجلد البرنامج.
  goto :end
)

if exist ".venv\Scripts\python.exe" (
  set PY=.venv\Scripts\python.exe
) else (
  set PY=python
)

%PY% -c "import faster_whisper" 2>nul
if errorlevel 1 (
  echo [تثبيت] محرك التعرف على الصوت غير مثبت. جارٍ التثبيت من مجلد wheels إن وجد...
  if exist "wheels" (
    %PY% -m pip install --no-index --find-links wheels faster-whisper
  ) else (
    %PY% -m pip install faster-whisper
  )
)

%PY% -c "import faster_whisper; print('[تم] محرك الصوت جاهز')"
echo.
echo [تم] البحث الصوتي جاهز. افتح البرنامج من run.bat، وستجد زر «اسأل بصوتك» داخل لوحة المساعد.
:end
echo.
pause
