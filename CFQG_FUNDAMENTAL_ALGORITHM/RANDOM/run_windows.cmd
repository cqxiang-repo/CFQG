@echo off
setlocal
cd /d "%~dp0"
python scripts\run_claims.py --config config.json %*
set "CFQG_EXIT=%ERRORLEVEL%"
if not "%CFQG_EXIT%"=="0" echo Run stopped with code %CFQG_EXIT%. See output above and report.md.
exit /b %CFQG_EXIT%
