@echo off
chcp 65001 >nul
title Stop Clipboard Fix Daemon
set "PIDFILE=%~dp0hotkey.pid"
if not exist "%PIDFILE%" (
  echo Daemon is not running.
  ping -n 3 127.0.0.1 >nul
  exit /b 0
)
set /p PID=<"%PIDFILE%"
taskkill /PID %PID% /F >nul 2>&1
if %ERRORLEVEL%==0 (
  echo Daemon stopped.
) else (
  echo Stop failed; process may have exited.
)
del "%PIDFILE%" >nul 2>&1
ping -n 3 127.0.0.1 >nul