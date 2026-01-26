"""性能分析器 - 计算交易性能指标。"""

from typing import List, Dict, Optional
from datetime import datetime
from dataclasses import dataclass
import statistics
import math

from app.utils.logger import logger


@dataclass
class Trade:
    """交易记录。"""
    symbol: str
    side: str  # long/short
    entry_price: float
    exit_price: Optional[float] = None
    entry_time: datetime = None
    exit_time: Optional[datetime] = None
    quantity: float = 0.0
    pnl: Optional[float] = None
    pnl_pct: Optional[float] = None
    leverage: int = 1


@dataclass
class PerformanceMetrics:
    """性能指标。"""
    total_trades: int  # 总交易次数
    winning_trades: int  # 盈利交易次数
    losing_trades: int  # 亏损交易次数
    win_rate: float  # 胜率 (0-1)
    total_pnl: float  # 总盈亏
    total_pnl_pct: float  # 总盈亏百分比
    avg_win: float  # 平均盈利
    avg_loss: float  # 平均亏损
    profit_factor: float  # 盈亏比 (总盈利/总亏损)
    max_drawdown: float  # 最大回撤
    max_drawdown_pct: float  # 最大回撤百分比
    sharpe_ratio: float  # 夏普比率
    avg_trade_duration_hours: float  # 平均交易时长(小时)
    expectancy: float  # 期望值
    calmar_ratio: float  # 卡玛比率


class PerformanceAnalyzer:
    """性能分析器 - 计算各种交易性能指标。"""

    def __init__(self):
        """初始化性能分析器。"""
        self.trades: List[Trade] = []
        logger.info("性能分析器初始化")

    def add_trade(self, trade: Trade):
        """添加交易记录。

        Args:
            trade: 交易记录
        """
        self.trades.append(trade)

    def calculate_metrics(
        self,
        trades: Optional[List[Trade]] = None,
        account_equity: float = 10000,
        risk_free_rate: float = 0.02
    ) -> PerformanceMetrics:
        """计算性能指标。

        Args:
            trades: 交易列表，不指定则使用内部交易列表
            account_equity: 账户净值
            risk_free_rate: 无风险利率（年化）

        Returns:
            性能指标
        """
        if trades is None:
            trades = self.trades

        # 过滤已完成的交易
        completed_trades = [t for t in trades if t.exit_price is not None]

        if not completed_trades:
            return self._empty_metrics()

        # 计算基础指标
        total_trades = len(completed_trades)
        winning_trades = [t for t in completed_trades if (t.pnl or 0) > 0]
        losing_trades = [t for t in completed_trades if (t.pnl or 0) < 0]

        win_count = len(winning_trades)
        loss_count = len(losing_trades)
        win_rate = win_count / total_trades if total_trades > 0 else 0

        total_pnl = sum(t.pnl or 0 for t in completed_trades)
        total_pnl_pct = sum(t.pnl_pct or 0 for t in completed_trades)

        avg_win = statistics.mean([t.pnl for t in winning_trades]) if winning_trades else 0
        avg_loss = statistics.mean([t.pnl for t in losing_trades]) if losing_trades else 0

        # 盈亏比
        total_wins = sum(t.pnl for t in winning_trades)
        total_losses = abs(sum(t.pnl for t in losing_trades))
        profit_factor = total_wins / total_losses if total_losses > 0 else float('inf')

        # 最大回撤
        max_drawdown, max_drawdown_pct = self._calculate_max_drawdown(completed_trades, account_equity)

        # 夏普比率
        sharpe_ratio = self._calculate_sharpe_ratio(completed_trades, account_equity, risk_free_rate)

        # 平均交易时长
        avg_duration = self._calculate_avg_duration(completed_trades)

        # 期望值
        expectancy = total_pnl / total_trades if total_trades > 0 else 0

        # 卡玛比率
        calmar_ratio = (total_pnl_pct / 100) / abs(max_drawdown_pct / 100) if max_drawdown_pct != 0 else 0

        return PerformanceMetrics(
            total_trades=total_trades,
            winning_trades=win_count,
            losing_trades=loss_count,
            win_rate=win_rate,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            max_drawdown=max_drawdown,
            max_drawdown_pct=max_drawdown_pct,
            sharpe_ratio=sharpe_ratio,
            avg_trade_duration_hours=avg_duration,
            expectancy=expectancy,
            calmar_ratio=calmar_ratio
        )

    def _empty_metrics(self) -> PerformanceMetrics:
        """返回空指标。"""
        return PerformanceMetrics(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0,
            total_pnl=0,
            total_pnl_pct=0,
            avg_win=0,
            avg_loss=0,
            profit_factor=0,
            max_drawdown=0,
            max_drawdown_pct=0,
            sharpe_ratio=0,
            avg_trade_duration_hours=0,
            expectancy=0,
            calmar_ratio=0
        )

    def _calculate_max_drawdown(
        self,
        trades: List[Trade],
        account_equity: float
    ) -> tuple[float, float]:
        """计算最大回撤。

        Args:
            trades: 交易列表
            account_equity: 账户净值

        Returns:
            (最大回撤金额, 最大回撤百分比)
        """
        if not trades:
            return 0, 0

        # 计算权益曲线
        equity_curve = [account_equity]
        running_equity = account_equity

        for trade in trades:
            if trade.pnl is not None:
                running_equity += trade.pnl
                equity_curve.append(running_equity)

        # 计算最大回撤
        peak = equity_curve[0]
        max_dd = 0
        max_dd_pct = 0

        for equity in equity_curve:
            if equity > peak:
                peak = equity

            drawdown = peak - equity
            drawdown_pct = (drawdown / peak) * 100 if peak > 0 else 0

            if drawdown > max_dd:
                max_dd = drawdown
                max_dd_pct = drawdown_pct

        return max_dd, max_dd_pct

    def _calculate_sharpe_ratio(
        self,
        trades: List[Trade],
        account_equity: float,
        risk_free_rate: float = 0.02
    ) -> float:
        """计算夏普比率。

        Args:
            trades: 交易列表
            account_equity: 账户净值
            risk_free_rate: 无风险利率（年化）

        Returns:
            夏普比率
        """
        if not trades:
            return 0

        # 计算每笔交易的收益率
        returns = [(t.pnl_pct or 0) / 100 for t in trades if t.pnl_pct is not None]

        if not returns:
            return 0

        # 平均收益率
        avg_return = statistics.mean(returns)

        # 标准差
        if len(returns) > 1:
            std_return = statistics.stdev(returns)
        else:
            std_return = 0

        # 夏普比率 = (平均收益率 - 无风险利率) / 标准差
        # 假设每年252个交易日
        if std_return > 0:
            sharpe = (avg_return - risk_free_rate / 252) / std_return * math.sqrt(252)
        else:
            sharpe = 0

        return sharpe

    def _calculate_avg_duration(self, trades: List[Trade]) -> float:
        """计算平均交易时长。

        Args:
            trades: 交易列表

        Returns:
            平均时长（小时）
        """
        completed_trades = [
            t for t in trades
            if t.entry_time and t.exit_time
        ]

        if not completed_trades:
            return 0

        durations = []
        for trade in completed_trades:
            duration = (trade.exit_time - trade.entry_time).total_seconds() / 3600  # 转换为小时
            durations.append(duration)

        return statistics.mean(durations) if durations else 0

    def generate_report(self, metrics: PerformanceMetrics) -> str:
        """生成性能报告。

        Args:
            metrics: 性能指标

        Returns:
            格式化的报告文本
        """
        report = f"""
{'='*60}
交易性能报告
{'='*60}

交易统计
{'-'*60}
总交易次数:     {metrics.total_trades}
盈利交易:       {metrics.winning_trades}
亏损交易:       {metrics.losing_trades}
胜率:          {metrics.win_rate:.2%}

盈亏分析
{'-'*60}
总盈亏:        ${metrics.total_pnl:,.2f}
总盈亏%:       {metrics.total_pnl_pct:.2f}%
平均盈利:       ${metrics.avg_win:,.2f}
平均亏损:       ${metrics.avg_loss:,.2f}
盈亏比:        {metrics.profit_factor:.2f}

风险指标
{'-'*60}
最大回撤:      ${metrics.max_drawdown:,.2f}
最大回撤%:     {metrics.max_drawdown_pct:.2f}%
夏普比率:      {metrics.sharpe_ratio:.3f}
卡玛比率:      {metrics.calmar_ratio:.3f}

其他指标
{'-'*60}
平均交易时长:  {metrics.avg_trade_duration_hours:.2f} 小时
期望值:        ${metrics.expectancy:.2f}

{'='*60}
"""
        return report

    def get_summary_dict(self, metrics: PerformanceMetrics) -> Dict:
        """获取性能指标摘要。

        Args:
            metrics: 性能指标

        Returns:
            指标字典
        """
        return {
            "total_trades": metrics.total_trades,
            "win_rate": f"{metrics.win_rate:.2%}",
            "total_pnl": f"${metrics.total_pnl:,.2f}",
            "total_pnl_pct": f"{metrics.total_pnl_pct:.2f}%",
            "sharpe_ratio": f"{metrics.sharpe_ratio:.3f}",
            "max_drawdown_pct": f"{metrics.max_drawdown_pct:.2f}%",
            "profit_factor": f"{metrics.profit_factor:.2f}",
            "expectancy": f"${metrics.expectancy:.2f}",
        }


# ============================================================================
# 辅助函数
# ============================================================================

def calculate_simple_sharpe_ratio(
    returns: List[float],
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252
) -> float:
    """计算简单夏普比率。

    Args:
        returns: 收益率列表
        risk_free_rate: 无风险利率（年化）
        periods_per_year: 每年周期数

    Returns:
        夏普比率
    """
    if not returns:
        return 0

    avg_return = statistics.mean(returns)

    if len(returns) > 1:
        std_return = statistics.stdev(returns)
    else:
        std_return = 0

    if std_return == 0:
        return 0

    sharpe = (avg_return * periods_per_year - risk_free_rate) / (std_return * math.sqrt(periods_per_year))

    return sharpe


def calculate_win_rate(trades: List[Trade]) -> float:
    """计算胜率。

    Args:
        trades: 交易列表

    Returns:
        胜率 (0-1)
    """
    if not trades:
        return 0

    completed = [t for t in trades if t.exit_price is not None]

    if not completed:
        return 0

    winners = [t for t in completed if (t.pnl or 0) > 0]

    return len(winners) / len(completed)


def calculate_profit_factor(trades: List[Trade]) -> float:
    """计算盈亏比。

    Args:
        trades: 交易列表

    Returns:
        盈亏比
    """
    if not trades:
        return 0

    completed = [t for t in trades if t.exit_price is not None]

    if not completed:
        return 0

    gross_profit = sum(t.pnl for t in completed if (t.pnl or 0) > 0)
    gross_loss = abs(sum(t.pnl for t in completed if (t.pnl or 0) < 0))

    if gross_loss == 0:
        return float('inf') if gross_profit > 0 else 0

    return gross_profit / gross_loss
