# -*- coding: utf-8 -*-
"""火山引擎Ark SDK适配器。

使用官方Ark SDK调用火山引擎AI服务。
"""

import os
from typing import Optional, Dict, List, Any
from dataclasses import dataclass

try:
    from volcenginesdkarkruntime import Ark
    ARK_SDK_AVAILABLE = True
except ImportError:
    ARK_SDK_AVAILABLE = False

from app.utils.logger import logger


@dataclass
class ArkResponse:
    """Ark SDK响应包装。"""
    content: str
    model: str
    usage: Optional[Dict] = None
    raw_response: Optional[Any] = None


class ArkService:
    """火山引擎Ark服务。
    
    使用官方Ark SDK调用DeepSeek等模型。
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
        model: str = "deepseek-v3.2",
        timeout: int = 30
    ):
        """初始化Ark服务。
        
        Args:
            api_key: API密钥
            base_url: API基础URL
            model: 模型名称
            timeout: 超时时间（秒）
        """
        if not ARK_SDK_AVAILABLE:
            raise ImportError(
                "volcenginesdkarkruntime未安装。"
                "请运行: pip install 'volcengine-python-sdk[ark]'"
            )
        
        self.api_key = api_key or os.getenv("VOLCENGINE_API_KEY")
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
        
        if not self.api_key:
            raise ValueError("VOLCENGINE_API_KEY未配置")
        
        # 创建Ark客户端
        self.client = Ark(
            base_url=self.base_url,
            api_key=self.api_key,
        )
        
        logger.info(f"Ark服务初始化成功: model={self.model}, base_url={self.base_url}")
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> ArkResponse:
        """发送聊天请求。
        
        Args:
            messages: 消息列表，格式: [{"role": "user", "content": "..."}]
            temperature: 温度参数
            max_tokens: 最大token数
        
        Returns:
            ArkResponse: 响应结果
        """
        try:
            # 构建prompt（Ark SDK使用input参数）
            prompt = self._messages_to_prompt(messages)
            
            logger.debug(f"发送Ark请求: model={self.model}, input长度={len(prompt)}")
            
            # 发送请求（同步调用）
            response = self.client.responses.create(
                model=self.model,
                input=prompt,
            )
            
            # 解析响应
            content = response.output.choices[0].message.content
            
            # 提取usage信息
            usage = None
            if hasattr(response, 'usage'):
                usage = {
                    "prompt_tokens": response.usage.input_tokens,
                    "completion_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.total_tokens,
                }
                logger.debug(
                    f"Token使用: {usage['total_tokens']} "
                    f"(输入:{usage['prompt_tokens']}, 输出:{usage['completion_tokens']})"
                )
            
            logger.info(f"Ark请求成功: model={self.model}")
            
            return ArkResponse(
                content=content,
                model=response.model,
                usage=usage,
                raw_response=response
            )
            
        except Exception as e:
            logger.error(f"Ark请求失败: {e}")
            raise
    
    def _messages_to_prompt(self, messages: List[Dict[str, str]]) -> str:
        """将消息列表转换为prompt字符串。
        
        Args:
            messages: 消息列表
        
        Returns:
            str: prompt字符串
        """
        prompt_parts = []
        
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            
            if role == "system":
                prompt_parts.append(f"【系统指令】\n{content}")
            elif role == "user":
                prompt_parts.append(f"【用户】\n{content}")
            elif role == "assistant":
                prompt_parts.append(f"【助手】\n{content}")
        
        return "\n\n".join(prompt_parts)
    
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
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = await self.chat(messages)
        return response.content


def create_ark_service(
    api_key: Optional[str] = None,
    model: str = "deepseek-v3.2",
    **kwargs
) -> ArkService:
    """创建Ark服务实例（工厂函数）。
    
    Args:
        api_key: API密钥
        model: 模型名称
        **kwargs: 其他参数
    
    Returns:
        ArkService: Ark服务实例
    """
    return ArkService(
        api_key=api_key,
        model=model,
        **kwargs
    )


__all__ = [
    "ArkService",
    "ArkResponse",
    "create_ark_service",
    "ARK_SDK_AVAILABLE",
]
