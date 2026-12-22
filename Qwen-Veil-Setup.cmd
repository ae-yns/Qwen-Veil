@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "PY_EXE="
for %%V in (3.13 3.12 3.14 3.11) do (
  for /f "usebackq delims=" %%P in (`py -%%V -c "import sys; sys.version_info>=(3,11) and print(sys.executable)" 2^>nul`) do (
    if not defined PY_EXE if exist "%%P" set "PY_EXE=%%P"
  )
)
if not defined PY_EXE (
  for %%D in (Python313 Python312 Python314 Python311) do (
    if not defined PY_EXE if exist "%LOCALAPPDATA%\Programs\Python\%%D\python.exe" set "PY_EXE=%LOCALAPPDATA%\Programs\Python\%%D\python.exe"
    if not defined PY_EXE if exist "%ProgramFiles%\%%D\python.exe" set "PY_EXE=%ProgramFiles%\%%D\python.exe"
  )
)
if not defined PY_EXE (
  for /f "usebackq delims=" %%P in (`py -3 -c "import sys; sys.version_info>=(3,11) and print(sys.executable)" 2^>nul`) do (
    if not defined PY_EXE if exist "%%P" set "PY_EXE=%%P"
  )
)
if not defined PY_EXE (
  for /f "usebackq delims=" %%P in (`python -c "import sys; sys.version_info>=(3,11) and print(sys.executable)" 2^>nul`) do (
    if not defined PY_EXE if exist "%%P" set "PY_EXE=%%P"
  )
)

if not defined PY_EXE (
  echo Python 3.11+ ^(3.13 recommended^) with Tk is required to run Qwen Veil Setup.
  echo Install it via:  winget install Python.Python.3.13
  echo Or download from: https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

if not "%~1"=="" goto :run_cli

set "PYW_EXE="
for %%I in ("%PY_EXE%") do set "PYW_EXE=%%~dpIpythonw.exe"
if not exist "%PYW_EXE%" set "PYW_EXE="
if defined PYW_EXE (
  "%PY_EXE%" -I -c "import tkinter" >nul 2>&1
  if errorlevel 1 set "PYW_EXE="
)
if defined PYW_EXE goto :run_gui_pyw

"%PY_EXE%" -I -B "%~dp0veil_setup_gui.py"
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%

:run_gui_pyw
start "" "%PYW_EXE%" -I -B "%~dp0veil_setup_gui.py"
exit /b 0

:run_cli
"%PY_EXE%" -I -B "%~dp0veil_setup_gui.py" --dispatch %*
exit /b %errorlevel%
