/**
 * AI交易员页面
 * 显示所有AI交易员列表和详细状态
 */

import React, { useState } from 'react';
import useSWR from 'swr';
import { useLanguage } from '../contexts/LanguageContext';
import { useAuth } from '../contexts/AuthContext';
import { tradingAPI } from '../lib/api';
import type { TraderInfo } from '../types';
import EquityChart from '../components/EquityChart';
import HistoricalPositions from '../components/HistoricalPositions';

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

          {/* 历史仓位 */}
          <HistoricalPositions traderId={selectedTrader.trader_id} />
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

