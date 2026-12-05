@echo off
rem Starts JIAS WITH Wi-Fi access for phones/tablets (HTTPS + one-time pairing code).
rem Trusted private network only. Needs openssl (free); Git for Windows includes it.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تشغيل البرنامج مع فتحه على الهاتف أو التابلت

set "OPENSSL="
where openssl >nul 2>nul
if not errorlevel 1 set "OPENSSL=1"
if not defined OPENSSL if exist "%ProgramFiles%\Git\usr\bin\openssl.exe" (
  set "PATH=%ProgramFiles%\Git\usr\bin;%PATH%"
  set "OPENSSL=1"
)
if not defined OPENSSL if exist "%ProgramFiles(x86)%\Git\usr\bin\openssl.exe" (
  set "PATH=%ProgramFiles(x86)%\Git\usr\bin;%PATH%"
  set "OPENSSL=1"
)

if not defined OPENSSL (
  echo ============================================================
  echo  فتح البرنامج على الهاتف أو التابلت يحتاج أداة openssl المجانية،
  echo  وهي غير موجودة على هذا الجهاز.
  echo.
  echo  الحل: ثبّت Git for Windows المجاني ^(جواه openssl^)، ثم شغّل هذا
  echo  الملف مرة أخرى.
  echo.
  echo  وسأشغّل لك البرنامج الآن على هذا الحاسوب فقط، وبياناتك كما هي.
  echo ============================================================
  echo.
  pause
  call "%~dp0run.bat"
  exit /b 0
)

set "JIAS_LAN=1"
call "%~dp0run.bat"
