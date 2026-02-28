"""测试同步性能的脚本。

对比优化前后的性能差异。
"""

import asyncio
import os
import time
from datetime import datetime, timedelta

from hyperliquid.info import Info


async def test_api_performance():
    """测试API性能"""
    print("=" * 60)
    print("测试 Hyperliquid API 性能")
    print("=" * 60)

    info = Info(None, skip_ws=True)
    address = os.getenv('TEST_WALLET_ADDRESS', '')

    # 测试 1: 全量获取（旧方法）
    print("\n[1] 测试全量获取（旧方法 user_fills）")
    start = time.time()
    all_fills = info.user_fills(address=address)
    elapsed = time.time() - start
    print(f"  记录数: {len(all_fills)}")
    print(f"  时间: {elapsed:.2f}秒")

    # 测试 2: 12小时时间范围（新方法）
    print("\n[2] 测试12小时时间范围（新方法 user_fills_by_time）")
    end_time = int(datetime.now().timestamp() * 1000)
    start_time = int((datetime.now() - timedelta(hours=12)).timestamp() * 1000)

    start = time.time()
    recent_fills = info.user_fills_by_time(address=address, start_time=start_time, end_time=end_time)
    elapsed = time.time() - start
    print(f"  记录数: {len(recent_fills)}")
    print(f"  时间: {elapsed:.2f}秒")

    # 性能对比
    print("\n" + "=" * 60)
    print("性能对比")
    print("=" * 60)
    reduction = (1 - len(recent_fills) / len(all_fills)) * 100
    print(f"数据量减少: {reduction:.1f}%")
    print(f"记录数: {len(all_fills)} → {len(recent_fills)}")


async def test_database_performance():
    """测试数据库性能"""
    print("\n" + "=" * 60)
    print("测试数据库批量操作性能")
    print("=" * 60)

    from app.database import async_session_maker
    from app.services.crud import bulk_upsert_trades, bulk_upsert_trades_optimized
    from sqlalchemy import select, func
    from app.models.database import Trade

    async with async_session_maker() as db:
        # 获取现有交易记录数
        count_result = await db.execute(select(func.count()).select_from(Trade))
        total_count = count_result.scalar() or 0

        print(f"\n数据库中现有交易记录: {total_count} 条")

        if total_count == 0:
            print("没有数据，跳过性能测试")
            return

        # 获取最近的100条记录用于测试
        result = await db.execute(
            select(Trade).order_by(Trade.entry_time.desc()).limit(100)
        )
        trades = result.scalars().all()

        # 准备测试数据
        test_data = []
        for trade in trades:
            test_data.append({
                'id': str(trade.id),
                'symbol': trade.symbol,
                'side': trade.side,
                'entry_price': trade.entry_price,
                'entry_time': trade.entry_time.isoformat() if trade.entry_time else None,
                'exit_price': trade.exit_price,
                'exit_time': trade.exit_time.isoformat() if trade.exit_time else None,
                'quantity': trade.quantity,
                'leverage': trade.leverage,
                'pnl': trade.pnl,
                'pnl_pct': trade.pnl_pct,
                'commission': trade.commission,
                'exit_reason': trade.exit_reason,
                'entry_order_id': '',  # Trade表没有这个字段，使用空字符串
                'exit_order_id': '',   # Trade表没有这个字段，使用空字符串
            })

        user_id = trades[0].user_id
        trader_id = trades[0].trader_id

        # 测试旧方法
        print(f"\n[1] 测试旧方法（N+1查询） - {len(test_data)} 条记录")
        start = time.time()
        result_old = await bulk_upsert_trades(db, test_data, user_id, trader_id)
        elapsed_old = time.time() - start
        print(f"  新增: {result_old['new']}, 更新: {result_old['updated']}")
        print(f"  时间: {elapsed_old:.2f}秒")

        # 测试新方法
        print(f"\n[2] 测试新方法（批量UPSERT） - {len(test_data)} 条记录")
        start = time.time()
        result_new = await bulk_upsert_trades_optimized(db, test_data, user_id, trader_id)
        elapsed_new = time.time() - start
        print(f"  处理: {result_new['total']}")
        print(f"  时间: {elapsed_new:.2f}秒")

        # 性能对比
        print("\n" + "=" * 60)
        print("性能对比")
        print("=" * 60)
        if elapsed_new > 0:
            speedup = elapsed_old / elapsed_new
            print(f"速度提升: {speedup:.1f}x")
            print(f"时间: {elapsed_old:.2f}秒 → {elapsed_new:.2f}秒")


async def main():
    """主函数"""
    print("\n" + "=" * 60)
    print("同步系统性能测试")
    print("=" * 60)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    await test_api_performance()
    await test_database_performance()

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
