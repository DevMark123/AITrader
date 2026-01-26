# AI-TRADER 故障排除指南

本文档记录了启动过程中可能遇到的所有错误及其解决方案。

## 🔧 启动错误汇总

### 1. 配置文件缺失

#### 错误: FileNotFoundError: .env 文件不存在

**原因**: 缺少环境配置文件

**解决方案**:
```bash
# Windows
copy .env.example .env

# Linux/macOS
cp .env.example .env
```

**说明**: `.env` 文件包含数据库路径、API密钥等配置。使用默认配置即可启动。

---

### 2. Python依赖问题

#### 错误 2.1: ModuleNotFoundError: No module named 'jwt'

**原因**: 缺少 PyJWT 包

**解决方案**:
```bash
pip install pyjwt
```

---

#### 错误 2.2: ModuleNotFoundError: No module named 'pyotp'

**原因**: 缺少 OTP 认证库

**解决方案**:
```bash
pip install pyotp qrcode
```

---

#### 错误 2.3: ImportError: email-validator is not installed

**原因**: 缺少邮箱验证库

**解决方案**:
```bash
pip install email-validator
```

---

#### 错误 2.4: ModuleNotFoundError: No module named 'loguru'

**原因**: 缺少日志库

**解决方案**:
```bash
pip install loguru
```

---

#### 错误 2.5: ModuleNotFoundError: No module named 'tenacity'

**原因**: 缺少重试库

**解决方案**:
```bash
pip install tenacity
```

---

#### 错误 2.6: ModuleNotFoundError: No module named 'ccxt'

**原因**: 缺少交易所集成库

**解决方案**:
```bash
pip install ccxt
```

---

#### 错误 2.7: ModuleNotFoundError: No module named 'binance'

**错误信息**:
```
ImportError: 请安装币安SDK: pip install binance-connector 或 pip install python-binance
```

**原因**: 缺少币安交易所SDK

**解决方案**:
```bash
pip install binance-connector python-binance
```

---

#### 错误 2.8: ImportError: No module named 'hyperliquid'

**错误信息**:
```
Hyperliquid需要hyperliquid-python-sdk库。请运行: pip install hyperliquid-python-sdk
导入错误: No module named 'hyperliquid'
```

**原因**: 缺少 Hyperliquid 交易所 SDK

**解决方案**:
```bash
pip install hyperliquid-python-sdk
```

---

#### 错误 2.9: ModuleNotFoundError: No module named 'apscheduler'

**原因**: 缺少任务调度库

**解决方案**:
```bash
pip install apscheduler
```

---

#### 错误 2.9: ModuleNotFoundError: No module named 'numpy' 或 'pandas'

**原因**: 缺少数据处理库

**解决方案**:
```bash
pip install numpy pandas
```

---

### 3. 数据库问题

#### 错误 3.1: sqlite3.OperationalError: no such table: xxx

**错误示例**:
```
sqlite3.OperationalError: no such table: performance_snapshots
```

**原因**: 数据库表未创建

**解决方案**:
```bash
# 1. 停止所有Python进程
taskkill //F //IM python.exe  # Windows
# 或
pkill -9 python  # Linux/macOS

# 2. 删除旧数据库
rm -f ai_trader.db*

# 3. 重新初始化数据库
python init_db.py
```

---

#### 错误 3.2: sqlite3.OperationalError: index ix_users_email already exists

**原因**: 数据库模型中存在重复索引定义（已在代码中修复）

**解决方案**:
```bash
# 1. 停止所有Python进程
taskkill //F //IM python.exe

# 2. 删除旧数据库
rm -f ai_trader.db*

# 3. 重新初始化
python init_db.py
```

---

#### 错误 3.3: sqlite3.OperationalError: database is locked

**原因**: 数据库被其他进程占用

**解决方案**:
```bash
# Windows - 查找并关闭占用数据库的进程
tasklist | findstr python
taskkill /PID <进程ID> /F

# Linux/macOS
ps aux | grep python
kill -9 <进程ID>

# 然后删除数据库锁文件
rm -f ai_trader.db-wal ai_trader.db-shm
```

---

### 4. 前端问题

#### 错误 4.1: Failed to resolve import "../lib/api"

**错误信息**:
```
[plugin:vite:import-analysis] Failed to resolve import "../lib/api" from "src/contexts/AuthContext.tsx"
```

**原因**: Vite开发服务器缓存问题或文件路径问题

**解决方案**:
```bash
# 检查文件是否存在（文件应该已存在）
ls web/src/lib/api.ts

# 如果文件存在，清除Vite缓存并重启
cd web
rm -rf node_modules/.vite  # Linux/macOS
# 或
rmdir /s /q node_modules\.vite  # Windows

npm run dev
```

**说明**: `web/src/lib/api.ts` 文件应该已存在于项目中

---

#### 错误 4.2: Cannot GET /api/xxx

**错误信息**:
```
Failed to load resource: the server responded with a status of 404 (Not Found)
```

**原因**: 后端API未启动或路径错误

**解决方案**:
1. 确认后端是否启动: 访问 http://localhost:8000/
2. 检查API路径是否正确 (应该是 `/api/...`)
3. 查看后端控制台日志

---

### 5. 认证问题

#### 错误 5.1: 无法验证凭据 (401 Unauthorized)

**错误信息**:
```json
{"detail":"无法验证凭据"}
```

**原因**:
- Token过期或无效
- 未登录访问需要认证的API
- Admin模式未启用

**解决方案**:
```bash
# 检查 .env 文件
ADMIN_MODE=true  # 确保为true

# 重启系统
python start.py
```

---

### 6. 端口占用问题

#### 错误 6.1: [Errno 48] Address already in use

**错误信息**:
```
uvicorn.error: [Errno 48] error while attempting to bind on address ('0.0.0.0', 8000): address already in use
```

**原因**: 端口8000或3000已被占用

**解决方案**:

**Windows**:
```bash
# 查找占用端口的进程
netstat -ano | findstr :8000
netstat -ano | findstr :3000

# 结束进程
taskkill /PID <进程ID> /F
```

**Linux/macOS**:
```bash
# 查找占用端口的进程
lsof -i :8000
lsof -i :3000

# 结束进程
kill -9 <进程ID>
```

**或者修改端口** (编辑 `.env`):
```bash
PORT=8080  # 修改后端端口
```

---

### 7. 初始化脚本问题

#### 错误 7.1: AttributeError: 'DatabaseManager' object has no attribute 'init_default_data'

**原因**: 数据库初始化脚本调用了不存在的方法（已修复）

**解决方案**: 已在 `init_db.py` 中修复，确保使用最新版本的文件。

---

## 📋 完整依赖安装清单

### 快速安装命令

**Windows 一键安装**:
```bash
pip install fastapi uvicorn[standard] python-multipart sqlalchemy aiosqlite alembic pydantic pydantic-settings email-validator "python-jose[cryptography]" "passlib[bcrypt]" pyotp bcrypt httpx openai anthropic numpy pandas python-dotenv loguru tenacity aiofiles qrcode ccxt binance-connector python-binance hyperliquid-python-sdk apscheduler prometheus-client
```

**Linux/macOS 一键安装**:
```bash
pip install fastapi 'uvicorn[standard]' python-multipart sqlalchemy aiosqlite alembic pydantic pydantic-settings email-validator 'python-jose[cryptography]' 'passlib[bcrypt]' pyotp bcrypt httpx openai anthropic numpy pandas python-dotenv loguru tenacity aiofiles qrcode ccxt binance-connector python-binance hyperliquid-python-sdk apscheduler prometheus-client
```

---

## 🔍 诊断步骤

如果遇到未列出的错误，按照以下步骤诊断：

### 1. 检查Python版本

```bash
python --version
# 应该 >= 3.10
```

### 2. 检查Node.js版本

```bash
node --version
# 应该 >= 16
```

### 3. 验证虚拟环境

```bash
# Windows
venv\Scripts\activate

# Linux/macOS
source venv/bin/activate

# 检查pip版本
pip --version
```

### 4. 验证依赖安装

```bash
pip list | grep -E "fastapi|uvicorn|sqlalchemy|pydantic"
```

### 5. 检查数据库

```bash
ls ai_trader.db
# 或
dir ai_trader.db  # Windows
```

### 6. 检查端口占用

```bash
# Windows
netstat -ano | findstr :8000
netstat -ano | findstr :3000

# Linux/macOS
lsof -i :8000
lsof -i :3000
```

### 7. 测试后端API

```bash
curl http://localhost:8000/
# 应该返回: {"success":true,...}
```

### 8. 测试前端

浏览器访问: http://localhost:3000

---

## 🆘 获取帮助

如果以上解决方案都无法解决问题：

1. **查看日志文件**:
   - 后端: 控制台输出
   - 前端: 浏览器开发者工具 Console

2. **检查数据库**:
   ```bash
   sqlite3 ai_trader.db ".tables"
   ```

3. **重置系统**:
   ```bash
   # 停止所有进程
   taskkill //F //IM python.exe

   # 删除数据库
   rm -f ai_trader.db*

   # 重新初始化
   python init_db.py

   # 重新启动
   python start.py
   ```

4. **查看文档**:
   - [SETUP.md](SETUP.md) - 安装指南
   - [CLAUDE.md](CLAUDE.md) - 项目文档
   - http://localhost:8000/docs - API文档

---

**最后更新**: 2026-01-26
