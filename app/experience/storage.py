"""本地存储管理模块。

负责管理交易数据和经验数据的本地文件存储。
"""

import json
import time
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timedelta

from app.config import settings
from app.utils.logger import logger


class ExperienceStorage:
    """经验存储管理器。

    提供交易数据和经验数据的本地文件存储功能。
    """

    def __init__(self, data_dir: str = None):
        """初始化存储管理器。

        Args:
            data_dir: 数据存储目录，默认从 settings 读取
        """
        self.data_dir = Path(data_dir or settings.EXPERIENCE_DATA_DIR)
        self._ensure_directory()

        logger.info(f"ExperienceStorage 初始化完成，数据目录: {self.data_dir}")

    def _ensure_directory(self):
        """确保数据目录存在。"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        logger.debug(f"数据目录已创建: {self.data_dir}")

    def save_trades(self, trades: List[dict], address: str) -> str:
        """保存交易数据到本地文件。

        Args:
            trades: 交易数据列表
            address: 钱包地址

        Returns:
            str: 保存的文件路径
        """
        timestamp = int(time.time() * 1000)
        filename = f"trades_{address}_{timestamp}.json"
        filepath = self.data_dir / filename

        data = {
            "address": address,
            "timestamp": timestamp,
            "count": len(trades),
            "trades": trades
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(f"交易数据已保存: {filepath} ({len(trades)} 笔)")

        # 清理旧文件
        self._cleanup_old_files("trades", address)

        return str(filepath)

    def load_trades(self, address: str) -> Optional[List[dict]]:
        """加载最新的交易数据文件。

        Args:
            address: 钱包地址

        Returns:
            交易数据列表，如果不存在则返回 None
        """
        pattern = f"trades_{address}_*.json"
        files = sorted(self.data_dir.glob(pattern), reverse=True)

        if not files:
            logger.debug(f"未找到交易数据文件: {pattern}")
            return None

        # 读取最新的文件
        filepath = files[0]
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            trades = data.get("trades", [])
            logger.info(f"加载交易数据: {filepath} ({len(trades)} 笔)")
            return trades

        except Exception as e:
            logger.error(f"读取交易数据失败: {filepath}, 错误: {e}")
            return None

    def save_experience(self, content: str, address: str) -> str:
        """保存经验内容到本地文件。

        Args:
            content: 经验内容文本
            address: 钱包地址

        Returns:
            str: 保存的文件路径
        """
        timestamp = int(time.time() * 1000)
        filename = f"experience_{address}_{timestamp}.json"
        filepath = self.data_dir / filename

        data = {
            "address": address,
            "generated_at": timestamp,
            "content": content
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        # 转换时间戳为可读格式
        readable_time = datetime.fromtimestamp(timestamp / 1000).strftime('%Y-%m-%d %H:%M:%S')
        logger.info(f"经验已保存: {filepath} (生成时间: {readable_time})")

        # 清理旧文件
        self._cleanup_old_files("experience", address)

        return str(filepath)

    def load_experience(self, address: str) -> Optional[dict]:
        """加载最新的经验文件。

        Args:
            address: 钱包地址

        Returns:
            dict: 包含 content 和 generated_at 的字典，如果不存在则返回 None
        """
        pattern = f"experience_{address}_*.json"
        files = sorted(self.data_dir.glob(pattern), reverse=True)

        if not files:
            logger.debug(f"未找到经验文件: {pattern}")
            return None

        # 读取最新的文件
        filepath = files[0]
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 转换时间戳为可读格式
            timestamp = data.get("generated_at", 0)
            readable_time = datetime.fromtimestamp(timestamp / 1000).strftime('%Y-%m-%d %H:%M:%S')

            logger.info(f"加载经验: {filepath} (生成时间: {readable_time})")
            return data

        except Exception as e:
            logger.error(f"读取经验文件失败: {filepath}, 错误: {e}")
            return None

    def is_experience_expired(self, address: str, max_age_hours: int) -> bool:
        """检查经验是否过期。

        Args:
            address: 钱包地址
            max_age_hours: 最大有效期（小时）

        Returns:
            bool: True 表示已过期
        """
        exp_data = self.load_experience(address)

        if not exp_data:
            return True  # 没有经验文件，视为过期

        timestamp = exp_data.get("generated_at", 0)
        if timestamp == 0:
            return True

        # 计算年龄（小时）
        current_time = int(time.time() * 1000)
        age_hours = (current_time - timestamp) / (1000 * 3600)

        is_expired = age_hours > max_age_hours

        if is_expired:
            logger.info(f"经验已过期: 年龄 {age_hours:.1f} 小时 > {max_age_hours} 小时")
        else:
            logger.debug(f"经验有效: 年龄 {age_hours:.1f} 小时")

        return is_expired

    def _cleanup_old_files(self, file_type: str, address: str):
        """清理旧文件，保留最近的 N 个文件。

        Args:
            file_type: 文件类型 ("trades" 或 "experience")
            address: 钱包地址
        """
        pattern = f"{file_type}_{address}_*.json"
        files = sorted(self.data_dir.glob(pattern), reverse=True)

        # 保留最近的 N 个文件
        max_files = settings.EXPERIENCE_MAX_FILES
        if len(files) <= max_files:
            return

        # 删除多余的文件
        files_to_delete = files[max_files:]
        for filepath in files_to_delete:
            try:
                filepath.unlink()
                logger.debug(f"删除旧文件: {filepath}")
            except Exception as e:
                logger.warning(f"删除文件失败: {filepath}, 错误: {e}")

    def cleanup_expired_files(self):
        """清理过期的文件（超过保留天数）。

        根据配置的 EXPERIENCE_RETENTION_DAYS 删除旧文件。
        """
        retention_days = settings.EXPERIENCE_RETENTION_DAYS
        cutoff_time = time.time() - (retention_days * 24 * 3600)  # 秒

        deleted_count = 0

        for filepath in self.data_dir.glob("*.json"):
            try:
                file_mtime = filepath.stat().st_mtime
                if file_mtime < cutoff_time:
                    filepath.unlink()
                    deleted_count += 1
                    logger.debug(f"删除过期文件: {filepath}")
            except Exception as e:
                logger.warning(f"清理过期文件失败: {filepath}, 错误: {e}")

        if deleted_count > 0:
            logger.info(f"清理了 {deleted_count} 个过期文件（超过 {retention_days} 天）")

    def get_all_addresses(self) -> List[str]:
        """获取所有有数据的钱包地址。

        Returns:
            List[str]: 钱包地址列表
        """
        addresses = set()

        for filepath in self.data_dir.glob("*.json"):
            # 从文件名提取地址
            # 文件名格式: trades_{address}_{timestamp}.json 或 experience_{address}_{timestamp}.json
            parts = filepath.stem.split('_')
            if len(parts) >= 2:
                address = parts[1]
                addresses.add(address)

        return sorted(list(addresses))

    def get_storage_info(self) -> dict:
        """获取存储信息统计。

        Returns:
            dict: 包含文件数量、总大小等信息的字典
        """
        files = list(self.data_dir.glob("*.json"))
        total_size = sum(f.stat().st_size for f in files)

        # 按类型统计
        trades_files = [f for f in files if f.name.startswith("trades_")]
        experience_files = [f for f in files if f.name.startswith("experience_")]

        return {
            "total_files": len(files),
            "total_size_mb": total_size / (1024 * 1024),
            "trades_files": len(trades_files),
            "experience_files": len(experience_files),
            "data_dir": str(self.data_dir)
        }
