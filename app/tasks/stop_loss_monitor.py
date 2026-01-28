"""定时止损监控系统 - 每5分钟为所有持仓更新分级止损。"""

from typing import Optional
from datetime import datetime

from app.utils.logger import logger


class StopLossMonitor:
    """止损监控器 - 管理所有持仓的分级止损更新。"""

    def __init__(self, exchange, trader_id: str):
        """初始化止损监控器。

        Args:
            exchange: 交易所实例（用于获取持仓和设置止损）
            trader_id: 交易器ID（用于日志）
        """
        self.exchange = exchange
        self.trader_id = trader_id
        self._running = False

        logger.info(f"止损监控器初始化: trader_id={trader_id}")

    async def update_all_stop_losses(self) -> dict:
        """为所有持仓更新分级止损。

        分级止损逻辑：
        - 盈利 < 5% → 止损设在 -5%（最大允许亏损5%）
        - 盈利 5-10% → 止损设在 5%（保护5%利润）
        - 盈利 10-15% → 止损设在 10%（保护10%利润）
        - 盈利 15-20% → 止损设在 15%（保护15%利润）
        - 盈利 20-25% → 止损设在 20%（保护20%利润）
        - 盈利 > 25% → 每10%一级，无上限（25%, 35%, 45%, ...）

        Returns:
            更新结果统计:
            {
                "total_positions": int,  # 总持仓数
                "updated": int,  # 成功更新的持仓数
                "failed": int,  # 失败的持仓数
                "skipped": int,  # 跳过的持仓数（无持仓或其他原因）
                "details": list  # 详细信息
            }
        """
        logger.info(f"[{self.trader_id}] 开始更新所有持仓的分级止损")

        # 获取所有持仓
        positions = await self.exchange.get_positions()

        if not positions:
            logger.info(f"[{self.trader_id}] 无持仓，跳过止损更新")
            return {
                "total_positions": 0,
                "updated": 0,
                "failed": 0,
                "skipped": 0,
                "details": []
            }

        total = len(positions)
        updated = 0
        failed = 0
        skipped = 0
        details = []

        for pos in positions:
            try:
                # 计算当前盈亏（用于日志）
                price_change_pct = 0
                if pos.entry_price > 0:
                    if pos.side == "long":
                        price_change_pct = ((pos.mark_price - pos.entry_price) / pos.entry_price) * 100
                    else:  # short
                        price_change_pct = ((pos.entry_price - pos.mark_price) / pos.entry_price) * 100

                current_pnl_pct = price_change_pct * pos.leverage

                # 计算分级止损级别
                if current_pnl_pct < 5.0:
                    stop_loss_level = -5.0
                elif current_pnl_pct <= 25.0:
                    # 5%-25%（含）：每5%一级，向下取整
                    stop_loss_level = int(current_pnl_pct / 5.0) * 5.0
                    if stop_loss_level > 20.0:
                        stop_loss_level = 20.0
                else:
                    # >25%：无上限，每10%一级
                    stop_loss_level = 25.0 + int((current_pnl_pct - 25.0) / 10.0) * 10.0

                logger.info(f"[{self.trader_id}] {pos.symbol}: "
                           f"方向={pos.side}, 杠杆={pos.leverage}x, "
                           f"入场=${pos.entry_price:.2f}, 标记=${pos.mark_price:.2f}, "
                           f"当前盈亏={current_pnl_pct:+.2f}%, 止损级别={stop_loss_level:+.2f}%")

                # ==================== 新增优化：比较止损价格 ====================

                # 计算目标止损价格（使用交易所的计算方法）
                target_sl_price = self.exchange.calculate_tiered_stop_loss(
                    entry_price=pos.entry_price,
                    mark_price=pos.mark_price,
                    position_side=pos.side,
                    leverage=pos.leverage
                )

                # 获取当前止损价格
                current_sl_price = pos.stop_loss_price

                # 比较当前止损价格与目标止损价格
                # 使用百分比容差（0.01%）自动适应不同价格区间
                PERCENTAGE_TOLERANCE = 0.0001  # 0.01%

                if current_sl_price is not None:
                    price_diff_pct = abs(current_sl_price - target_sl_price) / target_sl_price
                    if price_diff_pct < PERCENTAGE_TOLERANCE:
                        # 止损价格相同，跳过设置
                        skipped += 1
                        details.append({
                            "symbol": pos.symbol,
                            "status": "skipped",
                            "reason": "止损价格未变化",
                            "current_pnl_pct": round(current_pnl_pct, 2),
                            "stop_loss_level": round(stop_loss_level, 2),
                            "current_sl_price": round(current_sl_price, 2),
                            "target_sl_price": round(target_sl_price, 2),
                            "price_diff_pct": round(price_diff_pct * 100, 4)
                        })
                        logger.info(f"[{self.trader_id}] ⏭️ {pos.symbol} 止损价格未变化 "
                                   f"(${current_sl_price:.2f} ≈ ${target_sl_price:.2f}, "
                                   f"差异={price_diff_pct*100:.4f}%)，跳过设置")
                        continue

                # ==================== 优化结束 ====================

                # 设置分级止损
                success = await self.exchange.set_stop_loss(
                    symbol=pos.symbol + "USDT",
                    price=None,  # 自动计算
                    auto_calculate=True,
                    use_tiered=True  # 使用分级止损逻辑
                )

                if success:
                    updated += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "success",
                        "current_pnl_pct": round(current_pnl_pct, 2),
                        "stop_loss_level": round(stop_loss_level, 2),
                        "sl_price": round(target_sl_price, 2)  # 添加实际设置的价格
                    })
                    logger.info(f"[{self.trader_id}] ✅ {pos.symbol} 止损更新成功 (${target_sl_price:.2f})")
                else:
                    failed += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "failed",
                        "current_pnl_pct": round(current_pnl_pct, 2),
                        "stop_loss_level": round(stop_loss_level, 2),
                        "target_sl_price": round(target_sl_price, 2),
                        "error": "设置止损失败"
                    })
                    logger.error(f"[{self.trader_id}] ❌ {pos.symbol} 止损更新失败")

            except Exception as e:
                failed += 1
                details.append({
                    "symbol": pos.symbol,
                    "status": "error",
                    "error": str(e)
                })
                logger.error(f"[{self.trader_id}] ❌ {pos.symbol} 止损更新异常: {e}")

        logger.info(f"[{self.trader_id}] 止损更新完成: "
                   f"总计={total}, 成功={updated}, 失败={failed}, 跳过={skipped}")

        return {
            "total_positions": total,
            "updated": updated,
            "failed": failed,
            "skipped": skipped,
            "details": details
        }

    def is_running(self) -> bool:
        """检查监控器是否在运行。

        Returns:
            是否在运行
        """
        return self._running


async def create_stop_loss_monitor_task(exchange, trader_id: str):
    """创建止损监控任务函数（用于调度器）。

    Args:
        exchange: 交易所实例
        trader_id: 交易器ID

    Returns:
        异步任务函数
    """
    monitor = StopLossMonitor(exchange, trader_id)

    async def stop_loss_task():
        """执行止损监控任务。"""
        try:
            monitor._running = True
            result = await monitor.update_all_stop_losses()
            logger.info(f"[{trader_id}] 止损监控任务执行完成: "
                       f"成功={result['updated']}/{result['total_positions']}")
        except Exception as e:
            logger.error(f"[{trader_id}] 止损监控任务执行失败: {e}")
        finally:
            monitor._running = False

    return stop_loss_task
