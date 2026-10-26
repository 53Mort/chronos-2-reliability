@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Chronos 一键启动
cd /d "%~dp0"

echo ============================================================
echo   Chronos-2 时序预测与可靠性监测平台  v1.0
echo ============================================================
echo.

rem ---------- 环境检查 ----------
if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到 .venv 虚拟环境。
    echo        请先在项目根目录执行：
    echo            py -3.11 -m venv .venv
    echo            .\.venv\Scripts\python.exe -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
    echo            .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

if not exist "frontend\package.json" (
    echo [错误] 未找到 frontend 目录，请在项目根目录双击本脚本。
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [1/4] 首次运行，正在安装前端依赖（npm install）...
    pushd frontend
    call npm install
    if errorlevel 1 (
        echo [错误] npm install 失败，请确认已安装 Node.js 18+ 并加入 PATH。
        popd
        pause
        exit /b 1
    )
    popd
) else (
    echo [1/4] 前端依赖已就绪
)

call :check_port 8000 "后端"
if errorlevel 1 exit /b 1
call :check_port 5173 "前端"
if errorlevel 1 exit /b 1

rem ---------- 启动后端 ----------
echo [2/4] 启动后端  http://127.0.0.1:8000 ...
start "Chronos Backend" /d "%~dp0" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

set /a TRIES=0
:wait_backend
set /a TRIES+=1
curl -s -o nul http://127.0.0.1:8000/api/health
if not errorlevel 1 goto backend_ready
if %TRIES% geq 40 goto backend_failed
ping -n 2 127.0.0.1 >nul
goto wait_backend

:backend_failed
echo.
echo [错误] 后端 40 秒内未就绪，请查看 "Chronos Backend" 窗口中的报错。
pause
exit /b 1

:backend_ready
echo       后端已就绪

if exist "data\interim\household_clean.parquet" (
    curl -s -X POST http://127.0.0.1:8000/api/datasets/register-sample >nul 2>&1
    echo       内置样例数据集已检查
) else (
    echo       未找到样例数据，可稍后在「数据集管理」上传 CSV
)

rem ---------- 启动前端 ----------
echo [3/4] 启动前端  http://127.0.0.1:5173 ...
start "Chronos Frontend" /d "%~dp0frontend" cmd /k "npm run dev"

set /a TRIES=0
:wait_frontend
set /a TRIES+=1
curl -s -o nul http://127.0.0.1:5173/
if not errorlevel 1 goto frontend_ready
if %TRIES% geq 40 goto frontend_failed
ping -n 2 127.0.0.1 >nul
goto wait_frontend

:frontend_failed
echo.
echo [错误] 前端 40 秒内未就绪，请查看 "Chronos Frontend" 窗口中的报错。
pause
exit /b 1

:frontend_ready
echo       前端已就绪

rem ---------- 打开浏览器 ----------
echo [4/4] 打开浏览器 ...
start "" "http://127.0.0.1:5173"

echo.
echo ============================================================
echo   启动完成。关闭弹出的两个服务窗口即可停止服务。
echo.
echo     管理台     http://127.0.0.1:5173
echo     数据大屏   http://127.0.0.1:5173/screen
echo     接口文档   http://127.0.0.1:8000/docs
echo ============================================================
echo.
timeout /t 12 >nul
exit /b 0

rem ---------- 子过程：端口检查 ----------
:check_port
curl -s -o nul --max-time 2 http://127.0.0.1:%1/
if not errorlevel 1 (
    echo [错误] 端口 %1 已被占用（%2 可能已在运行）。
    echo        查看占用：netstat -ano ^| findstr :%1
    echo        结束占用：taskkill /PID 进程号 /F
    echo        或直接关闭上一次启动的服务窗口后重试。
    pause
    exit /b 1
)
exit /b 0
