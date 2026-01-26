"""持仓监控器 - 检测持仓变化和被动成交。"""

from typing import List, Dict, Optional, Any
from datetime import datetime
from dataclasses import dataclass
from app.exchanges.base import PositionInfo, BaseExchange
from app.utils.logger import logger


@dataclass
class PositionSnapshot:
    """持仓快照。

    用于存储某一时刻的持仓状态，用于后续比较检测变化。

    Attributes:
        symbol: 交易对符号
        side: 持仓方向（long/short）
        quantity: 持仓数量
        entry_price: 开仓价格
        timestamp: 快照时间戳
    """
    symbol: str
    side: str
    quantity: float
    entry_price: float
    timestamp: datetime


class PositionMonitor:
    """持仓监控器 - 检测持仓变化。

    通过比较持仓快照，检测新开仓、平仓、数量变化等事件。
    用于发现被动成交（止损触发、强平等）。

    Attributes:
        trader_id: 交易器ID
        previous_positions: 上一次的持仓快照字典
            key: "{symbol}_{side}"
            value: PositionSnapshot
    """

    def __init__(self, trader_id: str):
        """初始化持仓监控器。

        Args:
            trader_id: 交易器ID，用于日志记录
        """
        self.trader_id = trader_id
        self.previous_positions: Dict[str, PositionSnapshot] = {}
        logger.info(f"持仓监控器初始化: trader_id={trader_id}")

    async def check_position_changes(
        self,
        current_positions: List[PositionInfo]
    ) -> Dict[str, List]:
        """检查持仓变化。

        比较当前持仓与上一次快照，检测变化事件。

        Args:
            current_positions: 当前持仓列表

        Returns:
            变化事件字典:
            {
                "new_positions": [PositionInfo],      # 新开仓的持仓
                "closed_positions": [PositionSnapshot], # 已平仓的持仓（可能被动）
                "modified_positions": [{              # 数量变化的持仓
                    "previous": PositionSnapshot,
                    "current": PositionInfo,
                    "quantity_change": float
                }]
            }
        """
        # 将当前持仓转换为字典（key: "{symbol}_{side}", value: PositionInfo）
        # 只保留非零持仓（position_amt != 0）
        current_map = {
            f"{p.symbol}_{p.side}": p
            for p in current_positions
            if p.position_amt != 0
        }

        # 初始化变化字典
        changes = {
            "new_positions": [],
            "closed_positions": [],
            "modified_positions": [],
        }

        # 检测新增仓位（在当前存在，但上一次快照中不存在）
        for key, pos in current_map.items():
            if key not in self.previous_positions:
                changes["new_positions"].append(pos)
                logger.info(
                    f"[{self.trader_id}] 检测到新开仓: "
                    f"{pos.symbol} {pos.side} 数量={pos.position_amt}"
                )

        # 检测平仓仓位（在上一次快照中存在，但当前不存在）
        for key, prev in self.previous_positions.items():
            if key not in current_map:
                changes["closed_positions"].append(prev)
                logger.warning(
                    f"[{self.trader_id}] 检测到平仓: "
                    f"{prev.symbol} {prev.side} - 可能是被动成交（止损/强平）"
                )

        # 检测数量变化（在两次快照中都存在，但数量不同）
        for key, pos in current_map.items():
            if key in self.previous_positions:
                prev = self.previous_positions[key]
                # 使用阈值避免浮点数误差
                if abs(pos.position_amt - prev.quantity) > 0.001:
                    changes["modified_positions"].append({
                        "previous": prev,
                        "current": pos,
                        "quantity_change": pos.position_amt - prev.quantity
                    })
                    logger.info(
                        f"[{self.trader_id}] 检测到持仓数量变化: "
                        f"{pos.symbol} {pos.side} "
                        f"{prev.quantity} -> {pos.position_amt} "
                        f"(变化: {pos.position_amt - prev.quantity:+.4f})"
                    )

        # 更新快照
        self._update_snapshot(current_positions)

        return changes

    def _update_snapshot(self, positions: List[PositionInfo]):
        """更新持仓快照。

        将当前持仓状态保存为快照，用于下次比较。

        Args:
            positions: 当前持仓列表
        """
        self.previous_positions = {
            f"{p.symbol}_{p.side}": PositionSnapshot(
                symbol=p.symbol,
                side=p.side,
                quantity=p.position_amt,
                entry_price=p.entry_price,
                timestamp=datetime.utcnow()
            )
            for p in positions
            if p.position_amt != 0
        }

        logger.debug(
            f"[{self.trader_id}] 持仓快照已更新: "
            f"共{len(self.previous_positions)}个持仓"
        )

    def get_snapshot(self) -> Dict[str, PositionSnapshot]:
        """获取当前快照。

        Returns:
            当前持仓快照字典
        """
        return self.previous_positions.copy()

    def clear_snapshot(self):
        """清空快照。

        通常在重置监控器时使用。
        """
        self.previous_positions.clear()
        logger.info(f"[{self.trader_id}] 持仓快照已清空")

    async def detect_exit_price_from_exchange(
        self,
        exchange: BaseExchange,
        symbol: str,
        side: str,
        entry_time: datetime,
        quantity: float
    ) -> Optional[float]:
        """从交易所订单历史中检测实际平仓价格。

        Args:
            exchange: 交易所实例
            symbol: 交易对符号
            side: 持仓方向（long/short）
            entry_time: 开仓时间
            quantity: 平仓数量

        Returns:
            实际平仓价格，如果未找到则返回None
        """
        try:
            # 获取订单历史（最近100条）
            order_history = await exchange.get_order_history(symbol, limit=100)

            # 确定平仓方向（long平仓是SELL，short平仓是BUY）
            close_side = "SELL" if side == "long" else "BUY"

            # 过滤符合条件的成交记录
            entry_timestamp = int(entry_time.timestamp() * 1000)

            matching_orders = [
                order for order in order_history
                if order["side"] == close_side
                and order["status"] == "FILLED"
                and order["time"] > entry_timestamp  # 时间在开仓之后
                and abs(order["quantity"] - quantity) < 0.001  # 数量匹配（允许误差）
            ]

            if not matching_orders:
                logger.warning(
                    f"[{self.trader_id}] 未找到匹配的平仓订单: "
                    f"{symbol} {side} entry_time={entry_time} quantity={quantity}"
                )
                return None

            # 取最近的一条成交记录
            latest_order = max(matching_orders, key=lambda x: x["time"])

            logger.info(
                f"[{self.trader_id}] 从交易所找到平仓价格: "
                f"{symbol} {side} exit_price=${latest_order['avg_price']:.2f} "
                f"time={datetime.fromtimestamp(latest_order['time']/1000)}"
            )

            return latest_order["avg_price"]

        except Exception as e:
            logger.error(f"[{self.trader_id}] 从交易所检测平仓价格失败: {e}")
            return None
