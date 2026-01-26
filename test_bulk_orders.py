"""测试 bulk_orders 调用"""

import asyncio
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })

    await sdk._ensure_connection()

    # 先查询当前持仓
    print("\n查询当前持仓...")
    positions = await sdk.get_positions()
    print(f"持仓数量: {len(positions)}")
    for pos in positions:
        print(f"  {pos.symbol}: {pos.position_amt} ({pos.side})")
        print(f"    入场价: {pos.entry_price}")
        print(f"    标记价: {pos.mark_price}")

    if not positions:
        print("\n没有持仓，无法测试止损单")
        return

    # 使用第一个持仓进行测试
    pos = positions[0]
    is_long = pos.position_amt > 0
    quantity = abs(pos.position_amt)

    print(f"\n{'多' if is_long else '空'}仓止损测试")
    print(f"数量: {quantity}")

    # 计算止损价
    if is_long:
        # 多仓止损：价格下跌5%
        stop_loss_price = pos.entry_price * 0.95
        is_buy = False  # 多仓止损是卖出
    else:
        # 空仓止损：价格上涨5%
        stop_loss_price = pos.entry_price * 1.05
        is_buy = True  # 空仓止损是买入

    print(f"止损触发价: {stop_loss_price:.2f}")

    # 测试订单
    test_order = {
        "coin": pos.symbol,
        "is_buy": is_buy,
        "sz": quantity,
        "limit_px": stop_loss_price * (1.01 if is_buy else 0.99),  # 触发后的执行价
        "order_type": {"limit": {"tif": "Gtc"}},
        "reduce_only": True,
        "trigger": {"triggerPx": stop_loss_price, "isMarkTrigger": True}
    }

    print("测试 bulk_orders 调用...")
    print(f"订单: {test_order}")

    try:
        # 先尝试不带 grouping 参数
        result = sdk.exchange.bulk_orders([test_order])
        print(f"\n返回类型: {type(result)}")
        print(f"返回值: {result}")
        print(f"返回内容类型: {type(str(result))}")
    except Exception as e:
        print(f"\n异常: {e}")
        print(f"异常类型: {type(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test())
