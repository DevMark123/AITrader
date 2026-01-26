@echo off
echo 正在停止后端进程...
taskkill /F /IM python.exe >nul 2>&1

echo 等待进程结束...
timeout /t 2 /nobreak >nul

echo 删除数据库锁定文件...
del /F /Q ai_trader.db-shm >nul 2>&1
del /F /Q ai_trader.db-wal >nul 2>&1

echo 数据库文件保留 (ai_trader.db)

echo 启动后端...
start "AI-TRADER Backend" ./venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

echo 完成！
pause
