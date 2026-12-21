@echo off
title MySchool Learn
cd /d "%~dp0"
echo Starting MySchool Learn at http://127.0.0.1:5070  (close this window to stop it)
start "" http://127.0.0.1:5070
python app.py
