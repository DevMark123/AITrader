/**
 * AI竞赛页面
 * 显示AI交易员竞赛排行榜和对比数据
 */

import React from 'react';
import useSWR from 'swr';
import { useLanguage } from '../contexts/LanguageContext';
import { useAuth } from '../contexts/AuthContext';
import { tradingAPI } from '../lib/api';
import type { TraderInfo } from '../types';

export default function CompetitionPage() {
  const { t } = useLanguage();
  const { user } = useAuth();

  // 获取当前用户的交易员数据
  const { data: traders, error, isLoading } = useSWR<TraderInfo[]>(
    user ? `traders-${user.id}` : null,
    tradingAPI.getTraders,
    {
      refreshInterval: 5000, // 每5秒刷新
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
    return (
      <div className="glass-card p-8">
        <div className="text-center text-binance-muted">
          <p className="text-lg mb-2">{t('noDataAvailable')}</p>
          <p className="text-sm">{t('noTradersYet')}</p>
        </div>
      </div>
    );
  }

  // 排序：按收益率排序
  const leaderboard = [...traders].sort((a, b) => b.total_pnl_pct - a.total_pnl_pct);

  return (
    <div className="space-y-6">
      {/* 页面标题和用户信息 */}
      <div className="glass-card p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-2xl font-bold">{t('competition')}</h2>
            {user && (
              <p className="text-sm text-binance-muted mt-2">
                📧 {user.email} | 🆔 {user.id.substring(0, 8)}...
              </p>
            )}
          </div>
          <div className="glass-card px-4 py-2 bg-binance-yellow/10">
            <div className="text-sm text-binance-yellow font-medium">
              {t('totalTraders')}: {traders.length}
            </div>
          </div>
        </div>
      </div>

      {/* 排行榜 */}
      <div className="glass-card overflow-hidden">
        <div className="p-6 border-b border-glass">
          <h3 className="text-lg font-semibold">{t('leaderboard')}</h3>
        </div>

        {/* 表格 */}
        <div className="overflow-x-auto p-4">
          <table className="glass-table w-full">
            <thead>
              <tr>
                <th>{t('rank')}</th>
                <th>{t('trader')}</th>
                <th>{t('aiProvider')}</th>
                <th className="text-right">{t('totalEquity')}</th>
                <th className="text-right">{t('returnPct')}</th>
                <th className="text-right">{t('totalTrades')}</th>
                <th className="text-center">{t('status')}</th>
              </tr>
            </thead>
            <tbody>
              {leaderboard.map((trader, index) => {
                // 安全地获取数值，使用默认值避免 undefined 错误
                const equity = trader.account_equity ?? 0;
                const pnlPct = trader.total_pnl_pct ?? 0;
                const cycleCount = trader.cycle_count ?? 0;

                return (
                  <tr key={trader.trader_id}>
                    <td className="font-mono">
                      {index === 0 && <span className="text-binance-yellow mr-1">🏆</span>}
                      {index + 1}
                    </td>
                    <td className="font-medium">{trader.name || trader.trader_id}</td>
                    <td className="text-sm text-binance-muted">{trader.ai_provider || 'N/A'}</td>
                    <td className="text-right font-mono">
                      ${equity.toFixed(2)}
                    </td>
                    <td className={`text-right font-mono ${pnlPct >= 0 ? 'text-green' : 'text-red'}`}>
                      {pnlPct >= 0 ? '+' : ''}{pnlPct.toFixed(2)}%
                    </td>
                    <td className="text-right font-mono">{cycleCount}</td>
                    <td className="text-center">
                      <span className={`status-dot ${trader.is_running ? 'running' : 'stopped'}`}></span>
                      <span className="text-xs text-binance-muted ml-2">
                        {trader.is_running ? t('isRunning') : t('isStopped')}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
