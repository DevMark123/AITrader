# Glassmorphism 样式手动更新指南

由于 SettingsPage.tsx 和 TradingPanelPage.tsx 的复杂性,建议手动应用以下样式更改:

## SettingsPage.tsx 需要修改的地方:

1. **第 38 行** - Tab 切换卡片已经是 `glass-card` ✅

2. **其他卡片** - 搜索以下模式并替换:
   - `className="card"` → `className="glass-card"`
   - `className="input"` → `className="glass-input"`
   - `className="btn btn-primary"` → `className="btn-glass-primary"`
   - `className="btn btn-danger"` → `className="btn-glass-danger"`
   - `className="btn btn-success"` → `className="btn-glass-success"`
   - `text-gray-400` → `text-binance-muted`

## TradingPanelPage.tsx 需要修改的地方:

1. **第 38 行** - 交易员选择器已经是 `glass-card` ✅

2. **其他地方**:
   - `className="card"` → `className="glass-card"`
   - `className="input"` → `className="glass-input"`
   - 按钮样式已经更新 ✅

## 快速修复命令:

在 PowerShell 中运行以下命令:

```powershell
# 进入页面目录
cd D:\OKX_robot\AI-trader\web\src\pages

# 使用正确的编码重新保存文件
$Content = Get-Content -Path 'SettingsPage.tsx' -Encoding UTF8
$Content | Set-Content -Path 'SettingsPage.tsx' -Encoding UTF8
```

## 或者,使用 VSCode 的查找替换功能:

1. 打开 SettingsPage.tsx
2. 按 Ctrl+H 打开查找替换
3. 启用正则表达式模式
4. 依次替换:
   - 查找: `className="card"` 替换: `className="glass-card"`
   - 查找: `className="(btn|input) ([^"]*)"` 替换: `className="$1-glass-$2"` (需要手动调整)

## 当前状态:

✅ 已完成的页面:
- LoginPage.tsx
- RegisterPage.tsx
- CompetitionPage.tsx
- AITradersPage.tsx
- 导航栏 (App.tsx)
- Tailwind 配置
- index.css 样式

⚠️ 需要手动完成:
- SettingsPage.tsx (文件编码问题,需要手动修复)
- TradingPanelPage.tsx (部分完成)

## 测试:

```bash
cd web
npm run dev
```

访问 http://localhost:3000 查看效果

主要页面(登录、注册、竞赛、交易员)已经完成 Glassmorphism 改造!
