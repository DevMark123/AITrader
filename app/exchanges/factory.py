"""交易所工厂类。

根据配置创建对应的交易所实例。
"""

from typing import Dict, Type

from app.config import settings
from app.exchanges.base import BaseExchange
from app.exchanges.binance import BinanceFutures
from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from app.utils.logger import logger


class ExchangeFactory:
    """交易所工厂。

    根据配置创建对应的交易所实例。
    使用单例模式缓存已创建的实例。
    """

    _exchange_classes: Dict[str, Type[BaseExchange]] = {
        "binance": BinanceFutures,
        "hyperliquid": HyperliquidSDK,  # 使用官方SDK实现
    }

    # 实例缓存（使用配置哈希作为key）
    _instances: Dict[str, BaseExchange] = {}

    @classmethod
    def create(cls, exchange_type: str, config: dict | None = None) -> BaseExchange:
        """创建交易所实例。

        Args:
            exchange_type: 交易所类型（"binance"等）
            config: 配置字典，如果为None则从settings获取

        Returns:
            BaseExchange: 交易所实例

        Raises:
            ValueError: 不支持的交易所类型

        Examples:
            >>> # 使用自定义配置
            >>> config = {"api_key": "xxx", "secret_key": "yyy"}
            >>> exchange = ExchangeFactory.create("binance", config)

            >>> # 使用系统配置
            >>> exchange = ExchangeFactory.create("binance")
        """
        # 如果没有提供配置，从settings获取
        if config is None:
            config = cls._get_config_from_settings(exchange_type)

        exchange_type_lower = exchange_type.lower()
        exchange_class = cls._exchange_classes.get(exchange_type_lower)

        if not exchange_class:
            supported = list(cls._exchange_classes.keys())
            raise ValueError(
                f"不支持的交易所: {exchange_type}. "
                f"支持的类型: {supported}"
            )

        # 生成缓存key（基于exchange_type和配置）
        import json
        cache_key = f"{exchange_type_lower}:{json.dumps(config, sort_keys=True)}"

        # 检查缓存
        if cache_key in cls._instances:
            return cls._instances[cache_key]

        # 创建新实例并缓存
        logger.debug(f"创建新交易所实例: {exchange_type}")
        instance = exchange_class(config)
        cls._instances[cache_key] = instance
        return instance

    @classmethod
    def register(cls, exchange_type: str, exchange_class: Type[BaseExchange]) -> None:
        """注册新的交易所类型。

        Args:
            exchange_type: 交易所类型标识
            exchange_class: 交易所类（必须继承BaseExchange）

        Raises:
            ValueError: 交易所类未继承BaseExchange

        Examples:
            >>> class MyExchange(BaseExchange):
            ...     # 实现接口方法
            ...     pass
            >>> ExchangeFactory.register("my_exchange", MyExchange)
        """
        if not issubclass(exchange_class, BaseExchange):
            raise ValueError("交易所类必须继承BaseExchange")

        cls._exchange_classes[exchange_type.lower()] = exchange_class
        logger.info(f"注册新交易所: {exchange_type} -> {exchange_class.__name__}")

    @classmethod
    def supported_exchanges(cls) -> list[str]:
        """获取支持的交易所列表。

        Returns:
            list[str]: 支持的交易所类型列表
        """
        return list(cls._exchange_classes.keys())

    @classmethod
    def _get_config_from_settings(cls, exchange_type: str) -> dict:
        """从系统配置获取交易所配置。

        Args:
            exchange_type: 交易所类型

        Returns:
            dict: 配置字典
        """
        exchange_type = exchange_type.lower()

        if exchange_type == "binance":
            return {
                "api_key": settings.BINANCE_API_KEY.get_secret_value(),
                "secret_key": settings.BINANCE_API_SECRET.get_secret_value(),
                "testnet": settings.BINANCE_TESTNET,
            }
        elif exchange_type == "hyperliquid":
            return {
                "private_key": settings.HYPERLIQUID_PRIVATE_KEY.get_secret_value(),
                "testnet": settings.HYPERLIQUID_TESTNET,
            }
        else:
            raise ValueError(f"未配置的交易所: {exchange_type}")

    @classmethod
    def create_binance(cls, config: dict | None = None) -> BinanceFutures:
        """创建币安交易所实例（便捷方法）。

        Args:
            config: 配置字典，如果为None则从settings获取

        Returns:
            BinanceFutures: 币安交易所实例
        """
        if config is None:
            config = cls._get_config_from_settings("binance")

        return BinanceFutures(config)
