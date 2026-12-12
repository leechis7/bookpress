@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv-build
if errorlevel 1 goto :failed
".venv-build\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto :failed
".venv-build\Scripts\python.exe" scripts\build_windows.py
if errorlevel 1 goto :failed
echo.
echo Versioned release package: dist\release
pause
exit /b 0
:failed
echo.
echo Build failed. See the error above. Python 3.11+ 64-bit is required.
pause
exit /b 1
