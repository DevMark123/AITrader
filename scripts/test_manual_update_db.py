"""手动更新数据库测试脚本 - 直接更新指定记录。"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.database import get_db
from app.models.database import Trade


async def main():
    """主函数。"""
    print("\n" + "=" * 60)
    print("手动更新数据库测试")
    print("=" * 60 + "\n")

    # 获取未平仓的交易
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

        print(f"找到未平仓的交易:")
        print(f"  Trade ID: {trade.id}")
        print(f"  Symbol: {trade.symbol} {trade.side}")
        print(f"  Entry Price: ${trade.entry_price:.2f}")
        print(f"  Quantity: {trade.quantity}")
        print(f"  Leverage: {trade.leverage}x")
        print(f"  Entry Time: {trade.entry_time}")

        # 手动输入平仓价格进行测试
        print("\n请输入实际平仓价格（或直接回车使用测试价格）:")
        print("示例: 如果开仓价是3085.40，平仓价假设是3100.00")

        # 由于无法交互，使用测试数据
        # 空单：entry_price=3085.40, 如果价格上涨会亏损
        # 假设价格涨到3100，空单亏损
        test_exit_price = 3100.00  # 测试价格

        print(f"\n使用测试平仓价格: ${test_exit_price:.2f}")

        # 计算盈亏
        if trade.side == "long":
            price_change_pct = ((test_exit_price - trade.entry_price) / trade.entry_price) * 100
        else:  # short
            price_change_pct = ((trade.entry_price - test_exit_price) / trade.entry_price) * 100

        pnl_pct = price_change_pct * trade.leverage
        position_value_usd = trade.quantity * trade.entry_price * trade.leverage
        pnl = position_value_usd * pnl_pct / 100

        print(f"\n盈亏计算:")
        print(f"  价格变化: {price_change_pct:.2f}%")
        print(f"  杠杆后盈亏: {pnl_pct:.2f}%")
        print(f"  盈亏金额: ${pnl:.2f}")

        # 判断平仓原因
        exit_reason = "manual"  # 手动测试
        if pnl_pct < -20:
            exit_reason = "liquidation" if pnl_pct < -40 else "stop_loss"
        elif pnl_pct > 15:
            exit_reason = "take_profit"

        print(f"  平仓原因: {exit_reason}")

        # 更新数据库
        print(f"\n正在更新数据库...")
        trade.exit_price = test_exit_price
        trade.exit_time = datetime.utcnow()
        trade.exit_reason = exit_reason
        trade.pnl = pnl
        trade.pnl_pct = pnl_pct

        await db.commit()
        await db.refresh(trade)

        print("=" * 60)
        print("成功更新交易记录!")
        print(f"  Entry: ${trade.entry_price:.2f}")
        print(f"  Exit: ${test_exit_price:.2f}")
        print(f"  PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")
        print(f"  Reason: {exit_reason}")
        print(f"  Time: {trade.exit_time}")
        print("=" * 60)

        print("\n验证SQL:")
        print(f"SELECT * FROM trades WHERE id = '{trade.id}';\n")

        break

    print("测试完成!")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()
