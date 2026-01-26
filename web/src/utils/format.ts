/**
 * 格式化工具函数
 */

/**
 * 格式化数字为货币格式
 */
export function formatCurrency(value: number, decimals: number = 2): string {
  if (isNaN(value)) return '$0.00';

  const absValue = Math.abs(value);
  let formatted: string;

  if (absValue >= 1000000) {
    formatted = `$${(value / 1000000).toFixed(decimals)}M`;
  } else if (absValue >= 1000) {
    formatted = `$${(value / 1000).toFixed(decimals)}K`;
  } else {
    formatted = `$${value.toFixed(decimals)}`;
  }

  return formatted;
}

/**
 * 格式化百分比
 */
export function formatPercent(value: number, decimals: number = 2): string {
  if (isNaN(value)) return '0.00%';
  const sign = value >= 0 ? '+' : '';
  return `${sign}${value.toFixed(decimals)}%`;
}

/**
 * 格式化时间戳
 */
export function formatTimestamp(timestamp: string | Date): string {
  const date = typeof timestamp === 'string' ? new Date(timestamp) : timestamp;
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

/**
 * 格式化相对时间
 */
export function formatRelativeTime(timestamp: string | Date): string {
  const date = typeof timestamp === 'string' ? new Date(timestamp) : timestamp;
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSecs = Math.floor(diffMs / 1000);
  const diffMins = Math.floor(diffSecs / 60);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffSecs < 60) {
    return '刚刚';
  } else if (diffMins < 60) {
    return `${diffMins}分钟前`;
  } else if (diffHours < 24) {
    return `${diffHours}小时前`;
  } else if (diffDays < 7) {
    return `${diffDays}天前`;
  } else {
    return formatTimestamp(date);
  }
}

/**
 * 格式化持续时间(秒转为可读格式)
 */
export function formatDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);

  if (hours > 0) {
    return `${hours}小时${minutes}分钟`;
  } else if (minutes > 0) {
    return `${minutes}分钟${secs}秒`;
  } else {
    return `${secs}秒`;
  }
}

/**
 * 格式化交易对符号
 */
export function formatSymbol(symbol: string): string {
  return symbol.replace('-', '/');
}

/**
 * 根据数值返回颜色类名
 */
export function getValueColor(value: number): string {
  if (value > 0) return 'text-green';
  if (value < 0) return 'text-red';
  return 'text-gray-400';
}

/**
 * 截断文本
 */
export function truncate(text: string, maxLength: number = 50): string {
  if (text.length <= maxLength) return text;
  return text.substring(0, maxLength) + '...';
}

/**
 * 格式化AI思维过程(COT)
 * 保留缩进和换行
 */
export function formatCoT(trace: string): string {
  if (!trace) return '';
  // 保留原有的缩进和换行
  return trace;
}
