/**
 * 交易面板页面
 * 手动控制交易员和查看实时状�?
 */

import { useState } from 'react';
import useSWR from 'swr';
import { useLanguage } from '../contexts/LanguageContext';
import { tradingAPI } from '../lib/api';
import type { Position, SystemStatus, TraderInfo } from '../types';

export default function TradingPanelPage() {
  const { t } = useLanguage();
  const [selectedTraderId, setSelectedTraderId] = useState<string | null>(null);
  const [isExecuting, setIsExecuting] = useState(false);

  // 获取所有交易员
  const { data: traders, mutate: mutateTraders } = useSWR<TraderInfo[]>(
    'traders',
    tradingAPI.getTraders,
    {
      refreshInterval: 10000,  // 10秒轮�?减少API调用频率
    }
  );

  if (!traders || traders.length === 0) {
    return <div className="text-center text-binance-muted">{t('loading')}</div>;
  }

  const selectedTrader = traders.find(t => t.trader_id === selectedTraderId) || traders[0];

  return (
    <div className="space-y-6">
      {/* 页面标题 */}
      <h2 className="text-2xl font-bold">{t('navTrading')}</h2>

      {/* 交易员选择�?*/}
      <div className="glass-card p-6">
        <label className="block text-sm font-medium mb-2">{t('selectTrader')}</label>
        <select
          value={selectedTrader?.trader_id || ''}
          onChange={(e) => setSelectedTraderId(e.target.value)}
          className="glass-input w-full"
        >
          {traders.map((trader) => (
            <option key={trader.trader_id} value={trader.trader_id}>
              {trader.name || trader.trader_id} ({trader.ai_provider})
            </option>
          ))}
        </select>
      </div>

      {/* 选中的交易员控制面板 */}
      {selectedTrader && (
        <>
          {/* 控制按钮 */}
          <div className="glass-card p-6">
            <h3 className="text-lg font-semibold mb-4">{t('status')}</h3>
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-3">
                <span className={`status-dot ${selectedTrader.is_running ? 'running' : 'stopped'}`}></span>
                <span className="text-sm">
                  {selectedTrader.is_running ? t('isRunning') : t('isStopped')}
                </span>
              </div>

              <div className="flex space-x-3">
                {selectedTrader.is_running ? (
                  <button
                    onClick={async () => {
                      await tradingAPI.stopTrader(selectedTrader.trader_id);
                      mutateTraders();
                    }}
                    className="btn-glass-danger">
                    {t('stopTrader')}
                  </button>
                ) : (
                  <button
                    onClick={async () => {
                      await tradingAPI.startTrader(selectedTrader.trader_id);
                      mutateTraders();
                    }}
                    className="btn-glass-success">
                    {t('startTrader')}
                  </button>
                )}

                <button
                  onClick={async () => {
                    setIsExecuting(true);
                    try {
                      await tradingAPI.executeCycle(selectedTrader.trader_id);
                      mutateTraders();
                    } finally {
                      setIsExecuting(false);
                    }
                  }}
                  disabled={isExecuting}
                  className="btn-glass-primary">
                  {isExecuting ? t('loading') : t('executeCycle')}
                </button>
              </div>
            </div>
          </div>

          {/* 实时状�?*/}
          <TraderStatus traderId={selectedTrader.trader_id} />

          {/* 当前持仓 */}
          <TraderPositions traderId={selectedTrader.trader_id} />

          {/* AI决策日志 */}
          <TraderDecisions traderId={selectedTrader.trader_id} />
        </>
      )}
    </div>
  );
}

/**
 * 交易员状态组�?
 */
function TraderStatus({ traderId }: { traderId: string }) {
  const { t } = useLanguage();
  const { data: status, isLoading } = useSWR<SystemStatus>(
    `status-${traderId}`,
    () => tradingAPI.getStatus(traderId),
    {
      refreshInterval: 10000,  // 10秒轮�?减少API调用频率(�?秒降�?
    }
  );

  if (isLoading) {
    return <div className="glass-card p-6 text-center">{t('loading')}</div>;
  }

  if (!status) {
    return null;
  }

  // 安全地获�?account_state，提供默认�?
  const accountState = status.account_state ?? {
    total_equity: 0,
    available_balance: 0,
    margin_used: 0,
    unrealized_pnl: 0,
    position_count: 0,
    timestamp: new Date().toISOString()
  };

  // 计算缓存剩余时间
  const getCacheStatus = () => {
    if (!status.cache_expires_at || status.cached === false) {
      return { isCached: false, remainingSeconds: 0, text: '实时', color: 'text-green' };
    }

    const expiresAt = new Date(status.cache_expires_at).getTime();
    const now = Date.now();
    const remainingMs = expiresAt - now;
    const remainingSeconds = Math.max(0, Math.floor(remainingMs / 1000));

    if (remainingSeconds <= 0) {
      return { isCached: false, remainingSeconds: 0, text: '即将刷新', color: 'text-yellow' };
    }

    const minutes = Math.floor(remainingSeconds / 60);
    const seconds = remainingSeconds % 60;

    if (minutes > 0) {
      return {
        isCached: true,
        remainingSeconds,
        text: `缓存 (${minutes}分${seconds}秒后刷新)`,
        color: remainingSeconds < 30 ? 'text-yellow' : 'text-binance-muted'
      };
    } else {
      return {
        isCached: true,
        remainingSeconds,
        text: `缓存 (${seconds}秒后刷新)`,
        color: remainingSeconds < 30 ? 'text-yellow' : 'text-binance-muted'
      };
    }
  };

  const cacheStatus = getCacheStatus();

  return (
    <div className="glass-card p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">{t('accountEquity')}</h3>
        <div className="flex items-center gap-2 text-xs">
          <span className={`px-2 py-1 rounded ${cacheStatus.isCached ? 'bg-binance-muted/20' : 'bg-green/20'} ${cacheStatus.isCached ? 'text-binance-muted' : 'text-green'} font-medium`}>
            {cacheStatus.text}
          </span>
          {status.cache_ttl_seconds && (
            <span className="text-gray-500">
              TTL: {status.cache_ttl_seconds}秒
            </span>
          )}
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <div className="text-sm text-binance-muted mb-1">{t('totalEquity')}</div>
          <div className="text-xl font-bold font-mono">
            ${accountState.total_equity.toFixed(2)}
          </div>
        </div>

        <div>
          <div className="text-sm text-binance-muted mb-1">{t('availableBalance')}</div>
          <div className="text-xl font-bold font-mono text-green">
            ${accountState.available_balance.toFixed(2)}
          </div>
        </div>

        <div>
          <div className="text-sm text-binance-muted mb-1">{t('accountMarginUsed')}</div>
          <div className="text-xl font-bold font-mono text-yellow">
            ${accountState.margin_used.toFixed(2)}
          </div>
        </div>

        <div>
          <div className="text-sm text-binance-muted mb-1">{t('unrealizedPnl')}</div>
          <div className={`text-xl font-bold font-mono ${accountState.unrealized_pnl >= 0 ? 'text-green' : 'text-red'}`}>
            {accountState.unrealized_pnl >= 0 ? '+' : ''}${accountState.unrealized_pnl.toFixed(2)}
          </div>
        </div>

        <div>
          <div className="text-sm text-binance-muted mb-1">{t('positionCount')}</div>
          <div className="text-xl font-bold font-mono">
            {accountState.position_count}
          </div>
        </div>

        <div>
          <div className="text-sm text-binance-muted mb-1">{t('lastUpdate')}</div>
          <div className="text-sm font-mono">
            {new Date(accountState.timestamp ?? Date.now()).toLocaleString('zh-CN', {
              year: 'numeric',
              month: '2-digit',
              day: '2-digit',
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
              hour12: false
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

/**
 * 交易员持仓组�?
 */
function TraderPositions({ traderId }: { traderId: string }) {
  const { t } = useLanguage();
  const { data: positions, isLoading } = useSWR<Position[]>(
    `positions-${traderId}`,
    () => tradingAPI.getPositions(traderId),
    {
      refreshInterval: 10000,  // 10秒轮�?减少API调用频率
    }
  );

  if (isLoading) {
    return <div className="glass-card p-6 text-center">{t('loading')}</div>;
  }

  if (!positions || positions.length === 0) {
    return (
      <div className="glass-card p-8 text-center text-binance-muted">
        {t('noPositions')}
      </div>
    );
  }

  return (
    <div className="glass-card p-6">
      <h3 className="text-lg font-semibold mb-4">{t('positions')}</h3>
      <div className="overflow-x-auto -mx-2">
        <table className="glass-table w-full">
          <thead>
            <tr>
              <th>{t('symbol')}</th>
              <th>{t('side')}</th>
              <th className="text-right">{t('quantity')}</th>
              <th className="text-right">{t('entryPrice')}</th>
              <th className="text-right">{t('markPrice')}</th>
              <th className="text-right">{t('leverage')}</th>
              <th className="text-right">{t('profitAmount')}</th>
              <th className="text-right">{t('profitMargin')}</th>
              <th className="text-right">{t('positionMarginUsed')}</th>
              <th className="text-right">{t('liquidationPrice')}</th>
              <th className="text-center">{t('stopLoss')}</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((position, idx) => {
              // 安全地获取数�?
              const symbol = position.symbol || 'N/A';
              const side = position.side || 'long';
              const quantity = position.quantity ?? 0;
              const entryPrice = position.entry_price ?? 0;
              const markPrice = position.mark_price ?? 0;
              const leverage = position.leverage ?? 1;
              const unrealizedPnl = position.unrealized_pnl ?? 0;
              const unrealizedPnlPct = position.unrealized_pnl_pct ?? 0;
              const marginUsed = position.margin_used ?? 0;
              const liquidationPrice = position.liquidation_price ?? 0;

              // 使用后端计算的盈亏额和止�?止损价格
              const profitAmount = position.profit_amount ?? 0;
              const takeProfitPrice = position.take_profit_price ?? 0;
              const stopLossPrice = position.stop_loss_price ?? 0;

              return (
                <tr key={idx}>
                  <td className="font-medium">{symbol}</td>
                  <td>
                    <span className={`px-2 py-1 rounded text-xs font-medium ${side === 'LONG' ? 'bg-green/20 text-green' : 'bg-red/20 text-red'
                      }`}>
                      {side === 'LONG' ? t('long') : t('short')}
                    </span>
                  </td>
                  <td className="text-right font-mono">{quantity.toFixed(4)}</td>
                  <td className="text-right font-mono">${entryPrice.toFixed(2)}</td>
                  <td className="text-right font-mono">${markPrice.toFixed(2)}</td>
                  <td className="text-right font-mono">{leverage}x</td>
                  <td className={`text-right font-mono ${unrealizedPnl >= 0 ? 'text-green' : 'text-red'}`}>
                    {profitAmount >= 0 ? '+' : ''}${profitAmount.toFixed(2)}
                  </td>
                  <td className={`text-right font-mono ${unrealizedPnl >= 0 ? 'text-green' : 'text-red'}`}>
                    {unrealizedPnlPct >= 0 ? '+' : ''}{unrealizedPnlPct.toFixed(2)}%
                  </td>
                  <td className="text-right font-mono">${marginUsed.toFixed(2)}</td>
                  <td className="text-right font-mono text-red">${liquidationPrice.toFixed(2)}</td>
                  <td className="text-center">
                    <div className="flex flex-col items-center gap-1 text-xs">
                      {takeProfitPrice > 0 && (
                        <div className="text-green">
                          TP: ${takeProfitPrice.toFixed(2)}
                        </div>
                      )}
                      {stopLossPrice > 0 && (
                        <div className="text-red">
                          SL: ${stopLossPrice.toFixed(2)}
                        </div>
                      )}
                      {takeProfitPrice === 0 && stopLossPrice === 0 && (
                        <div className="text-gray-500">--</div>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/**
 * 交易员决策日志组�?
 */
function TraderDecisions({ traderId }: { traderId: string }) {
  const { t } = useLanguage();
  const { data: decisions, isLoading } = useSWR<any[]>(
    `decisions-${traderId}`,
    () => tradingAPI.getLatestDecisions(traderId, 20),
    {
      refreshInterval: 10000,  // 10秒轮�?减少API调用频率
    }
  );

  if (isLoading) {
    return <div className="glass-card p-6 text-center">{t('loading')}</div>;
  }

  if (!decisions || decisions.length === 0) {
    return (
      <div className="glass-card p-6">
        <h3 className="text-lg font-semibold mb-4">AI决策日志</h3>
        <div className="text-center text-binance-muted py-8">
          <p>暂无决策记录</p>
          <p className="text-sm mt-2">启动交易员后,AI决策将在此显示</p>
        </div>
      </div>
    );
  }

  return (
    <div className="glass-card p-6">
      <h3 className="text-lg font-semibold mb-4">AI决策日志</h3>
      <div className="space-y-4 max-h-96 overflow-y-auto">
        {decisions.map((decision, idx) => (
          <div key={idx} className="border border-gray-700 rounded-lg p-4 bg-gray-800">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-mono text-binance-muted">
                周期 #{decision.cycle_number || idx + 1}
              </span>
              <span className="text-xs text-gray-500">
                {new Date(decision.timestamp || Date.now()).toLocaleString()}
              </span>
            </div>

            {/* 决策列表 */}
            {decision.decisions && decision.decisions.length > 0 ? (
              <div className="space-y-2">
                {decision.decisions.map((d: any, dIdx: number) => (
                  <div key={dIdx} className="flex items-start space-x-3">
                    <div className={`flex-shrink-0 w-20 text-center py-1 px-2 rounded text-xs font-medium ${d.action === 'open_long' || d.action === 'buy' ? 'bg-green-900 text-green-300' :
                        d.action === 'open_short' || d.action === 'sell' ? 'bg-red-900 text-red-300' :
                          'bg-gray-700 text-gray-300'
                      }`}>
                      {d.symbol || 'N/A'}
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center space-x-2">
                        <span className={`text-sm font-medium ${d.action === 'open_long' || d.action === 'buy' ? 'text-green' :
                            d.action === 'open_short' || d.action === 'sell' ? 'text-red' :
                              'text-yellow'
                          }`}>
                          {d.action === 'open_long' ? '做多' :
                            d.action === 'open_short' ? '做空' :
                              d.action === 'close_long' ? '平多' :
                                d.action === 'close_short' ? '平空' :
                                  d.action === 'wait' ? '观望' : d.action}
                        </span>
                        {d.confidence && (
                          <span className="text-xs text-binance-muted">
                            置信度: {(d.confidence * 100).toFixed(0)}%
                          </span>
                        )}
                      </div>
                      {d.reason && (
                        <p className="text-sm text-binance-muted mt-1">{d.reason}</p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-binance-muted">无具体决策</p>
            )}

            {/* 原始响应（可展开查看）*/}
            {decision.raw_response && (
              <details className="mt-3">
                <summary className="text-xs text-gray-500 cursor-pointer hover:text-gray-300">
                  查看AI完整响应
                </summary>
                <pre className="mt-2 text-xs text-binance-muted bg-gray-900 p-2 rounded overflow-x-auto">
                  {decision.raw_response}
                </pre>
              </details>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}


