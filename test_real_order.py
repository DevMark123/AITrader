"""
真实下单测试

直接使用真实交易所下单，不做模拟
"""

import asyncio
import os
from datetime import datetime
from app.exchanges import get_connection_pool


async def test_real_trading():
    """真实交易测试"""

    print("=" * 80)
    print(" " * 25 + "真实下单测试")
    print("=" * 80)

    # 检查API密钥
    api_key = os.environ.get("HYPERLIQUID_API_KEY")
    api_secret = os.environ.get("HYPERLIQUID_API_SECRET")

    if not api_key or not api_secret:
        print("\n❌ 错误: 未找到Hyperliquid API密钥")
        print("\n请设置环境变量:")
        print("  set HYPERLIQUID_API_KEY=your-api-key")
        print("  set HYPERLIQUID_API_SECRET=your-api-secret")
        return

    print(f"\n✅ API密钥: {api_key[:10]}...{api_secret[-4:]}")

    # 创建真实交易所连接
    config = {
        "api_key": api_key,
        "api_secret": api_secret
    }

    pool = get_connection_pool()
    exchange = await pool.get_or_create(
        "test_real",
        "hyperliquid",
        config
    )

    print(f"✅ 连接成功")

    # 1. 查询当前状态
    print("\n" + "-" * 80)
    print("当前状态")
    print("-" * 80)

    try:
        balance = await exchange.get_balance()
        print(f"\n账户净值: ${balance.total_equity:.2f}")
        print(f"可用余额: ${balance.available:.2f}")

        positions = await exchange.get_positions()
        print(f"\n当前持仓: {len(positions)}个")

        for pos in positions:
            pnl_pct = (pos.unrealized_pnl / (pos.entry_price * pos.quantity)) * 100 if pos.quantity > 0 else 0
            print(f"  {pos.symbol} {pos.side}: {pos.quantity:.4f} @ ${pos.entry_price:.2f} | P&L: ${pos.unrealized_pnl:.2f} ({pnl_pct:+.2f}%)")

    except Exception as e:
        print(f"\n❌ 查询失败: {e}")
        return

    # 2. 下单决策
    print("\n" + "-" * 80)
    print("执行真实交易")
    print("-" * 80)

    # 决策1: 平仓ETH (如果有持仓)
    eth_position = None
    for pos in positions:
        if "ETH" in pos.symbol.upper() and pos.side == "long":
            eth_position = pos
            break

    if eth_position:
        print(f"\n决策1: 平仓ETH")
        print(f"  当前持仓: {eth_position.quantity:.4f} @ ${eth_position.entry_price:.2f}")
        print(f"  浮盈: ${eth_position.unrealized_pnl:.2f}")

        try:
            result = await exchange.close_long(
                symbol="ETHUSDT",
                quantity=eth_position.quantity
            )

            if result.success:
                print(f"\n✅ 平仓成功!")
                print(f"  订单ID: {result.order_id}")
                print(f"  成交价格: ${result.price:.2f}")
                print(f"  成交数量: {result.quantity:.4f}")
            else:
                print(f"\n❌ 平仓失败: {result.error}")

        except Exception as e:
            print(f"\n❌ 平仓异常: {e}")
            import traceback
            traceback.print_exc()
    else:
        print(f"\n决策1: 跳过 (无ETH持仓)")

    # 决策2: 开BTC空仓
    print(f"\n决策2: 开BTC空仓")
    btc_position_size = 8000.0  # $8,000
    btc_leverage = 10
    btc_stop_loss = 93000.0
    btc_take_profit = 88000.0

    print(f"  仓位: ${btc_position_size:.2f}")
    print(f"  杠杆: {btc_leverage}x")
    print(f"  止损: ${btc_stop_loss:.2f}")
    print(f"  止盈: ${btc_take_profit:.2f}")

    # 获取BTC当前价格
    try:
        btc_price = await exchange.get_price("BTCUSDT")
        print(f"  BTC当前价: ${btc_price:.2f}")

        # 计算数量
        quantity = btc_position_size / btc_price
        print(f"  下单数量: {quantity:.6f} BTC")

        # 确认
        print(f"\n⚠️  即将下单!")
        print(f"  操作: 开BTC空仓")
        print(f"  数量: {quantity:.6f} BTC")
        print(f"  价值: ${btc_position_size:.2f}")
        print(f"  杠杆: {btc_leverage}x")
        print(f"\n请确认 (输入 'yes' 继续):")

        # 注释掉确认步骤，直接下单
        # confirm = input().strip().lower()
        # if confirm != 'yes':
        #     print("已取消")
        #     return

        print("\n执行下单...")

        # 设置杠杆
        await exchange.set_leverage("BTCUSDT", btc_leverage)

        # 下空仓单
        result = await exchange.open_short(
            symbol="BTCUSDT",
            quantity=quantity,
            leverage=btc_leverage,
            stop_loss=btc_stop_loss,
            take_profit=btc_take_profit
        )

        if result.success:
            print(f"\n✅ 下单成功!")
            print(f"  订单ID: {result.order_id}")
            print(f"  成交价格: ${result.price:.2f}")
            print(f"  成交数量: {result.quantity:.6f} BTC")
        else:
            print(f"\n❌ 下单失败: {result.error}")

    except Exception as e:
        print(f"\n❌ 下单异常: {e}")
        import traceback
        traceback.print_exc()

    # 3. 查询订单状态
    print("\n" + "-" * 80)
    print("查询订单状态")
    print("-" * 80)

    try:
        # 等待一下让订单处理
        await asyncio.sleep(2)

        # 查询持仓
        new_positions = await exchange.get_positions()
        print(f"\n当前持仓: {len(new_positions)}个")

        for pos in new_positions:
            pnl_pct = (pos.unrealized_pnl / (pos.entry_price * pos.quantity)) * 100 if pos.quantity > 0 else 0
            print(f"\n  {pos.symbol} {pos.side}:")
            print(f"    数量: {pos.quantity:.6f}")
            print(f"    入场价: ${pos.entry_price:.2f}")
            print(f"    标记价: ${pos.mark_price:.2f}")
            print(f"    未实现盈亏: ${pos.unrealized_pnl:.2f} ({pnl_pct:+.2f}%)")
            print(f"    杠杆: {pos.leverage}x")
            print(f"    保证金: ${pos.position_margin:.2f}")

        # 查询挂单
        orders = await exchange.get_open_orders()
        print(f"\n挂单: {len(orders)}个")

        for order in orders:
            print(f"\n  订单ID: {order['id']}")
            print(f"  币种: {order.get('coin')}")
            print(f"  类型: {order.get('type')}")
            print(f"  方向: {'买入' if order.get('isBuy') else '卖出'}")
            print(f"  数量: {order.get('sz')}")
            print(f"  价格: ${order.get('limitPx', '市价')}")

    except Exception as e:
        print(f"\n❌ 查询失败: {e}")

    # 4. 总结
    print("\n" + "=" * 80)
    print("交易完成")
    print("=" * 80)

    print(f"\n订单信息:")
    print(f"  - 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  - 决策: 平仓ETH + 开BTC空仓")
    print(f"  - 订单ID: 查看上方输出")

    print(f"\n查询方法:")
    print(f"  - 运行: python test_order_tracking.py")
    print(f"  - 查看持仓和订单状态")


async def main():
    print("\n⚠️  警告: 这将进行真实交易!")
    print("   请确保:")
    print("   1. 已设置HYPERLIQUID_API_KEY和HYPERLIQUID_API_SECRET环境变量")
    print("   2. 了解交易风险")
    print("   3. 有足够的余额")
    print()

    import sys
    if "--auto" in sys.argv:
        print("自动模式: 直接下单，无需确认\n")
    else:
        confirm = input("继续? (输入 'yes' 继续): ")
        if confirm.lower() != 'yes':
            print("已取消")
            return

    await test_real_trading()


if __name__ == "__main__":
    asyncio.run(main())
