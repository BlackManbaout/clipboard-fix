@echo off
title Clipboard Fix Daemon
start "" "%~dp0clipboard_fix_daemon.exe" --daemon %*
echo Daemon started. Press Ctrl+Alt+C to fix clipboard. Run stop_daemon.bat to stop.
ping -n 4 127.0.0.1 >nul