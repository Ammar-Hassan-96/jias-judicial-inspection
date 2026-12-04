@echo off
rem Starts JIAS WITH Wi-Fi access for phones/tablets (HTTPS + one-time pairing code). Trusted private network only.
rem Needs openssl (free). Git for Windows includes it. Without openssl it starts LOCAL only (this computer) instead.
set "JIAS_LAN=1"
call "%~dp0run.bat"
