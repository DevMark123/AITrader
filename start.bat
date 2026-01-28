@echo off
chcp 65001 > nul
echo ========================================
echo  AI-TRADER 系统启动 (PDM)
echo ========================================
echo.

REM 检查 PDM
pdm --version >nul 2>&1
if errorlevel 1 (
    echo [错误] PDM 未安装或不在 PATH 中
    echo.
    echo 请先运行: pip install -U pdm
    echo 或运行迁移脚本: python migrate_to_pdm.py
    echo.
    pause
    exit /b 1
)

echo [OK] PDM 已就绪
echo.

REM 启动后端
echo [1/2] 启动后端服务器...
start "AI-TRADER Backend" cmd /k "title AI-TRADER Backend && pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

REM 等待后端启动
echo 等待后端启动...
timeout /t 5 /nobreak > nul

REM 检查前端依赖
if not exist "web\node_modules" (
    echo [警告] 前端依赖未安装，正在安装...
    cd web
    call npm install
    cd ..
)

REM 启动前端
echo [2/2] 启动前端服务器...
start "AI-TRADER Frontend" cmd /k "title AI-TRADER Frontend && cd web && npm run dev"

echo.
echo ========================================
echo  系统启动完成！
echo ========================================
echo.
echo  后端 API:    http://localhost:8000
echo  API 文档:    http://localhost:8000/docs
echo  前端界面:    http://localhost:3000 (或 3001)
echo.
echo  按任意键关闭此窗口...
echo  提示：关闭启动窗口不会停止服务
echo  需要停止服务时，请关闭后端和前端窗口
echo ========================================
pause > nul
