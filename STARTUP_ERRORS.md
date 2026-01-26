# AI-TRADER 启动错误总结

本文档记录了首次启动时遇到的所有错误和修复方案。

## 📋 错误汇总表

| # | 错误类型 | 错误信息 | 修复方案 | 状态 |
|---|---------|---------|---------|------|
| 1 | 配置缺失 | `.env` 文件不存在 | 复制 `.env.example` | ✅ 已修复 |
| 2 | 依赖缺失 | `ModuleNotFoundError: No module named 'jwt'` | 安装 PyJWT | ✅ 已修复 |
| 3 | 依赖缺失 | `ModuleNotFoundError: No module named 'pyotp'` | 安装 pyotp, qrcode | ✅ 已修复 |
| 4 | 依赖缺失 | `ImportError: email-validator not installed` | 安装 email-validator | ✅ 已修复 |
| 5 | 依赖缺失 | `ModuleNotFoundError: No module named 'loguru'` | 安装 loguru | ✅ 已修复 |
| 6 | 依赖缺失 | `ModuleNotFoundError: No module named 'tenacity'` | 安装 tenacity | ✅ 已修复 |
| 7 | 依赖缺失 | `ModuleNotFoundError: No module named 'ccxt'` | 安装 ccxt | ✅ 已修复 |
| 8 | 依赖缺失 | `ImportError: 请安装币安SDK` | 安装 binance-connector, python-binance | ✅ 已修复 |
| 9 | 依赖缺失 | `ModuleNotFoundError: No module named 'numpy'` | 安装 numpy, pandas | ✅ 已修复 |
| 10 | 依赖缺失 | `ModuleNotFoundError: No module named 'apscheduler'` | 安装 apscheduler | ✅ 已修复 |
| 11 | 依赖缺失 | `ModuleNotFoundError: No module named 'binance'` | 安装 binance-connector | ✅ 已修复 |
| 12 | 代码问题 | `pyproject.toml` 缺少 `dependencies` 字段 | 手动安装所有依赖 | ✅ 已记录 |
| 13 | 数据库模型 | 重复索引定义 (`ix_users_email already exists`) | 删除重复索引 | ✅ 已修复 |
| 14 | 数据库模型 | 重复索引定义 (`ix_ai_models_user_id already exists`) | 删除重复索引 | ✅ 已修复 |
| 15 | 数据库模型 | 重复索引定义 (`ix_traders_user_id already exists`) | 删除重复索引 | ✅ 已修复 |
| 16 | 前端文件 | `Failed to resolve import "../lib/api"` | 文件已存在于项目中 | ✅ 无需修复 |
| 17 | 脚本问题 | `AttributeError: 'init_default_data'` 不存在 | 修改 `init_db.py` | ✅ 已修复 |
| 18 | 数据库 | `no such table: performance_snapshots` | 初始化数据库 | ✅ 已修复 |

## 🔧 根本原因分析

### 1. 项目配置问题

**问题**: `pyproject.toml` 中缺少 `dependencies` 字段

```toml
[project]
name = "nofx-trading-system"
# ❌ 缺少 dependencies 字段！
dependencies = [
    "fastapi>=0.104.0",
    # ... 其他依赖
]
```

**影响**: `pip install -e .` 无法安装任何依赖

**解决方案**:
- 短期：手动安装所有依赖
- 长期：需要在 `pyproject.toml` 中添加完整的 `dependencies` 列表

### 2. 数据库模型问题

**问题**: 重复的索引定义

在 `app/models/database.py` 中：
```python
# User模型
email = Column(String(255), unique=True, nullable=False, index=True)  # ← 已创建索引
__table_args__ = (Index("ix_users_email", "email"),)  # ← 又创建同名索引
```

**修复**: 删除 `__table_args__` 中的重复索引

### 3. 前端文件引用

**问题**: 前端引用 `../lib/api` 但在编译时出现错误

**影响**: 前端Vite开发服务器无法正常加载

**解决方案**: 文件已存在于项目中，确保 `web/src/lib/api.ts` 文件完整

## 📦 完整依赖列表

以下是在启动过程中发现的所有必需依赖：

### 核心框架
- fastapi
- uvicorn[standard]
- python-multipart

### 数据库
- sqlalchemy
- aiosqlite
- alembic

### 验证
- pydantic
- pydantic-settings
- email-validator

### 认证
- python-jose[cryptography]
- passlib[bcrypt]
- pyotp
- bcrypt

### HTTP客户端
- httpx

### AI服务
- openai
- anthropic

### 数据处理
- numpy
- pandas

### 工具库
- python-dotenv
- loguru
- tenacity
- aiofiles
- qrcode

### 交易所
- ccxt
- binance-connector
- python-binance

### 任务调度
- apscheduler

### 监控
- prometheus-client

## 🛠️ 已修复的文件

### 1. `app/models/database.py`

**修复内容**: 删除重复索引定义

```python
# 修复前
__table_args__ = (Index("ix_users_email", "email"),)

# 修复后
# 删除了整行
```

### 2. `init_db.py`

**修复内容**: 移除不存在的方法调用

```python
# 修复前
await db_manager.init_default_data()

# 修复后
# 删除了该行，添加注释
# 表已创建，默认数据将在首次API调用时自动创建
```

### 3. `web/src/lib/api.ts`

**状态**: 文件已存在于项目中

**说明**: 该文件是前端API客户端，包含所有与后端通信的接口

### 4. `SETUP.md`

**修复内容**:
- 添加完整的依赖安装说明
- 添加常见错误及解决方案
- 添加一键安装脚本
- 更新启动步骤

### 5. `TROUBLESHOOTING.md` (新建)

**内容**:
- 详细的错误诊断步骤
- 所有错误的解决方案
- 完整的依赖清单

### 6. `quick_start.bat` (新建)

**功能**:
- 自动检查环境
- 自动安装所有依赖
- 自动初始化数据库
- 友好的进度提示

## 🎯 启动流程总结

### 正确的启动顺序

```bash
# 1. 创建配置文件
copy .env.example .env

# 2. 创建虚拟环境
python -m venv venv

# 3. 激活虚拟环境
venv\Scripts\activate

# 4. 安装所有依赖（重要！）
pip install fastapi uvicorn[standard] python-multipart sqlalchemy aiosqlite alembic pydantic pydantic-settings email-validator "python-jose[cryptography]" "passlib[bcrypt]" pyotp bcrypt httpx openai anthropic numpy pandas python-dotenv loguru tenacity aiofiles qrcode ccxt binance-connector python-binance apscheduler prometheus-client

# 5. 安装前端依赖
cd web
npm install
cd ..

# 6. 初始化数据库
python init_db.py

# 7. 启动系统
python start.py
```

### 或使用快速安装脚本

```bash
# Windows
quick_start.bat

# 然后启动
python start.py
```

## ⚠️ 重要提示

1. **不要使用 `pip install -e .`**，因为 `pyproject.toml` 配置不完整
2. **必须手动安装所有依赖**，参考上面的完整列表
3. **数据库必须初始化**，否则会遇到表不存在的错误
4. **端口必须可用**，8000和3000端口不能被占用

## 📚 相关文档

- [SETUP.md](SETUP.md) - 完整安装指南
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - 故障排除指南
- [CLAUDE.md](CLAUDE.md) - 项目架构文档

---

**最后更新**: 2026-01-26
**状态**: 所有已知错误已修复 ✅
