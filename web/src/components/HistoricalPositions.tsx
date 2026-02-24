/**
 * 历史仓位组件
 * 显示交易员的历史仓位记录（已平仓）
 */

import React, { useState } from 'react';
import useSWR from 'swr';
import { format } from 'date-fns';
import { useLanguage } from '../contexts/LanguageContext';
import { tradingAPI } from '../lib/api';
import type { HistoricalPosition } from '../types';

interface HistoricalPositionsProps {
  traderId: string;
}

export default function HistoricalPositions({ traderId }: HistoricalPositionsProps) {
  const { t } = useLanguage();
  const [timeRange, setTimeRange] = useState<string>('30d');

  const { data: trades, isLoading, error } = useSWR<HistoricalPosition[]>(
    `trades-history-${traderId}-${timeRange}`,
    () => tradingAPI.getHistoricalPositions(traderId, timeRange),
    {
      refreshInterval: 0,  // 历史数据不需要自动刷新
      revalidateOnFocus: false,
      keepPreviousData: true,
    }
  );

  if (isLoading && !trades) {
    return (
      <div className="glass-card p-6 text-center">
        <div className="spinner"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-card p-6 text-center text-red">
        数据加载失败，请稍后重试
      </div>
    );
  }

  if (!trades || trades.length === 0) {
    return (
      <div className="glass-card p-8 text-center text-binance-muted">
        暂无历史仓位记录
      </div>
    );
  }

  return (
    <div className="glass-card p-6">
      {/* 标题和时间筛选器 */}
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">历史仓位</h3>
        <TimeFilter value={timeRange} onChange={setTimeRange} />
      </div>

      {/* 历史仓位表格 */}
      <HistoricalPositionsTable trades={trades} />
    </div>
  );
}

/**
 * 时间筛选器组件
 */
function TimeFilter({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const filters = [
    { label: '最近7天', value: '7d' },
    { label: '最近30天', value: '30d' },
    { label: '全部历史', value: 'all' },
  ];

  return (
    <div className="flex gap-2">
      {filters.map((filter) => (
        <button
          key={filter.value}
          onClick={() => onChange(filter.value)}
          className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
            value === filter.value
              ? 'bg-blue-500/30 text-blue-300 border border-blue-500/50'
              : 'bg-gray-700/30 text-gray-400 border border-gray-600/50 hover:bg-gray-600/30'
          }`}
        >
          {filter.label}
        </button>
      ))}
    </div>
  );
}

/**
 * 历史仓位表格组件
 */
function HistoricalPositionsTable({ trades }: { trades: HistoricalPosition[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="historical-table w-full">
        <thead>
          <tr>
            <th>交易对</th>
            <th className="text-center">方向</th>
            <th className="text-right">数量</th>
            <th className="text-right">杠杆</th>
            <th className="text-right">开仓价格</th>
            <th className="text-right">平仓价格</th>
            <th>开仓时间</th>
            <th>平仓时间</th>
            <th className="text-right">盈亏金额</th>
            <th className="text-right">盈亏%</th>
            <th className="text-right">手续费</th>
          </tr>
        </thead>
        <tbody>
          {trades.map((trade) => (
            <tr key={trade.id}>
              {/* 交易对 */}
              <td className="font-medium">{trade.symbol}</td>

              {/* 方向 */}
              <td className="text-center">
                <span
                  className={`px-2 py-1 rounded text-xs font-medium ${
                    trade.side === 'long' || trade.side === 'LONG'
                      ? 'bg-green/20 text-green'
                      : 'bg-red/20 text-red'
                  }`}
                >
                  {trade.side === 'long' || trade.side === 'LONG' ? 'LONG' : 'SHORT'}
                </span>
              </td>

              {/* 数量 */}
              <td className="text-right font-mono">{trade.quantity.toFixed(3)}</td>

              {/* 杠杆 */}
              <td className="text-right font-mono">{trade.leverage}x</td>

              {/* 开仓价格 */}
              <td className="text-right font-mono">${trade.entry_price.toFixed(2)}</td>

              {/* 平仓价格 */}
              <td className="text-right font-mono">${trade.exit_price.toFixed(2)}</td>

              {/* 开仓时间 */}
              <td className="text-sm">{format(new Date(trade.entry_time), 'yyyy-MM-dd HH:mm')}</td>

              {/* 平仓时间 */}
              <td className="text-sm">{format(new Date(trade.exit_time), 'yyyy-MM-dd HH:mm')}</td>

              {/* 盈亏金额 */}
              <td
                className={`text-right font-mono ${trade.pnl >= 0 ? 'text-green' : 'text-red'}`}
              >
                {trade.pnl >= 0 ? '+' : ''}${trade.pnl.toFixed(2)}
              </td>

              {/* 盈亏% */}
              <td className={`text-right font-mono ${trade.pnl >= 0 ? 'text-green' : 'text-red'}`}>
                {trade.pnl_pct !== null && trade.pnl_pct !== undefined
                  ? `${trade.pnl_pct >= 0 ? '+' : ''}${trade.pnl_pct.toFixed(2)}%`
                  : '-'}
              </td>

              {/* 手续费 */}
              <td className="text-right font-mono text-binance-muted">
                -${trade.commission.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
