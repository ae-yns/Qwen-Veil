@echo off
setlocal DisableDelayedExpansion
set "runner=py -3.13"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe" set runner="%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe"
%runner% -I -B "%~dp0setup_veil.py" install %*
set "rc=%errorlevel%"
if "%~1"=="" pause
exit /b %rc%
