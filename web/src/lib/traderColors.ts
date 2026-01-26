/**
 * 交易员颜色配置
 * 为不同交易员分配一致的图表颜色
 */

const COLORS = [
  '#F0B90B', // 黄色 (Binance主色)
  '#0ECB81', // 绿色
  '#F6465D', // 红色
  '#3B82F6', // 蓝色
  '#8B5CF6', // 紫色
  '#EC4899', // 粉色
  '#14B8A6', // 青色
  '#F59E0B', // 橙色
  '#6366F1', // 靛蓝
  '#84CC16', // 青柠
];

/**
 * 根据交易员ID获取颜色
 * 使用哈希确保同一个ID总是得到相同的颜色
 */
export function getTraderColor(traderId: string): string {
  // 简单的哈希函数
  let hash = 0;
  for (let i = 0; i < traderId.length; i++) {
    const char = traderId.charCodeAt(i);
    hash = ((hash << 5) - hash) + char;
    hash = hash & hash; // Convert to 32bit integer
  }

  // 使用哈希值选择颜色，确保为正数
  const index = Math.abs(hash) % COLORS.length;
  return COLORS[index];
}

/**
 * 获取多个交易员的颜色
 */
export function getTraderColors(traderIds: string[]): Record<string, string> {
  const colors: Record<string, string> = {};
  traderIds.forEach(id => {
    colors[id] = getTraderColor(id);
  });
  return colors;
}
