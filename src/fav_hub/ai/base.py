"""AI 总结的接口抽象 —— 本期只放骨架，未来接 Claude / OpenAI 兼容时按此签名实现."""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class SummarizeRequest(BaseModel):
    favorite_id: int
    text: str
    images: list[str] = []
    # 调用方可以指定模型，None 表示由实现按 settings.ai_model 决定
    model: str | None = None


class SummarizeResult(BaseModel):
    summary: str
    tags: list[str] = []
    model: str


class Summarizer(Protocol):
    """所有 AI 总结实现都遵循的接口."""

    async def summarize(self, req: SummarizeRequest) -> SummarizeResult: ...
