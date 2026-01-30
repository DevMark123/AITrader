# 火山引擎DeepSeek API集成指南

## 📋 概述

本项目已成功集成火山引擎的DeepSeek API，作为新的AI服务提供商（provider）使用。

## 🎯 功能特性

- ✅ 与现有provider（deepseek、qwen）相同的接口
- ✅ 支持所有AI决策相关功能
- ✅ 可全局或特定交易器使用
- ✅ 完全向后兼容

## ⚙️ 配置步骤

### 1. 设置环境变量

在项目根目录的`.env`文件中添加以下配置：

```bash
# 火山引擎DeepSeek (Volcengine)
VOLCENGINE_API_KEY=your-volcengine-api-key-here
VOLCENGINE_BASE_URL=https://ark.cn-beijing.volces.com/api/coding/v3
VOLCENGINE_DEFAULT_MODEL=doubao-seed-code
VOLCENGINE_MAX_TOKENS=4096
```

**配置说明**：
- `VOLCENGINE_API_KEY`: 火山引擎API密钥（必填）
- `VOLCENGINE_BASE_URL`: API端点（默认：https://ark.cn-beijing.volces.com/api/coding/v3）
- `VOLCENGINE_DEFAULT_MODEL`: 默认模型（默认：doubao-seed-code）
- `VOLCENGINE_MAX_TOKENS`: 最大token令数（默认：4096）

**可用模型**：
- `doubao-seed-code` - 豆包代码模型（推荐，响应快）
- `deepseek-v3.2` - DeepSeek模型
- `glm-4.7` - 智谱AI模型
- `kimi-k2-thinking` - 月之暗面思考模型
- `kimi-k2.5` - 月之暗面模型

### 2. 获取API密钥

1. 访问火山引擎控制台：https://console.volcengine.com
2. 创建或登录账号
3. 进入API密钥管理页面
4. 创建新的API密钥并复制

### 3. （可选）设置全局默认

如果想让整个项目默认使用火山引擎，修改`.env`文件：

```bash
DEFAULT_AI_PROVIDER=volcengine
DEFAULT_AI_MODEL=deepseek-v3.2
```

## 💡 使用方式

### 方式1：全局默认使用

```bash
# .env
DEFAULT_AI_PROVIDER=volcengine
VOLCENGINE_API_KEY=your_api_key
```

所有未指定`ai_provider`的交易器都会使用火山引擎。

### 方式2：特定交易器使用（推荐）

```python
from app.core.trader import Trader, TraderConfig

# 创建配置
config = TraderConfig(
    trader_id="my_volcengine_trader",
    name="火山引擎交易器",
    ai_provider="volcengine",  # 指定使用火山引擎
    account_equity=1000.0,
    execution_mode="paper",
    exchange_name="hyperliquid",
    watch_symbols=["BTCUSDC", "ETHUSDC", "SOLUSDC"],
    candidate_coins=[
        {"symbol": "BTCUSDC", "sources": ["ai500"]},
        {"symbol": "ETHUSDC", "sources": ["ai500"]},
    ],
    # ... 其他配置
)

# 创建交易器
trader = Trader(config)
await trader.initialize()
```

### 方式3：决策引擎直接使用

```python
from app.core.decision_engine import create_decision_engine

# 创建决策引擎
engine = create_decision_engine(
    ai_provider="volcengine"
)

# 生成决策
result = await engine.make_decision(
    context=context,
    account_equity=1000
)
```

### 方式4：经验分析器使用

```python
from app.experience.analyzer import ExperienceAnalyzer

# 创建分析器
analyzer = ExperienceAnalyzer(ai_provider="volcengine")

# 分析交易
experience = await analyzer.analyze_trades(trades)
```

### 方式5：AI服务直接使用

```python
from app.services.ai_service import AIService, AIMessage

# 创建AI服务
ai_service = AIService(
    provider="volcengine",
    timeout=30
)

# 发送消息
messages = [
    AIMessage(role="system", content="你是交易助手"),
    AIMessage(role="user", content="BTC现在多少钱？")
]

response = await ai_service.chat(messages)
print(response.content)
```

## 🧪 测试验证

### 测试1：运行API测试脚本

```bash
python test_volcengine.py
```

这将测试：
- 配置加载
- AI服务创建
- 简单对话
- 交易决策提示词

### 测试2：运行交易器示例

```bash
python examples/volcengine_trader_example.py
```

这将：
- 创建使用火山引擎的交易器
- 初始化决策引擎
- 执行单个交易周期
- 显示决策结果

## 📊 Provider对比

| 特性 | deepseek | qwen | volcengine |
|------|----------|------|-------------|
| API端点 | `api.deepseek.com` | `dashscope.aliyuncs.com` | `ark.cn-beijing.volces.com` |
| 默认模型 | `deepseek-chat` | `qwen-plus` | `deepseek-v3.2` |
| 配置前缀 | `DEEPSEEK_` | `QWEN_` | `VOLCENGINE_` |
| 成本 | 标准 | 标准 | 更便宜 |

## ⚠️ 注意事项

1. **API密钥安全**：不要将`.env`文件提交到版本控制系统
2. **网络要求**：需要能够访问`ark.cn-beijing.volces.com`
3. **成本控制**：注意监控API使用量和成本
4. **模型版本**：确保使用的模型名称在火山引擎中可用

## 🔧 故障排查

### 问题1：API密钥未设置

**错误信息**：`API密钥未配置，请设置 VOLCENGINE_API_KEY`

**解决方法**：在`.env`文件中设置`VOLCENGINE_API_KEY`

### 问题2：API调用失败

**错误信息**：`AI API错误: 401 - Unauthorized`

**解决方法**：
- 检查API密钥是否正确
- 检查API密钥是否已激活
- 检查网络连接

### 问题3：模型不存在

**错误信息**：`Model not found: deepseek-v3.2`

**解决方法**：
- 检查火山引擎控制台确认可用模型
- 在`.env`中修改`VOLCENGINE_DEFAULT_MODEL`
- 或在代码中指定正确的模型名称

### 问题4：连接超时

**错误信息**：`AI请求超时`

**解决方法**：
- 增加`AI_TIMEOUT_SECONDS`配置（.env）
- 或在代码中指定`timeout`参数

## 📚 参考资料

- 火山引擎API文档：https://www.volcengine.com/docs/82379/1099455
- 火山引擎控制台：https://console.volcengine.com
- DeepSeek模型文档：https://platform.deepseek.com/docs

## 🆘 更新日志

### v1.0.0 (2025-01-30)
- ✅ 添加volcengine provider支持
- ✅ 添加配置字段到`app/config.py`
- ✅ 更新`app/services/ai_service.py`
- ✅ 更新`app/experience/analyzer.py`
- ✅ 更新`.env`和`.env.example`
- ✅ 添加测试脚本`test_volcengine.py`
- ✅ 添加使用示例`examples/volcengine_trader_example.py`

## 💬 支持

如有问题，请查看：
1. 本文档的"故障排查"章节
2. 项目日志文件（`logs/`目录）
3. 火山引擎API文档

---

**祝交易顺利！** 🚀
