# 决策参数一致性分析

## 📋 TradingDecision 数据类定义

**文件**: `app/core/decision_engine.py:25-35`

```python
@dataclass
class TradingDecision:
    """交易决策。"""
    symbol: str                      # 必填
    action: str                      # 必填
    leverage: Optional[int] = None   # 可选
    position_size_usd: Optional[float] = None  # 可选
    stop_loss: Optional[float] = None          # 可选
    take_profit: Optional[float] = None        # 可选
    confidence: Optional[int] = None           # 可选
    risk_usd: Optional[float] = None           # 可选
    reasoning: Optional[str] = None            # 可选
```

---

## 📤 AI系统提示词要求的格式

**文件**: `app/core/decision_engine.py:214-224`

```json
[
  {
    "symbol": "BTCUSDT",
    "action": "open_short",
    "leverage": {btc_eth_leverage},
    "position_size_usd": {account_equity*5:.0f},
    "stop_loss": 97000,
    "take_profit": 91000,
    "confidence": 85,
    "risk_usd": 300,
    "reasoning": "下跌趋势+MACD死叉"
  },
  {
    "symbol": "ETHUSDT",
    "action": "close_long",
    "reasoning": "止盈离场"
  }
]
```

**提示词中的字段说明**:
- `action`: open_long | open_short | close_long | close_short | hold | wait
- `confidence`: 0-100（开仓建议≥75）
- **开仓时必填**: leverage, position_size_usd, stop_loss, take_profit, confidence, risk_usd, reasoning

---

## ✅ 验证逻辑要求

### 1. 基础验证 (所有action)

**文件**: `app/core/decision_engine.py:644-647`

```python
# 基础验证
if decision.action not in ["open_long", "open_short", "close_long", "close_short", "hold", "wait"]:
    errors.append(f"{decision.symbol}: 无效的action '{decision.action}'")
    continue
```

**要求**:
- ✅ `symbol`: 必须是非空字符串
- ✅ `action`: 必须是以下之一: `open_long`, `open_short`, `close_long`, `close_short`, `hold`, `wait`

---

### 2. 开仓验证 (仅 open_long, open_short)

**文件**: `app/core/decision_engine.py:650-660`

```python
# 开仓决策需要验证更多字段
if decision.action in ["open_long", "open_short"]:
    decision_errors = self._validate_open_position(
        decision,
        account_equity,
        btc_eth_leverage,
        altcoin_leverage
    )

    if decision_errors:
        errors.extend([f"{decision.symbol}: {err}" for err in decision_errors])
        continue
```

#### 开仓必填字段检查

**文件**: `app/core/decision_engine.py:690-702`

```python
# 1. 验证必填字段
required_fields = {
    "leverage": decision.leverage,
    "position_size_usd": decision.position_size_usd,
    "stop_loss": decision.stop_loss,
    "take_profit": decision.take_profit,
    "confidence": decision.confidence,
    "risk_usd": decision.risk_usd,
    "reasoning": decision.reasoning
}

for field_name, field_value in required_fields.items():
    if field_value is None:
        errors.append(f"缺少必填字段: {field_name}")
```

**开仓时必填**:
- ✅ `leverage`: 不能为None
- ✅ `position_size_usd`: 不能为None
- ✅ `stop_loss`: 不能为None
- ✅ `take_profit`: 不能为None
- ✅ `confidence`: 不能为None
- ✅ `risk_usd`: 不能为None
- ✅ `reasoning`: 不能为None

#### 开仓数值验证

**杠杆限制** (line 708-715):
```python
max_leverage = btc_eth_leverage if symbol in ["BTCUSDT", "ETHUSDT"] else altcoin_leverage

if decision.leverage <= 0:
    errors.append(f"杠杆必须大于0，当前: {decision.leverage}")
elif decision.leverage > max_leverage:
    errors.append(f"杠杆超限，当前: {decision.leverage}，最大: {max_leverage}")
```

**测试模式值**:
- BTC/ETH最大杠杆: 10x
- 山寨币最大杠杆: 10x

**仓位限制** (line 718-724):
```python
min_position = account_equity * 0.1  # 测试模式：10%
max_position = account_equity * 15   # 15倍

if decision.position_size_usd < min_position:
    errors.append(f"仓位过小，当前: ${decision.position_size_usd:.0f}，最小: ${min_position:.0f}")
elif decision.position_size_usd > max_position:
    errors.append(f"仓位过大，当前: ${decision.position_size_usd:.0f}，最大: ${max_position:.0f}")
```

**测试模式值** (账户净值$10,000):
- 最小仓位: $1,000 (10%)
- 最大仓位: $150,000 (15x)

**止损止盈验证** (line 727-735):
```python
if decision.stop_loss and decision.take_profit:
    if decision.action == "open_long":
        # 做多：止损 < 当前价格 < 止盈
        if decision.stop_loss >= decision.take_profit:
            errors.append(f"做多止损价格必须小于止盈价格")
    elif decision.action == "open_short":
        # 做空：止盈 < 当前价格 < 止损
        if decision.take_profit >= decision.stop_loss:
            errors.append(f"做空止盈价格必须小于止损价格")
```

**信心度验证** (line 737-739):
```python
if decision.confidence < 0 or decision.confidence > 100:
    errors.append(f"信心度范围0-100，当前: {decision.confidence}")
```

**风险金额验证** (line 745-751):
```python
max_risk = account_equity * 0.05  # 测试模式：5%

if decision.risk_usd > max_risk:
    errors.append(f"风险金额超限，当前: ${decision.risk_usd:.0f}，最大: ${max_risk:.0f}")
```

**测试模式值** (账户净值$10,000):
- 最大风险: $500 (5%)

---

### 3. 平仓验证 (close_long, close_short)

**文件**: `app/core/decision_engine.py:650` 之后

**要求**:
- ✅ `symbol`: 非空字符串
- ✅ `action`: "close_long" 或 "close_short"
- ⚠️ `leverage`: 可选（但通常会被忽略）
- ⚠️ `position_size_usd`: 可选（但建议填写，用于确定平仓数量）
- ⚠️ `stop_loss`, `take_profit`: 不需要（平仓时不需要）
- ⚠️ `confidence`: 可选
- ⚠️ `risk_usd`: 不需要
- ✅ `reasoning`: 建议填写

**注意**: 平仓决策**不会**调用 `_validate_open_position`，所以不需要开仓的那些必填字段！

---

### 4. 观望/持有验证 (hold, wait)

**要求**:
- ✅ `symbol`: 非空字符串
- ✅ `action`: "hold" 或 "wait"
- ⚠️ 其他所有字段都是可选的

**注意**: 这些action会被执行器跳过（`trader.py:339-341`），不需要具体参数。

---

## 🔍 字段名一致性检查

| 字段 | 数据类 | AI提示词 | 验证逻辑 | 执行器 | 状态 |
|------|--------|----------|----------|--------|------|
| `symbol` | ✅ | ✅ | ✅ | ✅ | ✅ 一致 |
| `action` | ✅ | ✅ | ✅ | ✅ | ✅ 一致 |
| `leverage` | ✅ | ✅ | ✅ | ✅ | ✅ 一致 |
| `position_size_usd` | ✅ | ✅ | ✅ | ✅ | ✅ 一致 |
| `stop_loss` | ✅ | ✅ | ✅ | ✅ (已修复) | ✅ 一致 |
| `take_profit` | ✅ | ✅ | ✅ | ✅ (已修复) | ✅ 一致 |
| `confidence` | ✅ | ✅ | ✅ | N/A | ✅ 一致 |
| `risk_usd` | ✅ | ✅ | ✅ | N/A | ✅ 一致 |
| `reasoning` | ✅ | ✅ | ✅ | N/A | ✅ 一致 |

---

## ⚠️ 发现的问题

### 问题1: 执行器使用错误的字段名 ❌ (已修复)

**位置**: `app/core/trader.py:366, 375`

**修复前**:
```python
stop_loss=decision.stop_loss_price,  # ❌ 错误
take_profit=decision.take_profit_price  # ❌ 错误
```

**修复后**:
```python
stop_loss=decision.stop_loss,  # ✅ 正确
take_profit=decision.take_profit  # ✅ 正确
```

---

## 📊 完整参数矩阵

### 开仓决策 (open_long, open_short)

| 字段 | 必填 | 类型 | 范围/限制 | 示例 |
|------|------|------|-----------|------|
| `symbol` | ✅ | str | "BTCUSDT", "ETHUSDT" 等 | "BTCUSDT" |
| `action` | ✅ | str | "open_long", "open_short" | "open_long" |
| `leverage` | ✅ | int | 1-10 (测试模式) | 10 |
| `position_size_usd` | ✅ | float | 1000-150000 (测试模式, 10k净值) | 8000.0 |
| `stop_loss` | ✅ | float | 做多<止盈, 做空>止盈 | 90000.0 |
| `take_profit` | ✅ | float | 做多>止损, 做空<止损 | 95000.0 |
| `confidence` | ✅ | int | 0-100, 建议≥60 (测试模式) | 75 |
| `risk_usd` | ✅ | float | ≤500 (测试模式, 5% of 10k) | 200.0 |
| `reasoning` | ✅ | str | 任意文本 | "突破阻力位" |

**完整示例**:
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
  "reasoning": "BTC突破关键阻力位，成交量放大，MACD金叉"
}
```

---

### 平仓决策 (close_long, close_short)

| 字段 | 必填 | 类型 | 说明 | 示例 |
|------|------|------|------|------|
| `symbol` | ✅ | str | 要平仓的币种 | "ETHUSDT" |
| `action` | ✅ | str | "close_long", "close_short" | "close_long" |
| `position_size_usd` | ⚠️ | float | 建议填写 | 5000.0 |
| `reasoning` | ⚠️ | str | 建议填写 | "止盈离场" |
| `leverage` | ❌ | int | 不需要 | - |
| `stop_loss` | ❌ | float | 不需要 | - |
| `take_profit` | ❌ | float | 不需要 | - |
| `confidence` | ❌ | int | 可选 | 85 |
| `risk_usd` | ❌ | float | 不需要 | - |

**完整示例**:
```json
{
  "symbol": "ETHUSDT",
  "action": "close_long",
  "position_size_usd": 5000.0,
  "reasoning": "ETH获利3.59%，到达阻力位，平仓锁定利润"
}
```

**最小示例**:
```json
{
  "symbol": "ETHUSDT",
  "action": "close_long",
  "reasoning": "止盈"
}
```

---

### 观望决策 (hold, wait)

| 字段 | 必填 | 类型 | 说明 | 示例 |
|------|------|------|------|------|
| `symbol` | ✅ | str | 币种 | "SOLUSDT" |
| `action` | ✅ | str | "hold", "wait" | "wait" |
| `reasoning` | ⚠️ | str | 可选 | "震荡观望" |

**完整示例**:
```json
{
  "symbol": "SOLUSDT",
  "action": "wait",
  "reasoning": "SOL横盘震荡，缺乏明确信号，保持观望"
}
```

**最小示例**:
```json
{
  "symbol": "SOLUSDT",
  "action": "wait"
}
```

---

## 🧪 验证测试

### 测试1: 开仓决策（完整参数）

```bash
python quick_test.py
# 选择 1 (测试预设开仓决策)
```

**预期结果**:
- ✅ 解析成功
- ✅ 验证通过（0个错误）
- ✅ 可以执行

---

### 测试2: 平仓决策（最小参数）

```bash
python quick_test.py
# 选择 2 (测试预设平仓决策)
```

**预期结果**:
- ✅ 解析成功
- ✅ 验证通过（0个错误）
- ✅ 可以执行

---

### 测试3: 观望决策

```bash
python quick_test.py
# 选择 3 (测试预设观望决策)
```

**预期结果**:
- ✅ 解析成功
- ✅ 验证通过（0个错误）
- ⚠️ 会被执行器跳过（line 339: "跳过wait操作"）

---

## 📝 总结

### ✅ 参数一致性: 完全一致

1. **数据类定义**: ✅ 正确
2. **AI提示词**: ✅ 正确
3. **验证逻辑**: ✅ 正确
4. **执行器**: ✅ 已修复

### 🎯 关键点

1. **开仓决策**: 需要**全部9个字段**
2. **平仓决策**: 只需要**symbol, action**, 其他可选
3. **观望决策**: 只需要**symbol, action**, reasoning可选
4. **字段名**: 全部使用 `stop_loss` 和 `take_profit`（不是 `stop_loss_price`）

### ⚠️ 注意事项

1. **测试模式参数**:
   - 最小仓位: $1,000 (10%)
   - 最大风险: $500 (5%)
   - 信心度门槛: ≥60
   - 最大持仓: 5个

2. **symbol格式**:
   - 提示词中使用 "BTCUSDT" (币安格式)
   - 但Hyperliquid可能使用 "BTC"
   - 需要在执行器中处理格式转换

3. **数值类型**:
   - `position_size_usd`: float
   - `leverage`: int
   - `confidence`: int
   - `risk_usd`: float

### 🔄 下一步

- [ ] 确认symbol格式处理（BTC vs BTCUSDT）
- [ ] 测试完整的开仓→持仓→平仓流程
- [ ] 验证风险金额计算逻辑
- [ ] 检查quantity计算（line 352: `current_price = 100.0` 是硬编码）
