"""Provider 共用工具：时间解析、upsert 去重."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from sqlmodel import Session, select

from ..models import Favorite


def parse_dt(value: str | None) -> datetime | None:
    """解析 ISO8601；失败返回 None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def naive_utc(dt: datetime | None) -> datetime | None:
    """SQLite naive 列统一存 UTC naive."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


UpsertAction = Literal["created", "updated"]


def upsert(
    session: Session,
    platform: str,
    fav_dict: dict[str, Any],
) -> tuple[UpsertAction, Favorite]:
    """按 (platform, external_id) 联合唯一键去重写入或更新.

    fav_dict 必须含 ``external_id``；``platform`` 由调用方传入. 不 commit.
    保留已存在记录的 AI 字段（summary/tags/ai_*）不被重新爬取覆盖.
    """
    external_id = fav_dict.get("external_id")
    if not external_id:
        raise ValueError(f"节点缺少 external_id，无法去重: {fav_dict!r}")

    existing = session.exec(
        select(Favorite).where(
            Favorite.platform == platform,
            Favorite.external_id == external_id,
        )
    ).first()

    payload = {**fav_dict, "platform": platform}

    if existing is None:
        fav = Favorite(**payload)
        session.add(fav)
        return "created", fav

    # 已存在：刷新除主键、AI 字段以外的所有字段
    skip = {"platform", "external_id", "summary", "tags", "ai_model", "ai_processed_at"}
    for key, value in payload.items():
        if key in skip:
            continue
        setattr(existing, key, value)
    return "updated", existing
