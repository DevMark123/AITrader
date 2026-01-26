/**
 * 收益曲线图表组件
 * 显示交易员的收益(盈亏)变化历史
 */

import React, { useEffect, useState } from 'react';
import useSWR from 'swr';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { tradingAPI } from '../lib/api';
import type { EquityHistoryPoint } from '../types';

interface EquityChartProps {
  traderId: string;
  showPercent?: boolean;
  initialBalance?: number; // 添加初始本金参数
}

export default function EquityChart({ traderId, showPercent = false, initialBalance = 10000 }: EquityChartProps) {
  const [displayMode, setDisplayMode] = useState<'usd' | 'percent'>('usd');

  // 获取收益历史数据
  const { data: history, isLoading } = useSWR<EquityHistoryPoint[]>(
    `equity-history-${traderId}`,
    () => tradingAPI.getEquityHistory(traderId),
    {
      refreshInterval: 30000, // 30秒刷新
    }
  );

  if (isLoading) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="spinner"></div>
      </div>
    );
  }

  if (!history || history.length === 0) {
    return <div className="text-center text-gray-400">暂无数据</div>;
  }

  // 获取最新的收益值(用于显示当前收益)
  const latestPnL = history[history.length - 1]?.equity || 0;
  const latestPnLPct = (latestPnL / initialBalance) * 100;

  // 格式化数据 - 现在显示收益而不是权益
  const chartData = history.map((point) => {
    if (displayMode === 'percent') {
      // 收益率 = (当前收益 / 初始本金) * 100
      return {
        time: new Date(point.timestamp).toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit' }),
        value: (point.equity / initialBalance) * 100,
      };
    }
    // 显示收益金额
    return {
      time: new Date(point.timestamp).toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit' }),
      value: point.equity,
    };
  });

  // 找出最高点和最低点
  const maxValue = Math.max(...chartData.map(d => d.value));
  const minValue = Math.min(...chartData.map(d => d.value));

  // 确保Y轴范围包含0,这样收益曲线更直观
  const yMin = Math.min(minValue, 0);
  const yMax = Math.max(maxValue, 0);
  // 添加5%的边距
  const yRange = yMax - yMin;
  const yPadding = yRange === 0 ? 100 : yRange * 0.05;

  return (
    <div className="space-y-4">
      {/* 工具栏 */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-4">
          <button
            onClick={() => setDisplayMode('usd')}
            className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
              displayMode === 'usd'
                ? 'bg-binance-yellow text-binance-bg'
                : 'bg-binance-border text-gray-400 hover:text-gray-200'
            }`}
          >
            显示收益($)
          </button>
          <button
            onClick={() => setDisplayMode('percent')}
            className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
              displayMode === 'percent'
                ? 'bg-binance-yellow text-binance-bg'
                : 'bg-binance-border text-gray-400 hover:text-gray-200'
            }`}
          >
            显示收益率(%)
          </button>
        </div>

        <div className="text-sm text-gray-400">
          {displayMode === 'usd' ? (
            <>
              当前收益:{' '}
              <span className={`font-mono ${latestPnL >= 0 ? 'text-green' : 'text-red'}`}>
                {latestPnL >= 0 ? '+' : ''}
                ${latestPnL.toFixed(2)}
              </span>
            </>
          ) : (
            <>
              当前收益率:{' '}
              <span className={`font-mono ${latestPnLPct >= 0 ? 'text-green' : 'text-red'}`}>
                {latestPnLPct >= 0 ? '+' : ''}
                {latestPnLPct.toFixed(2)}%
              </span>
            </>
          )}
        </div>
      </div>

      {/* 图表 */}
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="#2B3139" />
          <XAxis
            dataKey="time"
            stroke="#848E9C"
            tick={{ fill: '#848E9C', fontSize: 12 }}
          />
          <YAxis
            stroke="#848E9C"
            tick={{ fill: '#848E9C', fontSize: 12 }}
            domain={[yMin - yPadding, yMax + yPadding]}
            tickFormatter={(value) => {
              if (displayMode === 'percent') {
                return `${value.toFixed(1)}%`;
              }
              return `$${value.toFixed(0)}`;
            }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1E2329',
              border: '1px solid #2B3139',
              borderRadius: '8px',
              color: '#EAECEF',
            }}
            formatter={(value: number) => {
              if (displayMode === 'percent') {
                return [`${value.toFixed(2)}%`, '收益率'];
              }
              return [`$${value.toFixed(2)}`, '收益'];
            }}
            labelStyle={{ color: '#848E9C' }}
          />
          <Legend
            wrapperStyle={{ color: '#848E9C' }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#F0B90B"
            strokeWidth={2}
            dot={false}
            name={displayMode === 'usd' ? '收益($)' : '收益率(%)'}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
