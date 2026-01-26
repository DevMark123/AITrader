# AI-TRADER 快速上手指南

本指南帮助你在5分钟内启动AI-TRADER加密货币交易系统。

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

### 3. 安装后端依赖

```bash
# 创建虚拟环境(推荐)
python -m venv venv

# 激活虚拟环境
# Windows
venv\Scripts\activate
# Linux/macOS
source venv/bin/activate

# 安装依赖
pip install -e .
```

### 4. 安装前端依赖

```bash
cd web
npm install
cd ..
```

### 5. 初始化数据库

```bash
python init_db.py
```

这会创建一个空的数据库,包含默认的AI模型配置和交易所配置。

### 6. 启动系统

```bash
python start.py
```

这会同时启动:
- 后端API服务 (http://localhost:8000)
- 前端界面 (http://localhost:3000)

### 7. 打开浏览器

访问 http://localhost:3000

### 8. 配置API密钥

通过Web界面配置:
1. 进入 **Settings** 页面
2. 添加 **AI提供商** 的API密钥(OpenAI、Anthropic、DeepSeek等)
3. 添加 **交易所** 的API密钥(Binance、Hyperliquid等)
4. 保存配置

**重要**: 系统默认为纸面交易模式,不会执行真实交易。

## 常见问题

### Q: 数据库初始化失败怎么办?

```bash
# 删除现有数据库并重新初始化
python reset_db.py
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
3. 是否安装了所有依赖?
4. 端口8000和3000是否被占用?

**查看详细日志**:
- 后端日志: `logs/api/`
- 前端日志: 浏览器开发者工具Console

### Q: 如何获取API密钥?

- **OpenAI**: https://platform.openai.com/api-keys
- **Anthropic**: https://console.anthropic.com/
- **Binance**: https://www.binance.com/en/my/settings/api-management
- **Hyperliquid**: https://hyperliquid.xyz/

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
