@echo off
REM ============================================================
REM  Flux 3D tripmap - local HTTP server for geolocation
REM  Browsers only grant geolocation on https / localhost.
REM  Serves the built pages inside "dist" at http://127.0.0.1:8765/
REM  Usage: run this file, then open the URL it prints.
REM ============================================================
setlocal
cd /d "%~dp0..\dist"
set "PORT=8765"
if not exist "cn\index.html" (
  echo [Flux 3D tripmap] dist\cn\index.html not found - build first.
  echo   py -3 -X utf8 shared\build.py cn
  echo Or open the online version:
  echo   https://www.aiec.fun/tripmap/cn/index.html
  pause
  exit /b 1
)
echo [Flux 3D tripmap] Serving %CD% on http://127.0.0.1:%PORT%/
where py >nul 2>nul
if not errorlevel 1 (
  start "tripmap-local" cmd /c "py -3 -m http.server %PORT% --bind 127.0.0.1"
  goto :open
)
where python >nul 2>nul
if not errorlevel 1 (
  start "tripmap-local" cmd /c "python -m http.server %PORT% --bind 127.0.0.1"
  goto :open
)
echo Python 3 not found. Install Python 3, or open the online version:
echo   https://www.aiec.fun/tripmap/cn/index.html
pause
exit /b 1
:open
timeout /t 3 >nul
start "" "http://127.0.0.1:%PORT%/cn/index.html"
echo If the browser does not ask for location, check the site permission
echo (address bar icon -^> Site settings -^> Location -^> Allow) and reload.
endlocal
