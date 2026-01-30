"""AI服务模块。

提供统一的AI模型调用接口：
- 支持DeepSeek API
- 支持Qwen API
- 支持自定义OpenAI兼容API
- 异步API调用
- 错误处理和重试
- Token计数
"""

import asyncio
import json
from typing import Optional, Dict, List
from dataclasses import dataclass

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.utils.logger import logger


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class AIMessage:
    """AI消息。"""
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class AIResponse:
    """AI响应。"""
    content: str
    model: str
    usage: Optional[Dict] = None  # {"prompt_tokens": x, "completion_tokens": y, "total_tokens": z}
    raw_response: Optional[Dict] = None


@dataclass
class TokenUsage:
    """Token使用。"""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

    def to_dict(self) -> Dict:
        """转换为字典。"""
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens
        }


# ============================================================================
# AI服务类
# ============================================================================

class AIService:
    """AI服务类。

    统一支持多个AI模型提供商：
    - DeepSeek API (https://api.deepseek.com)
    - Qwen API (通义千问)
    - Volcengine API (火山引擎)
    - 自定义OpenAI兼容API
    """

    # 默认配置
    DEFAULT_MODEL = "deepseek-chat"
    DEFAULT_TEMPERATURE = 0.7
    DEFAULT_MAX_TOKENS = 4096
    DEFAULT_TIMEOUT = 30  # 秒

    # API端点
    API_ENDPOINTS = {
        "deepseek": "https://api.deepseek.com/v1/chat/completions",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "volcengine": "https://ark.cn-beijing.volces.com/api/coding/v3/chat/completions",
    }

    def __init__(
        self,
        provider: str = "deepseek",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout: Optional[int] = None
    ):
        """初始化AI服务。

        Args:
            provider: 提供商 ("deepseek" | "qwen" | "volcengine" | "custom")
            api_key: API密钥（可选）
            base_url: 自定义API端点（provider="custom"时使用）
            model: 模型名称
            temperature: 温度参数（0-2）
            max_tokens: 最大token数
            timeout: 请求超时时间（秒），None时使用settings.AI_TIMEOUT_SECONDS
        """
        self.provider = provider
        self.api_key = api_key  # API密钥（通过 set_api_key 或直接提供）
        self.base_url = base_url or self._get_default_base_url(provider)
        self.model = model or self._get_default_model(provider)
        self.temperature = temperature
        self.max_tokens = max_tokens
        # 如果未提供timeout，使用配置文件中的设置
        self.timeout = timeout if timeout is not None else settings.AI_TIMEOUT_SECONDS

        logger.info(f"AIService初始化: provider={provider}, model={self.model}, timeout={self.timeout}秒")

    async def load_api_key_from_db(self, db: "AsyncSession", user_id: str) -> None:
        """从数据库加载API密钥。

        Args:
            db: 数据库会话
            user_id: 用户ID

        Raises:
            ValueError: 未找到API配置
        """
        from app.services.crud import get_ai_api_key
        try:
            self.api_key = await get_ai_api_key(db, user_id, self.provider)
            logger.info(f"从数据库加载API密钥成功: {self.provider}")
        except ValueError as e:
            raise ValueError(f"未找到 {self.provider} 的API配置，请先在设置页面配置。错误：{str(e)}")

    async def _get_api_key(self) -> str:
        """获取API密钥（优先使用提供的，否则从数据库获取）。

        Returns:
            API密钥字符串

        Raises:
            ValueError: 未找到API密钥配置
        """
        # 如果在初始化时直接提供了 api_key，直接使用
        if self.api_key:
            return self.api_key

        # 先查缓存
        if self.provider in self._config_cache:
            return self._config_cache[self.provider]

        # 从数据库查询
        if not self.db or not self.user_id:
            raise ValueError(f"API密钥未配置，且未提供数据库会话和用户ID")

        from app.services.crud import get_ai_api_key
        try:
            api_key = await get_ai_api_key(self.db, self.user_id, self.provider)
            # 缓存结果
            self._config_cache[self.provider] = api_key
            return api_key
        except ValueError as e:
            raise ValueError(f"未找到 {self.provider} 的API配置，请先在设置页面配置。错误：{str(e)}")

    def clear_cache(self):
        """清除配置缓存（配置更新时调用）。"""
        self._config_cache.clear()
        logger.debug("AIService配置缓存已清除")

    def _get_default_base_url(self, provider: str) -> Optional[str]:
        """获取默认API端点。"""
        return self.API_ENDPOINTS.get(provider)

    def _get_default_model(self, provider: str) -> str:
        """获取默认模型名称。"""
        if provider == "deepseek":
            return "deepseek-chat"
        elif provider == "qwen":
            return "qwen-plus"
        elif provider == "volcengine":
            return "deepseek-v3.2"
        return self.DEFAULT_MODEL

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def _make_request(self, messages: List[Dict]) -> Dict:
        """发送API请求（带重试）。

        Args:
            messages: 消息列表

        Returns:
            dict: API响应

        Raises:
            Exception: API请求失败
        """
        if not self.api_key:
            raise ValueError(f"API密钥未配置，请先调用 load_api_key_from_db() 或在初始化时提供 api_key")

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens
        }

        logger.debug(f"发送AI请求: {self.provider}/{self.model}")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if not self.base_url:
                raise ValueError("base_url未设置")
            response = await client.post(
                self.base_url,
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            return response.json()

    async def chat(
        self,
        messages: List[AIMessage],
        return_raw: bool = False
    ) -> AIResponse:
        """发送聊天请求。

        Args:
            messages: 消息列表
            return_raw: 是否返回原始响应

        Returns:
            AIResponse: AI响应

        Examples:
            >>> service = AIService(provider="deepseek")
            >>> messages = [
            ...     AIMessage(role="system", content="You are a helpful assistant."),
            ...     AIMessage(role="user", content="Hello!")
            ... ]
            >>> response = await service.chat(messages)
            >>> print(response.content)
        """
        try:
            # 转换为API格式
            api_messages = [
                {"role": msg.role, "content": msg.content}
                for msg in messages
            ]

            # 发送请求
            result = await self._make_request(api_messages)

            # 解析响应
            content = result["choices"][0]["message"]["content"]

            usage = None
            if "usage" in result:
                usage_data = result["usage"]
                usage = TokenUsage(
                    prompt_tokens=usage_data.get("prompt_tokens", 0),
                    completion_tokens=usage_data.get("completion_tokens", 0),
                    total_tokens=usage_data.get("total_tokens", 0)
                )
                logger.debug(f"Token使用: {usage.total_tokens} (输入:{usage.prompt_tokens}, 输出:{usage.completion_tokens})")

            response = AIResponse(
                content=content,
                model=self.model,
                usage=usage.to_dict() if usage else None,
                raw_response=result if return_raw else None
            )
            
            logger.info(f"AI请求成功: {self.provider}/{self.model}")
            return response

        except httpx.HTTPStatusError as e:
            logger.error(f"AI API错误: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"AI请求失败: {e}")
            raise

    async def chat_simple(
        self,
        system_prompt: str,
        user_prompt: str
    ) -> str:
        """简化的聊天接口。

        Args:
            system_prompt: 系统提示词
            user_prompt: 用户提示词

        Returns:
            str: AI响应内容

        Examples:
            >>> service = AIService()
            >>> response = await service.chat_simple(
            ...     "You are a trading assistant.",
            ...     "What is BTC price?"
            ... )
        """
        messages = [
            AIMessage(role="system", content=system_prompt),
            AIMessage(role="user", content=user_prompt)
        ]

        response = await self.chat(messages)
        return response.content

    def count_tokens(self, text: str) -> int:
        """估算token数量（粗略估计）。

        Args:
            text: 文本内容

        Returns:
            int: 估算的token数量

        Note:
            这是一个粗略估计，实际token数可能略有不同。
            中文约1.5-2字符/token，英文约4字符/token。
        """
        # 简单估算：中文字符*1.5 + 英文单词数
        chinese_chars = len([c for c in text if '\u4e00' <= c <= '\u9fff'])
        english_chars = len(text) - chinese_chars

        # 中文约1.5字符/token，英文约4字符/token
        estimated_tokens = int(chinese_chars / 1.5 + english_chars / 4)

        return max(1, estimated_tokens)

    async def close(self):
        """关闭连接（当前实现无状态连接，此方法为兼容性保留）。"""
        pass

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出。"""
        await self.close()


# ============================================================================
# 工厂函数
# ============================================================================

def create_ai_service(
    provider: str = "deepseek",
    api_key: Optional[str] = None,
    **kwargs
) -> AIService:
    """创建AI服务实例（工厂函数）。

    Args:
        provider: 提供商
        api_key: API密钥（可选）
        **kwargs: 其他参数传递给AIService

    Returns:
        AIService: AI服务实例

    Examples:
        >>> # 使用DeepSeek（稍后加载API密钥）
        >>> service = create_ai_service(provider="deepseek")
        >>> await service.load_api_key_from_db(db, user_id)

        >>> # 使用Qwen（直接提供API密钥）
        >>> service = create_ai_service(
        ...     provider="qwen",
        ...     api_key="your_qwen_api_key"
        ... )

        >>> # 使用自定义API
        >>> service = create_ai_service(
        ...     provider="custom",
        ...     base_url="https://your-api.com/v1/chat/completions",
        ...     api_key="your_api_key",
        ...     model="your-model"
        ... )
    """
    return AIService(
        provider=provider,
        api_key=api_key,
        **kwargs
    )


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    "AIService",
    "AIMessage",
    "AIResponse",
    "TokenUsage",
    "create_ai_service",
]
