@echo off
setlocal
title SmartPark AI
cd /d "%~dp0"
rem Use the Python launcher if it is there, otherwise "python".
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3.11 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  echo Then double-click this file again.
  pause
  exit /b 1
)
%PY% start_local.py %*
if errorlevel 1 pause
endlocal
