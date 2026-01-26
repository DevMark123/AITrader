#!/bin/bash

echo "========================================"
echo " AI-TRADER 系统启动"
echo "========================================"
echo ""

# 检查虚拟环境
if [ ! -f "venv/bin/activate" ]; then
    echo "[错误] 虚拟环境不存在，请先运行："
    echo "  python3 -m venv venv"
    echo "  source venv/bin/activate"
    echo "  pip install -e ."
    echo ""
    exit 1
fi

# 启动后端
echo "[1/2] 启动后端服务器..."
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

# 等待后端启动
echo "等待后端启动..."
sleep 5

# 检查前端依赖
if [ ! -d "web/node_modules" ]; then
    echo "[警告] 前端依赖未安装，正在安装..."
    cd web
    npm install
    cd ..
fi

# 启动前端
echo "[2/2] 启动前端服务器..."
cd web
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "========================================"
echo " 系统启动完成！"
echo "========================================"
echo ""
echo " 后端 API:    http://localhost:8000"
echo " API 文档:    http://localhost:8000/docs"
echo " 前端界面:    http://localhost:3000 (或 3001)"
echo ""
echo " 按下 Ctrl+C 停止所有服务"
echo "========================================"

# 等待信号
trap "echo ''; echo '正在停止服务...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM

wait
