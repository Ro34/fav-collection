"""收藏动态表 —— 以 (platform, external_id) 联合唯一键去重."""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Column, Index, UniqueConstraint
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel


class Favorite(SQLModel, table=True):
    __tablename__ = "favorite"
    __table_args__ = (
        UniqueConstraint("platform", "external_id", name="uq_platform_external"),
        Index("ix_fav_platform_collected", "platform", "collected_at"),
        Index("ix_fav_user_time", "user_id", "post_created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    # 多 provider 唯一键
    platform: str = Field(index=True, description="jike / weibo / ...")
    external_id: str = Field(index=True, description="平台内的动态 id")

    # 兼容字段：旧 jike_id 列保留，新写入仅 platform+external_id；旧数据迁移后两者并存
    jike_id: Optional[str] = Field(default=None, index=True)

    # 类型 / 内容
    type: str = Field(description="平台各自定义：jike ORIGINAL_POST/REPOST；weibo original/retweet")
    content: str = Field(default="")

    # 通用媒体 / 链接（数量少，JSON 直存）
    pictures: list = Field(default_factory=list, sa_column=Column(JSON))
    urls_in_text: list = Field(default_factory=list, sa_column=Column(JSON))
    video: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    link_info: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # 平台专属嵌套（jike: topic/repost_target；weibo: retweeted_status/pic_infos 等）
    platform_extra: dict = Field(default_factory=dict, sa_column=Column(JSON))

    # 旧 jike 专属字段保留，方便老数据展示（不再用于新平台）
    repost_target: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    topic: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # 作者
    user_id: str = Field(index=True)
    username: str = Field(default="")
    screen_name: str = Field(default="")
    user_avatar: Optional[str] = None

    # 统计
    like_count: int = 0
    comment_count: int = 0
    repost_count: int = 0

    # 时间
    post_created_at: datetime = Field(index=True, description="动态发布时间")
    collected_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="收藏时间（接口提供则用接口值；否则入库时间）",
    )

    # AI 预留
    summary: Optional[str] = None
    tags: Optional[list] = Field(default=None, sa_column=Column(JSON))
    ai_model: Optional[str] = None
    ai_processed_at: Optional[datetime] = None

    # 原始节点（字段变更/补字段时回填）
    raw_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=datetime.utcnow)
