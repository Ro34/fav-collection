"""爬取任务历史 —— 前端状态条按 platform 读最新一行."""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class CrawlJob(SQLModel, table=True):
    __tablename__ = "crawl_job"

    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str = Field(default="jike", index=True, description="jike / weibo / ...")

    started_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    finished_at: Optional[datetime] = None

    # running / success / failed / auth_error
    status: str = Field(default="running", index=True)
    # incremental / full
    mode: str = Field(default="incremental")

    pages_fetched: int = 0
    items_fetched: int = 0
    items_new: int = 0
    items_updated: int = 0

    # has_next_false / hit_existing / max_pages / auth_error / failed
    stop_reason: Optional[str] = None
    error_message: Optional[str] = None
