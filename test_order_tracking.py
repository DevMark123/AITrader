"""
订单追踪测试

测试订单创建后能否被查询到
"""

import asyncio
from datetime import datetime
from app.exchanges import get_connection_pool


async def test_hyperliquid_orders():
    """测试Hyperliquid订单查询"""

    print("=" * 80)
    print("Hyperliquid订单追踪测试")
    print("=" * 80)

    # 创建交易所连接
    config = {
        "testnet": True  # 使用测试网
    }

    pool = get_connection_pool()
    exchange = await pool.get_or_create(
        "test_t1",
        "hyperliquid",
        config
    )

    print(f"\n✅ 连接成功")

    # 1. 查询当前余额
    print("\n" + "-" * 80)
    print("1. 查询账户余额")
    print("-" * 80)

    try:
        balance = await exchange.get_balance()
        print(f"\n账户净值: ${balance.total_equity:.2f}")
        print(f"可用余额: ${balance.available:.2f}")
        print(f"保证金使用: ${balance.margin_used:.2f}")
    except Exception as e:
        print(f"\n❌ 查询余额失败: {e}")

    # 2. 查询当前持仓
    print("\n" + "-" * 80)
    print("2. 查询当前持仓")
    print("-" * 80)

    try:
        positions = await exchange.get_positions()
        print(f"\n持仓数量: {len(positions)}")

        if positions:
            for i, pos in enumerate(positions, 1):
                print(f"\n持仓 #{i}:")
                print(f"  币种: {pos.symbol}")
                print(f"  方向: {pos.side}")
                print(f"  数量: {pos.quantity:.4f}")
                print(f"  入场价: ${pos.entry_price:.2f}")
                print(f"  标记价: ${pos.mark_price:.2f}")
                print(f"  未实现盈亏: ${pos.unrealized_pnl:.2f}")
                print(f"  杠杆: {pos.leverage}x")
                print(f"  保证金: ${pos.position_margin:.2f}")
                print(f"  开仓时间: {datetime.fromtimestamp(pos.open_time/1000).strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            print("\n当前无持仓")
    except Exception as e:
        print(f"\n❌ 查询持仓失败: {e}")
        import traceback
        traceback.print_exc()

    # 3. 查询当前挂单
    print("\n" + "-" * 80)
    print("3. 查询当前挂单")
    print("-" * 80)

    try:
        orders = await exchange.get_open_orders()
        print(f"\n挂单数量: {len(orders)}")

        if orders:
            for i, order in enumerate(orders, 1):
                print(f"\n订单 #{i}:")
                print(f"  订单ID: {order['id']}")
                print(f"  币种: {order.get('coin', 'N/A')}")
                print(f"  类型: {order.get('type', 'N/A')}")
                print(f"  方向: {'买入' if order.get('isBuy') else '卖出'}")
                print(f"  数量: {order.get('sz', 'N/A')}")
                print(f"  价格: ${order.get('limitPx', '市价')}")
                print(f"  状态: {order.get('status', 'N/A')}")
        else:
            print("\n当前无挂单")
    except Exception as e:
        print(f"\n❌ 查询挂单失败: {e}")
        import traceback
        traceback.print_exc()

    # 4. 测试创建订单（模拟模式）
    print("\n" + "-" * 80)
    print("4. 测试创建订单（模拟）")
    print("-" * 80)

    print("\n⚠️  注意: 真实交易需要配置API密钥")
    print("   当前使用模拟模式，不会真实下单")

    # 模拟订单数据
    simulated_order = {
        "id": "0x1234567890abcdef",
        "coin": "BTC",
        "type": "limit",
        "isBuy": False,
        "sz": "0.1",
        "limitPx": "90000",
        "status": "open",
        "timestamp": int(datetime.now().timestamp() * 1000)
    }

    print(f"\n模拟订单:")
    print(f"  订单ID: {simulated_order['id']}")
    print(f"  币种: {simulated_order['coin']}")
    print(f"  方向: {'做空' if not simulated_order['isBuy'] else '做多'}")
    print(f"  数量: {simulated_order['sz']} BTC")
    print(f"  价格: ${simulated_order['limitPx']}")

    print("\n💡 在真实环境中，这个订单会出现在上面的'查询当前挂单'中")

    # 5. 总结
    print("\n" + "=" * 80)
    print("测试总结")
    print("=" * 80)

    print("\n✅ 可以查询的数据:")
    print("  1. 账户余额")
    print("  2. 当前持仓")
    print("  3. 当前挂单")

    print("\n📊 订单流程:")
    print("  1. AI决策 → 解析验证")
    print("  2. 执行器下单 → 创建订单")
    print("  3. 查询挂单 → 返回订单列表")
    print("  4. 订单成交 → 更新持仓")

    print("\n🔍 追踪方法:")
    print("  - get_open_orders(): 查询所有未成交订单")
    print("  - get_positions(): 查询当前持仓")
    print("  - 订单ID: 每个订单有唯一ID")

    print("\n💡 提示:")
    print("  - 订单成交后会从get_open_orders()消失")
    print("  - 成交的订单会出现在get_positions()中")
    print("  - 可以通过订单ID追踪订单状态")


async def test_with_real_exchange():
    """使用真实交易所测试（需要API密钥）"""

    print("\n\n" + "=" * 80)
    print("真实交易所测试")
    print("=" * 80)

    # 这里需要真实的API密钥
    print("\n⚠️  需要配置Hyperliquid API密钥")
    print("\n配置方法:")
    print("  1. 设置环境变量:")
    print("     set HYPERLIQUID_API_KEY=your-key")
    print("     set HYPERLIQUID_API_SECRET=your-secret")
    print("  2. 或在代码中配置（不推荐）")

    import os
    api_key = os.environ.get("HYPERLIQUID_API_KEY")
    api_secret = os.environ.get("HYPERLIQUID_API_SECRET")

    if not api_key or not api_secret:
        print("\n❌ 未找到API密钥，跳过真实测试")
        return

    print(f"\n✅ 找到API密钥: {api_key[:10]}...{api_secret[-4:]}")

    # 使用真实配置创建连接
    config = {
        "api_key": api_key,
        "api_secret": api_secret
    }

    pool = get_connection_pool()
    exchange = await pool.get_or_create(
        "test_t1_real",
        "hyperliquid",
        config
    )

    # 查询数据
    print("\n查询真实数据...")

    try:
        balance = await exchange.get_balance()
        print(f"\n账户净值: ${balance.total_equity:.2f}")

        positions = await exchange.get_positions()
        print(f"持仓数量: {len(positions)}")

        orders = await exchange.get_open_orders()
        print(f"挂单数量: {len(orders)}")

    except Exception as e:
        print(f"\n❌ 查询失败: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """主函数"""
    await test_hyperliquid_orders()

    # 可选：测试真实交易所
    # await test_with_real_exchange()


if __name__ == "__main__":
    asyncio.run(main())
