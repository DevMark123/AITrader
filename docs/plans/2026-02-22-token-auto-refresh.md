# Token 7天自动过期 + 页面加载刷新实现计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**目标:** 将用户登录 token 有效期从 24 小时延长到 7 天，并在每次页面加载时自动检查和刷新即将过期的 token

**架构:** 后端修改 JWT 过期时间配置；前端在 AuthContext 初始化时解码 JWT 检查过期时间，剩余时间少于 1 天时自动调用刷新 API

**技术栈:** Python FastAPI (后端), React TypeScript (前端), JWT 认证

---

## Task 1: 修改后端 token 过期时间配置

**Files:**
- Modify: `app/config.py:59`

**Step 1: 修改 ACCESS_TOKEN_EXPIRE_MINUTES 默认值**

将默认值从 1440 分钟（24小时）改为 10080 分钟（7天）：

```python
# 找到第59行，修改为：
ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=10080, ge=1, le=10080)  # 7天 (10080分钟)
```

**Step 2: 验证配置语法正确**

Run: `python -c "from app.config import settings; print(f'Token expires in: {settings.ACCESS_TOKEN_EXPIRE_MINUTES} minutes')"`
Expected: `Token expires in: 10080 minutes`

**Step 3: 提交配置修改**

```bash
git add app/config.py
git commit -m "feat(config): extend access token expiry to 7 days (10080 minutes)"
```

---

## Task 2: 添加前端 token 解码工具函数

**Files:**
- Create: `web/src/utils/token.ts`
- Modify: `web/src/contexts/AuthContext.tsx:1-10`

**Step 1: 创建 token 工具文件**

```typescript
/**
 * Token 工具函数
 */

export interface TokenPayload {
  exp: number;  // 过期时间（Unix 时间戳，秒）
  iat: number;  // 签发时间（Unix 时间戳，秒）
  sub: string;  // 用户 ID
  email: string;
  type: string;
}

/**
 * 解码 JWT token
 * @param token - JWT token 字符串
 * @returns 解码后的 payload，解析失败返回 null
 */
export function decodeToken(token: string): TokenPayload | null {
  try {
    // JWT 格式: header.payload.signature
    const parts = token.split('.');
    if (parts.length !== 3) {
      return null;
    }

    // 解码 payload (Base64 URL 编码)
    const payload = parts[1];
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/');
    const jsonStr = atob(base64);
    return JSON.parse(jsonStr) as TokenPayload;
  } catch (error) {
    console.warn('Token解码失败:', error);
    return null;
  }
}

/**
 * 计算 token 剩余有效时间（毫秒）
 * @param token - JWT token 字符串
 * @returns 剩余毫秒数，已过期返回负数，解析失败返回 null
 */
export function getTokenTimeUntilExpiry(token: string): number | null {
  const payload = decodeToken(token);
  if (!payload) {
    return null;
  }

  const expiresAt = payload.exp * 1000;  // 转换为毫秒
  const now = Date.now();
  return expiresAt - now;
}

/**
 * 检查 token 是否需要刷新
 * @param token - JWT token 字符串
 * @param thresholdMs - 刷新阈值（毫秒），默认 1 天
 * @returns 是否需要刷新
 */
export function shouldRefreshToken(token: string, thresholdMs: number = 24 * 60 * 60 * 1000): boolean {
  const timeUntilExpiry = getTokenTimeUntilExpiry(token);
  if (timeUntilExpiry === null) {
    return false;
  }

  // 剩余时间少于阈值且未过期
  return timeUntilExpiry < thresholdMs && timeUntilExpiry > 0;
}

/**
 * 检查 token 是否已过期
 * @param token - JWT token 字符串
 * @returns 是否已过期
 */
export function isTokenExpired(token: string): boolean {
  const timeUntilExpiry = getTokenTimeUntilExpiry(token);
  return timeUntilExpiry !== null && timeUntilExpiry <= 0;
}
```

**Step 2: 提交工具文件**

```bash
git add web/src/utils/token.ts
git commit -m "feat(auth): add JWT token decoding and validation utilities"
```

---

## Task 3: 修改 AuthContext 添加自动刷新逻辑

**Files:**
- Modify: `web/src/contexts/AuthContext.tsx:40-76`

**Step 1: 在 AuthContext 顶部添加导入**

```typescript
import { decodeToken, getTokenTimeUntilExpiry, isTokenExpired } from '../utils/token';
```

**Step 2: 修改 initAuth 函数，添加 token 检查和刷新逻辑**

替换原有的 `initAuth` 函数中的 if (savedToken && savedUser) 部分：

```typescript
if (savedToken && savedUser) {
  // 管理员模式不需要检查刷新
  if (savedToken === 'admin-mode') {
    const userData = JSON.parse(savedUser);
    setToken(savedToken);
    setUser(userData);
    setIsAdmin(true);
  } else {
    // 检查 token 是否已过期
    if (isTokenExpired(savedToken)) {
      console.warn('Token已过期，清除登录状态');
      localStorage.removeItem('auth_token');
      localStorage.removeItem('auth_user');
      localStorage.removeItem('refresh_token');
      setIsLoading(false);
      return;
    }

    // 检查是否需要刷新（剩余时间少于1天）
    const ONE_DAY = 24 * 60 * 60 * 1000;
    const timeUntilExpiry = getTokenTimeUntilExpiry(savedToken);

    if (timeUntilExpiry !== null && timeUntilExpiry < ONE_DAY) {
      console.info('Token即将过期，尝试自动刷新...');
      const refreshToken = localStorage.getItem('refresh_token');

      if (refreshToken) {
        try {
          const response = await api.refreshToken(refreshToken);
          if (response.success && response.data?.access_token) {
            const newToken = response.data.access_token;
            localStorage.setItem('auth_token', newToken);
            setToken(newToken);
            console.info('Token自动刷新成功');
          } else {
            throw new Error('刷新响应无效');
          }
        } catch (error) {
          console.warn('Token刷新失败:', error);
          // 刷新失败，清除登录状态
          localStorage.removeItem('auth_token');
          localStorage.removeItem('auth_user');
          localStorage.removeItem('refresh_token');
          setIsLoading(false);
          return;
        }
      } else {
        console.warn('无 refresh_token，跳过自动刷新');
      }
    }

    // 恢复登录状态
    const userData = JSON.parse(savedUser);
    setToken(savedToken);
    setUser(userData);
  }
}
```

**注意**: 保留原有的 ADMIN_MODE_ENABLED 分支不变。

**Step 3: 提交修改**

```bash
git add web/src/contexts/AuthContext.tsx
git commit -m "feat(auth): add auto-refresh on page load when token < 1 day remaining"
```

---

## Task 4: 手动测试验证

**Files:**
- No code changes
- Test: Manual verification

**Step 1: 启动后端服务**

```bash
# 终端1
cd /path/to/AI-trader
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Step 2: 启动前端服务**

```bash
# 终端2
cd /path/to/AI-trader/web
npm run dev
```

**Step 3: 测试登录验证 token 有效期**

1. 打开浏览器开发者工具 (F12)
2. 访问 `http://localhost:3000`
3. 登录系统
4. 在 Application > Local Storage 中找到 `auth_token`
5. 复制 token 值，在 https://jwt.io 解码
6. 验证 `exp` 字段 = 当前时间 + 7 天

**Step 4: 测试自动刷新功能**

1. 在浏览器控制台执行以下代码，模拟快过期的 token：

```javascript
// 获取当前 token
const token = localStorage.getItem('auth_token');
// 解码并修改过期时间为 2 小时后
const payload = JSON.parse(atob(token.split('.')[1]));
payload.exp = Math.floor(Date.now() / 1000) + 7200; // 2小时后过期
// 重新编码
const newPayload = btoa(JSON.stringify(payload));
const parts = token.split('.');
parts[1] = newPayload;
const modifiedToken = parts.join('.');
// 保存修改后的 token
localStorage.setItem('auth_token', modifiedToken);
```

2. 刷新页面
3. 查看控制台日志，应看到 "Token即将过期，尝试自动刷新..."
4. 验证 localStorage 中的 `auth_token` 已更新
5. 验证新 token 的过期时间已重置为 7 天后

**Step 5: 测试过期处理**

1. 在控制台执行以下代码，模拟已过期的 token：

```javascript
const token = localStorage.getItem('auth_token');
const payload = JSON.parse(atob(token.split('.')[1]));
payload.exp = Math.floor(Date.now() / 1000) - 3600; // 1小时前过期
const newPayload = btoa(JSON.stringify(payload));
const parts = token.split('.');
parts[1] = newPayload;
localStorage.setItem('auth_token', parts.join('.'));
```

2. 刷新页面
3. 验证登录状态已清除，跳转到登录页
4. 验证 localStorage 中的认证信息已清空

**Step 6: 测试刷新失败降级**

1. 修改后端 `/auth/refresh` 接口临时返回错误，或阻断网络
2. 使用快过期的 token 刷新页面
3. 验证显示错误提示并清除登录状态
4. 恢复网络/接口

---

## Task 5: 添加单元测试（可选）

**Files:**
- Create: `web/src/utils/token.test.ts`

**Step 1: 安装测试依赖**

```bash
cd web
npm install --save-dev vitest @vitest/ui
```

**Step 2: 创建测试文件**

```typescript
import { describe, it, expect } from 'vitest';
import { decodeToken, getTokenTimeUntilExpiry, shouldRefreshToken, isTokenExpired } from './token';

describe('Token Utils', () => {
  const createMockToken = (exp: number): string => {
    const header = { alg: 'HS256', typ: 'JWT' };
    const payload = { exp, iat: Math.floor(Date.now() / 1000), sub: 'user123', email: 'test@example.com', type: 'access' };

    const encodeBase64Url = (obj: any) => {
      return btoa(JSON.stringify(obj)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=/g, '');
    };

    return `${encodeBase64Url(header)}.${encodeBase64Url(payload)}.signature`;
  };

  it('should decode valid token', () => {
    const exp = Math.floor(Date.now() / 1000) + 3600;
    const token = createMockToken(exp);
    const payload = decodeToken(token);

    expect(payload).not.toBeNull();
    expect(payload?.sub).toBe('user123');
    expect(payload?.email).toBe('test@example.com');
  });

  it('should return null for invalid token', () => {
    expect(decodeToken('invalid.token.here')).toBeNull();
    expect(decodeToken('not-three-parts')).toBeNull();
  });

  it('should calculate correct time until expiry', () => {
    const exp = Math.floor(Date.now() / 1000) + 3600; // 1小时后
    const token = createMockToken(exp);
    const timeUntil = getTokenTimeUntilExpiry(token);

    expect(timeUntil).not.toBeNull();
    expect(timeUntil).toBeGreaterThan(3500 * 1000); // 约59分钟以上
    expect(timeUntil).toBeLessThan(3700 * 1000); // 约61分钟以下
  });

  it('should detect expired token', () => {
    const exp = Math.floor(Date.now() / 1000) - 3600; // 1小时前过期
    const token = createMockToken(exp);

    expect(isTokenExpired(token)).toBe(true);
    expect(getTokenTimeUntilExpiry(token)).toBeLessThan(0);
  });

  it('should determine when to refresh', () => {
    const oneHourFromNow = Math.floor(Date.now() / 1000) + 3600;
    const token = createMockToken(oneHourFromNow);

    // 默认阈值是1天，1小时后过期的token应该需要刷新
    expect(shouldRefreshToken(token)).toBe(true);
  });

  it('should not refresh fresh token', () => {
    const sixDaysFromNow = Math.floor(Date.now() / 1000) + (6 * 24 * 3600);
    const token = createMockToken(sixDaysFromNow);

    expect(shouldRefreshToken(token)).toBe(false);
  });
});
```

**Step 3: 运行测试**

```bash
npm run test
```

**Step 4: 提交测试**

```bash
git add web/src/utils/token.test.ts web/package.json web/package-lock.json
git commit -m "test(auth): add unit tests for token utilities"
```

---

## Task 6: 更新环境变量示例文件（可选）

**Files:**
- Modify: `.env.example`

**Step 1: 添加注释说明新的默认值**

```bash
# ... 其他配置 ...

# JWT配置
# ACCESS_TOKEN_EXPIRE_MINUTES: Access token过期时间（分钟）
# 默认: 10080 (7天)
# 最大: 10080 (7天)
# ACCESS_TOKEN_EXPIRE_MINUTES=10080

# REFRESH_TOKEN_EXPIRE_DAYS: Refresh token过期时间（天）
# 默认: 30 (30天)
# REFRESH_TOKEN_EXPIRE_DAYS=30
```

**Step 2: 提交文档更新**

```bash
git add .env.example
git commit -m "docs(config): document token expiry configuration defaults"
```

---

## 完成检查清单

- [ ] 后端配置 `ACCESS_TOKEN_EXPIRE_MINUTES` 改为 10080
- [ ] 前端创建 `token.ts` 工具文件
- [ ] 前端 `AuthContext` 添加自动刷新逻辑
- [ ] 登录后验证 token 有效期为 7 天
- [ ] 验证快过期 token 自动刷新
- [ ] 验证过期 token 清除登录状态
- [ ] 验证刷新失败时的降级处理
- [ ] （可选）添加单元测试
- [ ] （可选）更新环境变量文档
