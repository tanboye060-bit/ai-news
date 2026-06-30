"""
LLM统一调用层
基于LiteLLM封装，支持多模型切换、Token用量记录、成本预警
"""
import json
import asyncio
from datetime import datetime
from typing import Optional

import litellm
from sqlalchemy.orm import Session

from app.config import settings
from app.models import LLMUsage

# 禁用SSL证书验证（企业网络环境可能需要）
litellm.ssl_verify = False


# 费用估算（每千token单价，单位：元）
COST_RATES = {
    "deepseek/deepseek-chat": {"input": 0.001, "output": 0.002},
    "deepseek/deepseek-reasoner": {"input": 0.004, "output": 0.016},
    "deepseek/deepseek-v3": {"input": 0.002, "output": 0.008},
    "deepseek/deepseek-v4": {"input": 0.003, "output": 0.012},
    "openai/gpt-4o": {"input": 0.018, "output": 0.072},
    "openai/gpt-4o-mini": {"input": 0.001, "output": 0.004},
    "qwen/qwen-max": {"input": 0.014, "output": 0.042},
    "qwen/qwen-plus": {"input": 0.006, "output": 0.018},
    "qwen/qwen-turbo": {"input": 0.003, "output": 0.006},
    "ollama": {"input": 0.0, "output": 0.0},  # 本地模型不计费
}


class LLMClient:
    """LLM统一调用客户端（支持多模型多密钥自动路由）"""

    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.default_model = settings.LLM_MODEL
        self.temperature = settings.LLM_TEMPERATURE
        self.max_tokens = settings.LLM_MAX_TOKENS
        self.timeout = settings.LLM_TIMEOUT

        # 多模型密钥映射表
        self._model_keys = {}
        if settings.QWEN_API_KEY:
            self._model_keys["qwen"] = {
                "api_key": settings.QWEN_API_KEY,
                "api_base": settings.QWEN_API_BASE,
            }
        if settings.DEEPSEEK_API_KEY:
            self._model_keys["deepseek"] = {
                "api_key": settings.DEEPSEEK_API_KEY,
                "api_base": settings.DEEPSEEK_API_BASE,
            }

        # 设置LiteLLM全局配置（默认用第一个可用密钥）
        if settings.LLM_API_KEY:
            litellm.api_key = settings.LLM_API_KEY
        elif self._model_keys:
            first_key = next(iter(self._model_keys.values()))
            litellm.api_key = first_key["api_key"]
            if first_key.get("api_base"):
                litellm.api_base = first_key["api_base"]
        if settings.LLM_API_BASE:
            litellm.api_base = settings.LLM_API_BASE

    async def call_llm(
        self,
        prompt: str,
        system_prompt: str = "",
        model: Optional[str] = None,
        purpose: str = "analysis",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        调用LLM并返回文本响应

        Args:
            prompt: 用户提示
            system_prompt: 系统提示
            model: 模型名称（不指定则用默认）
            purpose: 调用用途标签（用于成本统计）
            temperature: 温度参数
            max_tokens: 最大token数

        Returns:
            LLM响应文本
        """
        model = model or self.default_model
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        # 重试机制
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # 根据模型自动路由API Key
                call_kwargs = self._build_call_kwargs(model, messages, temperature, max_tokens)

                response = await asyncio.wait_for(
                    litellm.acompletion(ssl_verify=False, **call_kwargs),
                    timeout=self.timeout,
                )

                # 提取响应
                content = response.choices[0].message.content or ""

                # 记录用量
                usage = getattr(response, "usage", None)
                if usage and self.db:
                    self._record_usage(
                        model=model,
                        prompt_tokens=usage.prompt_tokens or 0,
                        completion_tokens=usage.completion_tokens or 0,
                        purpose=purpose,
                    )

                return content

            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    print(f"[LLM] 超时，重试 {attempt + 1}/{max_retries}")
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise RuntimeError(f"LLM调用超时（{self.timeout}s）")

            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"[LLM] 错误: {e}，重试 {attempt + 1}/{max_retries}")
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise RuntimeError(f"LLM调用失败: {e}")

    async def call_llm_json(
        self,
        prompt: str,
        system_prompt: str = "",
        model: Optional[str] = None,
        purpose: str = "analysis",
    ) -> dict:
        """
        调用LLM并解析JSON响应

        Returns:
            解析后的字典
        """
        raw = await self.call_llm(prompt, system_prompt, model, purpose)

        # 尝试提取JSON（处理markdown代码块包裹的情况）
        text = raw.strip()
        if text.startswith("```"):
            # 移除代码块标记
            lines = text.split("\n")
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # 尝试从文本中找到第一个 { 和最后一个 }
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            print(f"[LLM] JSON解析失败，原始响应: {raw[:200]}...")
            return {"error": "JSON解析失败", "raw": raw}

    def _build_call_kwargs(self, model: str, messages: list, temperature: float, max_tokens: int) -> dict:
        """根据模型名称自动路由API Key和Base
        
        当使用自定义api_base时（DashScope/DeepSeek的OpenAI兼容接口），
        LiteLLM需要model以 openai/ 为前缀。
        例：qwen/qwen-max -> openai/qwen-max
        """
        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temperature or self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }

        # 从模型名提取提供商前缀（如 qwen/qwen-max -> qwen）
        provider = model.split("/")[0] if "/" in model else model

        if provider in self._model_keys:
            key_config = self._model_keys[provider]
            kwargs["api_key"] = key_config["api_key"]
            if key_config.get("api_base"):
                kwargs["api_base"] = key_config["api_base"]
                # 使用自定义api_base（OpenAI兼容接口）时需要openai/前缀
                model_name = model.split("/", 1)[1] if "/" in model else model
                kwargs["model"] = f"openai/{model_name}"

        return kwargs

    def _record_usage(self, model: str, prompt_tokens: int, completion_tokens: int, purpose: str):
        """记录LLM调用用量"""
        if not self.db:
            return

        total_tokens = prompt_tokens + completion_tokens

        # 计算费用
        rates = COST_RATES.get(model, COST_RATES.get(model.split("/")[0], {"input": 0.005, "output": 0.015}))
        cost = (prompt_tokens / 1000 * rates["input"]) + (completion_tokens / 1000 * rates["output"])

        usage = LLMUsage(
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost=cost,
            purpose=purpose,
            called_at=datetime.now(),
        )
        self.db.add(usage)
        self.db.commit()

        # 检查月费用是否超过阈值
        self._check_cost_alert()

    def _check_cost_alert(self):
        """检查月累计费用是否超过阈值"""
        if not self.db:
            return

        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        from sqlalchemy import func
        total_cost = (
            self.db.query(func.sum(LLMUsage.cost))
            .filter(LLMUsage.called_at >= month_start)
            .scalar()
        ) or 0.0

        if total_cost >= settings.LLM_COST_THRESHOLD:
            print(f"[费用预警] 本月LLM累计费用 ¥{total_cost:.2f} 已超过阈值 ¥{settings.LLM_COST_THRESHOLD}")
            # 可以在这里触发邮件告警（避免循环调用，标记一个flag即可）

    def get_monthly_usage_stats(self) -> dict:
        """获取本月LLM用量统计"""
        if not self.db:
            return {}

        from sqlalchemy import func
        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        total = (
            self.db.query(
                func.count(LLMUsage.id),
                func.sum(LLMUsage.total_tokens),
                func.sum(LLMUsage.cost),
            )
            .filter(LLMUsage.called_at >= month_start)
            .first()
        )

        # 按用途分组
        by_purpose = (
            self.db.query(
                LLMUsage.purpose,
                func.count(LLMUsage.id),
                func.sum(LLMUsage.total_tokens),
                func.sum(LLMUsage.cost),
            )
            .filter(LLMUsage.called_at >= month_start)
            .group_by(LLMUsage.purpose)
            .all()
        )

        return {
            "total_calls": total[0] or 0,
            "total_tokens": total[1] or 0,
            "total_cost": float(total[2] or 0),
            "by_purpose": {
                row[0]: {"calls": row[1], "tokens": row[2], "cost": float(row[3] or 0)}
                for row in by_purpose
            },
        }
