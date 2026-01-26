"""Prometheus监控指标定义。"""

from prometheus_client import Counter, Gauge, Histogram, Info, generate_latest
from prometheus_client.core import CollectorRegistry
from typing import Optional
import time

from app.utils.logger import logger


# ============================================================================
# 创建指标注册表
# ============================================================================

registry = CollectorRegistry()


# ============================================================================
# 交易指标
# ============================================================================

# 交易周期总数
trading_cycles_total = Counter(
    'trading_cycles_total',
    'Total number of trading cycles executed',
    ['trader_id', 'status'],
    registry=registry
)

# 决策数量
decisions_total = Counter(
    'decisions_total',
    'Total number of trading decisions made',
    ['trader_id', 'action'],  # action: open_long, open_short, close_long, close_short, hold
    registry=registry
)

# 当前持仓数
open_positions = Gauge(
    'open_positions',
    'Number of currently open positions',
    ['trader_id'],
    registry=registry
)

# 账户净值
account_equity = Gauge(
    'account_equity',
    'Current account equity in USD',
    ['trader_id'],
    registry=registry
)

# 总盈亏
total_pnl = Gauge(
    'total_pnl',
    'Total profit and loss in USD',
    ['trader_id'],
    registry=registry
)

# 总盈亏百分比
total_pnl_percent = Gauge(
    'total_pnl_percent',
    'Total profit and loss percentage',
    ['trader_id'],
    registry=registry
)


# ============================================================================
# 性能指标
# ============================================================================

# 周期执行时长
cycle_duration = Histogram(
    'cycle_duration_seconds',
    'Trading cycle execution duration in seconds',
    ['trader_id'],
    buckets=[10, 30, 60, 120, 300, 600, 1800],  # 10s到30min
    registry=registry
)

# AI API调用时长
ai_api_duration = Histogram(
    'ai_api_duration_seconds',
    'AI API call duration in seconds',
    ['provider', 'model'],
    buckets=[0.5, 1, 2, 5, 10, 30, 60],
    registry=registry
)

# AI Token使用量
ai_tokens_total = Counter(
    'ai_tokens_total',
    'Total AI tokens consumed',
    ['provider', 'model', 'type'],  # type: prompt, completion, total
    registry=registry
)

# 决策验证错误
decision_validation_errors = Counter(
    'decision_validation_errors_total',
    'Total number of decision validation errors',
    ['trader_id', 'error_type'],
    registry=registry
)


# ============================================================================
# 错误指标
# ============================================================================

# 周期执行错误
cycle_errors = Counter(
    'cycle_errors_total',
    'Total number of cycle execution errors',
    ['trader_id', 'error_type'],
    registry=registry
)

# API调用失败
api_failures = Counter(
    'api_failures_total',
    'Total number of API call failures',
    ['api_name', 'error_type'],
    registry=registry
)


# ============================================================================
# 系统指标
# ============================================================================

# 活跃交易器数量
active_traders = Gauge(
    'active_traders',
    'Number of active traders',
    registry=registry
)

# 调度任务数量
scheduled_jobs = Gauge(
    'scheduled_jobs',
    'Number of scheduled jobs',
    registry=registry
)

# 系统信息
system_info = Info(
    'system',
    'System information',
    registry=registry
)


# ============================================================================
# Metrics Helper类
# ============================================================================

class MetricsHelper:
    """Metrics辅助类 - 简化指标记录。"""

    def __init__(self, trader_id: str):
        """初始化Metrics辅助类。

        Args:
            trader_id: 交易器ID
        """
        self.trader_id = trader_id

    def record_cycle_start(self):
        """记录周期开始。"""
        self._cycle_start_time = time.time()

    def record_cycle_complete(self, success: bool = True, error_type: str = ""):
        """记录周期完成。

        Args:
            success: 是否成功
            error_type: 错误类型
        """
        duration = time.time() - self._cycle_start_time

        status = "success" if success else "error"
        trading_cycles_total.labels(
            trader_id=self.trader_id,
            status=status
        ).inc()

        cycle_duration.labels(
            trader_id=self.trader_id
        ).observe(duration)

        if not success:
            cycle_errors.labels(
                trader_id=self.trader_id,
                error_type=error_type
            ).inc()

    def record_decision(self, action: str):
        """记录决策。

        Args:
            action: 决策类型
        """
        decisions_total.labels(
            trader_id=self.trader_id,
            action=action
        ).inc()

    def record_ai_call(
        self,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        duration: float
    ):
        """记录AI API调用。

        Args:
            provider: AI提供商
            model: 模型名称
            prompt_tokens: 输入token数
            completion_tokens: 输出token数
            total_tokens: 总token数
            duration: 调用时长（秒）
        """
        ai_api_duration.labels(
            provider=provider,
            model=model
        ).observe(duration)

        ai_tokens_total.labels(
            provider=provider,
            model=model,
            type='prompt'
        ).inc(prompt_tokens)

        ai_tokens_total.labels(
            provider=provider,
            model=model,
            type='completion'
        ).inc(completion_tokens)

        ai_tokens_total.labels(
            provider=provider,
            model=model,
            type='total'
        ).inc(total_tokens)

    def record_validation_error(self, error_type: str):
        """记录验证错误。

        Args:
            error_type: 错误类型
        """
        decision_validation_errors.labels(
            trader_id=self.trader_id,
            error_type=error_type
        ).inc()

    def update_position_count(self, count: int):
        """更新持仓数量。

        Args:
            count: 持仓数量
        """
        open_positions.labels(
            trader_id=self.trader_id
        ).set(count)

    def update_account_metrics(
        self,
        equity: float,
        pnl: float,
        pnl_pct: float
    ):
        """更新账户指标。

        Args:
            equity: 账户净值
            pnl: 总盈亏
            pnl_pct: 总盈亏百分比
        """
        account_equity.labels(
            trader_id=self.trader_id
        ).set(equity)

        total_pnl.labels(
            trader_id=self.trader_id
        ).set(pnl)

        total_pnl_percent.labels(
            trader_id=self.trader_id
        ).set(pnl_pct)


# ============================================================================
# 全局辅助函数
# ============================================================================

def get_metrics_text() -> bytes:
    """获取Prometheus格式的指标文本。

    Returns:
        指标文本
    """
    return generate_latest(registry)


def update_system_info(
    version: str,
    python_version: str,
    environment: str
):
    """更新系统信息。

    Args:
        version: 应用版本
        python_version: Python版本
        environment: 运行环境
    """
    system_info.info({
        'version': version,
        'python_version': python_version,
        'environment': environment
    })


def update_active_traders(count: int):
    """更新活跃交易器数量。

    Args:
        count: 交易器数量
    """
    active_traders.set(count)


def update_scheduled_jobs(count: int):
    """更新调度任务数量。

    Args:
        count: 任务数量
    """
    scheduled_jobs.set(count)


def record_api_failure(api_name: str, error_type: str):
    """记录API失败。

    Args:
        api_name: API名称
        error_type: 错误类型
    """
    api_failures.labels(
        api_name=api_name,
        error_type=error_type
    ).inc()


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # Metrics
    'trading_cycles_total',
    'decisions_total',
    'open_positions',
    'account_equity',
    'total_pnl',
    'total_pnl_percent',
    'cycle_duration',
    'ai_api_duration',
    'ai_tokens_total',
    'decision_validation_errors',
    'cycle_errors',
    'api_failures',
    'active_traders',
    'scheduled_jobs',
    'system_info',
    # Helper classes and functions
    'MetricsHelper',
    'get_metrics_text',
    'update_system_info',
    'update_active_traders',
    'update_scheduled_jobs',
    'record_api_failure',
]
