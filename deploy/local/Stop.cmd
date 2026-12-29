@echo off
setlocal
cd /d "%~dp0" || exit /b 1
docker context inspect --format "{{.Endpoints.docker.Host}}" | "%SystemRoot%\System32\findstr.exe" /B /L /I /C:"npipe:////./pipe/" >nul
if errorlevel 1 (
  echo Select a local Docker Desktop context before using this package.
  pause
  exit /b 1
)
docker compose -f compose.yaml stop
if errorlevel 1 (
  pause
  exit /b 1
)
