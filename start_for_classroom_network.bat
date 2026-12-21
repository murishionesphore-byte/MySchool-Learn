@echo off
title MySchool Learn (classroom network)
cd /d "%~dp0"
echo Other computers on this network can open MySchool Learn at:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do echo    http://%%a:5070
echo Close this window to stop it.
set MYSCHOOL_HOST=0.0.0.0
start "" http://127.0.0.1:5070
python app.py
