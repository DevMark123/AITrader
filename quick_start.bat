@echo off
REM ==============================================================================
REM AI-TRADER 快速安装脚本
REM ==============================================================================
REM 此脚本将自动安装所有依赖并初始化数据库
REM ==============================================================================

echo.
echo ===============================================================================
echo   AI-TRADER 快速安装脚本
echo ===============================================================================
echo.

REM 检查Python版本
echo [1/7] 检查Python版本...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python未安装或不在PATH中
    echo 请安装Python 3.10或更高版本: https://www.python.org/
    pause
    exit /b 1
)

for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo [OK] Python版本: %PYTHON_VERSION%
echo.

REM 检查Node.js版本
echo [2/7] 检查Node.js版本...
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js未安装或不在PATH中
    echo 请安装Node.js 16或更高版本: https://nodejs.org/
    pause
    exit /b 1
)

for /f "tokens=1" %%i in ('node --version') do set NODE_VERSION=%%i
echo [OK] Node.js版本: %NODE_VERSION%
echo.

REM 创建.env文件
echo [3/7] 创建配置文件...
if not exist .env (
    copy .env.example .env >nul
    echo [OK] .env文件已创建
) else (
    echo [OK] .env文件已存在
)
echo.

REM 创建虚拟环境
echo [4/7] 创建Python虚拟环境...
if not exist venv (
    python -m venv venv
    echo [OK] 虚拟环境已创建
) else (
    echo [OK] 虚拟环境已存在
)
echo.

REM 激活虚拟环境并安装依赖
echo [5/7] 安装Python依赖（这可能需要几分钟）...
call venv\Scripts\activate.bat

echo.
echo 安装核心框架...
pip install fastapi uvicorn[standard] python-multipart --quiet
echo 安装数据库...
pip install sqlalchemy aiosqlite alembic --quiet
echo 安装验证库...
pip install pydantic pydantic-settings email-validator --quiet
echo 安装认证库...
pip install "python-jose[cryptography]" "passlib[bcrypt]" pyotp bcrypt --quiet
echo 安装HTTP客户端...
pip install httpx --quiet
echo 安装AI服务...
pip install openai anthropic --quiet
echo 安装数据处理库...
pip install numpy pandas --quiet
echo 安装工具库...
pip install python-dotenv loguru tenacity aiofiles qrcode --quiet
echo 安装交易所SDK...
pip install ccxt binance-connector python-binance hyperliquid-python-sdk --quiet
echo 安装任务调度...
pip install apscheduler --quiet
echo 安装监控...
pip install prometheus-client --quiet

echo [OK] Python依赖安装完成
echo.

REM 安装前端依赖
echo [6/7] 安装前端依赖...
cd web
if not exist node_modules (
    call npm install
    echo [OK] 前端依赖安装完成
) else (
    echo [OK] 前端依赖已存在
)
cd ..
echo.

REM 初始化数据库
echo [7/7] 初始化数据库...
if exist ai_trader.db (
    echo [WARN] 数据库已存在，跳过初始化
) else (
    python init_db.py
    if errorlevel 1 (
        echo [ERROR] 数据库初始化失败
        pause
        exit /b 1
    )
    echo [OK] 数据库初始化完成
)
echo.

echo ===============================================================================
echo   安装完成！
echo ===============================================================================
echo.
echo 下一步:
echo   1. 运行: python start.py
echo   2. 打开浏览器访问: http://localhost:3000
echo.
echo 如遇问题，请查看:
echo   - SETUP.md - 完整安装指南
echo   - TROUBLESHOOTING.md - 故障排除指南
echo.
echo ===============================================================================
pause
