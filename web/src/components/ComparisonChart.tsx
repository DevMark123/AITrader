/**
 * 对比图表组件
 * 对比两个交易员的权益曲线
 */

import React, { useMemo } from 'react';
import useSWR from 'swr';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { tradingAPI } from '../lib/api';
import type { EquityHistoryPoint } from '../types';
import { getTraderColor } from '../lib/traderColors';

interface ComparisonChartProps {
  trader1Id: string;
  trader2Id: string;
}

export default function ComparisonChart({ trader1Id, trader2Id }: ComparisonChartProps) {
  // 获取两个交易员的权益历史
  const { data: history1, isLoading: loading1 } = useSWR<EquityHistoryPoint[]>(
    `equity-history-${trader1Id}`,
    () => tradingAPI.getEquityHistory(trader1Id)
  );

  const { data: history2, isLoading: loading2 } = useSWR<EquityHistoryPoint[]>(
    `equity-history-${trader2Id}`,
    () => tradingAPI.getEquityHistory(trader2Id)
  );

  if (loading1 || loading2) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="spinner"></div>
      </div>
    );
  }

  if (!history1 || !history2 || history1.length === 0 || history2.length === 0) {
    return <div className="text-center text-gray-400">暂无对比数据</div>;
  }

  // 合并并格式化数据
  const chartData = useMemo(() => {
    const initialEquity1 = history1[0]?.equity || 10000;
    const initialEquity2 = history2[0]?.equity || 10000;

    // 创建时间点映射
    const map1 = new Map(history1.map(p => [p.timestamp, (p.equity - initialEquity1) / initialEquity1 * 100]));
    const map2 = new Map(history2.map(p => [p.timestamp, (p.equity - initialEquity2) / initialEquity2 * 100]));

    // 合并所有时间点
    const allTimestamps = Array.from(new Set([...history1, ...history2].map(p => p.timestamp))).sort();

    return allTimestamps.map(timestamp => ({
      time: new Date(timestamp).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
      trader1: map1.get(timestamp) ?? null,
      trader2: map2.get(timestamp) ?? null,
    }));
  }, [history1, history2]);

  const color1 = getTraderColor(trader1Id);
  const color2 = getTraderColor(trader2Id);

  // 计算收益率范围
  const allValues = chartData.flatMap(d => [d.trader1, d.trader2].filter(v => v !== null) as number[]);
  const minValue = Math.min(...allValues);
  const maxValue = Math.max(...allValues);

  return (
    <div className="space-y-4">
      {/* 图例说明 */}
      <div className="flex items-center justify-center space-x-8 text-sm">
        <div className="flex items-center space-x-2">
          <div
            className="w-4 h-1 rounded"
            style={{ backgroundColor: color1 }}
          ></div>
          <span className="text-gray-300">交易员 1</span>
        </div>
        <div className="flex items-center space-x-2">
          <div
            className="w-4 h-1 rounded"
            style={{ backgroundColor: color2 }}
          ></div>
          <span className="text-gray-300">交易员 2</span>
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
            domain={[minValue * 1.01, maxValue * 1.01]}
            tickFormatter={(value) => `${value.toFixed(1)}%`}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1E2329',
              border: '1px solid #2B3139',
              borderRadius: '8px',
              color: '#EAECEF',
            }}
            formatter={(value: number | null, name: string) => {
              if (value === null) return ['-', name];
              return [`${value.toFixed(2)}%`, name === 'trader1' ? '交易员 1' : '交易员 2'];
            }}
            labelStyle={{ color: '#848E9C' }}
          />
          <Legend
            wrapperStyle={{ color: '#848E9C' }}
          />
          <Line
            type="monotone"
            dataKey="trader1"
            stroke={color1}
            strokeWidth={2}
            dot={false}
            name="交易员 1"
            connectNulls={false}
          />
          <Line
            type="monotone"
            dataKey="trader2"
            stroke={color2}
            strokeWidth={2}
            dot={false}
            name="交易员 2"
            connectNulls={false}
          />
        </LineChart>
      </ResponsiveContainer>

      {/* 统计信息 */}
      <div className="grid grid-cols-2 gap-4 text-center text-sm">
        <div className="p-3 bg-binance-bg rounded">
          <div className="text-gray-400 mb-1">交易员 1 最终收益率</div>
          <div className={`text-lg font-bold ${chartData[chartData.length - 1].trader1! >= 0 ? 'text-green' : 'text-red'}`}>
            {chartData[chartData.length - 1].trader1! >= 0 ? '+' : ''}
            {chartData[chartData.length - 1].trader1?.toFixed(2)}%
          </div>
        </div>
        <div className="p-3 bg-binance-bg rounded">
          <div className="text-gray-400 mb-1">交易员 2 最终收益率</div>
          <div className={`text-lg font-bold ${chartData[chartData.length - 1].trader2! >= 0 ? 'text-green' : 'text-red'}`}>
            {chartData[chartData.length - 1].trader2! >= 0 ? '+' : ''}
            {chartData[chartData.length - 1].trader2?.toFixed(2)}%
          </div>
        </div>
      </div>
    </div>
  );
}
