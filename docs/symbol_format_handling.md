# Symbol格式处理分析

## 📊 发现的问题

代码中存在**两种symbol格式混用**的情况：

1. **币安格式**: `BTCUSDT`, `ETHUSDT` (带USDT后缀)
2. **Hyperliquid格式**: `BTC`, `ETH` (无后缀)

---

## 🔍 Symbol格式使用位置

### 1. AI系统提示词 (使用币安格式)

**文件**: `app/core/decision_engine.py:216-217`

```python
[
  {"symbol": "BTCUSDT", "action": "open_short", ...},
  {"symbol": "ETHUSDT", "action": "close_long", ...}
]
```

✅ **正确**: AI应该返回`BTCUSDT`格式

---

### 2. 验证逻辑 (使用币安格式)

**文件**: `app/core/decision_engine.py:710`

```python
max_leverage = btc_eth_leverage if symbol in ["BTCUSDT", "ETHUSDT"] else altcoin_leverage
```

✅ **正确**: 验证时检查`BTCUSDT`, `ETHUSDT`

---

### 3. Hyperliquid SDK (自动处理转换)

**文件**: `app/exchanges/hyperliquid_sdk.py`

所有交易方法都会自动移除`USDT`和`-PERP`后缀：

```python
# line 310
coin = symbol.replace("USDT", "").replace("-PERP", "")

# line 569 (open_long)
coin = symbol.replace("USDT", "").replace("-PERP", "")

# line 608 (open_short)
coin = symbol.replace("USDT", "").replace("-PERP", "")

# line 797 (close_long)
coin = symbol.replace("USDT", "").replace("-PERP", "")

# line 863 (close_short)
coin = symbol.replace("USDT", "").replace("-PERP", "")

# line 916 (get_price)
coin = symbol.replace("USDT", "").replace("-PERP", "")
```

✅ **自动处理**: SDK会自动将`BTCUSDT`转换为`BTC`

---

### 4. 市场数据 (使用币安格式)

**文件**: `app/core/market_data.py` (多处)

```python
# line 270-272
if "BTCUSDT" in market_data:
    btc = market_data["BTCUSDT"]

# line 281, 295, 365, etc.
symbol: 交易对符号（如"BTCUSDT"）
```

✅ **正确**: 市场数据使用`BTCUSDT`格式

---

## ✅ 结论

### Symbol格式转换是自动的

1. **AI返回**: `BTCUSDT` (币安格式) ✅
2. **验证检查**: `BTCUSDT` in ["BTCUSDT", "ETHUSDT"] ✅
3. **SDK转换**: `BTCUSDT` → `BTC` (自动) ✅
4. **实际交易**: 使用`BTC` (Hyperliquid格式) ✅

### 无需额外转换

当前实现已经正确处理了两种格式的转换：

- ✅ AI可以安全返回`BTCUSDT`格式
- ✅ 验证逻辑正确检查`BTCUSDT`格式
- ✅ SDK自动转换为Hyperliquid所需的`BTC`格式
- ✅ 不需要手动转换

---

## 📋 完整流程示例

### 开BTC多仓

1. **AI返回决策**:
   ```json
   {
     "symbol": "BTCUSDT",
     "action": "open_long",
     "leverage": 10,
     "position_size_usd": 8000.0,
     "stop_loss": 90000.0,
     "take_profit": 95000.0,
     "confidence": 75,
     "risk_usd": 200.0,
     "reasoning": "突破阻力位"
   }
   ```

2. **验证通过**:
   ```python
   # symbol in ["BTCUSDT", "ETHUSDT"] → True
   # 使用BTC/ETH杠杆上限
   max_leverage = btc_eth_leverage  # 10
   ```

3. **执行器调用**:
   ```python
   # trader.py:362
   await self.executor.open_long(
       symbol="BTCUSDT",  # 传入币安格式
       quantity=0.087,
       leverage=10,
       stop_loss=90000.0,
       take_profit=95000.0
   )
   ```

4. **SDK自动转换**:
   ```python
   # hyperliquid_sdk.py:569
   coin = symbol.replace("USDT", "").replace("-PERP", "")
   # coin = "BTCUSDT".replace("USDT", "") = "BTC"
   ```

5. **实际交易**:
   ```python
   # hyperliquid_sdk.py:612
   result = self.exchange.market_open(
       name="BTC",  # 使用Hyperliquid格式
       is_buy=True,
       sz=0.087,
       ...
   )
   ```

---

## ⚠️ 注意事项

### 1. 验证时的symbol检查

当前代码只检查`BTCUSDT`和`ETHUSDT`：

```python
# decision_engine.py:710
max_leverage = btc_eth_leverage if symbol in ["BTCUSDT", "ETHUSDT"] else altcoin_leverage
```

**问题**: 如果AI返回`BTC`或`BTC-PERP`，会被当作山寨币处理。

**建议**: 增加更灵活的判断

```python
# 提取基础币种
from app.utils.helpers import parse_symbol_pair
base_quote = parse_symbol_pair(symbol)

max_leverage = btc_eth_leverage if base_quote[0] in ["BTC", "ETH"] else altcoin_leverage
```

### 2. 测试时的symbol格式

在`quick_test.py`和测试工具中，应该使用`BTCUSDT`格式：

```python
# ✅ 正确
decision = {
    "symbol": "BTCUSDT",  # 币安格式
    "action": "open_long",
    ...
}

# ❌ 错误（会导致验证失败）
decision = {
    "symbol": "BTC",  # Hyperliquid格式
    "action": "open_long",
    ...
}
```

### 3. 更新测试工具

**文件**: `quick_test.py`

当前测试使用的是不带`USDT`的symbol：

```python
# line 38
"symbol": "BTC",  # ⚠️ 应该改为 "BTCUSDT"

# line 54
"symbol": "ETH",  # ⚠️ 应该改为 "ETHUSDT"

# line 70
"symbol": "SOL",  # ⚠️ 应该改为 "SOLUSDT"
```

**建议修复**: 将测试工具中的symbol改为`BTCUSDT`格式，与系统保持一致。

---

## 🔄 建议的改进

### 改进1: 统一symbol格式

在`TradingDecision`中增加symbol格式规范化：

```python
@dataclass
class TradingDecision:
    symbol: str
    action: str

    def __post_init__(self):
        """规范化symbol格式"""
        # 统一转换为币安格式
        from app.utils.helpers import normalize_symbol
        self.symbol = normalize_symbol(self.symbol, exchange="binance")
```

### 改进2: 更灵活的验证

```python
def _validate_open_position(self, decision, account_equity, btc_eth_leverage, altcoin_leverage):
    # 提取基础币种
    from app.utils.helpers import parse_symbol_pair
    try:
        base_currency = parse_symbol_pair(decision.symbol)[0]
    except:
        base_currency = decision.symbol.replace("USDT", "").replace("-PERP", "")

    # 判断是否为BTC/ETH
    max_leverage = btc_eth_leverage if base_currency in ["BTC", "ETH"] else altcoin_leverage
```

### 改进3: 更新测试工具

```python
# quick_test.py
decision_json = {
    "symbol": "BTCUSDT",  # ✅ 使用币安格式
    "action": "open_long",
    ...
}
```

---

## 📊 总结

| 项目 | 当前格式 | 状态 | 说明 |
|------|---------|------|------|
| AI提示词 | BTCUSDT | ✅ 正确 | 币安标准格式 |
| 验证逻辑 | BTCUSDT | ✅ 正确 | 检查["BTCUSDT", "ETHUSDT"] |
| SDK转换 | 自动 | ✅ 正确 | USDT自动移除 |
| 测试工具 | BTC | ⚠️ 需修复 | 应该使用BTCUSDT |
| 实际交易 | BTC | ✅ 正确 | Hyperliquid格式 |

### 关键点

1. ✅ **AI应该返回**: `BTCUSDT`格式
2. ✅ **验证逻辑**: 已正确处理
3. ✅ **SDK转换**: 自动处理，无需担心
4. ⚠️ **测试工具**: 需要更新为`BTCUSDT`格式

### 无需修改的地方

- ✅ 系统提示词 (已经是BTCUSDT格式)
- ✅ 验证逻辑 (已经检查BTCUSDT)
- ✅ SDK转换 (已经自动处理)

### 需要修改的地方

- ⚠️ 测试工具 (`quick_test.py`中的symbol应该加USDT后缀)
- ⚠️ 文档示例 (确保所有示例使用BTCUSDT格式)
