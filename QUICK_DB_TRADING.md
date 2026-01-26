# 真实交易测试 - 快速开始指南

## ❌ 错误提示

如果看到 `API密钥未配置` 错误，说明数据库中的交易所配置没有设置API密钥。

---

## 🔧 配置API密钥

### 方法1: 使用Web界面（推荐）

1. 启动Web服务
   ```bash
   python -m uvicorn app.main:app --reload
   ```

2. 打开浏览器访问
   ```
   http://localhost:8000
   ```

3. 登录后进入"交易所管理"

4. 点击"添加交易所"或编辑现有交易所

5. 填写以下信息：
   - **名称**: Hyperliquid Mainnet
   - **类型**: hyperliquid
   - **API密钥**: 你的Hyperliquid API Key
   - **API私钥**: 你的Hyperliquid API Secret
   - **启用**: 勾选

6. 点击"保存"

---

### 方法2: 直接修改数据库

⚠️ **谨慎使用**: 仅用于测试

```python
import asyncio
from app.database import async_session_maker
from app.models.database import Exchange
from sqlalchemy import select, update

async def update_exchange_api():
    async with async_session_maker() as db:
        # 查询交易所
        query = select(Exchange).where(Exchange.id == "your_exchange_id")
        result = await db.execute(query)
        exchange = result.scalar_one_or_none()

        if exchange:
            # 更新API密钥
            exchange.api_key = "your-api-key-here"
            exchange.secret_key = "your-api-secret-here"

            await db.commit()
            print("✅ API密钥已更新")
        else:
            print("❌ 交易所不存在")

# 运行
asyncio.run(update_exchange_api())
```

---

## 🚀 配置完成后执行交易

### 1. 查看交易员列表

```bash
python test_t1_from_db.py list
```

**输出示例**:
```
找到 1 个交易员:

ID: fc540256-54e2-467f-ae8f-8d3721f0bc42
  名称: t1交易员
  交易所ID: exchange_1
  初始资金: $10000
  状态: 运行中
```

### 2. 执行真实交易

```bash
python test_t1_from_db.py fc540256-54e2-467f-ae8f-8d3721f0bc42
```

或者使用简短ID（如果支持）:
```bash
python test_t1_from_db.py t1
```

---

## 📊 交易详情

### AI决策

1. **平仓ETH** (如果有持仓)
   - 锁定+3.59%利润

2. **开BTC空仓**
   - 仓位: $8,000
   - 杠杆: 10x
   - 止损: $93,000
   - 止盈: $88,000
   - 风险: $320 (3.2%)

---

## 🔍 检查配置

### 查看交易所配置状态

```python
import asyncio
from app.database import async_session_maker
from app.models.database import Exchange
from sqlalchemy import select

async def check_exchanges():
    async with async_session_maker() as db:
        query = select(Exchange)
        result = await db.execute(query)
        exchanges = result.scalars().all()

        print(f"\n找到 {len(exchanges)} 个交易所配置:\n")

        for ex in exchanges:
            has_key = "✅" if ex.api_key else "❌"
            has_secret = "✅" if ex.secret_key else "❌"
            enabled = "✅" if ex.enabled else "❌"

            print(f"ID: {ex.id}")
            print(f"  名称: {ex.name}")
            print(f"  类型: {ex.type}")
            print(f"  启用: {enabled}")
            print(f"  API密钥: {has_key}")
            print(f"  API私钥: {has_secret}")
            print()

asyncio.run(check_exchanges())
```

运行:
```bash
python -c "
import asyncio
from app.database import async_session_maker
from app.models.database import Exchange
from sqlalchemy import select

async def check():
    async with async_session_maker() as db:
        result = await db.execute(select(Exchange))
        exchanges = result.scalars().all()

        for ex in exchanges:
            has_key = '✅' if ex.api_key else '❌'
            has_secret = '✅' if ex.secret_key else '❌'
            print(f'{ex.id} | {ex.name} | API密钥:{has_key} | 私钥:{has_secret}')

asyncio.run(check())
"
```

---

## ✅ 配置清单

执行交易前确认：

- [ ] 交易所配置已创建
- [ ] API密钥已填写
- [ ] API私钥已填写
- [ ] 交易所已启用
- [ ] 交易员已关联交易所
- [ ] 有足够余额

---

## 📞 获取Hyperliquid API密钥

1. 访问 [Hyperliquid](https://hyperliquid.xyz/)
2. 连接钱包
3. 进入API设置
4. 创建API密钥
5. 复制API Key和Secret
6. 在Web界面中填写

---

## 🛑 常见问题

### Q: 如何查看当前有哪些交易员？

A: 运行 `python test_t1_from_db.py list`

### Q: API密钥在哪里配置？

A: 在Web界面的"交易所管理"中配置

### Q: 为什么提示API密钥未配置？

A: 说明数据库中的交易所配置没有填写API密钥字段，需要在Web界面中补充

### Q: 如何跳过验证直接使用临时密钥？

A: 可以修改代码直接使用环境变量，但建议使用数据库管理配置
