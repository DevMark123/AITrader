#!/usr/bin/env python3
"""
AI-TRADER 一键启动脚本
同时启动后端和前端服务器
"""

import os
import sys
import subprocess
import time
import platform
from pathlib import Path


def print_banner():
    """打印启动横幅"""
    print("=" * 80)
    print("  AI-TRADER 系统启动 (PDM)")
    print("=" * 80)
    print()


def check_pdm():
    """检查 PDM 是否可用"""
    try:
        result = subprocess.run(
            ['pdm', '--version'],
            capture_output=True,
            text=True,
            check=True
        )
        print(f"[OK] PDM 版本: {result.stdout.strip()}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("[错误] PDM 未安装或不在 PATH 中")
        print("\n请先运行: pip install -U pdm")
        print("或运行迁移脚本: python migrate_to_pdm.py")
        return False


def check_node_modules():
    """检查前端依赖"""
    node_modules = Path("web/node_modules")
    if not node_modules.exists():
        print("[警告] 前端依赖未安装，正在安装...")
        os.chdir("web")
        subprocess.run(["npm", "install"], check=True)
        os.chdir("..")
        print("[完成] 前端依赖安装完成")
        print()


def start_backend():
    """启动后端服务器"""
    print("[1/2] 启动后端服务器...")

    if platform.system() == "Windows":
        # Windows: 使用新窗口启动
        cmd = 'start "AI-TRADER Backend" cmd /k "title AI-TRADER Backend && pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"'
        subprocess.run(cmd, shell=True)
    else:
        # Linux/macOS: 后台启动
        cmd = "pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
        subprocess.Popen(cmd, shell=True, executable="/bin/bash")

    print("[完成] 后端服务器已启动")
    return True


def start_frontend():
    """启动前端服务器"""
    print("[2/2] 启动前端服务器...")

    os.chdir("web")

    if platform.system() == "Windows":
        # Windows: 使用新窗口启动
        cmd = 'start "AI-TRADER Frontend" cmd /k "title AI-TRADER Frontend && npm run dev"'
        subprocess.run(cmd, shell=True)
    else:
        # Linux/macOS: 后台启动
        subprocess.Popen("npm run dev", shell=True, executable="/bin/bash")

    os.chdir("..")
    print("[完成] 前端服务器已启动")
    return True


def print_success():
    """打印成功信息"""
    print()
    print("=" * 80)
    print("  系统启动完成！")
    print("=" * 80)
    print()
    print("  后端 API:    http://localhost:8000")
    print("  API 文档:    http://localhost:8000/docs")
    print("  ReDoc:       http://localhost:8000/redoc")
    print("  前端界面:    http://localhost:3000 (或 3001)")
    print()
    print("=" * 80)
    if platform.system() == "Windows":
        print("\n提示：关闭此窗口不会停止服务")
        print("需要停止服务时，请关闭后端和前端窗口")
    else:
        print("\n提示：按下 Ctrl+C 停止所有服务")
    print("=" * 80)
    print()


def main():
    """主函数"""
    print_banner()

    # 检查 PDM
    if not check_pdm():
        sys.exit(1)

    # 检查前端依赖
    check_node_modules()

    # 启动后端
    if not start_backend():
        print("[错误] 后端启动失败")
        sys.exit(1)

    # 等待后端启动
    print("等待后端启动...")
    time.sleep(5)

    # 启动前端
    if not start_frontend():
        print("[错误] 前端启动失败")
        sys.exit(1)

    # 打印成功信息
    print_success()

    # Windows 不需要等待
    if platform.system() != "Windows":
        print("服务运行中，按下 Ctrl+C 停止...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n正在停止服务...")
            print("请手动关闭后端和前端进程")
            sys.exit(0)


if __name__ == "__main__":
    main()
