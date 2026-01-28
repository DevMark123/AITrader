# AI-TRADER 完整安装指南

本指南提供 AI-TRADER 系统的完整安装和配置步骤。

---

## 目录

1. [系统要求](#系统要求)
2. [快速开始](#快速开始)
3. [详细安装步骤](#详细安装步骤)
4. [PDM 依赖管理](#pdm-依赖管理)
5. [配置说明](#配置说明)
6. [故障排除](#故障排除)
7. [高级配置](#高级配置)

---

## 系统要求

### 必需软件

| 软件 | 最低版本 | 推荐版本 | 说明 |
|------|---------|---------|------|
| Python | 3.10 | 3.12+ | 编程语言运行时 |
| Node.js | 16 | 20+ | 前端构建工具 |
| Git | 2.0 | 最新版 | 版本控制（可选） |

### 操作系统支持

- ✅ Windows 10/11
- ✅ macOS 11+
- ✅ Linux（Ubuntu 20.04+, Debian 11+, CentOS 8+）

### 硬件要求

- **CPU**: 2 核心以上
- **内存**: 4GB 以上（推荐 8GB）
- **磁盘**: 2GB 可用空间

---

## 快速开始

### Windows 用户

```batch
# 1. 克隆仓库
git clone <your-repo-url>
cd AI-trader

# 2. 运行一键迁移脚本
python migrate_to_pdm.py

# 3. 初始化数据库
pdm run python init_db.py

# 4. 启动系统
python start.bat
# 或
python start.py
```

### Linux/macOS 用户

```bash
# 1. 克隆仓库
git clone <your-repo-url>
cd AI-trader

# 2. 运行一键迁移脚本
python3 migrate_to_pdm.py

# 3. 初始化数据库
pdm run python init_db.py

# 4. 启动系统
bash start.sh
# 或
python3 start.py
```

---

## 详细安装步骤

### 步骤 1：安装 Python

#### Windows

1. 访问 [Python.org](https://www.python.org/downloads/)
2. 下载 Python 3.10 或更高版本
3. 运行安装程序，**勾选 "Add Python to PATH"**
4. 验证安装：
   ```cmd
   python --version
   ```

#### macOS

```bash
# 使用 Homebrew（推荐）
brew install python@3.12

# 或从官网下载安装包
# https://www.python.org/downloads/macos/
```

#### Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install python3.12 python3.12-venv python3-pip
```

### 步骤 2：安装 Node.js

#### Windows

1. 访问 [Node.js.org](https://nodejs.org/)
2. 下载 LTS 版本
3. 运行安装程序

#### macOS

```bash
brew install node
```

#### Linux

```bash
# Ubuntu/Debian
curl -fsSL https://deb.nodesource.com/setup_lts.x | sudo -E bash -
sudo apt-get install -y nodejs

# 或使用 nvm（推荐）
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.0/install.sh | bash
nvm install --lts
```

### 步骤 3：克隆项目

```bash
git clone https://github.com/your-username/AI-trader.git
cd AI-trader
```

### 步骤 4：运行 PDM 迁移脚本

**自动化迁移（推荐）**：

```bash
# Windows
python migrate_to_pdm.py

# Linux/macOS
python3 migrate_to_pdm.py
```

该脚本会自动：
- ✅ 检查系统环境
- ✅ 安装 PDM（如果未安装）
- ✅ 创建 pyproject.toml
- ✅ 安装所有依赖
- ✅ 更新启动脚本
- ✅ 验证迁移结果

**手动安装（高级用户）**：

```bash
# 1. 安装 PDM
pip install -U pdm

# 2. 安装依赖
pdm install

# 3. 安装开发依赖（可选）
pdm install -d
```

### 步骤 5：配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件
# Windows: notepad .env
# Linux/macOS: nano .env
```

**最小配置**（开箱即用）：

```bash
# 系统默认使用模拟交易模式，以下配置可选
ADMIN_MODE=true  # 开发环境启用管理员模式
DEBUG=false      # 生产环境设为 false
```

**完整配置**（生产环境）：

参考 `.env.example` 文件，配置：
- AI 服务 API 密钥（OpenAI、Anthropic、DeepSeek）
- 交易所 API 密钥
- 数据库连接
- 安全设置

### 步骤 6：初始化数据库

```bash
# 使用 PDM 运行
pdm run python init_db.py

# 或直接运行（启动脚本已更新）
python init_db.py
```

**输出示例**：
```
Initializing database...
Database initialized successfully!
```

### 步骤 7：启动系统

#### 方式一：一键启动（推荐）

```bash
# Windows
python start.bat

# Linux/macOS
bash start.sh
```

#### 方式二：使用 PDM

```bash
# 后端
pdm run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 前端（新终端）
cd web
npm run dev
```

#### 方式三：使用 Python 脚本

```bash
python start.py
```

### 步骤 8：访问系统

- **前端界面**: http://localhost:3000
- **后端 API**: http://localhost:8000
- **API 文档**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## PDM 依赖管理

### 什么是 PDM？

PDM（Python Development Master）是现代 Python 项目依赖管理工具，具有以下优势：

- ✅ **PEP 582 兼容**：无需虚拟环境激活
- ✅ **依赖锁定**：确保可重现构建
- ✅ **快速安装**：并行依赖解析
- ✅ **多 Python 版本**：轻松切换 Python 版本
- ✅ **构建系统集成**：直接构建和发布包

### PDM 常用命令

#### 基础命令

```bash
# 安装所有依赖
pdm install

# 安装生产依赖（不含开发依赖）
pdm install --prod

# 安装开发依赖
pdm install -d

# 安装特定包
pdm add <package-name>

# 安装开发依赖
pdm add -d <package-name>

# 移除包
pdm remove <package-name>

# 更新所有依赖
pdm update

# 更新特定包
pdm update <package-name>

# 查看已安装包
pdm list

# 查看依赖树
pdm graph
```

#### 运行命令

```bash
# 使用 PDM 环境运行脚本
pdm run python <script>.py

# 运行测试
pdm run pytest

# 启动服务器
pdm run uvicorn app.main:app --reload

# 运行任意命令
pdm run <command>
```

#### 依赖组

```bash
# 安装特定依赖组
pdm install -G dev          # 开发工具
pdm install -G hyperliquid  # Hyperliquid DEX
pdm install -G all          # 所有可选依赖

# 添加到依赖组
pdm add -dG dev pytest      # 添加到 dev 组
```

### PDM 项目结构

```
AI-trader/
├── pyproject.toml      # 项目配置和依赖定义
├── pdm.lock            # 依赖锁定文件（自动生成）
├── .pdm-python         # Python 版本标记
├── .pdm-build/         # 构建缓存
├── __pypackages__/      # PEP 582 包安装目录（可选）
└── app/                # 源代码
```

### 虚拟环境管理

PDM 自动管理虚拟环境，无需手动创建：

```bash
# 查看 PDM Python 路径
pdm run python -c "import sys; print(sys.executable)"

# 列出所有虚拟环境
pdm info

# 清理缓存
pdm cache clear

# 移除虚拟环境
pdm remove python <version>
```

### 依赖锁定

`pdm.lock` 文件确保团队使用相同版本的依赖：

```bash
# 更新锁定文件
pdm lock

# 检查依赖一致性
pdm check

# 从锁定文件安装（严格模式）
pdm install --frozen-lockfile
```

---

## 配置说明

### 环境变量详解

#### 核心配置

```bash
# 应用设置
APP_NAME=AI-TRADER
APP_VERSION=1.0.0
DEBUG=false
ENVIRONMENT=development

# 服务器
HOST=0.0.0.0
PORT=8080
WORKERS=1
```

#### 数据库配置

```bash
# SQLite（开发环境）
DATABASE_URL=sqlite+aiosqlite:///./ai_trader.db

# PostgreSQL（生产环境）
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ai_trader
```

#### AI 服务配置

```bash
# OpenAI（兼容 DeepSeek、Qwen）
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_DEFAULT_MODEL=gpt-4

# Anthropic (Claude)
ANTHROPIC_API_KEY=sk-ant-...

# 默认提供商
DEFAULT_AI_PROVIDER=openai
```

#### 交易所配置

```bash
# Binance
BINANCE_API_KEY=...
BINANCE_API_SECRET=...
BINANCE_TESTNET=true

# Hyperliquid
HYPERLIQUID_PRIVATE_KEY=...
HYPERLIQUID_TESTNET=true
```

#### 交易参数

```bash
MAX_POSITIONS=3
MAX_POSITION_SIZE_USD=10000
MAX_LEVERAGE_BTC_ETH=10
MAX_LEVERAGE_ALTCOIN=5
TRADING_INTERVAL_MINUTES=3
```

#### 功能开关

```bash
ENABLE_TRADING=false          # 实盘交易
ENABLE_AUTO_TRADING=false     # 自动交易
ADMIN_MODE=true               # 管理员模式（开发环境）
```

### 安全最佳实践

1. **永远不要提交 `.env` 文件到 Git**
   ```bash
   # .gitignore 已包含
   .env
   ```

2. **生产环境必须修改默认值**
   ```bash
   SECRET_KEY=your-secret-key-change-in-production-at-least-32-chars
   ADMIN_MODE=false
   DEBUG=false
   ```

3. **使用强密码和 JWT 密钥**
   ```bash
   # 生成安全密钥
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **配置 CORS**
   ```bash
   CORS_ORIGINS=["https://yourdomain.com"]
   ```

---

## 故障排除

### 常见问题

#### 问题 1：PDM 安装失败

**症状**：
```
ERROR: Could not find a version that satisfies the requirement pdm
```

**解决方案**：

```bash
# 方案 1：升级 pip
python -m pip install --upgrade pip
pip install pdm

# 方案 2：使用 pipx（推荐）
pip install pipx
pipx install pdm

# 方案 3：使用安装脚本（Linux/macOS）
curl -sSL https://pdm-project.org/install-pdm.py | python3 -
```

#### 问题 2：依赖安装冲突

**症状**：
```
Encountered error while generating lock file
```

**解决方案**：

```bash
# 清理缓存
pdm cache clear

# 删除现有锁定文件
rm pdm.lock

# 重新安装
pdm install --no-sync
pdm lock
```

#### 问题 3：数据库初始化失败

**症状**：
```
sqlite3.OperationalError: no such table: xxx
```

**解决方案**：

```bash
# 删除现有数据库
rm -f ai_trader.db*

# 重新初始化
pdm run python init_db.py
```

#### 问题 4：端口被占用

**症状**：
```
OSError: [Errno 48] Address already in use
```

**解决方案**：

```bash
# Windows - 查找并终止进程
netstat -ano | findstr :8000
taskkill /PID <进程ID> /F

# Linux/macOS
lsof -ti:8000 | xargs kill -9

# 或修改 .env 中的端口
PORT=8080
```

#### 问题 5：前端依赖安装失败

**症状**：
```
npm ERR! code ERESOLVE
```

**解决方案**：

```bash
# 清理缓存
cd web
rm -rf node_modules package-lock.json
npm cache clean --force
npm install
```

#### 问题 6：ModuleNotFoundError

**症状**：
```
ModuleNotFoundError: No module named 'xxx'
```

**解决方案**：

```bash
# 确认使用 PDM 运行
pdm run python <script>.py

# 或重新安装依赖
pdm install
```

### 获取帮助

如果问题仍未解决：

1. **查看日志**
   - 后端日志：控制台输出
   - 前端日志：浏览器开发者工具（F12）

2. **检查环境**
   ```bash
   pdm info
   pdm check
   ```

3. **查看文档**
   - [CLAUDE.md](CLAUDE.md) - 开发指南
   - [README.md](README.md) - 项目概述

4. **提交 Issue**
   - GitHub Issues
   - 附带错误日志和环境信息

---

## 高级配置

### 使用 PostgreSQL

```bash
# 安装 PostgreSQL 驱动
pdm add "psycopg[async]"

# 配置 .env
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ai_trader

# 运行迁移
pdm run alembic upgrade head
```

### 使用 Redis（可选）

```bash
# 安装 Redis 客户端
pdm add redis

# 配置 Redis
REDIS_URL=redis://localhost:6379/0
```

### 多 Python 版本管理

```bash
# 安装不同 Python 版本
pdm use python3.10
pdm use python3.11
pdm use python3.12

# 查看可用版本
pdm python list
```

### Docker 部署

```dockerfile
# Dockerfile
FROM python:3.12-slim

WORKDIR /app

# 安装 PDM
RUN pip install pdm

# 复制项目文件
COPY pyproject.toml pdm.lock ./

# 安装依赖
RUN pdm install --prod

# 复制源代码
COPY . .

# 暴露端口
EXPOSE 8000

# 启动命令
CMD ["pdm", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## 下一步

安装完成后：

1. ✅ 阅读 [CLAUDE.md](CLAUDE.md) 了解系统架构
2. ✅ 访问 http://localhost:8000/docs 查看 API 文档
3. ✅ 配置 AI 和交易所 API 密钥
4. ✅ 创建第一个交易机器人
5. ✅ 运行测试：`pdm run pytest`

---

## 许可证

MIT License

---

**祝交易愉快！** 🚀
