@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
docker info >nul 2>&1
if errorlevel 1 goto docker
if not defined AGL_LOCAL_USER set "AGL_LOCAL_USER=%USERNAME%"
echo Starting AGL Studio and OpenViking. The first download may take several minutes.
docker compose -f compose.yaml up -d --wait --wait-timeout 180
if errorlevel 1 goto failed
set "AGL_URL="
for /f "delims=" %%U in ('docker compose -f compose.yaml exec -T studio python -m agl.local open') do set "AGL_URL=%%U"
if not defined AGL_URL goto failed
if not "%AGL_URL:~0,28%"=="http://127.0.0.1:8767/#open=" goto failed
if /i "%~1"=="--print-url" (
  echo %AGL_URL%
  exit /b 0
)
start "" "%AGL_URL%"
if errorlevel 1 goto failed
exit /b 0

:docker
echo Start Docker Desktop using Linux containers and run Start.cmd again.
goto finish
:failed
echo Could not open Studio. Check port 8767 and see README.md for help.
:finish
if /i not "%~1"=="--print-url" pause
exit /b 1
