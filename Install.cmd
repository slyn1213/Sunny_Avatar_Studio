@echo off
setlocal
cd /d "%~dp0"
py -3.11 -B -X utf8 install.py
if errorlevel 1 pause
