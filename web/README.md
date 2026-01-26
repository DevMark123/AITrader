# AI-TRADER - Web Frontend

基于 React + TypeScript + Vite 的 AI 交易系统前端应用。

## 技术栈

### 核心框架
- **React 18.3.1** - UI 框架
- **TypeScript 5.8.3** - 类型安全
- **Vite 6.0.7** - 构建工具

### 状态管理
- **Zustand 5.0.2** - 轻量级状态管理
- **SWR 2.2.5** - 数据获取和缓存
- **React Context** - 全局状态(Auth, Language)

### UI 组件
- **TailwindCSS 3.4.17** - CSS 框架
- **Recharts 2.15.2** - 图表组件

### 字体
- **Inter** - 正文字体
- **IBM Plex Mono** - 等宽字体

## 项目结构

```
web/
├── src/
│   ├── components/        # 可复用组件
│   │   ├── ComparisonChart.tsx    # 对比图表
│   │   ├── EquityChart.tsx        # 权益曲线
│   │   ├── ErrorBoundary.tsx      # 错误边界
│   │   └── LoadingSpinner.tsx     # 加载动画
│   ├── contexts/         # React Context
│   │   ├── AuthContext.tsx        # 认证上下文
│   │   └── LanguageContext.tsx    # 语言上下文
│   ├── hooks/            # 自定义 Hooks
│   │   └── useSystemConfig.ts     # 系统配置Hook
│   ├── i18n/             # 国际化
│   │   └── translations.ts        # 中英文翻译
│   ├── lib/              # 工具库
│   │   ├── api.ts                # API 客户端
│   │   └── traderColors.ts        # 交易员颜色配置
│   ├── pages/            # 页面组件
│   │   ├── CompetitionPage.tsx    # 竞赛页面
│   │   ├── AITradersPage.tsx      # 交易员页面
│   │   ├── TradingPanelPage.tsx   # 交易面板
│   │   ├── LoginPage.tsx          # 登录页面
│   │   └── RegisterPage.tsx       # 注册页面
│   ├── utils/            # 工具函数
│   │   ├── format.ts             # 格式化工具
│   │   └── validation.ts         # 验证工具
│   ├── types/            # TypeScript 类型定义
│   │   └── index.ts              # 全局类型
│   ├── App.tsx           # 根组件
│   ├── main.tsx          # 应用入口
│   └── index.css         # 全局样式
├── index.html            # HTML 模板
├── package.json          # 项目配置
├── tsconfig.json         # TypeScript 配置
├── vite.config.ts        # Vite 配置
├── tailwind.config.js    # TailwindCSS 配置
└── postcss.config.js     # PostCSS 配置
```

## 功能特性

### 1. 用户认证
- JWT Token 认证
- OTP 两步验证(可选)
- 管理员模式自动登录
- Token 自动刷新

### 2. 多语言支持
- 中文/英文切换
- 参数化翻译
- 本地存储语言偏好

### 3. AI 竞赛页面
- 实时排行榜
- 正面对决对比
- 权益曲线对比图
- 自动数据刷新(5秒)

### 4. AI 交易员页面
- 交易员列表和详情
- 权益曲线图表
- 决策历史展示
- AI 思维过程(COT)查看
- 持仓信息
- 性能统计指标

### 5. 交易面板
- 手动控制交易员(启动/停止)
- 执行单次交易周期
- 实时账户状态
- 当前持仓管理

### 6. 响应式设计
- 移动端适配
- Binance 风格深色主题
- 流畅的动画效果

## 开发环境设置

### 前置要求
- Node.js >= 18.0.0
- npm >= 9.0.0

### 安装依赖

```bash
cd web
npm install
```

### 启动开发服务器

```bash
npm run dev
```

开发服务器将在 `http://localhost:3000` 启动,并自动代理 API 请求到后端 `http://localhost:8000`。

### 构建生产版本

```bash
npm run build
```

构建产物将输出到 `dist/` 目录。

### 预览生产构建

```bash
npm run preview
```

### 代码检查

```bash
npm run lint
```

## 环境变量

创建 `.env.local` 文件:

```bash
# API 基础 URL(可选,默认使用 Vite 代理)
VITE_API_BASE_URL=http://localhost:8000
```

## 部署

### Docker 部署

使用项目根目录的 `docker-compose.yml`:

```bash
docker-compose up -d
```

前端将部署在 `http://localhost:3000`。

### Nginx 部署

1. 构建生产版本:
```bash
npm run build
```

2. 配置 Nginx:
```nginx
server {
    listen 80;
    server_name your-domain.com;

    root /path/to/web/dist;
    index index.html;

    # SPA 路由支持
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 代理
    location /api/ {
        proxy_pass http://localhost:8000/api/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }
}
```

### Vercel 部署

1. 安装 Vercel CLI:
```bash
npm install -g vercel
```

2. 部署:
```bash
vercel
```

3. 配置环境变量在 Vercel 控制台

## 开发指南

### 添加新页面

1. 在 `src/pages/` 创建页面组件
2. 在 `src/App.tsx` 中导入并添加路由
3. 在 `src/i18n/translations.ts` 添加翻译

### 添加 API 端点

1. 在 `src/types/index.ts` 定义类型
2. 在 `src/lib/api.ts` 添加 API 函数
3. 使用 SWR 在组件中获取数据

### 样式规范

- 优先使用 TailwindCSS 工具类
- 自定义样式放在 `src/index.css`
- 颜色使用 Binance 主题色:
  - 背景: `#0B0E11`
  - 卡片: `#1E2329`
  - 主色: `#F0B90B` (黄色)
  - 盈利: `#0ECB81` (绿色)
  - 亏损: `#F6465D` (红色)

### 代码规范

- 使用 TypeScript 严格模式
- 组件使用函数式组件 + Hooks
- 遵循 ESLint 规则
- 使用 Prettier 格式化代码

## 浏览器支持

- Chrome >= 90
- Firefox >= 88
- Safari >= 14
- Edge >= 90

## 故障排除

### 开发服务器无法启动

确保端口 3000 未被占用:
```bash
# Windows
netstat -ano | findstr :3000
taskkill /PID <PID> /F

# macOS/Linux
lsof -ti:3000 | xargs kill -9
```

### API 请求失败

1. 检查后端服务是否运行在 `http://localhost:8000`
2. 检查 Vite 代理配置在 `vite.config.ts`
3. 查看浏览器控制台的网络请求

### 构建失败

清除缓存并重新构建:
```bash
rm -rf node_modules dist
npm install
npm run build
```

## 许可证

MIT License

## 联系方式

- 项目地址: https://github.com/your-org/AI-trader
- 文档: `docs/20-frontend-overview.md`
