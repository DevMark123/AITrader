"""验证数据库更新结果。"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.database import get_db
from app.models.database import Trade


async def main():
    """主函数。"""
    print("\n" + "=" * 60)
    print("验证数据库更新结果")
    print("=" * 60 + "\n")

    async for db in get_db():
        # 查询所有已平仓的交易（最近5条）
        result = await db.execute(
            select(Trade).where(
                Trade.exit_price.isnot(None)
            ).order_by(Trade.exit_time.desc()).limit(5)
        )
        trades = result.scalars().all()

        print(f"找到 {len(trades)} 条已平仓的交易:\n")

        for i, trade in enumerate(trades, 1):
            print(f"{i}. Trade ID: {trade.id}")
            print(f"   Symbol: {trade.symbol} {trade.side}")
            print(f"   Entry: ${trade.entry_price:.2f} -> Exit: ${trade.exit_price:.2f}")
            print(f"   PnL: ${trade.pnl:.2f} ({trade.pnl_pct:+.2f}%)")
            print(f"   Reason: {trade.exit_reason}")
            print(f"   Time: {trade.exit_time}")
            print()

        # 特别查询我们刚才更新的记录
        target_id = "63aeef07-e16c-4b52-ad01-42972bec4f5b"
        result2 = await db.execute(
            select(Trade).where(Trade.id == target_id)
        )
        target_trade = result2.scalars().first()

        if target_trade:
            print("=" * 60)
            print("目标交易记录详情:")
            print(f"  ID: {target_trade.id}")
            print(f"  Symbol: {target_trade.symbol} {target_trade.side}")
            print(f"  Entry Price: ${target_trade.entry_price:.2f}")
            print(f"  Exit Price: ${target_trade.exit_price:.2f}")
            print(f"  Quantity: {target_trade.quantity}")
            print(f"  Leverage: {target_trade.leverage}x")
            print(f"  Entry Time: {target_trade.entry_time}")
            print(f"  Exit Time: {target_trade.exit_time}")
            print(f"  Exit Reason: {target_trade.exit_reason}")
            print(f"  PnL: ${target_trade.pnl:.2f}")
            print(f"  PnL %: {target_trade.pnl_pct:.2f}%")
            print(f"  Stop Loss: {target_trade.stop_loss_price}")
            print(f"  Take Profit: {target_trade.take_profit_price}")
            print("=" * 60)

        break

    print("\n验证完成!")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()
