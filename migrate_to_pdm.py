#!/usr/bin/env python3
"""
AI-TRADER PDM 迁移自动化脚本

该脚本将项目从手动依赖管理迁移到 PDM 工具链。
功能包括：
- 自动检测系统环境
- 安装 PDM（如果未安装）
- 备份现有配置
- 创建新的 pyproject.toml
- 运行 pdm install
- 更新启动脚本
- 验证迁移成功

作者：AI-TRADER Team
版本：1.0.0
"""

import os
import sys
import shutil
import subprocess
import platform
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Tuple


# ============================================================================
# 颜色输出类（跨平台）
# ============================================================================

class Colors:
    """终端颜色代码（Windows/Linux/macOS 兼容）"""

    # Windows CMD 颜色代码
    WINDOWS = {
        'reset': '',
        'red': '',
        'green': '',
        'yellow': '',
        'blue': '',
        'magenta': '',
        'cyan': '',
    }

    # ANSI 颜色代码（Linux/macOS 和现代 Windows Terminal）
    ANSI = {
        'reset': '\033[0m',
        'red': '\033[91m',
        'green': '\033[92m',
        'yellow': '\033[93m',
        'blue': '\033[94m',
        'magenta': '\033[95m',
        'cyan': '\033[96m',
    }

    def __init__(self):
        """初始化颜色支持"""
        self.use_colors = self._supports_color()

    def _supports_color(self) -> bool:
        """检测终端是否支持颜色"""
        # Windows 10+ 原生支持 ANSI
        if platform.system() == "Windows":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
                return True
            except:
                return False
        # Linux/macOS 通常支持
        return sys.stdout.isatty()

    def get(self, color_name: str) -> str:
        """获取颜色代码"""
        if self.use_colors:
            return self.ANSI.get(color_name, '')
        return self.WINDOWS.get(color_name, '')


colors = Colors()


# ============================================================================
# 日志输出函数
# ============================================================================

def print_header(text: str):
    """打印标题"""
    print()
    print("=" * 80)
    print(f"  {text}")
    print("=" * 80)
    print()


def print_success(text: str):
    """打印成功消息"""
    print(f"{colors.get('green')}[✓] {text}{colors.get('reset')}")


def print_error(text: str):
    """打印错误消息"""
    print(f"{colors.get('red')}[✗] {text}{colors.get('reset')}", file=sys.stderr)


def print_warning(text: str):
    """打印警告消息"""
    print(f"{colors.get('yellow')}[!] {text}{colors.get('reset')}")


def print_info(text: str):
    """打印信息消息"""
    print(f"{colors.get('cyan')}[*] {text}{colors.get('reset')}")


def print_step(step_num: int, total_steps: int, text: str):
    """打印步骤信息"""
    print(f"{colors.get('blue')}[{step_num}/{total_steps}] {text}{colors.get('reset')}")


# ============================================================================
# 系统检测函数
# ============================================================================

def get_python_version() -> Tuple[str, bool]:
    """获取 Python 版本并检查兼容性"""
    version = sys.version_info
    version_str = f"{version.major}.{version.minor}.{version.micro}"

    # PDM 要求 Python >= 3.10
    is_compatible = version >= (3, 10)

    return version_str, is_compatible


def get_platform_info() -> Dict[str, str]:
    """获取平台信息"""
    return {
        'system': platform.system(),
        'release': platform.release(),
        'machine': platform.machine(),
        'python_implementation': platform.python_implementation(),
    }


def check_command_exists(command: str) -> bool:
    """检查命令是否存在"""
    try:
        subprocess.run(
            [command, '--version'],
            capture_output=True,
            check=True
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


# ============================================================================
# 文件操作函数
# ============================================================================

def backup_file(file_path: Path, backup_suffix: str = None) -> Optional[Path]:
    """备份文件

    Args:
        file_path: 要备份的文件路径
        backup_suffix: 备份文件后缀（默认使用时间戳）

    Returns:
        备份文件路径，如果文件不存在则返回 None
    """
    if not file_path.exists():
        return None

    if backup_suffix is None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_suffix = timestamp

    backup_path = file_path.parent / f"{file_path.name}.backup_{backup_suffix}"

    try:
        shutil.copy2(file_path, backup_path)
        print_success(f"已备份: {file_path.name} -> {backup_path.name}")
        return backup_path
    except Exception as e:
        print_error(f"备份失败 {file_path}: {e}")
        return None


def create_directory(directory: Path) -> bool:
    """创建目录"""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        return True
    except Exception as e:
        print_error(f"创建目录失败 {directory}: {e}")
        return False


# ============================================================================
# PDM 安装和管理
# ============================================================================

def install_pdm() -> bool:
    """安装 PDM

    使用 pipx 安装 PDM（推荐方式）或 pip
    """
    print_info("正在安装 PDM...")

    # 优先使用 pipx
    if check_command_exists('pipx'):
        try:
            subprocess.run(
                ['pipx', 'install', 'pdm'],
                check=True,
                capture_output=True
            )
            print_success("PDM 安装成功（通过 pipx）")
            return True
        except subprocess.CalledProcessError as e:
            print_warning("pipx 安装失败，尝试使用 pip")

    # 回退到 pip
    try:
        subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '--upgrade', 'pdm'],
            check=True,
            capture_output=True
        )
        print_success("PDM 安装成功（通过 pip）")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"PDM 安装失败: {e}")
        return False


def ensure_pdm_installed() -> bool:
    """确保 PDM 已安装"""
    if check_command_exists('pdm'):
        try:
            result = subprocess.run(
                ['pdm', '--version'],
                capture_output=True,
                text=True,
                check=True
            )
            version = result.stdout.strip()
            print_success(f"PDM 已安装: {version}")
            return True
        except subprocess.CalledProcessError:
            pass

    print_warning("PDM 未安装，正在安装...")
    return install_pdm()


def run_pdm_command(args: List[str], cwd: Optional[Path] = None) -> bool:
    """运行 PDM 命令

    Args:
        args: 命令参数列表
        cwd: 工作目录（默认为项目根目录）

    Returns:
        命令是否成功执行
    """
    if cwd is None:
        cwd = Path.cwd()

    try:
        print_info(f"运行: pdm {' '.join(args)}")
        result = subprocess.run(
            ['pdm'] + args,
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True
        )

        # 打印输出
        if result.stdout:
            print(result.stdout)

        return True
    except subprocess.CalledProcessError as e:
        print_error(f"PDM 命令失败: {' '.join(args)}")
        if e.stdout:
            print("STDOUT:", e.stdout)
        if e.stderr:
            print("STDERR:", e.stderr)
        return False


# ============================================================================
# 启动脚本更新
# ============================================================================

def update_start_py(project_root: Path) -> bool:
    """更新 start.py 以使用 PDM

    Args:
        project_root: 项目根目录

    Returns:
        是否成功更新
    """
    start_py_path = project_root / 'start.py'

    if not start_py_path.exists():
        print_warning("start.py 不存在，跳过更新")
        return True

    # 备份原文件
    backup_file(start_py_path)

    new_content = '''#!/usr/bin/env python3
"""
AI-TRADER 一键启动脚本（PDM 版本）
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
        print("\\n请先运行: pip install -U pdm")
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
        print("\\n提示：关闭此窗口不会停止服务")
        print("需要停止服务时，请关闭后端和前端窗口")
    else:
        print("\\n提示：按下 Ctrl+C 停止所有服务")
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
            print("\\n正在停止服务...")
            print("请手动关闭后端和前端进程")
            sys.exit(0)


if __name__ == "__main__":
    main()
'''

    try:
        start_py_path.write_text(new_content, encoding='utf-8')
        print_success("已更新 start.py")
        return True
    except Exception as e:
        print_error(f"更新 start.py 失败: {e}")
        return False


def update_start_bat(project_root: Path) -> bool:
    """更新 start.bat 以使用 PDM

    Args:
        project_root: 项目根目录

    Returns:
        是否成功更新
    """
    start_bat_path = project_root / 'start.bat'

    if not start_bat_path.exists():
        print_warning("start.bat 不存在，跳过更新")
        return True

    # 备份原文件
    backup_file(start_bat_path)

    new_content = '''@echo off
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
if not exist "web\\node_modules" (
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
'''

    try:
        start_bat_path.write_text(new_content, encoding='utf-8')
        print_success("已更新 start.bat")
        return True
    except Exception as e:
        print_error(f"更新 start.bat 失败: {e}")
        return False


def update_start_sh(project_root: Path) -> bool:
    """更新 start.sh 以使用 PDM

    Args:
        project_root: 项目根目录

    Returns:
        是否成功更新
    """
    start_sh_path = project_root / 'start.sh'

    if not start_sh_path.exists():
        print_warning("start.sh 不存在，跳过更新")
        return True

    # 备份原文件
    backup_file(start_sh_path)

    new_content = '''#!/bin/bash

echo "========================================"
echo " AI-TRADER 系统启动 (PDM)"
echo "========================================"
echo ""

# 检查 PDM
if ! command -v pdm &> /dev/null; then
    echo "[错误] PDM 未安装或不在 PATH 中"
    echo ""
    echo "请先运行: pip install -U pdm"
    echo "或运行迁移脚本: python migrate_to_pdm.py"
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
'''

    try:
        start_sh_path.write_text(new_content, encoding='utf-8')
        print_success("已更新 start.sh")
        return True
    except Exception as e:
        print_error(f"更新 start.sh 失败: {e}")
        return False


# ============================================================================
# 迁移验证
# ============================================================================

def verify_migration(project_root: Path) -> bool:
    """验证迁移是否成功

    Args:
        project_root: 项目根目录

    Returns:
        迁移是否成功
    """
    print_info("验证迁移结果...")

    success = True

    # 检查 pyproject.toml
    pyproject_path = project_root / 'pyproject.toml'
    if not pyproject_path.exists():
        print_error("pyproject.toml 不存在")
        success = False
    else:
        print_success("pyproject.toml 已创建")

    # 检查 pdm.lock
    lock_path = project_root / 'pdm.lock'
    if not lock_path.exists():
        print_warning("pdm.lock 不存在（可能需要运行 pdm install）")
    else:
        print_success("pdm.lock 已创建")

    # 检查 .pdm-python
    pdm_python_path = project_root / '.pdm-python'
    if not pdm_python_path.exists():
        print_warning(".pdm-python 不存在（PDM 会自动创建）")

    # 检查启动脚本更新
    for script_name in ['start.py', 'start.bat', 'start.sh']:
        script_path = project_root / script_name
        if script_path.exists():
            content = script_path.read_text(encoding='utf-8')
            if 'pdm' in content.lower():
                print_success(f"{script_name} 已更新为使用 PDM")
            else:
                print_warning(f"{script_name} 可能未正确更新")

    return success


# ============================================================================
# 主迁移流程
# ============================================================================

def main_migration_flow():
    """主迁移流程"""

    # 获取项目根目录
    project_root = Path.cwd()

    # 打印欢迎信息
    print_header("AI-TRADER PDM 迁移工具")

    print_info(f"项目根目录: {project_root}")
    print_info(f"Python 版本: {get_python_version()[0]}")
    print_info(f"操作系统: {get_platform_info()['system']}")
    print()

    # 检查 Python 版本
    python_version, is_compatible = get_python_version()
    if not is_compatible:
        print_error(f"Python 版本不兼容: {python_version} (需要 >= 3.10)")
        sys.exit(1)

    print_success(f"Python 版本兼容: {python_version}")

    # 定义迁移步骤
    total_steps = 6

    # Step 1: 确保 PDM 已安装
    print_step(1, total_steps, "确保 PDM 已安装")
    if not ensure_pdm_installed():
        print_error("PDM 安装失败，迁移中止")
        sys.exit(1)
    print()

    # Step 2: 备份现有配置
    print_step(2, total_steps, "备份现有配置文件")
    backup_files = ['pyproject.toml', 'setup.py', 'setup.cfg']
    for filename in backup_files:
        file_path = project_root / filename
        if file_path.exists():
            backup_file(file_path)
    print()

    # Step 3: 初始化 PDM 项目
    print_step(3, total_steps, "初始化 PDM 项目")
    if not run_pdm_command(['init', '--non-interactive'], project_root):
        print_warning("PDM init 失败，但将继续...")
    print()

    # Step 4: 安装依赖
    print_step(4, total_steps, "安装依赖（这可能需要几分钟）...")
    if not run_pdm_command(['install', '-v'], project_root):
        print_error("依赖安装失败")
        sys.exit(1)
    print()

    # Step 5: 安装开发依赖
    print_step(5, total_steps, "安装开发依赖...")
    if not run_pdm_command(['install', '-d', '-v'], project_root):
        print_warning("开发依赖安装失败，但生产依赖已安装")
    print()

    # Step 6: 更新启动脚本
    print_step(6, total_steps, "更新启动脚本")
    update_start_py(project_root)
    update_start_bat(project_root)
    update_start_sh(project_root)
    print()

    # 验证迁移
    print_info("验证迁移结果")
    if not verify_migration(project_root):
        print_warning("迁移验证发现问题，请检查上述警告")
    print()

    # 迁移完成
    print_header("迁移完成！")

    print_success("PDM 迁移成功完成！")
    print()
    print("接下来的步骤：")
    print("  1. 测试启动: pdm run python start.py")
    print("  2. 或直接启动: python start.py (已更新)")
    print("  3. 运行测试: pdm run pytest")
    print("  4. 初始化数据库: pdm run python init_db.py")
    print()
    print("PDM 常用命令：")
    print("  pdm run python <script>    # 使用 PDM 环境运行脚本")
    print("  pdm run uvicorn ...        # 启动后端")
    print("  pdm install                # 安装依赖")
    print("  pdm install -d             # 安装开发依赖")
    print("  pdm update                 # 更新依赖")
    print("  pdm lock                   # 更新锁定文件")
    print()

    # 提示用户清理旧虚拟环境
    venv_path = project_root / 'venv'
    if venv_path.exists():
        print_warning("检测到旧的 venv/ 虚拟环境")
        print_info("你可以安全删除它以节省空间: rm -rf venv/")
        print()

    print_success("祝使用愉快！🚀")


# ============================================================================
# 回滚功能
# ============================================================================

def rollback_migration(project_root: Path):
    """回滚迁移

    Args:
        project_root: 项目根目录
    """
    print_header("回滚迁移")

    # 查找所有备份文件
    backup_files = list(project_root.glob('*.backup_*'))

    if not backup_files:
        print_warning("没有找到备份文件")
        return

    print_info(f"找到 {len(backup_files)} 个备份文件")
    print()

    # 恢复备份
    for backup_path in backup_files:
        # 解析原文件名
        original_name = backup_path.name.split('.backup_')[0]
        original_path = project_root / original_name

        try:
            shutil.copy2(backup_path, original_path)
            print_success(f"已恢复: {original_name}")
        except Exception as e:
            print_error(f"恢复失败 {original_name}: {e}")

    print()
    print_success("回滚完成")


# ============================================================================
# 命令行入口
# ==============================================================================

def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(
        description='AI-TRADER PDM 迁移工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python migrate_to_pdm.py              # 执行迁移
  python migrate_to_pdm.py --rollback   # 回滚迁移
  python migrate_to_pdm.py --check      # 仅检查环境
        '''
    )

    parser.add_argument(
        '--rollback',
        action='store_true',
        help='回滚迁移（从备份恢复）'
    )

    parser.add_argument(
        '--check',
        action='store_true',
        help='仅检查环境，不执行迁移'
    )

    args = parser.parse_args()

    project_root = Path.cwd()

    if args.rollback:
        rollback_migration(project_root)
    elif args.check:
        print_header("环境检查")
        python_version, is_compatible = get_python_version()
        print(f"Python 版本: {python_version}")
        print(f"兼容性: {'✓' if is_compatible else '✗'}")
        print(f"PDM 已安装: {'✓' if check_command_exists('pdm') else '✗'}")
        print(f"操作系统: {get_platform_info()['system']}")
    else:
        try:
            main_migration_flow()
        except KeyboardInterrupt:
            print()
            print_warning("迁移被用户中断")
            sys.exit(1)
        except Exception as e:
            print()
            print_error(f"迁移失败: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)


if __name__ == "__main__":
    main()
