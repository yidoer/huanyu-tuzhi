@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set PORT=8777

rem ---- 找一个可用的 Python ----
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( where py >nul 2>nul && set "PY=py" )
if not defined PY (
  echo.
  echo   [错误] 没有找到 Python。
  echo   请先安装 Python 3，或手动在本文件夹运行：
  echo       python -m http.server %PORT%
  echo.
  pause
  exit /b 1
)

echo.
echo   寰宇图志 — 本地预览
echo   正在启动服务器 http://127.0.0.1:%PORT%
echo   （关闭本窗口即停止服务器）
echo.

rem ---- 稍等片刻再开浏览器，确保服务器已就绪 ----
start "" cmd /c "timeout /t 1 >nul & start "" http://127.0.0.1:%PORT%/"

rem ---- 前台运行服务器；关窗口即退出 ----
%PY% -m http.server %PORT%

echo.
echo   服务器已停止。
pause
