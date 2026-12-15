@echo off
rem Shim so the scheduled task's action never has to be re-registered when the launcher
rem changes. The real logic is in serve_budget.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0serve_budget.ps1"
