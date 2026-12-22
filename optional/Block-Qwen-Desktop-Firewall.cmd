@echo off
setlocal EnableExtensions

rem Optional opt-in Windows Firewall helper for native Qwen Code Desktop.
rem Strictly targets %LOCALAPPDATA%\Qwen Code Desktop\qwen-code-desktop.exe ONLY.
rem Never modifies msedgewebview2.exe, other apps, or Brave agent-browser.
rem Not needed for standalone Veil.py (which uses offline-locked Brave/Edge directly).

set "ACTION=%~1"
if "%ACTION%"=="" (
    echo Optional Windows Firewall rule for Qwen Code Desktop
    echo   Target: %LOCALAPPDATA%\Qwen Code Desktop\qwen-code-desktop.exe
    echo   ^(Never touches msedgewebview2.exe, other apps, or Brave.^)
    echo.
    echo   1  Add outbound block rule ^(requires Admin/UAC^)
    echo   2  Remove outbound block rule ^(requires Admin/UAC^)
    echo   3  Check current rule status
    echo.
    set /p "PICK=Choose 1-3: "
    if "%PICK%"=="1" set "ACTION=add"
    if "%PICK%"=="2" set "ACTION=remove"
    if "%PICK%"=="3" set "ACTION=status"
)

if /i "%ACTION%"=="--add" set "ACTION=add"
if /i "%ACTION%"=="--remove" set "ACTION=remove"
if /i "%ACTION%"=="--status" set "ACTION=status"

set "RULE_NAME=Block Qwen Code Desktop Outbound"
set "TARGET_EXE=%LOCALAPPDATA%\Qwen Code Desktop\qwen-code-desktop.exe"

if /i "%ACTION%"=="status" (
    powershell -NoProfile -Command "$r = Get-NetFirewallRule -DisplayName '%RULE_NAME%' -ErrorAction SilentlyContinue; if ($r) { $r | Select-Object DisplayName,Enabled,Direction,Action,Profile | Format-Table -AutoSize; $r | Get-NetFirewallApplicationFilter | Format-List Program } else { Write-Host 'Rule is NOT installed.' }"
    goto :done
)

if /i "%ACTION%"=="add" (
    if not exist "%TARGET_EXE%" (
        echo Qwen Code Desktop executable not found at: "%TARGET_EXE%"
        exit /b 1
    )
    powershell -NoProfile -Command "$exe = ('%TARGET_EXE%').Replace(\"'\",\"''\"); $cmd = \"New-NetFirewallRule -DisplayName '%RULE_NAME%' -Description 'Blocks outbound traffic from qwen-code-desktop.exe only.' -Direction Outbound -Action Block -Program '$exe' -Profile Any -Enabled True\"; if (-not (Get-NetFirewallRule -DisplayName '%RULE_NAME%' -ErrorAction SilentlyContinue)) { Start-Process powershell -Verb RunAs -Wait -ArgumentList @('-NoProfile','-Command',$cmd) } else { Write-Host 'Rule already exists.' }"
    powershell -NoProfile -Command "$r = Get-NetFirewallRule -DisplayName '%RULE_NAME%' -ErrorAction SilentlyContinue; if ($r) { Write-Host 'OK: Rule active.'; $r | Select-Object DisplayName,Enabled,Direction,Action | Format-Table -AutoSize } else { Write-Host 'Rule not found (UAC may have been cancelled).'; exit 1 }"
    goto :done
)

if /i "%ACTION%"=="remove" (
    powershell -NoProfile -Command "$cmd = \"Remove-NetFirewallRule -DisplayName '%RULE_NAME%' -ErrorAction SilentlyContinue\"; Start-Process powershell -Verb RunAs -Wait -ArgumentList @('-NoProfile','-Command',$cmd)"
    powershell -NoProfile -Command "if (Get-NetFirewallRule -DisplayName '%RULE_NAME%' -ErrorAction SilentlyContinue) { Write-Host 'Rule still present (UAC may have been cancelled).'; exit 1 } else { Write-Host 'OK: Rule removed.' }"
    goto :done
)

echo Cancelled or invalid option.
exit /b 1

:done
if "%~1"=="" pause
exit /b %errorlevel%
