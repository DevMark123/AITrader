@echo off
REM NoFX 项目 - 快速启动脚本 (CMD版本)
REM 使用方法：双击此文件或在 CMD 中运行 activate.bat

echo ========================================
echo   NoFX AI Trading System
echo ========================================
echo.

REM 激活虚拟环境
echo [INFO] Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo [SUCCESS] Virtual environment activated!
echo.
echo Current Python:
python -c "import sys; print(sys.executable)"
echo.
echo Useful commands:
echo    python -m app.main          - Start server
echo    pip install -r requirements.txt  - Install dependencies
echo    deactivate                  - Exit virtual environment
echo.
echo ========================================
pause
