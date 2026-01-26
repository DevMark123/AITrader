/**
 * AI交易员页面
 * 显示所有AI交易员列表和详细状态
 */

import React, { useState } from 'react';
import useSWR from 'swr';
import { useLanguage } from '../contexts/LanguageContext';
import { useAuth } from '../contexts/AuthContext';
import { tradingAPI } from '../lib/api';
import type { TraderInfo, Position } from '../types';
import EquityChart from '../components/EquityChart';

export default function AITradersPage() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [selectedTraderId, setSelectedTraderId] = useState<string | null>(null);

  // 获取当前用户的交易员
  const { data: traders, error, isLoading } = useSWR<TraderInfo[]>(
    user ? `traders-${user.id}` : null,
    tradingAPI.getTraders,
    {
      refreshInterval: 10000,  // 10秒轮询,减少API调用频率
    }
  );

  if (isLoading) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="spinner"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-card p-6">
        <div className="text-center text-red">
          {t('error')}: {error.message}
        </div>
      </div>
    );
  }

  if (!traders || traders.length === 0) {
    return <div className="glass-card p-8 text-center text-binance-muted">{t('loading')}</div>;
  }

  const selectedTrader = traders.find(t => t.trader_id === selectedTraderId) || traders[0];

  // 安全地获取数值，使用默认值
  const accountEquity = selectedTrader?.account_equity ?? 0;
  const totalPnl = selectedTrader?.total_pnl ?? 0;
  const totalPnlPct = selectedTrader?.total_pnl_pct ?? 0;

  return (
    <div className="space-y-6">
      {/* 页面标题和用户信息 */}
      <div className="glass-card p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-2xl font-bold">{t('traders')}</h2>
            {user && (
              <p className="text-sm text-binance-muted mt-2">
                📧 {user.email} | 🆔 {user.id.substring(0, 8)}...
              </p>
            )}
          </div>
        </div>
      </div>

      {/* 交易员选择器 */}
      <div className="glass-card p-6">
        <label className="block text-sm font-medium mb-3 text-binance-text">{t('selectTrader')}</label>
        <select
          value={selectedTrader?.trader_id || ''}
          onChange={(e) => setSelectedTraderId(e.target.value)}
          className="glass-input w-full"
        >
          {traders.map((trader) => (
            <option key={trader.trader_id} value={trader.trader_id}>
              {trader.name || trader.trader_id} ({trader.ai_provider || 'N/A'})
            </option>
          ))}
        </select>
      </div>

      {/* 选中的交易员详情 */}
      {selectedTrader && (
        <>
          {/* 基本信息 */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="glass-card p-6">
              <div className="text-sm text-binance-muted mb-2">{t('totalEquity')}</div>
              <div className="text-2xl font-bold font-mono">
                ${accountEquity.toFixed(2)}
              </div>
            </div>

            <div className="glass-card p-6">
              <div className="text-sm text-binance-muted mb-2">{t('totalPnl')}</div>
              <div className={`text-2xl font-bold font-mono ${totalPnl >= 0 ? 'text-green' : 'text-red'}`}>
                {totalPnl >= 0 ? '+' : ''}${totalPnl.toFixed(2)}
              </div>
            </div>

            <div className="glass-card p-6">
              <div className="text-sm text-binance-muted mb-2">{t('totalPnlPct')}</div>
              <div className={`text-2xl font-bold font-mono ${totalPnlPct >= 0 ? 'text-green' : 'text-red'}`}>
                {totalPnlPct >= 0 ? '+' : ''}{totalPnlPct.toFixed(2)}%
              </div>
            </div>
          </div>

          {/* 收益曲线 */}
          <TraderEquityChart traderId={selectedTrader.trader_id} initialBalance={selectedTrader.initial_balance || 10000} />

          {/* 持仓信息 */}
          <TraderPositions traderId={selectedTrader.trader_id} />
        </>
      )}
    </div>
  );
}

/**
 * 交易员收益曲线组件
 */
function TraderEquityChart({ traderId, initialBalance }: { traderId: string; initialBalance: number }) {
  const { t } = useLanguage();

  return (
    <div className="glass-card p-6 overflow-hidden">
      <h3 className="text-lg font-semibold mb-4">{t('pnlChart')}</h3>
      <div className="-mx-2">
        <EquityChart traderId={traderId} initialBalance={initialBalance} />
      </div>
    </div>
  );
}

/**
 * 交易员持仓组件
 */
function TraderPositions({ traderId }: { traderId: string }) {
  const { t } = useLanguage();
  const { data: positions, isLoading, error } = useSWR<Position[]>(
    `positions-${traderId}`,
    () => tradingAPI.getPositions(traderId),
    {
      refreshInterval: 10000,  // 10秒轮询,减少API调用频率
      // 保持之前的数据，即使新的请求失败
      keepPreviousData: true,
      // 失败时不重试（避免频繁重试）
      onErrorRetry: (error, key, config, revalidate, { retryCount }) => {
        // 只在第一次失败时记录日志，后续不重试
        if (retryCount === 0) {
          console.error('持仓数据获取失败，保持之前的数据:', error);
        }
        // 不自动重试，等待下一个刷新间隔
      },
    }
  );

  if (isLoading && !positions) {
    return <div className="glass-card p-6 text-center">{t('loading')}</div>;
  }

  if (error) {
    // 网络错误时，如果有之前的数据就显示，否则显示错误信息
    if (positions && positions.length > 0) {
      return (
        <div className="glass-card p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold">{t('positions')}</h3>
            <span className="text-xs text-binance-yellow">网络连接不稳定,显示缓存数据</span>
          </div>
          <div className="-mx-2">
            <PositionTable positions={positions} t={t} />
          </div>
        </div>
      );
    }
    return (
      <div className="glass-card p-6 text-center text-binance-muted">
        网络连接失败,请稍后刷新
      </div>
    );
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
      <div className="-mx-2">
        <PositionTable positions={positions} t={t} />
      </div>
    </div>
  );
}

/**
 * 持仓表格组件
 */
function PositionTable({ positions, t }: { positions: Position[], t: any }) {
  return (
    <div className="overflow-x-auto">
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
            <th className="text-right">{t('marginUsed')}</th>
            <th className="text-right">{t('liquidationPrice')}</th>
            <th className="text-center">{t('stopLoss')}</th>
          </tr>
        </thead>
        <tbody>
          {positions.map((position, idx) => {
            // 安全地获取数值
            const quantity = position.quantity ?? 0;
            const entryPrice = position.entry_price ?? 0;
            const markPrice = position.mark_price ?? 0;
            const leverage = position.leverage ?? 1;
            const unrealizedPnl = position.unrealized_pnl ?? 0;
            const unrealizedPnlPct = position.unrealized_pnl_pct ?? 0;
            const marginUsed = position.margin_used ?? 0;
            const liquidationPrice = position.liquidation_price ?? 0;

            // 使用后端计算的盈亏额和止盈/止损价格
            const profitAmount = position.profit_amount ?? 0;
            const takeProfitPrice = position.take_profit_price ?? 0;
            const stopLossPrice = position.stop_loss_price ?? 0;

            return (
              <tr key={idx}>
                <td className="font-medium">{position.symbol || 'N/A'}</td>
                <td>
                  <span className={`px-2 py-1 rounded text-xs font-medium ${
                    position.side === 'LONG' ? 'bg-green/20 text-green' : 'bg-red/20 text-red'
                  }`}>
                    {position.side === 'LONG' ? t('long') : t('short')}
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
                      <div className="text-binance-muted">--</div>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

