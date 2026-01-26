"""订单管理器 - 跟踪订单状态。"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.database import Order as OrderModel
from app.exchanges.base import BaseExchange
from app.utils.logger import logger


class OrderManager:
    """订单管理器 - 跟踪和管理所有订单。

    职责：
    1. 创建订单记录
    2. 跟踪订单状态
    3. 检测订单成交

    Attributes:
        trader_id: 交易器ID
        user_id: 用户ID
        exchange: 交易所实例
    """

    def __init__(self, trader_id: str, user_id: str, exchange: BaseExchange):
        """初始化订单管理器。

        Args:
            trader_id: 交易器ID
            user_id: 用户ID
            exchange: 交易所实例
        """
        self.trader_id = trader_id
        self.user_id = user_id
        self.exchange = exchange
        logger.info(f"订单管理器初始化: trader_id={trader_id}")

    async def create_order(
        self,
        db: AsyncSession,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float = None,
        stop_price: float = None,
        order_category: str = "entry",
        trade_id: str = None
    ) -> OrderModel:
        """创建订单并记录到数据库。

        Args:
            db: 数据库会话
            symbol: 交易对符号
            side: 订单方向（BUY/SELL）
            order_type: 订单类型（MARKET/LIMIT/STOP_MARKET/STOP_LIMIT）
            quantity: 订单数量
            price: LIMIT订单价格
            stop_price: STOP订单触发价
            order_category: 订单类型（entry/exit/stop_loss/take_profit）
            trade_id: 关联的交易ID

        Returns:
            创建的订单对象

        Raises:
            Exception: 下单失败时抛出异常
        """
        try:
            # 调用交易所API下单
            exchange_result = await self._place_order_via_exchange(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price
            )

            # 创建数据库记录
            order = OrderModel(
                id=str(uuid4()),
                trader_id=self.trader_id,
                user_id=self.user_id,
                trade_id=trade_id,
                exchange_order_id=exchange_result.get("order_id"),
                symbol=symbol,
                side=side,
                order_type=order_type,
                price=price,
                stop_price=stop_price,
                quantity=quantity,
                filled_quantity=exchange_result.get("filled_qty", 0),
                avg_fill_price=exchange_result.get("avg_price"),
                status=exchange_result.get("status", "open"),
                order_category=order_category,
                created_at=datetime.utcnow()
            )

            # 如果有错误信息，记录
            if "error" in exchange_result:
                order.status = "failed"
                order.error_message = exchange_result["error"]

            db.add(order)
            await db.commit()
            await db.refresh(order)

            logger.info(
                f"[{self.trader_id}] 订单已创建: {symbol} {side} {order_type} "
                f"qty={quantity} price={price} stop_price={stop_price} "
                f"category={order_category} status={order.status}"
            )

            return order

        except Exception as e:
            logger.error(f"[{self.trader_id}] 创建订单失败: {e}")
            raise

    async def _place_order_via_exchange(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float = None,
        stop_price: float = None
    ) -> Dict[str, Any]:
        """通过交易所API下单。

        Args:
            symbol: 交易对符号
            side: 订单方向
            order_type: 订单类型
            quantity: 数量
            price: 价格
            stop_price: 止损价格

        Returns:
            下单结果字典，包含：
            - order_id: 交易所订单ID
            - status: 订单状态
            - filled_qty: 已成交数量
            - avg_price: 平均成交价
        """
        # 根据订单类型调用不同的交易所方法
        # 这里简化处理，实际需要根据交易所API调用
        # TODO: 实现真实的交易所下单逻辑

        if order_type == "MARKET":
            # 市价单通常立即成交
            result = {
                "order_id": f"market_{uuid4()}",
                "status": "filled",
                "filled_qty": quantity,
                "avg_price": 0.0,  # 需要从交易所获取
            }
        elif order_type == "STOP_MARKET":
            # 止损市价单
            result = {
                "order_id": f"stop_{uuid4()}",
                "status": "open",  # 挂单状态
                "filled_qty": 0,
                "avg_price": None,
            }
        else:
            # LIMIT订单等
            result = {
                "order_id": f"limit_{uuid4()}",
                "status": "open",
                "filled_qty": 0,
                "avg_price": None,
            }

        return result

    async def check_order_status(
        self,
        db: AsyncSession,
        order: OrderModel
    ) -> Optional[Dict[str, Any]]:
        """检查订单状态并更新数据库。

        Args:
            db: 数据库会话
            order: 订单对象

        Returns:
            如果状态发生变化，返回变化信息；否则返回None
        """
        if not order.exchange_order_id:
            logger.warning(f"[{self.trader_id}] 订单缺少exchange_order_id: {order.id}")
            return None

        try:
            # 调用交易所API查询订单状态
            # TODO: 实现真实的订单状态查询
            status_info = await self._get_order_status_from_exchange(
                order.exchange_order_id,
                order.symbol
            )

            old_status = order.status
            new_status = status_info.get("status", old_status)

            # 如果状态没有变化，直接返回
            if new_status == old_status:
                return None

            # 更新订单状态
            order.status = new_status
            order.filled_quantity = status_info.get("filled_qty", order.filled_quantity)
            order.avg_fill_price = status_info.get("avg_price", order.avg_fill_price)

            # 更新时间戳
            if new_status == "filled":
                order.filled_at = datetime.utcnow()
                logger.info(
                    f"[{self.trader_id}] 订单已成交: {order.symbol} {order.side} "
                    f"@ {order.avg_fill_price} qty={order.filled_quantity}"
                )
            elif new_status == "canceled":
                order.canceled_at = datetime.utcnow()
                logger.info(f"[{self.trader_id}] 订单已取消: {order.exchange_order_id}")
            elif new_status == "failed":
                order.error_message = status_info.get("error", "Unknown error")
                logger.error(f"[{self.trader_id}] 订单失败: {order.error_message}")

            await db.commit()

            return {
                "old_status": old_status,
                "new_status": new_status,
                "filled_quantity": order.filled_quantity,
                "avg_fill_price": order.avg_fill_price
            }

        except Exception as e:
            logger.error(f"[{self.trader_id}] 检查订单状态失败: order_id={order.id}, {e}")
            return None

    async def _get_order_status_from_exchange(
        self,
        exchange_order_id: str,
        symbol: str
    ) -> Dict[str, Any]:
        """从交易所获取订单状态。

        Args:
            exchange_order_id: 交易所订单ID
            symbol: 交易对符号

        Returns:
            订单状态信息字典
        """
        # TODO: 实现真实的交易所订单状态查询
        # 这里返回模拟数据
        return {
            "status": "open",  # 默认保持挂单状态
            "filled_qty": 0,
            "avg_price": None,
        }

    async def check_all_open_orders(
        self,
        db: AsyncSession
    ) -> List[Dict[str, Any]]:
        """检查所有未完成订单。

        Args:
            db: 数据库会话

        Returns:
            状态发生变化的订单列表
        """
        # 查询所有未完成订单
        result = await db.execute(
            select(OrderModel).where(
                OrderModel.trader_id == self.trader_id,
                OrderModel.status.in_(["open", "partially_filled"])
            )
        )
        orders = result.scalars().all()

        changes = []
        for order in orders:
            change = await self.check_order_status(db, order)
            if change:
                changes.append({
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "side": order.side,
                    **change
                })

        if changes:
            logger.info(
                f"[{self.trader_id}] 订单状态检查完成: "
                f"检查了{len(orders)}个订单, {len(changes)}个状态变化"
            )

        return changes

    async def cancel_order(
        self,
        db: AsyncSession,
        order: OrderModel
    ) -> bool:
        """取消订单。

        Args:
            db: 数据库会话
            order: 要取消的订单

        Returns:
            是否成功取消
        """
        try:
            # 调用交易所API取消订单
            # TODO: 实现真实的订单取消逻辑
            success = await self._cancel_order_via_exchange(order.exchange_order_id)

            if success:
                order.status = "canceled"
                order.canceled_at = datetime.utcnow()
                await db.commit()

                logger.info(f"[{self.trader_id}] 订单已取消: {order.exchange_order_id}")
                return True
            else:
                logger.warning(f"[{self.trader_id}] 取消订单失败: {order.exchange_order_id}")
                return False

        except Exception as e:
            logger.error(f"[{self.trader_id}] 取消订单异常: {e}")
            return False

    async def _cancel_order_via_exchange(self, exchange_order_id: str) -> bool:
        """通过交易所API取消订单。

        Args:
            exchange_order_id: 交易所订单ID

        Returns:
            是否成功取消
        """
        # TODO: 实现真实的订单取消逻辑
        return True

    async def get_order(
        self,
        db: AsyncSession,
        order_id: str
    ) -> Optional[OrderModel]:
        """获取订单记录。

        Args:
            db: 数据库会话
            order_id: 订单ID

        Returns:
            订单对象，不存在返回None
        """
        result = await db.execute(
            select(OrderModel).where(
                OrderModel.id == order_id,
                OrderModel.trader_id == self.trader_id
            )
        )
        return result.scalars().first()

    async def get_orders_by_trade(
        self,
        db: AsyncSession,
        trade_id: str
    ) -> List[OrderModel]:
        """获取某个交易的所有订单。

        Args:
            db: 数据库会话
            trade_id: 交易ID

        Returns:
            订单列表
        """
        result = await db.execute(
            select(OrderModel).where(
                OrderModel.trade_id == trade_id,
                OrderModel.trader_id == self.trader_id
            ).order_by(OrderModel.created_at)
        )
        return list(result.scalars().all())

    async def get_open_orders(
        self,
        db: AsyncSession
    ) -> List[OrderModel]:
        """获取所有未完成订单。

        Args:
            db: 数据库会话

        Returns:
            未完成订单列表
        """
        result = await db.execute(
            select(OrderModel).where(
                OrderModel.trader_id == self.trader_id,
                OrderModel.status.in_(["open", "partially_filled"])
            ).order_by(OrderModel.created_at)
        )
        return list(result.scalars().all())
