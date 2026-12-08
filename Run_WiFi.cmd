@echo off
rem Starts JIAS WITH Wi-Fi access for phones/tablets (HTTPS + one-time pairing code).
rem Trusted private network only. Needs openssl (free); Git for Windows includes it.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Run the program and open it on your phone or tablet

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
  echo  Opening the program on your phone or tablet needs the free openssl tool,
  echo  and it is not present on this computer.
  echo.
  echo  Fix: install Git for Windows, it includes openssl, then run this
  echo  file again.
  echo.
  echo  I will start the program now on this computer only; your data is untouched.
  echo ============================================================
  echo.
  pause
  call "%~dp0run.bat"
  exit /b 0
)

set "JIAS_LAN=1"
call "%~dp0run.bat"
