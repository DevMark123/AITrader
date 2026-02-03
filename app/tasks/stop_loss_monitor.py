"""定时止损监控系统 - 每2分钟为所有持仓更新动态追踪止损。"""

from typing import Optional
from datetime import datetime

from app.utils.logger import logger


def _safe_format(value, default="N/A", format_str=".2f"):
    """安全格式化值，避免None导致的格式化异常。"""
    if value is None:
        return default
    try:
        return f"{value:{format_str}}"
    except (TypeError, ValueError):
        return str(value)


def calculate_trailing_stop_loss(
    entry_price: float,
    current_price: float,
    current_stop_loss: float,
    leverage: float,
    position_side: str
) -> Optional[float]:
    """
    计算动态追踪止损价格。

    核心逻辑：
    1. 只有盈利达到入场价+3%（杠杆后）才启动追踪
    2. 止损 = 当前价格 - 3%（杠杆后）
    3. 多仓止损只能上移，空仓止损只能下移（保护利润方向）
    4. 最小更新幅度0.1%避免频繁API调用

    Args:
        entry_price: 入场价格
        current_price: 当前标记价格
        current_stop_loss: 当前止损价格
        leverage: 杠杆倍数
        position_side: 持仓方向 ("long" 或 "short")

    Returns:
        新止损价（如果需要更新）或 None（保持不变）
    """
    # 输入验证
    logger.info(f"🔍 追踪止损输入: entry={entry_price}, current={current_price}, stop_loss={current_stop_loss}, leverage={leverage}, side={position_side}")

    if not entry_price or not current_price or not current_stop_loss:
        logger.info(f"🔍 追踪止损失败: 输入验证失败 - entry={entry_price}, current={current_price}, stop_loss={current_stop_loss}")
        return None
    if not leverage or leverage <= 0:
        logger.info(f"🔍 追踪止损失败: 杠杆无效 - leverage={leverage}")
        return None

    # 1. 计算当前杠杆后盈利百分比
    if position_side == "long":
        price_change_pct = (current_price - entry_price) / entry_price
    else:  # short
        price_change_pct = (entry_price - current_price) / entry_price

    current_pnl_pct = price_change_pct * leverage
    logger.info(f"🔍 追踪止损计算: price_change_pct={price_change_pct:.6f}, leverage={leverage}, current_pnl_pct={current_pnl_pct:.6f} ({current_pnl_pct*100:.2f}%)")

    # 2. 未达到+3%启动条件（注意：current_pnl_pct 是小数形式，如 0.03 = 3%）
    if current_pnl_pct < 0.03:
        logger.info(f"🔍 追踪止损失败: 未达到启动条件 - 盈利{current_pnl_pct*100:.2f}% < 3.0%")
        return None

    # 3. 计算潜在新止损（当前价格 - 3%/杠杆）
    trailing_distance = 0.03 / leverage  # 3%除以杠杆

    if position_side == "long":
        new_stop_loss = current_price * (1 - trailing_distance)
    else:  # short
        new_stop_loss = current_price * (1 + trailing_distance)

    logger.info(f"🔍 追踪止损计算: 当前止损={current_stop_loss:.2f}, 新止损={new_stop_loss:.2f}, 方向={position_side}")

    # 4. 追踪止损只能向有利于保护利润的方向移动
    if position_side == "long":
        # 多仓：止损只能向上移动（价格上涨，止损上移保护利润）
        if new_stop_loss <= current_stop_loss:
            logger.info(f"🔍 追踪止损失败: 多仓止损不能后退 - {new_stop_loss:.2f} <= {current_stop_loss:.2f}")
            return None
    else:  # short
        # 空仓：止损只能向下移动（价格下跌，止损下移保护利润）
        if new_stop_loss >= current_stop_loss:
            logger.info(f"🔍 追踪止损失败: 空仓止损不能后退 - {new_stop_loss:.2f} >= {current_stop_loss:.2f}")
            return None

    # 5. 最小更新幅度检查（0.1%）
    if current_stop_loss > 0:
        change_pct = abs(new_stop_loss - current_stop_loss) / current_stop_loss
        if change_pct < 0.001:  # 0.1%
            return None

    return new_stop_loss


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
        """为所有持仓更新动态追踪止损。

        动态追踪止损逻辑：
        - 盈利 < 3% → 保持初始止损 -5%（不启动追踪）
        - 盈利 ≥ 3% → 启动追踪止损，止损 = 当前价格 - 3%（杠杆后）
        - 多仓止损只能上移，空仓止损只能下移（保护利润方向）
        - 最小更新幅度0.1%避免频繁API调用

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
        logger.info(f"[{self.trader_id}] 开始更新所有持仓的动态追踪止损")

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
                # 检查必要的价格数据和持仓信息
                if not pos.entry_price or not pos.mark_price or pos.entry_price <= 0:
                    logger.warning(f"[{self.trader_id}] ⚠️ {pos.symbol} 价格数据异常，跳过: "
                                   f"entry_price={pos.entry_price}, mark_price={pos.mark_price}")
                    skipped += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "skipped",
                        "reason": "价格数据异常"
                    })
                    continue

                if not pos.side or not pos.leverage or pos.leverage <= 0:
                    logger.warning(f"[{self.trader_id}] ⚠️ {pos.symbol} 持仓信息异常，跳过: "
                                   f"side={pos.side}, leverage={pos.leverage}")
                    skipped += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "skipped",
                        "reason": "持仓信息异常"
                    })
                    continue

                # 计算当前盈亏（用于日志）
                price_change_pct = 0
                if pos.entry_price > 0:
                    if pos.side == "long":
                        price_change_pct = ((pos.mark_price - pos.entry_price) / pos.entry_price) * 100
                    else:  # short
                        price_change_pct = ((pos.entry_price - pos.mark_price) / pos.entry_price) * 100

                current_pnl_pct = price_change_pct * pos.leverage

                # 获取当前止损价格
                current_sl_price = pos.stop_loss_price
                if not current_sl_price or current_sl_price <= 0:
                    # 没有止损价格或止损价格为0，跳过
                    logger.warning(f"[{self.trader_id}] ⚠️ {pos.symbol} 无效止损价格，跳过: {current_sl_price}")
                    skipped += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "skipped",
                        "reason": "无效止损价格"
                    })
                    continue

                # 计算新的追踪止损价格
                new_sl_price = calculate_trailing_stop_loss(
                    entry_price=pos.entry_price,
                    current_price=pos.mark_price,
                    current_stop_loss=current_sl_price,
                    leverage=pos.leverage,
                    position_side=pos.side
                )

                logger.info(f"[{self.trader_id}] {pos.symbol}: "
                           f"方向={pos.side}, 杠杆={pos.leverage}x, "
                           f"入场={_safe_format(pos.entry_price)}, "
                           f"标记={_safe_format(pos.mark_price)}, "
                           f"当前盈亏={_safe_format(current_pnl_pct, format_str='+.2f')}%, "
                           f"当前止损={_safe_format(current_sl_price)}, "
                           f"新止损={_safe_format(new_sl_price)}")

                # 如果不需要更新，跳过
                if new_sl_price is None:
                    skipped += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "skipped",
                        "reason": "追踪止损未启动或无需更新",
                        "current_pnl_pct": round(current_pnl_pct, 2),
                        "current_sl_price": round(current_sl_price, 2)
                    })
                    logger.info(f"[{self.trader_id}] ⏭️ {pos.symbol} 追踪止损未启动或无需更新")
                    continue

                # 设置新的止损价格
                success = await self.exchange.set_stop_loss(
                    symbol=pos.symbol + "USDT",
                    price=new_sl_price,
                    quantity=0  # 自动适配剩余仓位
                )

                if success:
                    updated += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "success",
                        "current_pnl_pct": round(current_pnl_pct, 2),
                        "old_sl_price": round(current_sl_price, 2),
                        "new_sl_price": round(new_sl_price, 2)
                    })
                    logger.info(f"[{self.trader_id}] ✅ {pos.symbol} 追踪止损更新成功 "
                               f"{_safe_format(current_sl_price)} → {_safe_format(new_sl_price)}")
                else:
                    failed += 1
                    details.append({
                        "symbol": pos.symbol,
                        "status": "failed",
                        "current_pnl_pct": round(current_pnl_pct, 2),
                        "current_sl_price": round(current_sl_price, 2),
                        "target_sl_price": round(new_sl_price, 2),
                        "error": "设置止损失败"
                    })
                    logger.error(f"[{self.trader_id}] ❌ {pos.symbol} 追踪止损更新失败")

            except Exception as e:
                failed += 1
                details.append({
                    "symbol": pos.symbol,
                    "status": "error",
                    "error": str(e)
                })
                # 输出详细的持仓信息用于调试
                logger.error(f"[{self.trader_id}] ❌ {pos.symbol} 追踪止损更新异常: {e}")
                logger.error(f"[{self.trader_id}] 持仓详情: symbol={pos.symbol}, side={pos.side}, "
                           f"entry_price={pos.entry_price}, mark_price={pos.mark_price}, "
                           f"leverage={pos.leverage}, stop_loss={pos.stop_loss_price}")
                import traceback
                logger.error(traceback.format_exc())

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
