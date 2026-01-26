"""市场数据相关API路由。"""

from fastapi import APIRouter, HTTPException, status, Query
from typing import List

from app.api.schemas import (
    APIResponse,
    MarketDataInfo,
    KlineData,
    SymbolInfo,
    GetKlinesRequest,
)
from app.core.market_data import MarketDataService
from app.utils.logger import logger


router = APIRouter()


# ============================================================================
# 初始化市场数据服务
# ============================================================================

# 创建服务实例（实际使用时应该从配置读取）
_market_service = None


def get_market_service():
    """获取市场数据服务实例。"""
    global _market_service
    if _market_service is None:
        # TODO: 从配置读取代理设置
        _market_service = MarketDataService()
    return _market_service


# ============================================================================
# 支持的币种列表
# ============================================================================

_SUPPORTED_SYMBOLS = [
    {"symbol": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "ETHUSDT", "base_asset": "ETH", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "SOLUSDT", "base_asset": "SOL", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "BNBUSDT", "base_asset": "BNB", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "XRPUSDT", "base_asset": "XRP", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "ADAUSDT", "base_asset": "ADA", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "DOGEUSDT", "base_asset": "DOGE", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "AVAXUSDT", "base_asset": "AVAX", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "DOTUSDT", "base_asset": "DOT", "quote_asset": "USDT", "status": "TRADING"},
    {"symbol": "LINKUSDT", "base_asset": "LINK", "quote_asset": "USDT", "status": "TRADING"},
]


# ============================================================================
# 市场数据端点
# ============================================================================

@router.get("/symbols", response_model=APIResponse)
async def get_symbols():
    """获取支持的币种列表。"""
    try:
        symbols = [SymbolInfo(**s) for s in _SUPPORTED_SYMBOLS]

        return APIResponse(
            success=True,
            message=f"获取币种列表成功，共{len(symbols)}个",
            data={
                "symbols": [s.model_dump() for s in symbols],
                "count": len(symbols)
            }
        )
    except Exception as e:
        logger.error(f"获取币种列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取币种列表失败: {str(e)}"
        )


@router.get("/data/{symbol}", response_model=APIResponse)
async def get_market_data(symbol: str):
    """获取指定币种的市场数据。

    Args:
        symbol: 交易对符号，如 BTCUSDT
    """
    try:
        # 验证币种
        symbol = symbol.upper()
        symbol_list = [s["symbol"] for s in _SUPPORTED_SYMBOLS]
        if symbol not in symbol_list:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"不支持的交易对: {symbol}"
            )

        # 获取市场数据
        service = get_market_service()
        market_data = await service.get_market_data(symbol)

        if market_data is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"获取市场数据失败: {symbol}"
            )

        # 转换为响应格式
        data = MarketDataInfo(
            symbol=market_data.symbol,
            price=market_data.price,
            price_change_1h=0.0,  # TODO: 从实际数据计算
            price_change_4h=0.0,
            price_change_24h=market_data.change_24h,
            volume_24h=market_data.volume_24h,
            high_24h=market_data.high_24h,
            low_24h=market_data.low_24h,
            open_interest=market_data.open_interest,
            funding_rate=market_data.funding_rate,
            mark_price=market_data.mark_price,
            index_price=market_data.index_price,
            timestamp=market_data.timestamp,
        )

        return APIResponse(
            success=True,
            message="获取市场数据成功",
            data=data.model_dump()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取市场数据失败: {symbol}, {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取市场数据失败: {str(e)}"
        )


@router.get("/klines/{symbol}", response_model=APIResponse)
async def get_klines(
    symbol: str,
    interval: str = Query("15m", description="K线间隔: 1m, 3m, 5m, 15m, 30m, 1h, 4h, 1d"),
    limit: int = Query(100, ge=1, le=1000, description="返回数量(1-1000)")
):
    """获取K线数据。

    Args:
        symbol: 交易对符号
        interval: K线间隔
        limit: 返回数量
    """
    try:
        # 验证币种
        symbol = symbol.upper()
        symbol_list = [s["symbol"] for s in _SUPPORTED_SYMBOLS]
        if symbol not in symbol_list:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"不支持的交易对: {symbol}"
            )

        # 获取K线数据
        service = get_market_service()
        from app.core.market_data import KlineInterval

        # 转换interval字符串到枚举
        interval_map = {
            "1m": KlineInterval.INTERVAL_1MINUTE,
            "3m": KlineInterval.INTERVAL_3MINUTE,
            "5m": KlineInterval.INTERVAL_5MINUTE,
            "15m": KlineInterval.INTERVAL_15MINUTE,
            "30m": KlineInterval.INTERVAL_30MINUTE,
            "1h": KlineInterval.INTERVAL_1HOUR,
            "4h": KlineInterval.INTERVAL_4HOUR,
            "1d": KlineInterval.INTERVAL_1DAY,
        }

        if interval not in interval_map:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的K线间隔: {interval}"
            )

        kline_interval = interval_map[interval]
        klines = await service.get_klines(symbol, kline_interval, limit)

        if klines is None or len(klines) == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"获取K线数据失败: {symbol}"
            )

        # 转换为响应格式
        kline_data = [
            KlineData(
                timestamp=k.timestamp,
                open=k.open_price,
                high=k.high_price,
                low=k.low_price,
                close=k.close_price,
                volume=k.volume,
                close_time=k.close_time,
                quote_volume=k.quote_volume,
                trades=k.trades,
            )
            for k in klines
        ]

        return APIResponse(
            success=True,
            message=f"获取K线数据成功，共{len(kline_data)}条",
            data={
                "symbol": symbol,
                "interval": interval,
                "klines": [k.model_dump() for k in kline_data],
                "count": len(kline_data)
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取K线数据失败: {symbol} {interval}, {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取K线数据失败: {str(e)}"
        )
