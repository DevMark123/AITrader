"""性能快照定时任务。

每10分钟记录交易器余额和性能指标到数据库。
"""

from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.models.database import Trade, Trader, PerformanceSnapshot
from app.core.performance import PerformanceAnalyzer, Trade as PerfTrade
from app.utils.logger import logger


async def record_performance_snapshot(
    trader_id: str,
    executor,  # LiveExecutor 或 PaperExecutor 实例
    db: AsyncSession
):
    """记录单个交易器的性能快照。

    Args:
        trader_id: 交易器ID
        executor: 执行器实例(用于获取余额)
        db: 数据库会话
    """
    try:
        # 1. 获取交易器信息
        result = await db.execute(
            select(Trader).options(selectinload(Trader.exchange)).where(Trader.id == trader_id)
        )
        trader = result.scalar_one_or_none()

        if not trader:
            logger.warning(f"交易器不存在: {trader_id}")
            return

        # 2. 获取当前账户状态
        account_status = await executor.get_account_status()

        total_balance = account_status.get("total_balance", 0)
        unrealized_pnl = account_status.get("unrealized_pnl", 0)
        total_equity = total_balance + unrealized_pnl

        # 3. 计算已实现盈亏(从数据库交易记录)
        result = await db.execute(
            select(func.sum(Trade.pnl)).where(
                Trade.trader_id == trader_id,
                Trade.pnl.isnot(None)
            )
        )
        realized_pnl = result.scalar() or 0

        # 4. 计算总盈亏
        total_pnl = total_equity - trader.initial_balance

        # 5. 计算性能指标(使用现有的PerformanceAnalyzer)
        # 获取所有历史交易
        result = await db.execute(
            select(Trade).where(
                Trade.trader_id == trader_id,
                Trade.exit_price.isnot(None)
            ).order_by(Trade.entry_time)
        )
        trades = result.scalars().all()

        performance_metrics = None
        sharpe_ratio = None
        win_rate = None
        max_drawdown_pct = None
        profit_factor = None

        if len(trades) > 0:
            try:
                # 将数据库 Trade 转换为 performance.Trade dataclass
                perf_trades = [
                    PerfTrade(
                        symbol=t.symbol,
                        side=t.side,
                        entry_price=float(t.entry_price),
                        exit_price=float(t.exit_price) if t.exit_price else None,
                        entry_time=t.entry_time,
                        exit_time=t.exit_time,
                        quantity=float(t.quantity),
                        pnl=float(t.pnl) if t.pnl is not None else None,
                        pnl_pct=float(t.pnl_pct) if t.pnl_pct is not None else None,
                        leverage=t.leverage,
                    )
                    for t in trades
                ]

                analyzer = PerformanceAnalyzer()
                metrics = analyzer.calculate_metrics(
                    trades=perf_trades,
                    account_equity=float(trader.initial_balance)
                )

                sharpe_ratio = metrics.sharpe_ratio
                win_rate = metrics.win_rate
                max_drawdown_pct = metrics.max_drawdown_pct
                profit_factor = metrics.profit_factor

                performance_metrics = {
                    "sharpe_ratio": sharpe_ratio,
                    "win_rate": win_rate,
                    "max_drawdown_pct": max_drawdown_pct,
                    "profit_factor": profit_factor,
                }
            except Exception as e:
                logger.error(f"计算性能指标失败: {e}")
                import traceback
                logger.error(traceback.format_exc())

        # 6. 创建快照记录
        snapshot = PerformanceSnapshot(
            trader_id=trader_id,
            snapshot_time=datetime.utcnow(),
            total_equity=total_equity,
            total_balance=total_balance,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl,
            total_pnl=total_pnl,
            sharpe_ratio=sharpe_ratio,
            win_rate=win_rate,
            total_trades=len(trades),
            winning_trades=len([t for t in trades if t.pnl and t.pnl > 0]),
            max_drawdown_pct=max_drawdown_pct,
            profit_factor=profit_factor,
        )

        db.add(snapshot)
        await db.commit()

        logger.info(
            f"✅ 性能快照已记录: {trader.name} "
            f"equity=${total_equity:.2f} pnl=${total_pnl:.2f} "
            f"sharpe={f'{sharpe_ratio:.2f}' if sharpe_ratio is not None else 'N/A'}"
        )

    except Exception as e:
        logger.error(f"记录性能快照失败 {trader_id}: {e}")
        import traceback
        logger.error(traceback.format_exc())
