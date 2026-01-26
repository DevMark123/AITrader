"""测试动态止损功能"""
import asyncio
import sys
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })
    await sdk._ensure_connection()

    # 查询当前持仓
    print("=" * 80)
    print("查询当前持仓...")
    print("=" * 80)
    positions = await sdk.get_positions()

    if not positions:
        print("\n无持仓，无法测试动态止损")
        return

    for pos in positions:
        print(f"\n{pos.symbol} 持仓:")
        print(f"  方向: {pos.side}")
        print(f"  数量: {pos.position_amt}")
        print(f"  杠杆: {pos.leverage}x")
        print(f"  入场价: ${pos.entry_price:.2f}")
        print(f"  标记价: ${pos.mark_price:.2f}")
        print(f"  浮盈: ${pos.un_realized_profit:.2f}")

        # 计算盈亏比例（考虑杠杆）
        if pos.side == "long":
            price_change_pct = ((pos.mark_price - pos.entry_price) / pos.entry_price) * 100
        else:
            price_change_pct = ((pos.entry_price - pos.mark_price) / pos.entry_price) * 100

        leveraged_pnl_pct = price_change_pct * pos.leverage

        print(f"  价格变动: {price_change_pct:+.2f}%")
        print(f"  杠杆盈亏: {leveraged_pnl_pct:+.2f}%")

        # 测试动态止损计算
        print(f"\n  测试动态止损计算...")
        stop_loss_price = sdk.calculate_dynamic_stop_loss(
            entry_price=pos.entry_price,
            mark_price=pos.mark_price,
            position_side=pos.side,
            unrealized_pnl=pos.un_realized_profit,
            leverage=pos.leverage
        )

        print(f"  计算出的止损价: ${stop_loss_price:.2f}")

        # 说明止损逻辑（统一逻辑：当前盈亏 - 5%）
        # 计算止损价对应的盈亏
        if pos.side == "long":
            price_change_at_stop = ((stop_loss_price - pos.entry_price) / pos.entry_price) * 100
        else:
            price_change_at_stop = ((pos.entry_price - stop_loss_price) / pos.entry_price) * 100

        leveraged_pnl_at_stop = price_change_at_stop * pos.leverage

        print(f"  逻辑: 当前杠杆盈亏{leveraged_pnl_pct:+.2f}%，止损设在{leveraged_pnl_at_stop:+.2f}%（-5%）")

        # 计算价格需要变动多少才能触发止损
        if pos.side == "long":
            price_move_to_stop = ((stop_loss_price - pos.mark_price) / pos.mark_price) * 100
        else:
            price_move_to_stop = ((pos.mark_price - stop_loss_price) / pos.mark_price) * 100

        print(f"  触发条件: 价格需要{('下跌' if price_move_to_stop > 0 else '上涨')} {abs(price_move_to_stop):.2f}%")

        # 设置动态止损
        print(f"\n  设置动态止损...")
        success = await sdk.set_stop_loss(
            symbol=pos.symbol + "USDT",
            price=None,  # 不指定价格
            auto_calculate=True  # 启用自动计算
        )

        if success:
            print(f"  [OK] 动态止损设置成功")
        else:
            print(f"  [X] 动态止损设置失败")

        # 测试重复调用（验证去重逻辑）
        print(f"\n  测试重复调用（验证去重）...")
        success2 = await sdk.set_stop_loss(
            symbol=pos.symbol + "USDT",
            price=None,
            auto_calculate=True
        )

        if success2:
            print(f"  [OK] 重复设置成功（旧单已取消，新单已创建）")
        else:
            print(f"  [X] 重复设置失败")

    # 查询挂单
    print("\n" + "=" * 80)
    print("查询挂单...")
    print("=" * 80)
    orders = await sdk.get_open_orders()

    print(f"\n挂单数量: {len(orders)}")
    for order in orders:
        if order['order_type'] == 'stop_loss':
            print(f"\n币种: {order['coin']}")
            print(f"  触发价: ${order.get('trigger_price', 'N/A'):.2f}")
            print(f"  is_position_tpsl: {order['is_position_tpsl']}")

            if order['is_position_tpsl']:
                print(f"  [OK] 这是持仓关联的止损单!")
            else:
                print(f"  [!] 这只是普通减仓委托")

if __name__ == "__main__":
    try:
        asyncio.run(test())
    except KeyboardInterrupt:
        print("\n\n已取消")
        sys.exit(0)
