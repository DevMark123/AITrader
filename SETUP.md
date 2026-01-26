# AI-TRADER 快速上手指南

本指南帮助你在5分钟内启动AI-TRADER加密货币交易系统。

## ⚠️ 重要提示

**项目配置问题**: `pyproject.toml` 中缺少 `dependencies` 字段，导致 `pip install -e .` 无法安装依赖。请按照下面的步骤手动安装所有依赖。

## 环境要求

- **Python**: 3.10 或更高版本
- **Node.js**: 16 或更高版本
- **Git**: 用于克隆仓库

## 快速启动(8步)

### 1. 克隆仓库

```bash
git clone <your-repository-url>
cd AI-trader
```

### 2. 创建配置文件

```bash
# Windows
copy .env.example .env

# Linux/macOS
cp .env.example .env
```

**提示**: `.env` 文件只包含基础系统设置(如数据库路径、端口等),暂时不需要编辑。

### 3. 创建Python虚拟环境

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows
venv\Scripts\activate

# Linux/macOS
source venv/bin/activate
```

### 4. 安装后端依赖（重要！）

**由于 `pyproject.toml` 配置问题，需要手动安装所有依赖**：

```bash
# 核心框架
pip install fastapi uvicorn[standard] python-multipart

# 数据库
pip install sqlalchemy aiosqlite alembic

# 验证和序列化
pip install pydantic pydantic-settings email-validator

# 认证
pip install "python-jose[cryptography]" "passlib[bcrypt]" pyotp bcrypt

# HTTP客户端
pip install httpx

# AI服务
pip install openai anthropic

# 数据处理
pip install numpy pandas

# 工具库
pip install python-dotenv loguru tenacity aiofiles qrcode

# 交易所
pip install ccxt binance-connector python-binance hyperliquid-python-sdk

# 任务调度
pip install apscheduler

# 监控
pip install prometheus-client
```

**一键安装脚本**（Windows）：
```bash
pip install fastapi uvicorn[standard] python-multipart sqlalchemy aiosqlite alembic pydantic pydantic-settings email-validator "python-jose[cryptography]" "passlib[bcrypt]" pyotp bcrypt httpx openai anthropic numpy pandas python-dotenv loguru tenacity aiofiles qrcode ccxt binance-connector python-binance hyperliquid-python-sdk apscheduler prometheus-client
```

### 5. 安装前端依赖

```bash
cd web
npm install
cd ..
```

### 6. 初始化数据库

```bash
python init_db.py
```

这会创建一个空的数据库,包含所有必要的表结构。

**⚠️ 如果初始化失败**：
```bash
# 删除现有数据库并重新初始化
rm -f ai_trader.db*
python init_db.py
```

### 7. 启动系统

```bash
python start.py
```

这会同时启动:
- 后端API服务 (http://localhost:8000)
- 前端界面 (http://localhost:3000)

### 8. 打开浏览器

访问 http://localhost:3000

**系统默认为管理员模式** (`ADMIN_MODE=true` in `.env`)，无需注册即可直接使用所有功能。

### 9. 配置API密钥（可选）

通过Web界面配置:
1. 进入 **Settings** 页面
2. 添加 **AI提供商** 的API密钥(OpenAI、Anthropic、DeepSeek等)
3. 添加 **交易所** 的API密钥(Binance、Hyperliquid等)
4. 保存配置

**重要**: 系统默认为纸面交易模式,不会执行真实交易。

## 🔧 启动过程中的常见错误及解决方案

### 错误1: ModuleNotFoundError: No module named 'xxx'

**原因**: 缺少Python依赖包

**解决方案**: 按照步骤4安装所有依赖，或针对特定包安装：
```bash
# 缺少JWT
pip install pyjwt

# 缺少OTP
pip install pyotp qrcode

# 缺少邮箱验证
pip install email-validator

# 缺少日志库
pip install loguru

# 缺少交易所SDK
pip install binance-connector python-binance

# 缺少任务调度
pip install apscheduler

# 缺少数据处理库
pip install numpy pandas
```

### 错误2: sqlite3.OperationalError: no such table: xxx

**原因**: 数据库表未创建

**解决方案**:
```bash
# 删除旧数据库
rm -f ai_trader.db*

# 重新初始化
python init_db.py
```

### 错误3: 索引冲突 (index already exists)

**原因**: 数据库模型中的重复索引定义（已在代码中修复）

**解决方案**:
```bash
# 删除旧数据库
rm -f ai_trader.db*

# 重新初始化
python init_db.py
```

### 错误4: 前端找不到 ../lib/api

**原因**: 前端API文件缺失（已创建）

**解决方案**: 如果仍然出现，检查文件是否存在：
```bash
ls web/src/lib/api.ts
```

### 错误5: ImportError: 请安装币安SDK

**原因**: 缺少币安交易所SDK

**解决方案**:
```bash
pip install binance-connector python-binance
```

### 错误6: AttributeError: 'DatabaseManager' object has no attribute 'init_default_data'

**原因**: 数据库初始化脚本调用了不存在的方法（已修复）

**解决方案**: 已在 `init_db.py` 中移除该调用

### 错误7: 端口被占用

**原因**: 8000或3000端口已被其他程序使用

**解决方案**:
```bash
# Windows - 查看占用端口的进程
netstat -ano | findstr :8000
netstat -ano | findstr :3000

# 杀死进程
taskkill /PID <进程ID> /F

# 或者修改 .env 文件中的端口配置
PORT=8080  # 后端端口
```

## 依赖清单

### Python依赖（完整列表）

```
# Web框架
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
python-multipart>=0.0.6

# 数据库
sqlalchemy>=2.0.0
aiosqlite>=0.19.0
alembic>=1.12.0

# 验证和序列化
pydantic>=2.5.0
pydantic-settings>=2.1.0
email-validator>=2.1.0

# 认证
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
pyotp>=2.9.0
bcrypt>=4.1.0

# HTTP客户端
httpx>=0.25.0

# AI服务
openai>=1.5.0
anthropic>=0.25.0

# 数据处理
numpy>=1.24.0
pandas>=2.0.0

# 工具库
python-dotenv>=1.0.0
loguru>=0.7.0
tenacity>=8.2.0
aiofiles>=23.0.0
qrcode>=7.4.0

# 交易所
ccxt>=4.0.0
binance-connector>=3.0.0
python-binance>=1.0.0

# 任务调度
apscheduler>=3.10.0

# 监控
prometheus-client>=0.19.0
```

### Node.js依赖

通过 `npm install` 自动安装，定义在 `web/package.json`

## 常见问题

### Q: 数据库初始化失败怎么办?

```bash
# 删除现有数据库并重新初始化
rm -f ai_trader.db*
python init_db.py
```

### Q: 如何切换到实盘交易模式?

1. 在Web界面进入 **Settings**
2. 找到 **Trading Mode** 设置
3. 将 `Paper Trading` 改为 `Live Trading`
4. **警告**: 实盘交易会使用真实资金,请谨慎操作!

### Q: 如何查看AI决策日志?

- 决策日志保存在 `logs/decisions/` 目录
- 每个决策包含完整的AI推理过程
- 通过Web界面的 **Decision Logs** 页面查看

### Q: 系统无法启动?

**检查清单**:
1. Python版本是否 >= 3.10? `python --version`
2. Node.js版本是否 >= 16? `node --version`
3. 是否安装了所有依赖? (见步骤4)
4. 端口8000和3000是否被占用?
5. 数据库是否已初始化? `python init_db.py`

**查看详细日志**:
- 后端日志: 控制台输出
- 前端日志: 浏览器开发者工具Console

### Q: 如何获取API密钥?

- **OpenAI**: https://platform.openai.com/api-keys
- **Anthropic**: https://console.anthropic.com/
- **Binance**: https://www.binance.com/en/my/settings/api-management
- **Hyperliquid**: https://hyperliquid.xyz/

### Q: 管理员模式是什么?

- `.env` 文件中 `ADMIN_MODE=true` 启用管理员模式
- 无需注册即可直接使用所有功能
- 仅用于开发和测试环境
- 生产环境请设置为 `false`

## 下一步

- 阅读 [CLAUDE.md](CLAUDE.md) 了解详细的系统架构和开发指南
- 访问 http://localhost:8000/docs 查看API文档
- 查看 [tests/](tests/) 目录了解测试用例

## 安全提示

- ⚠️ **永远不要** 将 `.env` 文件提交到Git
- ⚠️ **永远不要** 在公开代码中硬编码API密钥
- ✅ 使用交易所提供的 **只读权限** 或 **测试网** 进行测试
- ✅ 启用双重认证(2FA)保护你的交易所账户

## 技术支持

如遇问题,请查看:
1. [CLAUDE.md](CLAUDE.md) - 详细的项目文档
2. [logs/](logs/) - 错误日志
3. GitHub Issues (如果代码托管在GitHub)

---

**祝交易愉快!** 🚀
