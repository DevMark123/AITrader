# NoFX 项目 - 快速启动脚本
# 使用方法：在 PowerShell 中运行 .\activate.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  NoFX AI Trading System" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 激活虚拟环境
Write-Host "🔄 激活虚拟环境..." -ForegroundColor Yellow
& ".\venv\Scripts\Activate.ps1"

# 显示信息
Write-Host ""
Write-Host "✅ 虚拟环境已激活！" -ForegroundColor Green
Write-Host ""
Write-Host "📌 当前 Python:" -ForegroundColor White -NoNewline
python -c "import sys; print(' ' + sys.executable)"
Write-Host "📌 项目目录:" -ForegroundColor White -NoNewline
Write-Host " $PWD" -ForegroundColor Cyan
Write-Host ""
Write-Host "🚀 常用命令：" -ForegroundColor Yellow
Write-Host "   python -m app.main          # 启动服务" -ForegroundColor White
Write-Host "   pip install -r requirements.txt  # 安装依赖" -ForegroundColor White
Write-Host "   deactivate                  # 退出虚拟环境" -ForegroundColor White
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
