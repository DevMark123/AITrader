/**
 * Token 工具函数
 * 用于 JWT 解码、验证和过期时间检查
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
export function shouldRefreshToken(
  token: string,
  thresholdMs: number = 24 * 60 * 60 * 1000
): boolean {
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
