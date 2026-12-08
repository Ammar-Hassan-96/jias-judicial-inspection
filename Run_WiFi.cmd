@echo off
rem Starts JIAS WITH Wi-Fi access for phones/tablets (HTTPS + one-time pairing code).
rem Trusted private network only. The HTTPS certificate is made INSIDE the program,
rem so nothing has to be installed on this computer first.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Run the program and open it on your phone or tablet
set "JIAS_LAN=1"
if exist "%~dp0JIAS.exe" (
  echo Starting JIAS with phone access.
  echo Read the address and the one-time pairing code printed in this window.
  echo.
  "%~dp0JIAS.exe"
  exit /b %errorlevel%
)
call "%~dp0run.bat"
