@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "PY_CMD="
for %%V in (3.13 3.12 3.14 3.11) do (
  if not defined PY_CMD (
    py -%%V -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -%%V"
  )
)
if not defined PY_CMD if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe" (
  set "PY_CMD="%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe""
)
if not defined PY_CMD (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD (
  echo Python 3.11+ ^(3.13 recommended^) with Tk is required to run Qwen Veil Setup.
  echo Install it via:  winget install Python.Python.3.13
  echo Or download from: https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

if "%~1"=="" (
  set "PYW_EXE="
  for /f "usebackq delims=" %%P in (`%PY_CMD% -I -c "import os, sys, tkinter; exe=sys.executable; w=os.path.join(os.path.dirname(exe),'pythonw.exe'); print(w if os.path.isfile(w) else '')" 2^>nul`) do set "PYW_EXE=%%P"
  if defined PYW_EXE (
    start "" "%PYW_EXE%" -I -B "%~dp0veil_setup_gui.py"
    exit /b 0
  )
  %PY_CMD% -I -B "%~dp0veil_setup_gui.py"
  set "rc=%errorlevel%"
  if not "%rc%"=="0" pause
  exit /b %rc%
)

%PY_CMD% -I -B "%~dp0veil_setup_gui.py" --dispatch %*
exit /b %errorlevel%
