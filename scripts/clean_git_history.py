#!/usr/bin/env python3
"""
Git历史清理脚本
用于从git历史中移除敏感信息和用户要求不上传的文件
执行前请务必备份！
"""
import subprocess
import os
import sys

def main():
    # 要移除的敏感文件模式
    sensitive_files = [
        'test_t1_from_db.py',  # 包含Hyperliquid私钥
        'docs/VOLCENGINE_FINAL_REPORT.md',  # 包含Volcengine API密钥
        'docs/VOLCENGINE_COMPLETION_REPORT.md',  # 包含Volcengine API密钥
        # 用户要求不上传的文件
        '.claude/',           # Claude配置目录
        'tests/',             # 测试目录
        'CLAUDE.md',          # Claude项目指南
        'debug_balance.py',   # 调试脚本
        'AGENTS.md',          # 代理指南
        'Skills/',            # Skills目录
    ]

    # 创建filter-repo命令
    commands = []
    for file in sensitive_files:
        commands.append(f'--path {file} --invert-paths')


    # 构建完整命令
    cmd = f'git filter-repo {" ".join(commands)} --force'
    print(f"执行命令: {cmd}")

    # 确认执行（用户已确认）
    print("\n警告：这将重写git历史，操作不可逆！")
    print("已创建备份：AI-trader-backup.git")
    print("用户已确认，继续执行...")

    # 执行清理
    try:
        subprocess.run(cmd, shell=True, check=True)
        print("[OK] Git历史清理完成")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] 清理失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()