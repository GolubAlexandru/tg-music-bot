@echo off
rem Porneste botul si il reporneste automat daca se opreste din cauza unei erori.
rem Merge cu dublu-click sau din Task Scheduler (vezi README.md).
chcp 65001 >nul
title Bot muzica Telegram
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

if not exist ".venv\Scripts\python.exe" (
    echo [EROARE] Nu gasesc .venv\Scripts\python.exe. Vezi pasii de instalare din README.md.
    pause
    exit /b 1
)

echo Opresc botul daca ruleaza deja (ca sa nu porneasca de doua ori)...
rem Se opreste doar tunelul gratuit pornit de bot (cloudflared ... --url http://127.0.0.1:PORT).
rem Un tunel cu nume (serviciul Windows "cloudflared tunnel run", pentru WEBAPP_URL fix) ramane pornit.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*bot.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe'\" | Where-Object { $_.CommandLine -like '*--url*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

:run
echo.
echo [%date% %time%] Pornesc botul. Lasa fereastra deschisa cat vrei sa mearga.
echo Jurnal: logs\bot.log. Ca sa-l opresti: inchide fereastra.
echo.
".venv\Scripts\python.exe" bot.py
set CODE=%ERRORLEVEL%
if "%CODE%"=="3" (
    echo.
    echo [%date% %time%] Botul ruleaza deja intr-o alta fereastra - nu pornesc a doua copie.
    goto :eof
)
if "%CODE%"=="4" (
    echo.
    echo [%date% %time%] Repornesc dupa actualizare ^(/update^)...
    powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe'\" | Where-Object { $_.CommandLine -like '*--url*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
    goto run
)
if "%CODE%"=="0" (
    echo.
    echo [%date% %time%] Botul s-a oprit normal.
    goto :eof
)
echo.
echo [%date% %time%] Botul s-a oprit cu eroare (cod %CODE%). Repornesc in 15 secunde...
rem Opresc si tunelul gratuit ramas, ca sa porneasca unul nou (tunelul cu nume ramane).
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe'\" | Where-Object { $_.CommandLine -like '*--url*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
timeout /t 15 /nobreak >nul
goto run
