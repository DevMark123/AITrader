#!/bin/bash

echo "========================================"
echo " AI-TRADER 系统启动 (PDM)"
echo "========================================"
echo ""

# 检查 PDM
if ! command -v pdm &> /dev/null; then
    echo "[错误] PDM 未安装或不在 PATH 中"
    echo ""
    echo "请先运行: pip install -U pdm"
    echo "或运行迁移脚本: python3 migrate_to_pdm.py"
    echo ""
    exit 1
fi

echo "[OK] PDM 已就绪"
echo ""

# 启动后端
echo "[1/2] 启动后端服务器..."
pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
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
