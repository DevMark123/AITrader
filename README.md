# AI-TRADER

AI驱动的加密货币自动交易系统，支持多AI提供商和多交易所集成。

## 项目简介

AI-TRADER是一个智能加密货币交易系统，使用多个AI提供商（OpenAI、Anthropic、DeepSeek、Qwen）分析市场数据并自动执行交易决策。系统采用决策引擎→执行引擎的架构模式，支持模拟交易和实盘交易两种模式。

**核心特性：**
- 🤖 多AI提供商集成（OpenAI GPT-4、Anthropic Claude、DeepSeek、Qwen）
- 🏦 多交易所支持（Binance现货/合约、Hyperliquid DEX、Aster DEX）
- 📊 实时市场数据分析和技术指标计算
- 🎯 AI驱动的交易决策引擎
- 🛡️ 完善的风险管理系统
- 📈 可视化交易监控面板

## 快速开始

### 方式一：自动化安装（推荐）

#### Windows

```batch
git clone <your-repo-url>
cd AI-trader

# 一键迁移到 PDM
python migrate_to_pdm.py

# 初始化数据库
pdm run python init_db.py

# 启动系统
python start.bat
```

#### Linux/macOS

```bash
git clone <your-repo-url>
cd AI-trader

# 一键迁移到 PDM
python3 migrate_to_pdm.py

# 初始化数据库
pdm run python init_db.py

# 启动系统
bash start.sh
```

### 方式二：手动安装

**前提条件**：
- Python 3.10+
- Node.js 16+

**步骤**：

1. **安装 PDM**
   ```bash
   pip install -U pdm
   ```

2. **克隆项目**
   ```bash
   git clone <your-repo-url>
   cd AI-trader
   ```

3. **安装依赖**
   ```bash
   pdm install
   pdm install -d  # 开发依赖（可选）
   ```

4. **配置环境变量**
   ```bash
   cp .env.example .env
   # 编辑 .env 文件
   ```

5. **初始化数据库**
   ```bash
   pdm run python init_db.py
   ```

6. **启动系统**
   ```bash
   # 一键启动
   python start.py

   # 或分别启动
   pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload  # 后端
   cd web && npm run dev  # 前端（新终端）
   ```

7. **访问系统**
   - 前端：http://localhost:3000
   - API 文档：http://localhost:8000/docs

### PDM 常用命令

```bash
# 安装依赖
pdm install

# 运行脚本
pdm run python <script>.py

# 运行测试
pdm run pytest

# 添加新依赖
pdm add <package>

# 更新依赖
pdm update
```

### 详细的安装说明

查看 [SETUP.md](SETUP.md) 获取完整的安装指南和故障排除。

## 核心功能

### 交易模式
- **模拟交易**：默认模式，不执行真实交易，用于测试策略
- **实盘交易**：连接真实交易所API执行交易（需谨慎使用）

### AI决策流程
1. **市场数据采集**：从多个交易所获取实时价格、K线、订单簿数据
2. **技术分析**：计算RSI、MACD、布林带等技术指标
3. **AI分析**：使用链式思维提示让AI分析市场并生成交易决策
4. **风险管理**：验证仓位大小、杠杆率、风险回报比
5. **订单执行**：自动下单、设置止损止盈、跟踪订单状态

### 支持的交易操作
- 多空双向交易
- 自动止损止盈
- 分级止损策略
- 多仓位并发管理
- 资金费率套利

## 文档导航

- **[CLAUDE.md](CLAUDE.md)** - 完整的项目开发指南（架构、API、配置）
- **[SETUP.md](SETUP.md)** - 详细的环境配置和依赖安装说明
- **[web/README.md](web/README.md)** - 前端开发指南

## 项目结构

```
AI-trader/
├── app/                    # 后端核心代码
│   ├── core/              # 交易引擎（决策、执行、风险管理）
│   ├── exchanges/         # 交易所集成
│   ├── api/               # RESTful API路由
│   ├── services/          # 业务服务层
│   └── models/            # 数据模型
├── web/                   # 前端React应用
│   ├── src/
│   │   ├── pages/        # 页面组件
│   │   ├── components/   # UI组件
│   │   └── lib/          # API客户端
│   └── package.json
├── tests/                 # 测试文件
├── logs/                  # 日志文件
├── migrations/            # 数据库迁移
├── start.py              # 一键启动脚本
├── init_db.py            # 数据库初始化
└── .env.example          # 环境变量模板
```

## 技术栈

**后端：**
- Python 3.10+
- FastAPI - 高性能异步Web框架
- SQLAlchemy - ORM数据库操作
- Alembic - 数据库迁移工具
- asyncio - 异步编程

**前端：**
- React 18 + TypeScript
- Vite - 构建工具
- TailwindCSS - 样式框架
- Recharts - 图表库
- SWR - 数据获取

**AI/ML：**
- OpenAI GPT-4 / GPT-3.5
- Anthropic Claude 3
- DeepSeek
- 通义千问（Qwen）

**交易所：**
- Binance（现货 + U本位合约）
- Hyperliquid（去中心化交易所）
- Aster DEX

## 配置说明

系统通过环境变量进行配置，关键参数：

```bash
# AI提供商
DEFAULT_AI_PROVIDER=openai  # 选择默认AI
AI_TIMEOUT_SECONDS=30       # AI请求超时时间

# 交易参数
MAX_POSITIONS=3             # 最大并发仓位
MAX_POSITION_SIZE_USD=10000 # 单仓位最大金额
MAX_LEVERAGE_BTC_ETH=10     # BTC/ETH最大杠杆
MAX_LEVERAGE_ALTCOIN=5      # 其他币种最大杠杆
TRADING_INTERVAL_MINUTES=3  # 交易周期间隔

# 功能开关
ENABLE_TRADING=false        # 实盘交易开关（默认false）
ENABLE_AUTO_TRADING=true    # 自动交易开关
```

## 数据库

系统使用SQLAlchemy ORM + Alembic进行数据库管理：

```bash
# 创建迁移
alembic revision --autogenerate -m "描述"

# 执行迁移
alembic upgrade head

# 回滚迁移
alembic downgrade -1
```

## 开发指南

### 运行测试

```bash
pytest
pytest --cov=app --cov-report=html
```

### 代码格式化

```bash
# Python
black app/
isort app/

# JavaScript/TypeScript
cd web
npm run lint
```

### 类型检查

```bash
mypy app/
```

## 风险提示

⚠️ **重要警告：**

1. 加密货币交易具有高风险，可能导致本金损失
2. 默认使用模拟交易模式，实盘交易需谨慎
3. 建议先在测试网环境充分测试
4. 系统不保证盈利，使用风险自负
5. 请遵守当地法律法规

## 许可证

MIT License

## 贡献

欢迎提交Issue和Pull Request！

## 联系方式

如有问题或建议，请提交GitHub Issue。
