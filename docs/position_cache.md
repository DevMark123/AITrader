# Hyperliquid 持仓缓存机制

## 功能说明

为了解决 Hyperliquid API 不提供可靠开仓时间的问题，我们实现了一个内存缓存机制来跟踪持仓的开仓时间。

## 实现原理

### 缓存数据结构

```python
self._position_cache: dict = {
    "coin名称": {
        "side": "long" 或 "short",
        "open_time": 毫秒时间戳,
        "quantity": 持仓数量
    }
}
```

### 核心方法

1. **`_update_position_cache(coin, side, quantity, open_time)`**
   - 更新或新增持仓缓存
   - 如果 `open_time` 为 None，使用当前时间
   - 用途：开仓成功后调用

2. **`_get_position_open_time(coin, side)`**
   - 从缓存获取持仓的开仓时间
   - 返回毫秒时间戳，如果缓存中不存在则返回 None

3. **`_clear_position_cache(coin)`**
   - 清除指定币种的持仓缓存
   - 用途：平仓成功后调用

### 工作流程

#### 1. 开仓时（open_long / open_short）

```python
# 下单成功后
if "filled" in order_status:
    filled_data = order_status["filled"]

    # 记录到缓存
    self._update_position_cache(
        coin=coin,
        side="long" 或 "short",
        quantity=filled_data["totalSz"],
        open_time=int(time.time() * 1000)  # 当前时间
    )
```

#### 2. 获取持仓时（get_positions）

```python
# 对于每个持仓
open_time = self._get_position_open_time(coin, side)

if open_time is None:
    # 缓存中没有，使用当前时间并更新缓存
    open_time = int(time.time() * 1000)
    self._update_position_cache(coin, side, quantity, open_time)
    logger.info(f"新持仓 {coin} {side}，设置开仓时间为当前时间: {open_time}")
else:
    logger.debug(f"从缓存获取 {coin} {side} 开仓时间: {open_time}")

# 清理已平仓的缓存
cached_coins = set(self._position_cache.keys())
current_coins = set([pos.symbol for pos in positions])
cleared_coins = cached_coins - current_coins
for coin in cleared_coins:
    self._clear_position_cache(coin)
```

#### 3. 平仓时（close_long / close_short）

```python
# 平仓成功后
if status == "ok":
    # 清除该币种的持仓缓存
    self._clear_position_cache(coin)
```

## 特性

### 优点

1. **持久性**: 在交易员实例运行期间，开仓时间会被保留
2. **准确性**: 开仓时记录实际开仓时间，而不是每次都使用当前时间
3. **自动清理**: 平仓后自动清除缓存，获取持仓时也会清理不存在的持仓
4. **多币种支持**: 同时缓存多个币种的持仓信息

### 注意事项

1. **内存限制**: 缓存只存在于内存中，服务重启后会丢失
2. **多实例**: 每个交易员实例有独立的缓存，不共享
3. **缓存一致性**: 依赖 `get_positions` 的自动清理机制

## 使用示例

### 场景1: 开仓

```python
# 开 ETH 多仓
await exchange.open_long("ETH", 0.5, 3)

# 缓存状态:
# {
#     "ETH": {
#         "side": "long",
#         "open_time": 1736428800000,
#         "quantity": 0.5
#     }
# }
```

### 场景2: 获取持仓

```python
positions = await exchange.get_positions()

# 对于 ETH 持仓:
# open_time 从缓存获取: 1736428800000
```

### 场景3: 平仓

```python
# 平 ETH 仓位
await exchange.close_long("ETH")

# 缓存状态:
# {}  # ETH 的缓存被清除
```

## 相关文件

- 实现: [app/exchanges/hyperliquid_sdk.py](app/exchanges/hyperliquid_sdk.py)
- 数据模型: [app/exchanges/base.py](app/exchanges/base.py) - `PositionInfo.open_time`
