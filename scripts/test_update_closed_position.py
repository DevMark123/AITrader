"""测试脚本：手动更新已平仓但未更新数据库的持仓记录。

这个脚本会：
1. 查询数据库中exit_price为NULL的记录
2. 连接交易所获取该交易对的订单历史
3. 查找实际的平仓价格
4. 更新数据库记录
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.database import get_db
from app.models.database import Trade
from app.exchanges.factory import ExchangeFactory
from app.exchanges.binance import BinanceFutures
from app.config import settings
from app.utils.logger import logger


async def get_unclosed_trades():
    """获取所有未平仓的交易记录。"""
    async for db in get_db():
        result = await db.execute(
            select(Trade).where(
                Trade.exit_price.is_(None)
            ).order_by(Trade.entry_time.desc())
        )
        trades = result.scalars().all()
        return trades, db
    return [], None


async def query_exit_price_from_exchange(trade):
    """从交易所查询实际平仓价格。

    Args:
        trade: Trade对象

    Returns:
        实际平仓价格，如果未找到则返回None
    """
    try:
        # 获取交易所实例
        exchange = ExchangeFactory.create_exchange(
            exchange_type="binance",
            testnet=getattr(settings, 'BINANCE_TESTNET', True),
            api_key=getattr(settings, 'BINANCE_API_KEY', None),
            api_secret=getattr(settings, 'BINANCE_API_SECRET', None)
        )

        # 连接交易所
        await exchange.connect()

        # 获取订单历史
        symbol_with_usdt = f"{trade.symbol}USDT"
        logger.info(f"查询 {symbol_with_usdt} 的订单历史...")

        order_history = await exchange.get_order_history(symbol_with_usdt, limit=100)

        # 确定平仓方向（空单平仓是BUY）
        close_side = "SELL" if trade.side == "long" else "BUY"
        logger.info(f"平仓方向: {close_side} (side={trade.side})")

        # 过滤符合条件的成交记录
        entry_timestamp = int(trade.entry_time.timestamp() * 1000)

        matching_orders = [
            order for order in order_history
            if order["side"] == close_side
            and order["status"] == "FILLED"
            and order["time"] > entry_timestamp  # 时间在开仓之后
            and abs(order["quantity"] - trade.quantity) < 0.01  # 数量匹配（允许误差）
        ]

        if not matching_orders:
            logger.warning(f"未找到匹配的平仓订单")
            # 打印所有订单用于调试
            logger.info(f"总共查询到 {len(order_history)} 条订单历史")
            for i, order in enumerate(order_history[:5]):  # 只打印前5条
                logger.info(f"  订单{i+1}: side={order['side']}, qty={order['quantity']}, "
                          f"price={order['avg_price']}, time={datetime.fromtimestamp(order['time']/1000)}")
            await exchange.disconnect()
            return None

        # 取最近的一条成交记录
        latest_order = max(matching_orders, key=lambda x: x["time"])

        logger.info(f"✅ 找到匹配的平仓订单:")
        logger.info(f"   Order ID: {latest_order['order_id']}")
        logger.info(f"   Price: ${latest_order['avg_price']}")
        logger.info(f"   Quantity: {latest_order['quantity']}")
        logger.info(f"   Time: {datetime.fromtimestamp(latest_order['time']/1000)}")

        await exchange.disconnect()
        return latest_order["avg_price"]

    except Exception as e:
        logger.error(f"从交易所查询平仓价格失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return None


def calculate_pnl(trade, exit_price):
    """计算盈亏。

    Args:
        trade: Trade对象
        exit_price: 平仓价格

    Returns:
        (pnl_amount, pnl_pct)
    """
    if trade.side == "long":
        # 多头
        price_change_pct = ((exit_price - trade.entry_price) / trade.entry_price) * 100
    else:
        # 空头
        price_change_pct = ((trade.entry_price - exit_price) / trade.entry_price) * 100

    pnl_pct = price_change_pct * trade.leverage
    position_value_usd = trade.quantity * trade.entry_price * trade.leverage
    pnl = position_value_usd * pnl_pct / 100

    return pnl, pnl_pct


def determine_exit_reason(trade, exit_price):
    """判断平仓原因。

    Args:
        trade: Trade对象
        exit_price: 平仓价格

    Returns:
        平仓原因字符串
    """
    # 检查是否接近止损价（1%阈值）
    if trade.stop_loss_price and trade.stop_loss_price > 0:
        sl_diff_pct = abs(exit_price - trade.stop_loss_price) / trade.stop_loss_price * 100
        if sl_diff_pct < 1.0:
            return "stop_loss"

    # 检查是否接近止盈价（1%阈值）
    if trade.take_profit_price and trade.take_profit_price > 0:
        tp_diff_pct = abs(exit_price - trade.take_profit_price) / trade.take_profit_price * 100
        if tp_diff_pct < 1.0:
            return "take_profit"

    # 根据盈亏幅度推断
    if trade.side == "long":
        price_change = (exit_price - trade.entry_price) / trade.entry_price * 100
    else:
        price_change = (trade.entry_price - exit_price) / trade.entry_price * 100

    leveraged_pnl_pct = price_change * trade.leverage

    # 大额亏损（>20%）
    if leveraged_pnl_pct < -20:
        return "liquidation" if leveraged_pnl_pct < -40 else "stop_loss"

    # 大额盈利（>15%）
    if leveraged_pnl_pct > 15:
        return "take_profit"

    return "unknown"


async def update_trade_in_db(trade, exit_price, db):
    """更新数据库中的交易记录。

    Args:
        trade: Trade对象
        exit_price: 平仓价格
        db: 数据库会话
    """
    try:
        # 计算盈亏
        pnl, pnl_pct = calculate_pnl(trade, exit_price)

        # 判断平仓原因
        exit_reason = determine_exit_reason(trade, exit_price)

        # 更新Trade记录
        trade.exit_price = exit_price
        trade.exit_time = datetime.utcnow()
        trade.exit_reason = exit_reason
        trade.pnl = pnl
        trade.pnl_pct = pnl_pct

        await db.commit()
        await db.refresh(trade)

        logger.info("=" * 60)
        logger.info(f"✅ 成功更新交易记录: {trade.id}")
        logger.info(f"   Symbol: {trade.symbol} {trade.side}")
        logger.info(f"   Entry: ${trade.entry_price:.2f} -> Exit: ${exit_price:.2f}")
        logger.info(f"   Exit Reason: {exit_reason}")
        logger.info(f"   PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")
        logger.info("=" * 60)

        return True

    except Exception as e:
        logger.error(f"更新数据库失败: {e}")
        await db.rollback()
        return False


async def main():
    """主函数。"""
    print("\n" + "=" * 60)
    print("测试脚本：更新已平仓但未更新数据库的持仓")
    print("=" * 60 + "\n")

    # 1. 获取所有未平仓的交易
    print("步骤1: 查询数据库中未平仓的交易...")
    trades, db = await get_unclosed_trades()

    if not trades:
        print("✅ 没有未平仓的交易记录")
        return

    print(f"找到 {len(trades)} 条未平仓的交易记录\n")

    # 2. 显示所有未平仓交易
    print("未平仓的交易列表:")
    for i, trade in enumerate(trades, 1):
        print(f"\n{i}. Trade ID: {trade.id}")
        print(f"   Symbol: {trade.symbol} {trade.side}")
        print(f"   Entry Price: ${trade.entry_price:.2f}")
        print(f"   Quantity: {trade.quantity}")
        print(f"   Leverage: {trade.leverage}x")
        print(f"   Entry Time: {trade.entry_time}")
        print(f"   Stop Loss: ${trade.stop_loss_price}" if trade.stop_loss_price else "   Stop Loss: 未设置")
        print(f"   Take Profit: ${trade.take_profit_price}" if trade.take_profit_price else "   Take Profit: 未设置")

    # 3. 选择要更新的交易
    print("\n" + "-" * 60)
    choice = input(f"\n请输入要更新的交易编号 (1-{len(trades)})，或输入 'all' 更新所有: ").strip()

    if choice.lower() == 'all':
        selected_trades = trades
    else:
        try:
            index = int(choice) - 1
            if 0 <= index < len(trades):
                selected_trades = [trades[index]]
            else:
                print("❌ 无效的编号")
                return
        except ValueError:
            print("❌ 无效的输入")
            return

    # 4. 更新选中的交易
    print("\n步骤2: 从交易所查询实际平仓价格...")

    for trade in selected_trades:
        print(f"\n处理交易: {trade.symbol} {trade.side}")

        # 从交易所查询平仓价格
        exit_price = await query_exit_price_from_exchange(trade)

        if exit_price is None:
            print(f"❌ 无法获取平仓价格，跳过此交易")
            continue

        # 更新数据库
        success = await update_trade_in_db(trade, exit_price, db)

        if success:
            print(f"✅ 交易记录更新成功")
        else:
            print(f"❌ 交易记录更新失败")

    print("\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n用户中断操作")
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()
