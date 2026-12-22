@echo off
setlocal DisableDelayedExpansion
set "runner=py -3.13"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe" set runner="%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe"
%runner% -I -B "%~dp0check_runtime.py" %*
set "rc=%errorlevel%"
if "%~1"=="" pause
exit /b %rc%
