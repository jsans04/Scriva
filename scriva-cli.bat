@echo off
chcp 65001 >nul
title Scriva CLI
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo Rode o instalar.bat primeiro.
  pause
  exit /b 1
)
if "%~1"=="" (
  echo Comandos do Scriva:
  echo   scriva-cli historico --grep palavra
  echo   scriva-cli transcrever audio.mp3
  echo   scriva-cli reunioes listar
  echo   scriva-cli modelo listar
  echo   scriva-cli testar "texto de exemplo"
  echo   scriva-cli status
  pause
) else (
  "python\python.exe" scriva.py %*
)
