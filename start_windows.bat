@echo off
setlocal
title SmartPark AI
cd /d "%~dp0"
if not exist "start_local.py" (
  echo The project files are not next to this file.
  echo If you opened it from inside the ZIP, extract the whole ZIP first: right-click it, then "Extract All".
  echo Then double-click start_windows.bat in the extracted folder.
  pause
  exit /b 1
)
rem To force one Python, set SMARTPARK_PYTHON to the full path of its python.exe.
rem Use the Python launcher if it is there, otherwise "python".
set "PY="
if defined SMARTPARK_PYTHON set PY="%SMARTPARK_PYTHON%"
if not defined PY py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=py -3"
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
