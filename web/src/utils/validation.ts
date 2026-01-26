/**
 * 验证工具函数
 */

/**
 * 验证邮箱格式
 */
export function isValidEmail(email: string): boolean {
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  return emailRegex.test(email);
}

/**
 * 验证密码强度
 */
export function validatePassword(password: string): {
  isValid: boolean;
  errors: string[];
} {
  const errors: string[] = [];

  if (password.length < 6) {
    errors.push('密码长度至少为6位');
  }

  if (password.length > 50) {
    errors.push('密码长度不能超过50位');
  }

  return {
    isValid: errors.length === 0,
    errors,
  };
}

/**
 * 验证OTP码格式
 */
export function isValidOTP(code: string): boolean {
  // 6位数字
  return /^\d{6}$/.test(code);
}

/**
 * 验证交易对符号
 */
export function isValidSymbol(symbol: string): boolean {
  // 例如: BTC-USDT, ETH-USDT
  return /^[A-Z]+-[A-Z]+$/.test(symbol);
}

/**
 * 验证正数
 */
export function isPositiveNumber(value: any): boolean {
  return typeof value === 'number' && !isNaN(value) && value > 0;
}

/**
 * 验证非负数
 */
export function isNonNegativeNumber(value: any): boolean {
  return typeof value === 'number' && !isNaN(value) && value >= 0;
}
