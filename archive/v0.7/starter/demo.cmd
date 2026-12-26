@echo off
setlocal
chcp 65001 >nul
if not exist "%~dp0runtime\python.exe" (
  echo This launcher is for the Windows kit. In a source checkout use python -m starter demo.
  if /i not "%~1"=="--quiet" pause
  exit /b 2
)
echo AGL  ^|  企业上下文交接演示
echo 正在分进程回放 25 张模拟工单、两版制度。不会连接企业系统。
"%~dp0runtime\python.exe" -B -m starter demo --summary
set "result=%errorlevel%"
if "%result%"=="0" (
  echo 回放完成。打开 index.html 对照改派、暂停与继续办理的原因。
) else (
  echo 回放没有通过。请核对解压目录完整且可写。
)
if /i not "%~1"=="--quiet" pause
exit /b %result%
