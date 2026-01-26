"""测试空仓止损方向修复"""
import asyncio
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath('.'))

from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

async def test():
    # 初始化SDK
    config = {
        'private_key': os.getenv('HYPERLIQUID_PRIVATE_KEY'),
        'testnet': os.getenv('HYPERLIQUID_TESTNET', 'true').lower() == 'true'
    }

    sdk = HyperliquidSDK(config)
    await sdk.connect()

    # 获取持仓
    positions = await sdk.get_positions()

    for pos in positions:
        print(f"\n{'='*80}")
        print(f"币种: {pos.symbol}")
        print(f"side: {pos.side}")
        print(f"position_amt: {pos.position_amt}")
        print(f"entry_price: ${pos.entry_price:.2f}")
        print(f"mark_price: ${pos.mark_price:.2f}")
        print(f"unrealized_pnl: ${pos.un_realized_profit:.2f}")
        print(f"leverage: {pos.leverage}x")

        # 判断持仓方向
        is_long = pos.position_amt > 0
        print(f"\n判断结果:")
        print(f"  is_long = {is_long}")
        print(f"  持仓类型 = {'多仓' if is_long else '空仓'}")

        # 止损应该是买入还是卖出
        is_buy = not is_long
        print(f"  止损方向 = {'买入 (Close Short)' if is_buy else '卖出 (Close Long)'}")

        # 计算动态止损价
        stop_loss_price = sdk.calculate_dynamic_stop_loss(
            entry_price=pos.entry_price,
            mark_price=pos.mark_price,
            position_side=pos.side,
            unrealized_pnl=pos.un_realized_profit,
            leverage=pos.leverage
        )

        print(f"\n动态止损:")
        print(f"  止损价: ${stop_loss_price:.2f}")

        # 验证逻辑
        if pos.side == "short":
            # 空仓：止损应该买入
            if is_buy:
                print(f"  ✅ 正确！空仓止损是买入 (Close Short)")
            else:
                print(f"  ❌ 错误！空仓止损应该是买入，但现在是卖出")
        else:
            # 多仓：止损应该卖出
            if not is_buy:
                print(f"  ✅ 正确！多仓止损是卖出 (Close Long)")
            else:
                print(f"  ❌ 错误！多仓止损应该是卖出，但现在是买入")

if __name__ == "__main__":
    asyncio.run(test())
