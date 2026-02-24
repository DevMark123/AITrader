/**
 * TypeScript类型定义
 * AI-TRADER前端
 */

// ============================================================================
// 语言类型
// ============================================================================

export type Language = 'en' | 'zh';

// ============================================================================
// 交易员相关类型
// ============================================================================

export interface TraderInfo {
  trader_id: string;
  name: string;
  ai_provider: string;
  account_equity: number;
  total_pnl: number;
  total_pnl_pct: number;
  cycle_count: number;
  is_running: boolean;
}

export interface SystemStatus {
  total_equity: number;
  available_balance: number;
  total_unrealized_pnl: number;
  margin_used_pct: number;
  position_count: number;
  cycle_count: number;
  is_running: boolean;
  last_update: string;
  account_state?: AccountStateDetail;
  // 缓存状态
  cached?: boolean;
  cache_expires_at?: string | null;
  cache_ttl_seconds?: number;
}

export interface AccountStateDetail {
  total_equity: number;
  available_balance: number;
  margin_used: number;
  unrealized_pnl: number;
  position_count: number;
  timestamp?: string;
}

export interface Position {
  symbol: string;
  side: 'LONG' | 'SHORT' | 'long' | 'short';
  entry_price: number;
  mark_price: number;
  quantity: number;
  leverage: number;
  profit_amount: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  margin_used: number;
  liquidation_price: number;
  take_profit_price?: number;
  stop_loss_price?: number;
  update_time?: number;
  // 兼容旧字段
  position_amt?: number;
  un_realized_profit?: number;
}

export interface HistoricalPosition {
  id: string;
  symbol: string;
  side: string;
  quantity: number;
  leverage: number;
  entry_price: number;
  entry_time: string;
  exit_price: number;
  exit_time: string;
  pnl: number;
  pnl_pct: number | null;
  commission: number;
}

// ============================================================================
// 决策相关类型
// ============================================================================

export interface Decision {
  symbol: string;
  action: 'open_long' | 'open_short' | 'close_long' | 'close_short' | 'hold' | 'wait';
  leverage: number;
  position_size_usd: number;
  stop_loss_price?: number;
  take_profit_price?: number;
  confidence: number;
  reasoning: string;
  success?: boolean;
  error?: string;
}

export interface AccountState {
  total_balance: number;
  available_balance: number;
  margin_used_pct: number;
  position_count: number;
}

export interface DecisionRecord {
  cycle_number: number;
  timestamp: string;
  success: boolean;
  input_prompt?: string;
  cot_trace?: string;
  decisions?: Decision[];
  account_state?: AccountState;
  error?: string;
}

// ============================================================================
// 权益历史类型
// ============================================================================

export interface EquityHistoryPoint {
  timestamp: string;
  cycle_number: number;
  total_equity: number;
  total_pnl: number;
  total_pnl_pct: number;
}

// ============================================================================
// 统计数据类型
// ============================================================================

export interface TradingStatistics {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;
  total_pnl: number;
  total_pnl_pct: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  max_drawdown: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  expectancy: number;
}

export interface PerformanceMetrics {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;
  total_pnl: number;
  total_pnl_pct: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  max_drawdown: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  expectancy: number;
  calmar_ratio: number;
}

// ============================================================================
// 竞赛数据类型
// ============================================================================

export interface CompetitionData {
  traders: Array<{
    trader_id: string;
    name: string;
    total_pnl: number;
    total_pnl_pct: number;
    cycle_count: number;
  }>;
  start_time: string;
  duration_hours: number;
}

// ============================================================================
// 系统配置类型
// ============================================================================

export interface SystemConfig {
  admin_mode: boolean;
  admin_email: string;
  version: string;
  environment: string;
}

// ============================================================================
// API响应类型
// ============================================================================

export interface APIResponse<T = any> {
  success: boolean;
  message: string;
  data?: T;
  error_code?: string;
  details?: any;
}

// ============================================================================
// 认证相关类型
// ============================================================================

export interface User {
  id: string;
  email: string;
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface RegisterResponse {
  user_id: string;
  otp_secret: string;
  qr_code_url: string;
}

export interface LoginResponse {
  requires_otp: boolean;
  user_id?: string;
  token?: string;
  user?: User;
}
