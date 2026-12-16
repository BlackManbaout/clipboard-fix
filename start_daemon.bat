@echo off
chcp 65001 >nul
title Clipboard Fix Daemon
set "PYW=pyw"
where pyw >nul 2>&1 || set "PYW=pythonw"
start "" %PYW% "%~dp0clipboard_fix.py" --daemon %*
echo Daemon started. Press Ctrl+Alt+C to fix clipboard. Run stop_daemon.bat to stop.
ping -n 4 127.0.0.1 >nul