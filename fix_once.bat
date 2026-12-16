@echo off
chcp 65001 >nul
title Clipboard Fix (once)
set "PY=py -3"
where py >nul 2>&1 || set "PY=python"
%PY% "%~dp0clipboard_fix.py" --once %*
echo.
pause <nul