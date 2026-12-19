@echo off
REM BlitzCoder CLI Entry Point for Windows

setlocal
set SCRIPT_DIR=%~dp0
set PYTHONUTF8=1

where python >nul 2>nul
if %errorlevel%==0 (
    python "%SCRIPT_DIR%blitzcoder" %*
) else (
    py -3 "%SCRIPT_DIR%blitzcoder" %*
)
endlocal
