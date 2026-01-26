# Hyperliquid 止盈止损（TP/SL）实现说明

## 功能概述

本系统实现了与 Hyperliquid DEX 的持仓关联止盈止损功能，支持：
- 自动为持仓设置止损和止盈
- 订单与持仓关联（`is_position_tpsl: True`）
- 使用市价单触发成交
- 支持多仓和空仓

## 实现原理

### 核心机制

1. **绕过SDK限制**: Hyperliquid Python SDK 不支持 `grouping` 参数，直接调用 API
2. **使用 sz: 0**: 表示"默认平仓订单"，自动平掉整个持仓
3. **grouping="positionTpsl"**: 标记为持仓关联的 TP/SL 订单

### 订单结构

```python
{
    "coin": "BTC",
    "is_buy": True,  # 空仓TP/SL=买入，多仓TP/SL=卖出
    "sz": 0,  # 关键：0表示整个持仓
    "limit_px": 93000.0,  # 与triggerPx相同
    "order_type": {
        "trigger": {
            "isMarket": True,  # 触发后市价成交
            "triggerPx": 93000.0,  # 触发价格
            "tpsl": "sl"  # 或 "tp"
        }
    },
    "reduce_only": True
}
```

## 关键技术点

### 1. sz 字段的作用

| sz 值 | 行为 | is_position_tpsl |
|------|------|------------------|
| 实际数量（如 0.1073） | 固定大小订单 | False |
| 0 | 默认平仓订单（整个持仓） | True |

**关键发现**: 使用 `sz: 0` 是让订单被识别为持仓关联 TP/SL 的关键。

根据 Hyperliquid 官方文档：
> "TP/SL opened from the position form will have a size equal to the entire position by default. These orders will attempt to close the entire position at the time of trigger. **If a specific size is configured on these TP/SL orders, they will be fixed-sized** (i.e. they will not resize with the position after being placed)."

### 2. grouping 参数

- `"na"`: 普通订单（SDK 默认）
- `"normalTpsl"`: 与父订单关联
- `"positionTpsl"`: 与持仓关联 ✅

**重要**: Hyperliquid Python SDK 的 `bulk_orders()` 方法不支持 `grouping` 参数，需要绕过 SDK 直接调用 API。

### 3. 价格精度

- **5 位有效数字**（不是小数位数）
- 示例: `93000.123` → `93000.`

```python
def _round_price_to_sigfigs(self, price: float, sigfigs: int = 5) -> float:
    """将价格四舍五入到指定有效数字位数。"""
    if price == 0:
        return 0

    # 计算价格的数量级
    magnitude = abs(price)
    multiplier = 1.0

    # 调整到 [1, 10) 范围
    while magnitude >= 10:
        magnitude /= 10
        multiplier /= 10

    while magnitude < 1:
        magnitude *= 10
        multiplier *= 10

    # 应用有效数字精度
    for _ in range(sigfigs - 1):
        multiplier *= 10

    # 四舍五入
    rounded = int(price * multiplier + 0.5) / multiplier
    return rounded
```

### 4. 数量精度

从 Meta 动态获取币种精度：
- BTC: `szDecimals = 3` (如 `0.001`)
- ETH: `szDecimals = 2` (如 `0.01`)
- DOGE: `szDecimals = 1` (如 `10`)

```python
def _get_sz_decimals(self, coin: str) -> int:
    """获取币种的数量精度（小数位数）。"""
    # 从 meta 信息获取精度
    if hasattr(self, '_info') and self._info:
        meta = self._info.meta
        if meta and 'universe' in meta:
            for asset in meta['universe']:
                if asset.get('name') == coin:
                    return asset.get('szDecimals', 4)

    # 默认精度
    logger.warning(f"未找到 {coin} 的精度信息，使用默认值4")
    return 4
```

### 5. 方向判断

| 持仓类型 | 止损 | 止盈 | 说明 |
|---------|------|------|------|
| 多仓 | 卖出 | 卖出 | is_buy = False |
| 空仓 | 买入 | 买入 | is_buy = True |

**记忆方法**: 多仓 TP/SL 都是卖出平仓，空仓 TP/SL 都是买入平仓。

## 使用示例

### 设置止损

```python
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

sdk = HyperliquidSDK({
    'private_key': 'your_private_key',
    'testnet': True
})

# 方式1：手动指定止损价
success = await sdk.set_stop_loss(
    symbol="ETHUSDT",
    price=2925.0,  # 止损触发价
    quantity=None  # 自动查找持仓
)

# 方式2：启用动态止损计算（推荐）
success = await sdk.set_stop_loss(
    symbol="ETHUSDT",
    price=None,  # 不指定价格
    auto_calculate=True  # 自动根据盈亏和杠杆计算止损价
)
```

### 动态止损计算逻辑

`calculate_dynamic_stop_loss` 方法考虑了杠杆的影响，避免杠杆放大损失：

**盈利时**：
- 止损价锁定 95% 的利润（允许 5% 回撤）

**亏损时**：
- 根据杠杆计算合理的止损位
- 目标：限制杠杆放大后的损失在 25% 以内
- 计算公式：`最大价格变动% = 25% / 杠杆倍数`

**示例**：

| 持仓 | 杠杆 | 入场价 | 标记价 | 旧止损价 | 新止损价 | 说明 |
|------|------|--------|--------|----------|----------|------|
| BTC空仓 | 10x | $90,327 | $90,460 | $94,843 ❌ | $92,585 ✅ | 旧方式需价格上涨4.8%=48%损失 |
| ETH多仓 | 10x | $3,078 | $3,088 | $2,925 ❌ | $3,079 ✅ | 盈利状态，锁定95%利润 |

**关键改进**：
- ❌ **旧方式**：使用固定 95%/105% 止损，未考虑杠杆
  - 10x杠杆时，5%价格变动 = 50%盈亏，风险极高
- ✅ **新方式**：根据杠杆动态调整止损
  - 10x杠杆时，2.5%价格变动 = 25%损失（可控范围）

### 设置止盈

```python
# 为 BTC 空仓设置止盈
success = await sdk.set_take_profit(
    symbol="BTCUSDT",
    price=88000.0,
    quantity=None
)
```

### 为所有持仓添加止损

```python
# 查询当前持仓
positions = await sdk.get_positions()

for pos in positions:
    # 计算止损价
    if pos.side == "long":
        stop_loss_price = pos.entry_price * 0.95  # 价格下跌 5%
    elif pos.side == "short":
        stop_loss_price = pos.entry_price * 1.05  # 价格上涨 5%

    # 设置止损
    success = await sdk.set_stop_loss(
        symbol=pos.symbol + "USDT",
        price=stop_loss_price,
        quantity=abs(pos.position_amt)
    )

    if success:
        print(f"{pos.symbol} 止损设置成功 @ ${stop_loss_price:.2f}")
```

## 实现细节

### 绕过 SDK 限制

```python
# 不使用: self.exchange.bulk_orders([stop_order])
# 原因: SDK 硬编码了 grouping="na"

# 改用: 直接调用 API
from hyperliquid.utils.signing import (
    order_request_to_order_wire,
    sign_l1_action,
    get_timestamp_ms
)

# 构建订单请求
order_request = {
    "coin": coin,
    "is_buy": is_buy,
    "sz": 0,  # 关键：使用 0 表示整个持仓
    "limit_px": rounded_price,
    "order_type": {
        "trigger": {
            "isMarket": True,
            "triggerPx": rounded_price,
            "tpsl": "sl"  # 或 "tp"
        }
    },
    "reduce_only": True
}

# 转换为 OrderWire
asset = self.exchange.info.name_to_asset(coin)
order_wire = order_request_to_order_wire(order_request, asset)

# 手动构建 action，使用 grouping="positionTpsl"
timestamp = get_timestamp_ms()
order_action = {
    "type": "order",
    "orders": [order_wire],
    "grouping": "positionTpsl"  # 关键：持仓关联 TP/SL
}

# 签名并发送
signature = sign_l1_action(
    self.exchange.wallet,
    order_action,
    self.exchange.vault_address,
    timestamp,
    self.exchange.expires_after,
    self.exchange.base_url == self.exchange.info.base_url
)

payload = {
    "action": order_action,
    "nonce": timestamp,
    "signature": signature,
    "vaultAddress": self.exchange.vault_address,
}

result = self.exchange.post("/exchange", payload)
```

## 故障排查

### 问题 1: 订单未被识别为 TP/SL

**症状**: `is_position_tpsl: False`

**原因**:
- 使用了实际数量而不是 `sz: 0`
- 未使用 `grouping="positionTpsl"`

**解决**: 确保代码使用 `sz: 0`

### 问题 2: 订单被交易所拒绝

**症状**: "仅减仓而被拒绝"

**原因**: 保证金不足

**解决**:
- 确保账户有足够余额
- 调整止损价格避免过于接近当前价格

### 问题 3: SDK 不支持 grouping 参数

**症状**: `bulk_orders()` 方法无 grouping 参数

**解决**: 绕过 SDK，直接调用 API（参考实现代码）

### 问题 4: 价格精度错误

**症状**: 订单创建失败，提示价格精度不正确

**解决**: 使用 `_round_price_to_sigfigs()` 方法处理价格，确保 5 位有效数字

## 测试验证

### 测试命令

```bash
# 测试单个止损单
python test_debug_tpsl.py

# 测试多个持仓的止损
python test_position_tpsl.py

# 查询挂单状态
python check_orders.py
```

### 预期输出

```
挂单数量: 2

币种: ETH
  订单类型: Stop Market
  触发价: $2925.0
  是否触发: True
  is_position_tpsl: True
  [OK] 这是持仓关联的止盈止损单!

币种: BTC
  订单类型: Stop Market
  触发价: $94843.0
  是否触发: True
  is_position_tpsl: True
  [OK] 这是持仓关联的止盈止损单!
```

### Hyperliquid 测试网验证

1. 登录 https://testnet.hyperliquid.xyz/
2. 查看持仓详情
3. 确认止损单显示为 **"Stop Market"** 类型
4. 确认 `is_position_tpsl: True`

## 参考资料

- [Hyperliquid TP/SL 文档](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/take-profit-and-stop-loss-orders-tp-sl)
- [Hyperliquid Python SDK Issue #86](https://github.com/hyperliquid-dex/hyperliquid-python-sdk/issues/86)
- [Hyperliquid Exchange API](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/exchange-endpoint)
- [参考实现: alpha-trading](https://github.com/the-dev-z/alpha-trading/blob/z-dev-v2/trader/hyperliquid_trader.go)

## 版本历史

- **2026-01-10**: 初始实现，支持持仓关联 TP/SL
  - 关键突破: 发现 `sz: 0` 的作用
  - 成功实现 `is_position_tpsl: True`
  - 支持多仓和空仓

- **2026-01-10**: 新增智能止损管理
  - 动态止损计算：考虑杠杆影响，避免杠杆放大损失
  - 防重复止损：检测并替换现有止损单
  - `calculate_dynamic_stop_loss` 方法：根据盈亏状态和杠杆计算止损价
  - `set_stop_loss` 新增 `auto_calculate` 参数
