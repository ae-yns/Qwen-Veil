@echo off
setlocal EnableExtensions
call "%~dp0Block-Qwen-Desktop-Firewall.cmd" remove
set "rc=%errorlevel%"
if "%~1"=="" pause
exit /b %rc%
