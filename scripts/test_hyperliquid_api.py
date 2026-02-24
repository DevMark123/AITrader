"""Hyperliquid API 测试脚本。

测试 user_fills() API 返回的数据格式，用于验证：
1. 是否包含 closedPnl 字段（平仓盈亏）
2. 是否包含杠杆信息
3. 时间戳格式（秒/毫秒）
4. 成交方向字段

使用方法:
    python scripts/test_hyperliquid_api.py

注意: 需要在 .env 文件中配置有效的 HYPERLIQUID_PRIVATE_KEY
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings
from app.exchanges.hyperliquid_sdk import HyperliquidSDK


def print_header(text: str):
    """打印标题（支持中文）。"""
    print("=" * 80)
    print(text)
    print("=" * 80)
    print()


def print_section(text: str):
    """打印章节标题。"""
    print("-" * 80)
    print(text)
    print("-" * 80)


async def main():
    """主测试函数。"""
    print_header("Hyperliquid API 测试 - user_fills() 数据格式验证")

    # 检查私钥配置
    private_key = settings.HYPERLIQUID_PRIVATE_KEY
    if hasattr(private_key, 'get_secret_value'):
        private_key = private_key.get_secret_value()

    if not private_key or private_key == "your-hyperliquid-private-key-without-0x":
        print("错误: 未配置有效的 Hyperliquid 私钥")
        print("请在 .env 文件中设置 HYPERLIQUID_PRIVATE_KEY")
        return

    # 初始化 Hyperliquid SDK
    print("1. 初始化 Hyperliquid SDK...")
    try:
        config = {
            "private_key": private_key,
            "testnet": settings.HYPERLIQUID_TESTNET
        }
        sdk = HyperliquidSDK(config)

        # 连接
        print("   正在连接...")
        await sdk.connect()
        print("   [OK] 连接成功")
        print()

    except Exception as e:
        print(f"   [ERROR] 连接失败: {e}")
        return

    # 获取用户成交历史
    print("2. 调用 user_fills() API...")
    try:
        from hyperliquid.info import Info

        fills = sdk.info.user_fills(address=sdk.address)
        print(f"   获取到 {len(fills)} 条成交记录")
        print()

    except Exception as e:
        print(f"   [ERROR] API 调用失败: {e}")
        import traceback
        traceback.print_exc()
        return

    if not fills:
        print("   [WARNING] 没有成交记录，测试结束")
        return

    # 打印原始数据结构
    print("3. 原始数据结构（前3条）:")
    print_section("数据样本")
    for i, fill in enumerate(fills[:3], 1):
        print(f"\n记录 #{i}:")
        print(json.dumps(fill, indent=2, ensure_ascii=False))
    print()

    # 验证关键字段
    print("4. 验证关键字段:")
    print_section("字段验证")

    first_fill = fills[0]

    # 检查 closedPnl
    print("   closedPnl (平仓盈亏):")
    if 'closedPnl' in first_fill:
        print(f"      [OK] 存在，值: {first_fill['closedPnl']}")
        # 统计有多少条包含 closedPnl
        with_closed_pnl = sum(1 for f in fills if 'closedPnl' in f and f['closedPnl'] != 0)
        print(f"      [STATS] {with_closed_pnl}/{len(fills)} 条记录包含非零 closedPnl")
    else:
        print("      [X] 不存在")

    print()

    # 检查杠杆信息
    print("   杠杆信息 (leverage):")
    if 'leverage' in first_fill:
        print(f"      [OK] 存在，值: {first_fill['leverage']}")
    else:
        print("      [X] 不存在（需要从持仓推断）")

    print()

    # 检查时间戳
    print("   时间戳 (time):")
    if 'time' in first_fill:
        time_value = first_fill['time']
        print(f"      [OK] 存在，原始值: {time_value}")

        # 判断是秒还是毫秒
        if time_value > 10000000000:  # 毫秒时间戳大于这个值
            time_type = "毫秒"
            dt = datetime.fromtimestamp(time_value / 1000)
        else:
            time_type = "秒"
            dt = datetime.fromtimestamp(time_value)

        print(f"      [FORMAT] 格式: {time_type}时间戳")
        print(f"      [DATETIME] 转换后: {dt}")
    else:
        print("      [X] 不存在")

    print()

    # 检查成交方向
    print("   成交方向 (side/sz):")
    if 'sz' in first_fill:
        sz = float(first_fill['sz'])  # 转换为数字
        print(f"      [OK] 存在，sz: {sz}")

        # 正数表示买入，负数表示卖出
        side = "BUY (买入/开多)" if sz > 0 else "SELL (卖出/平空)"
        print(f"      [SIDE] 方向: {side}")
    else:
        print("      [X] 不存在")

    print()

    # 检查其他重要字段
    print("5. 其他重要字段:")
    print_section("完整字段列表")

    important_fields = [
        'coin',      # 币种
        'px',        # 成交价格
        'sz',        # 成交数量
        'side',      # 订单方向
        'oid',       # 订单ID
        'time',      # 成交时间
        'fee',       # 手续费
        'closedPnl', # 平仓盈亏
        'startPosition', # 起始仓位
        'leverage',  # 杠杆
    ]

    for field in important_fields:
        if field in first_fill:
            value = first_fill[field]
            print(f"   [OK] {field:20s}: {value}")
        else:
            print(f"   [X]  {field:20s}: 不存在")

    print()

    # 统计信息
    print("6. 统计信息:")
    print_section("数据统计")

    coins = set(f.get('coin') for f in fills if 'coin' in f)
    print(f"   涉及币种: {', '.join(sorted(coins))}")

    total_pnl = sum(float(f.get('closedPnl', 0)) for f in fills)
    print(f"   总平仓盈亏: {total_pnl:.4f} USDC")

    with_closed_pnl = [f for f in fills if 'closedPnl' in f and f['closedPnl'] != 0]
    print(f"   已平仓交易: {len(with_closed_pnl)} 条")

    print()

    # 保存完整数据到文件
    print("7. 保存完整数据到文件...")
    output_file = Path("data/hyperliquid_fills_sample.json")
    output_file.parent.mkdir(exist_ok=True)

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(fills, f, indent=2, ensure_ascii=False)

    print(f"   [OK] 已保存到: {output_file}")
    print()

    # 关闭连接
    print("8. 清理...")
    await sdk.disconnect()
    print("   [OK] 连接已关闭")
    print()

    print_header("测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
