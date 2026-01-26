"""决策记录服务 - 保存交易决策和执行结果。"""

import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional
from dataclasses import asdict
import aiofiles

from app.utils.logger import logger


class DecisionLogService:
    """决策记录服务 - 保存决策到文件。"""

    def __init__(self, base_dir: str = "logs/decisions"):
        """初始化决策记录服务。

        Args:
            base_dir: 日志基础目录
        """
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"决策记录服务初始化: {self.base_dir}")

    def _get_date_dir(self, date: Optional[datetime] = None) -> Path:
        """获取日期目录。

        Args:
            date: 日期，不指定则使用当前日期

        Returns:
            日期目录路径
        """
        if date is None:
            date = datetime.now()

        date_dir = self.base_dir / date.strftime("%Y-%m-%d")
        date_dir.mkdir(parents=True, exist_ok=True)

        return date_dir

    async def save_decision(
        self,
        trader_id: str,
        cycle_number: int,
        cot_trace: str,
        decisions: list,
        raw_response: str,
        model: str,
        token_usage: Optional[Dict] = None,
        metadata: Optional[Dict] = None
    ) -> str:
        """保存决策记录。

        Args:
            trader_id: 交易器ID
            cycle_number: 周期编号
            cot_trace: AI思维链
            decisions: 决策列表
            raw_response: 原始AI响应
            model: 使用的AI模型
            token_usage: Token使用统计
            metadata: 额外元数据

        Returns:
            保存的文件路径
        """
        try:
            date_dir = self._get_date_dir()

            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{trader_id}_cycle{cycle_number}_{timestamp}.json"
            filepath = date_dir / filename

            # 构建记录数据
            record = {
                "trader_id": trader_id,
                "cycle_number": cycle_number,
                "timestamp": datetime.now().isoformat(),
                "model": model,
                "cot_trace": cot_trace,
                "decisions": [self._serialize_decision(d) for d in decisions],
                "token_usage": token_usage,
                "metadata": metadata or {}
            }

            # 异步写入文件
            async with aiofiles.open(filepath, 'w', encoding='utf-8') as f:
                await f.write(json.dumps(record, ensure_ascii=False, indent=2))

            logger.debug(f"决策记录已保存: {filepath}")

            return str(filepath)

        except Exception as e:
            logger.error(f"保存决策记录失败: {e}")
            raise

    def _serialize_decision(self, decision: Any) -> Dict:
        """序列化决策对象。

        Args:
            decision: 决策对象

        Returns:
            序列化后的字典
        """
        if hasattr(decision, 'model_dump'):
            return decision.model_dump()
        elif hasattr(decision, '__dict__'):
            return decision.__dict__
        else:
            return decision

    async def save_execution_result(
        self,
        trader_id: str,
        cycle_number: int,
        decisions_made: int,
        duration_seconds: float,
        success: bool,
        error: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> str:
        """保存执行结果。

        Args:
            trader_id: 交易器ID
            cycle_number: 周期编号
            decisions_made: 执行的决策数
            duration_seconds: 执行时长
            success: 是否成功
            error: 错误信息
            metadata: 额外元数据

        Returns:
            保存的文件路径
        """
        try:
            date_dir = self._get_date_dir()

            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{trader_id}_cycle{cycle_number}_result_{timestamp}.json"
            filepath = date_dir / filename

            # 构建记录数据
            record = {
                "trader_id": trader_id,
                "cycle_number": cycle_number,
                "timestamp": datetime.now().isoformat(),
                "decisions_made": decisions_made,
                "duration_seconds": duration_seconds,
                "success": success,
                "error": error,
                "metadata": metadata or {}
            }

            # 异步写入文件
            async with aiofiles.open(filepath, 'w', encoding='utf-8') as f:
                await f.write(json.dumps(record, ensure_ascii=False, indent=2))

            logger.debug(f"执行结果已保存: {filepath}")

            return str(filepath)

        except Exception as e:
            logger.error(f"保存执行结果失败: {e}")
            raise

    async def get_decision_history(
        self,
        trader_id: str,
        date: Optional[datetime] = None,
        limit: int = 100
    ) -> list:
        """获取决策历史。

        Args:
            trader_id: 交易器ID
            date: 日期，不指定则使用当前日期
            limit: 返回数量限制

        Returns:
            决策记录列表
        """
        try:
            date_dir = self._get_date_dir(date)

            # 查找所有决策文件
            files = sorted(
                date_dir.glob(f"{trader_id}_cycle*_*.json"),
                key=lambda x: x.stat().st_mtime,
                reverse=True
            )

            # 限制数量
            files = files[:limit]

            # 读取文件
            records = []
            for filepath in files:
                try:
                    async with aiofiles.open(filepath, 'r', encoding='utf-8') as f:
                        content = await f.read()
                        record = json.loads(content)
                        records.append(record)
                except Exception as e:
                    logger.warning(f"读取决策文件失败: {filepath}, {e}")
                    continue

            return records

        except Exception as e:
            logger.error(f"获取决策历史失败: {e}")
            return []

    async def save_error(
        self,
        trader_id: str,
        cycle_number: int,
        error: Exception,
        context: Optional[Dict] = None
    ) -> str:
        """保存错误记录。

        Args:
            trader_id: 交易器ID
            cycle_number: 周期编号
            error: 异常对象
            context: 上下文信息

        Returns:
            保存的文件路径
        """
        try:
            date_dir = self._get_date_dir()

            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{trader_id}_cycle{cycle_number}_error_{timestamp}.json"
            filepath = date_dir / filename

            # 构建记录数据
            record = {
                "trader_id": trader_id,
                "cycle_number": cycle_number,
                "timestamp": datetime.now().isoformat(),
                "error_type": type(error).__name__,
                "error_message": str(error),
                "context": context or {}
            }

            # 异步写入文件
            async with aiofiles.open(filepath, 'w', encoding='utf-8') as f:
                await f.write(json.dumps(record, ensure_ascii=False, indent=2))

            logger.debug(f"错误记录已保存: {filepath}")

            return str(filepath)

        except Exception as e:
            logger.error(f"保存错误记录失败: {e}")
            raise


# ============================================================================
# 全局单例
# ============================================================================

_decision_log_service: Optional[DecisionLogService] = None


def get_decision_log_service() -> DecisionLogService:
    """获取决策记录服务单例。

    Returns:
        决策记录服务实例
    """
    global _decision_log_service
    if _decision_log_service is None:
        _decision_log_service = DecisionLogService()
    return _decision_log_service
