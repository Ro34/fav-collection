"""未启用 AI 时的占位实现 —— 调用即抛 NotImplementedError，由路由层转 501."""
from .base import SummarizeRequest, SummarizeResult


class NoopSummarizer:
    async def summarize(self, req: SummarizeRequest) -> SummarizeResult:  # noqa: ARG002
        raise NotImplementedError(
            "AI 总结尚未启用。请在 .env 配置 JIKE_AI_PROVIDER / JIKE_AI_API_KEY 后"
            "替换 deps.get_summarizer() 中的实现。"
        )
