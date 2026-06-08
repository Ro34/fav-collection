"""/api/crawl* —— 触发爬取与查询状态（按 platform 区分）."""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlmodel import select

from ..database import SessionDep
from ..exceptions import CrawlBusyError
from ..models import CrawlJob
from ..providers import ALL_PROVIDERS
from .deps import SettingsDep, get_crawler_for

router = APIRouter(prefix="/api/crawl", tags=["crawl"])


class CrawlTrigger(BaseModel):
    mode: Literal["incremental", "full"] = Field(
        default="incremental",
        description="incremental: 连续两页 0 新增即停；full: 翻到底或达到上限",
    )


class CrawlJobOut(BaseModel):
    job_id: int
    platform: str
    status: str
    mode: str
    started_at: str | None
    finished_at: str | None
    pages_fetched: int
    items_fetched: int
    items_new: int
    items_updated: int
    stop_reason: str | None
    error_message: str | None

    @classmethod
    def from_orm_obj(cls, job: CrawlJob) -> "CrawlJobOut":
        return cls(
            job_id=job.id or 0,
            platform=job.platform or "jike",
            status=job.status,
            mode=job.mode,
            started_at=job.started_at.isoformat() if job.started_at else None,
            finished_at=job.finished_at.isoformat() if job.finished_at else None,
            pages_fetched=job.pages_fetched,
            items_fetched=job.items_fetched,
            items_new=job.items_new,
            items_updated=job.items_updated,
            stop_reason=job.stop_reason,
            error_message=job.error_message,
        )


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=CrawlJobOut)
async def trigger_crawl(
    body: CrawlTrigger,
    background: BackgroundTasks,
    settings: SettingsDep,
    platform: str = Query("jike", description="平台名：jike / weibo / ..."),
):
    if platform not in ALL_PROVIDERS:
        raise HTTPException(status_code=404, detail=f"未知 platform: {platform}")
    provider = ALL_PROVIDERS[platform]
    if not provider.auth_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"{provider.label}的鉴权未配置，请在 .env 填入对应字段后重启",
        )

    crawler = get_crawler_for(platform)
    try:
        job = await crawler.trigger(body.mode)
    except CrawlBusyError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    background.add_task(crawler.run, job.id, body.mode)
    return CrawlJobOut.from_orm_obj(job)


@router.get("/status", response_model=CrawlJobOut | None)
async def latest_status(
    session: SessionDep,
    platform: str = Query("jike", description="按 platform 取最新一条；默认 jike"),
):
    """返回该 platform 最近一条 CrawlJob；表空返回 null."""
    job = session.exec(
        select(CrawlJob)
        .where(CrawlJob.platform == platform)
        .order_by(CrawlJob.started_at.desc())
        .limit(1)
    ).first()
    if job is None:
        return None
    return CrawlJobOut.from_orm_obj(job)


@router.get("/statuses", response_model=dict[str, CrawlJobOut | None])
async def all_statuses(session: SessionDep):
    """返回所有 platform 的最近一条 CrawlJob —— 前端顶部状态条用."""
    out: dict[str, CrawlJobOut | None] = {}
    for name in ALL_PROVIDERS:
        job = session.exec(
            select(CrawlJob)
            .where(CrawlJob.platform == name)
            .order_by(CrawlJob.started_at.desc())
            .limit(1)
        ).first()
        out[name] = CrawlJobOut.from_orm_obj(job) if job else None
    return out
