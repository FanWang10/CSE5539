@echo off
rem Shim so the scheduled task's action is a short path with no arguments to quote, the same
rem pattern as serve_budget.cmd. The real work is in install_llama_cpp.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_llama_cpp.ps1"
