/**
 * API客户端
 * 与后端FastAPI通信
 */

import type {
  APIResponse,
  DecisionRecord,
  EquityHistoryPoint,
  PerformanceMetrics,
  Position,
  SystemStatus,
  TraderInfo,
  CompetitionData,
  SystemConfig,
  RegisterResponse,
  LoginResponse,
  AuthTokens,
  User,
  HistoricalPosition,
} from '../types';

// ============================================================================
// API基础配置
// ============================================================================

// 开发环境使用localhost:8000，生产环境使用相对路径
const API_BASE_URL = process.env.NODE_ENV === 'production'
  ? '/api'
  : 'http://localhost:8000/api';

function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem('auth_token');
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };

  if (token && token !== 'admin-mode') {
    headers['Authorization'] = `Bearer ${token}`;
  }

  return headers;
}

async function fetchAPI<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  const response = await fetch(url, {
    ...options,
    headers: {
      ...getAuthHeaders(),
      ...options.headers,
    },
  });

  if (!response.ok) {
    let errorMessage = 'API request failed';
    try {
      const error = await response.json();
      errorMessage = error.detail || error.message || error.error || errorMessage;
    } catch (e) {
      errorMessage = `HTTP ${response.status}: ${response.statusText}`;
    }
    throw new Error(errorMessage);
  }

  return response.json();
}

// ============================================================================
// 认证API
// ============================================================================

export const authAPI = {
  /**
   * 用户注册
   */
  async register(email: string, password: string, confirm_password: string) {
    const params = new URLSearchParams();
    params.append('email', email);
    params.append('password', password);
    params.append('confirm_password', confirm_password);

    return fetchAPI<APIResponse<RegisterResponse>>('/auth/register', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: params.toString(),
    });
  },

  /**
   * 用户登录
   */
  async login(username: string, password: string, otp_code?: string) {
    const params = new URLSearchParams();
    params.append('username', username);
    params.append('password', password);
    if (otp_code) {
      params.append('otp_code', otp_code);
    }

    return fetchAPI<APIResponse<{ user: User; tokens: AuthTokens }>>('/auth/login', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: params.toString(),
    });
  },

  /**
   * 验证OTP
   */
  async verifyOTP(user_id: string, otp_code: string) {
    return fetchAPI<APIResponse>('/auth/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ user_id, otp_code }),
    });
  },

  /**
   * 刷新Token
   */
  async refreshToken(refresh_token: string) {
    return fetchAPI<APIResponse<AuthTokens>>(`/auth/refresh?refresh_token=${refresh_token}`, {
      method: 'POST',
    });
  },

  /**
   * 获取当前用户
   */
  async getCurrentUser() {
    return fetchAPI<APIResponse<{ user: User }>>('/auth/me');
  },

  /**
   * 生成OTP密钥
   */
  async generateOTP() {
    return fetchAPI<APIResponse<{ otp_secret: string; provisioning_uri: string }>>('/auth/otp/generate', {
      method: 'POST',
    });
  },

  /**
   * 禁用OTP
   */
  async disableOTP() {
    return fetchAPI<APIResponse>('/auth/otp/disable', {
      method: 'POST',
    });
  },
};

// ============================================================================
// 交易API
// ============================================================================

export const tradingAPI = {
  /**
   * 获取所有交易员
   */
  async getTraders(): Promise<TraderInfo[]> {
    const response = await fetchAPI<any>('/trading/traders');

    // 处理后端返回的数据，映射到前端类型
    if (response.success && response.data?.traders) {
      return response.data.traders.map((t: any) => ({
        trader_id: t.id || t.trader_id || '',
        name: t.name || 'Unknown',
        ai_provider: t.ai_provider || t.config?.ai_provider || 'Unknown',
        account_equity: t.account_equity || t.config?.account_equity || 0,
        total_pnl: t.total_pnl || 0,
        total_pnl_pct: t.total_pnl_pct || 0,
        cycle_count: t.cycle_count || 0,
        is_running: t.is_running || t.status === 'active' || false,
      }));
    }

    return [];
  },

  /**
   * 获取交易员状态
   */
  async getStatus(trader_id: string): Promise<SystemStatus> {
    const response = await fetchAPI<APIResponse<SystemStatus>>(`/trading/status/${trader_id}`);
    return response.data!;
  },

  /**
   * 获取持仓
   */
  async getPositions(trader_id: string): Promise<Position[]> {
    const response = await fetchAPI<APIResponse<{ positions: Position[]; count: number }>>(
      `/trading/positions/${trader_id}`
    );

    const positions = response.data?.positions || [];

    // 标准化持仓数据，确保字段名称一致
    return positions.map(pos => ({
      symbol: pos.symbol || '',
      side: (pos.side === 'long' ? 'LONG' : pos.side === 'short' ? 'SHORT' : pos.side) as 'LONG' | 'SHORT',
      entry_price: pos.entry_price || 0,
      mark_price: pos.mark_price || 0,
      quantity: pos.quantity || pos.position_amt || 0,
      leverage: pos.leverage || 1,
      profit_amount: pos.profit_amount || 0,
      unrealized_pnl: pos.unrealized_pnl || pos.un_realized_profit || 0,
      unrealized_pnl_pct: pos.unrealized_pnl_pct || 0,
      margin_used: pos.margin_used || 0,
      liquidation_price: pos.liquidation_price || 0,
      take_profit_price: pos.take_profit_price,
      stop_loss_price: pos.stop_loss_price,
      update_time: pos.update_time,
    }));
  },

  /**
   * 启动交易员
   */
  async startTrader(trader_id: string) {
    return fetchAPI<APIResponse>(`/trading/start/${trader_id}`, {
      method: 'POST',
    });
  },

  /**
   * 停止交易员
   */
  async stopTrader(trader_id: string) {
    return fetchAPI<APIResponse>(`/trading/stop/${trader_id}`, {
      method: 'POST',
    });
  },

  /**
   * 执行交易周期
   */
  async executeCycle(trader_id: string) {
    return fetchAPI<APIResponse>(`/trading/execute/${trader_id}`, {
      method: 'POST',
    });
  },

  /**
   * 获取决策历史
   */
  async getLatestDecisions(trader_id: string, limit: number = 10): Promise<DecisionRecord[]> {
    const response = await fetchAPI<APIResponse<{ decisions: DecisionRecord[] }>>(
      `/trading/decisions/${trader_id}?limit=${limit}`
    );
    return response.data?.decisions || [];
  },

  /**
   * 获取权益历史
   */
  async getEquityHistory(trader_id: string): Promise<EquityHistoryPoint[]> {
    const response = await fetchAPI<APIResponse<{ history: EquityHistoryPoint[] }>>(
      `/trading/equity-history/${trader_id}`
    );
    return response.data?.history || [];
  },

  /**
   * 获取性能指标
   */
  async getPerformance(trader_id: string): Promise<PerformanceMetrics> {
    const response = await fetchAPI<APIResponse<PerformanceMetrics>>(
      `/trading/performance/${trader_id}`
    );
    return response.data!;
  },

  /**
   * 获取历史仓位记录（已平仓）
   */
  async getHistoricalPositions(
    trader_id: string,
    time_range: string = '30d'
  ): Promise<HistoricalPosition[]> {
    const response = await fetchAPI<APIResponse<{ positions: HistoricalPosition[] }>>(
      `/trades/history/${trader_id}?time_range=${time_range}&limit=50`
    );
    return response.data?.positions || [];
  },
};

// ============================================================================
// 市场数据API
// ============================================================================

export const marketAPI = {
  /**
   * 获取市场数据
   */
  async getMarketData(symbol: string) {
    return fetchAPI<APIResponse<any>>(`/market/data/${symbol}`);
  },

  /**
   * 获取K线数据
   */
  async getKlines(symbol: string, interval: string, limit: number = 100) {
    return fetchAPI<APIResponse<any>>(`/market/klines/${symbol}?interval=${interval}&limit=${limit}`);
  },
};

// ============================================================================
// 管理员API
// ============================================================================

export const adminAPI = {
  /**
   * 获取系统配置
   */
  async getConfig(): Promise<SystemConfig> {
    const response = await fetchAPI<APIResponse<SystemConfig>>('/admin/config');
    return response.data!;
  },

  /**
   * 获取系统状态
   */
  async getSystemStatus() {
    return fetchAPI<APIResponse<any>>('/admin/status');
  },

  /**
   * 获取Prometheus指标
   */
  async getMetrics() {
    return fetchAPI<string>('/admin/metrics');
  },
};

// ============================================================================
// 竞赛API
// ============================================================================

export const competitionAPI = {
  /**
   * 获取竞赛数据
   */
  async getCompetition(): Promise<CompetitionData> {
    const response = await fetchAPI<APIResponse<CompetitionData>>('/trading/competition');
    return response.data!;
  }
}

// ============================================================================
// 导出统一API对象
// ============================================================================

export const api = {
  ...authAPI,
  ...tradingAPI,
  ...marketAPI,
  ...adminAPI,
  ...competitionAPI,
};

export default api;
