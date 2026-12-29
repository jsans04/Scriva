@echo off
chcp 65001 >nul
title Scriva - ditado por voz
cd /d "%~dp0"
if exist "python\pythonw.exe" (
  start "" "python\pythonw.exe" scriva.py
) else (
  echo Rode o instalar.bat primeiro.
  pause
)
