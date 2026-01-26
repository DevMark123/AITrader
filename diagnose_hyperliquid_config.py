"""
诊断 Hyperliquid 配置问题

检查系统中所有可能加载 Hyperliquid 私钥的位置
"""

import asyncio
import sqlite3
import os
from pathlib import Path


def check_database_config():
    """检查数据库中的配置"""
    print("\n" + "=" * 80)
    print("1. 检查数据库配置")
    print("=" * 80)

    db_path = Path("ai_trader.db")
    if not db_path.exists():
        print("❌ 数据库文件不存在: ai_trader.db")
        return None

    conn = sqlite3.connect('ai_trader.db')
    cursor = conn.cursor()

    # 查询所有 Hyperliquid 交易所配置
    cursor.execute("""
        SELECT id, user_id, type, name, enabled, testnet,
               substr(secret_key, 1, 20) || '...' as secret_preview,
               length(secret_key) as secret_length
        FROM exchanges
        WHERE type='hyperliquid'
    """)

    results = cursor.fetchall()
    conn.close()

    if not results:
        print("❌ 数据库中没有 Hyperliquid 配置")
        return None

    print(f"\n找到 {len(results)} 个 Hyperliquid 配置:\n")
    for row in results:
        exchange_id, user_id, type_, name, enabled, testnet, secret_preview, secret_length = row
        print(f"  ID: {exchange_id}")
        print(f"  Name: {name}")
        print(f"  User ID: {user_id}")
        print(f"  Enabled: {enabled}")
        print(f"  Testnet: {testnet}")
        print(f"  Secret Key (预览): {secret_preview}")
        print(f"  Secret Key (长度): {secret_length}")

        # 验证格式
        if secret_length:
            if secret_length != 64:
                print(f"  ⚠️  警告: 私钥长度应该是64字符，当前是 {secret_length}")
            else:
                print(f"  ✅ 私钥长度正确")

        print()

    return results


def check_env_config():
    """检查 .env 文件中的配置"""
    print("\n" + "=" * 80)
    print("2. 检查 .env 文件配置")
    print("=" * 80)

    env_path = Path(".env")
    if not env_path.exists():
        print("❌ .env 文件不存在")
        return None

    # 读取 .env 文件
    with open(env_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    hyperliquid_config = {}
    for line in lines:
        line = line.strip()
        if line.startswith('HYPERLIQUID_') and '=' in line:
            key, value = line.split('=', 1)
            hyperliquid_config[key] = value

    if not hyperliquid_config:
        print("⚠️  .env 文件中没有 Hyperliquid 配置")
        return None

    print("\n.env 文件中的 Hyperliquid 配置:\n")
    for key, value in hyperliquid_config.items():
        if 'PRIVATE_KEY' in key:
            # 只显示前10个和后4个字符
            if len(value) > 14:
                masked = f"{value[:10]}...{value[-4:]}"
            else:
                masked = "*" * len(value)
            print(f"  {key}: {masked} (长度: {len(value)})")

            # 验证格式
            if len(value) != 64:
                print(f"    ⚠️  警告: 私钥长度应该是64字符，当前是 {len(value)}")
            elif value.startswith('0x'):
                print(f"    ⚠️  警告: 私钥不应包含0x前缀")
            else:
                print(f"    ✅ 格式正确")
        else:
            print(f"  {key}: {value}")

    print()
    return hyperliquid_config


def check_running_traders():
    """检查正在运行的 trader"""
    print("\n" + "=" * 80)
    print("3. 检查数据库中的 trader 配置")
    print("=" * 80)

    conn = sqlite3.connect('ai_trader.db')
    cursor = conn.cursor()

    # 查询所有 Hyperliquid trader
    cursor.execute("""
        SELECT t.id, t.name, t.is_running, t.initial_balance,
               e.type as exchange_type,
               substr(e.secret_key, 1, 20) || '...' as secret_preview,
               length(e.secret_key) as secret_length
        FROM traders t
        JOIN exchanges e ON t.exchange_id = e.id
        WHERE e.type='hyperliquid'
    """)

    results = cursor.fetchall()
    conn.close()

    if not results:
        print("❌ 数据库中没有使用 Hyperliquid 的 trader")
        return None

    print(f"\n找到 {len(results)} 个使用 Hyperliquid 的 trader:\n")
    for row in results:
        trader_id, name, is_running, balance, exchange_type, secret_preview, secret_length = row
        print(f"  Trader ID: {trader_id}")
        print(f"  Name: {name}")
        print(f"  Is Running: {is_running}")
        print(f"  Balance: ${balance}")
        print(f"  Exchange: {exchange_type}")
        print(f"  Exchange Secret (预览): {secret_preview}")
        print(f"  Exchange Secret (长度): {secret_length}")

        if is_running:
            print(f"  ⚠️  此 trader 正在运行！")

        print()

    return results


def main():
    print("\n" + "=" * 80)
    print(" " * 20 + "Hyperliquid 配置诊断工具")
    print("=" * 80)

    # 1. 检查数据库配置
    db_config = check_database_config()

    # 2. 检查 .env 配置
    env_config = check_env_config()

    # 3. 检查运行中的 trader
    traders = check_running_traders()

    # 总结和建议
    print("\n" + "=" * 80)
    print("诊断总结")
    print("=" * 80)

    if db_config:
        print("\n✅ 数据库中有 Hyperliquid 配置")
        print("   系统应该从数据库读取配置，而不是 .env 文件")
    else:
        print("\n❌ 数据库中没有 Hyperliquid 配置")
        print("   需要通过 Web 界面创建交易所配置")

    if env_config:
        print("\n⚠️  .env 文件中有 Hyperliquid 配置")
        print("   如果数据库配置正确，.env 配置不会被使用")
        print("   除非代码中有地方直接从 settings 读取配置")

    if traders:
        running_count = sum(1 for t in traders if t[2])  # t[2] is is_running
        print(f"\n📊 找到 {len(traders)} 个使用 Hyperliquid 的 trader")
        if running_count > 0:
            print(f"   其中 {running_count} 个正在运行")
            print("\n⚠️  正在运行的 trader 会使用数据库中的配置")
            print("   如果配置错误，需要:")
            print("   1. 停止 trader")
            print("   2. 更新数据库中的 exchanges 表")
            print("   3. 重新启动 trader")

    print("\n" + "=" * 80)
    print("建议的修复步骤")
    print("=" * 80)
    print("""
1. 如果数据库配置为空:
   - 访问 http://localhost:3000
   - 进入 Settings → Exchanges
   - 添加 Hyperliquid 交易所配置
   - 输入正确的 64 字符十六进制私钥（不含 0x）

2. 如果数据库配置已存在但格式错误:
   - 通过 Web 界面更新配置
   - 或使用 SQL 直接更新:
     UPDATE exchanges SET secret_key = '你的64字符私钥' WHERE type = 'hyperliquid'

3. 如果 trader 正在运行:
   - 停止所有运行的 trader
   - 更新配置
   - 重新启动 trader

4. 验证修复:
   - 重启系统: python start.py
   - 查看日志，确认不再出现私钥验证错误
    """)


if __name__ == "__main__":
    main()
