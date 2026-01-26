"""测试脚本：更新Hyperliquid交易所已平仓但未更新数据库的持仓记录。"""

import asyncio
import sys
import os
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))
os.chdir(str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.database import get_db
from app.models.database import Trade
from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from app.config import settings


async def main():
    """主函数。"""
    print("\n" + "=" * 60)
    print("测试脚本：更新Hyperliquid已平仓但未更新数据库的持仓")
    print("=" * 60 + "\n")

    # 1. 获取第一条未平仓的交易
    print("步骤1: 查询数据库中未平仓的交易...")
    async for db in get_db():
        result = await db.execute(
            select(Trade).where(
                Trade.exit_price.is_(None)
            ).order_by(Trade.entry_time.desc()).limit(1)
        )
        trade = result.scalars().first()

        if not trade:
            print("没有找到未平仓的交易记录")
            break

        print(f"\n找到未平仓的交易:")
        print(f"  Trade ID: {trade.id}")
        print(f"  Symbol: {trade.symbol} {trade.side}")
        print(f"  Entry Price: ${trade.entry_price:.2f}")
        print(f"  Quantity: {trade.quantity}")
        print(f"  Leverage: {trade.leverage}x")
        print(f"  Entry Time: {trade.entry_time}")

        # 2. 创建Hyperliquid交易所实例
        print("\n步骤2: 连接Hyperliquid交易所...")

        # 获取私钥
        private_key = getattr(settings, 'HYPERLIQUID_PRIVATE_KEY', None)
        if hasattr(private_key, 'get_secret_value'):
            private_key = private_key.get_secret_value()

        config = {
            "private_key": private_key,
            "testnet": getattr(settings, 'HYPERLIQUID_TESTNET', False)
        }

        exchange = HyperliquidSDK(config)
        await exchange.connect()
        print("Hyperliquid交易所连接成功")

        # 3. 获取订单历史
        print("\n步骤3: 查询订单历史...")
        symbol_with_usdt = f"{trade.symbol}USDT"
        print(f"查询 {symbol_with_usdt} 的订单历史...")

        try:
            order_history = await exchange.get_order_history(symbol_with_usdt, limit=100)
            print(f"获取到 {len(order_history)} 条订单历史")

            # 4. 确定平仓方向
            close_side = "SELL" if trade.side == "long" else "BUY"
            print(f"\n平仓方向: {close_side}")

            # 5. 打印前5条订单用于调试
            print("\n最近5条订单:")
            for i, order in enumerate(order_history[:5]):
                order_time = datetime.fromtimestamp(order['time']/1000)
                print(f"  {i+1}. side={order['side']}, qty={order['quantity']:.6f}, "
                      f"price={order['avg_price']:.2f}, time={order_time}")

            # 6. 过滤符合条件的成交记录
            print("\n步骤4: 查找匹配的平仓订单...")
            entry_timestamp = int(trade.entry_time.timestamp() * 1000)

            matching_orders = [
                order for order in order_history
                if order["side"] == close_side
                and order["status"] == "FILLED"
                and order["time"] > entry_timestamp
                and abs(order["quantity"] - trade.quantity) < 0.01
            ]

            if not matching_orders:
                print("\n未找到完全匹配的订单，尝试放宽条件...")
                # 只匹配时间和方向
                matching_orders = [
                    order for order in order_history
                    if order["side"] == close_side
                    and order["status"] == "FILLED"
                    and order["time"] > entry_timestamp
                ]

                if matching_orders:
                    print(f"找到 {len(matching_orders)} 条可能匹配的订单（仅匹配时间和方向）")
                    # 取最近的一条
                    latest_order = max(matching_orders, key=lambda x: x["time"])
                    exit_price = latest_order["avg_price"]
                    print(f"使用最近的订单价格: ${exit_price:.2f}")
                else:
                    print("没有找到匹配的订单")
                    await exchange.disconnect()
                    break
            else:
                # 取最近的一条成交记录
                latest_order = max(matching_orders, key=lambda x: x["time"])
                exit_price = latest_order["avg_price"]
                print(f"找到匹配的订单: 价格=${exit_price:.2f}")

            # 7. 计算盈亏
            print("\n步骤5: 计算盈亏...")
            if trade.side == "long":
                price_change_pct = ((exit_price - trade.entry_price) / trade.entry_price) * 100
            else:
                price_change_pct = ((trade.entry_price - exit_price) / trade.entry_price) * 100

            pnl_pct = price_change_pct * trade.leverage
            position_value_usd = trade.quantity * trade.entry_price * trade.leverage
            pnl = position_value_usd * pnl_pct / 100

            print(f"  价格变化: {price_change_pct:.2f}%")
            print(f"  杠杆后盈亏: {pnl_pct:.2f}%")
            print(f"  盈亏金额: ${pnl:.2f}")

            # 8. 判断平仓原因
            print("\n步骤6: 判断平仓原因...")
            exit_reason = "unknown"

            if pnl_pct < -20:
                exit_reason = "liquidation" if pnl_pct < -40 else "stop_loss"
            elif pnl_pct > 15:
                exit_reason = "take_profit"

            print(f"  平仓原因: {exit_reason}")

            # 9. 更新数据库
            print("\n步骤7: 更新数据库...")
            trade.exit_price = exit_price
            trade.exit_time = datetime.utcnow()
            trade.exit_reason = exit_reason
            trade.pnl = pnl
            trade.pnl_pct = pnl_pct

            await db.commit()
            await db.refresh(trade)

            print("=" * 60)
            print("成功更新交易记录!")
            print(f"  Entry: ${trade.entry_price:.2f}")
            print(f"  Exit: ${exit_price:.2f}")
            print(f"  PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")
            print(f"  Reason: {exit_reason}")
            print("=" * 60)

            await exchange.disconnect()

        except Exception as e:
            print(f"\n获取订单历史失败: {e}")
            import traceback
            traceback.print_exc()
            await exchange.disconnect()

        break

    print("\n测试完成!\n")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()
