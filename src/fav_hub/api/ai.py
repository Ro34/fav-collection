"""/api/favorites/{id}/summarize —— AI 总结占位路由.

本期 deps.get_summarizer 返回 NoopSummarizer，调用即触发 501；
未来切换实现后，无需改动本路由代码 —— 只要把 deps 工厂换成新的 Summarizer.
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from ..ai import SummarizeRequest
from ..database import SessionDep
from ..models import Favorite
from .deps import SummarizerDep

router = APIRouter(prefix="/api/favorites", tags=["ai"])


class SummarizeBody(BaseModel):
    model: str | None = None


class SummarizeOut(BaseModel):
    favorite_id: int
    summary: str
    tags: list[str]
    model: str
    processed_at: datetime


@router.post(
    "/{fav_id}/summarize",
    response_model=SummarizeOut,
    responses={
        501: {"description": "AI 总结未启用"},
        404: {"description": "Favorite 不存在"},
    },
)
async def summarize(
    fav_id: int,
    body: SummarizeBody,
    session: SessionDep,
    summarizer: SummarizerDep,
):
    fav = session.get(Favorite, fav_id)
    if fav is None:
        raise HTTPException(status_code=404, detail=f"Favorite {fav_id} 不存在")

    req = SummarizeRequest(
        favorite_id=fav_id,
        text=fav.content,
        images=[p.get("picUrl", "") for p in (fav.pictures or []) if p.get("picUrl")],
        model=body.model,
    )
    try:
        result = await summarizer.summarize(req)
    except NotImplementedError as e:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail={
                "error": "summarization_not_implemented",
                "hint": str(e),
            },
        )

    # 未来：把结果写回 favorite.summary / tags / ai_model / ai_processed_at
    fav.summary = result.summary
    fav.tags = result.tags
    fav.ai_model = result.model
    fav.ai_processed_at = datetime.utcnow()
    session.add(fav)
    session.commit()

    return SummarizeOut(
        favorite_id=fav_id,
        summary=result.summary,
        tags=result.tags,
        model=result.model,
        processed_at=fav.ai_processed_at,
    )
