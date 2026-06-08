"""Favorite 列表 / 详情的 API 响应模型."""
from datetime import datetime

from pydantic import BaseModel

from ..models import Favorite


class UserBrief(BaseModel):
    username: str
    screen_name: str
    avatar: str | None = None


class FavoriteStats(BaseModel):
    like: int
    comment: int
    repost: int


class FavoriteAI(BaseModel):
    summary: str | None = None
    tags: list[str] | None = None
    model: str | None = None
    processed_at: datetime | None = None


class FavoriteRead(BaseModel):
    """列表与详情通用 —— 详情多带 raw_json/platform_extra."""
    id: int
    platform: str
    external_id: str
    jike_id: str | None = None         # 兼容旧字段（前端旧版可能用）
    type: str
    content: str
    pictures: list = []
    urls_in_text: list = []
    video: dict | None = None
    link_info: dict | None = None
    repost_target: dict | None = None  # 兼容旧 jike 数据
    topic: dict | None = None          # 兼容旧 jike 数据
    platform_extra: dict = {}
    user: UserBrief
    stats: FavoriteStats
    post_created_at: datetime
    collected_at: datetime
    ai: FavoriteAI
    raw_json: dict | None = None

    @classmethod
    def from_orm(cls, fav: Favorite, *, include_raw: bool = False) -> "FavoriteRead":
        return cls(
            id=fav.id or 0,
            platform=fav.platform or "jike",
            external_id=fav.external_id or fav.jike_id or "",
            jike_id=fav.jike_id,
            type=fav.type,
            content=fav.content,
            pictures=fav.pictures or [],
            urls_in_text=fav.urls_in_text or [],
            video=fav.video,
            link_info=fav.link_info,
            repost_target=fav.repost_target,
            topic=fav.topic,
            platform_extra=fav.platform_extra or {},
            user=UserBrief(
                username=fav.username,
                screen_name=fav.screen_name,
                avatar=fav.user_avatar,
            ),
            stats=FavoriteStats(
                like=fav.like_count,
                comment=fav.comment_count,
                repost=fav.repost_count,
            ),
            post_created_at=fav.post_created_at,
            collected_at=fav.collected_at,
            ai=FavoriteAI(
                summary=fav.summary,
                tags=fav.tags,
                model=fav.ai_model,
                processed_at=fav.ai_processed_at,
            ),
            raw_json=fav.raw_json if include_raw else None,
        )


class FavoriteListResponse(BaseModel):
    total: int
    page: int
    size: int
    items: list[FavoriteRead]


class AuthorCount(BaseModel):
    platform: str = "jike"
    username: str
    screen_name: str
    count: int
