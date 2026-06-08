"""/api/favorites* —— 列表筛选、详情、作者聚合（按 platform 过滤）."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_
from sqlmodel import select

from ..database import SessionDep
from ..models import Favorite
from ..schemas.favorite import AuthorCount, FavoriteListResponse, FavoriteRead

router = APIRouter(prefix="/api/favorites", tags=["favorites"])


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


@router.get("", response_model=FavoriteListResponse)
def list_favorites(
    session: SessionDep,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    platforms: Optional[str] = Query(
        None, description="平台多选 CSV，如 'jike' 或 'jike,weibo'；不传则全部"
    ),
    author: Optional[str] = Query(None, description="按 username 精确匹配"),
    keyword: Optional[str] = Query(None, description="正文 / 作者昵称模糊匹配"),
    has_image: Optional[bool] = Query(None, description="仅含图片"),
    type: Optional[str] = Query(None, description="动态类型（平台各异）"),
    date_from: Optional[datetime] = Query(None, alias="from"),
    date_to: Optional[datetime] = Query(None, alias="to"),
    order: str = Query(
        "collected_desc",
        pattern="^(post_desc|post_asc|collected_desc|collected_asc)$",
    ),
):
    stmt = select(Favorite)
    count_stmt = select(func.count()).select_from(Favorite)

    conditions = []
    platform_list = _split_csv(platforms)
    if platform_list:
        conditions.append(Favorite.platform.in_(platform_list))
    if author:
        conditions.append(Favorite.username == author)
    if keyword:
        kw = f"%{keyword}%"
        conditions.append(or_(Favorite.content.like(kw), Favorite.screen_name.like(kw)))
    if type:
        conditions.append(Favorite.type == type)
    if date_from:
        conditions.append(Favorite.post_created_at >= date_from)
    if date_to:
        conditions.append(Favorite.post_created_at <= date_to)
    if has_image is True:
        conditions.append(func.json_array_length(Favorite.pictures) > 0)
    elif has_image is False:
        conditions.append(func.json_array_length(Favorite.pictures) == 0)

    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if order == "post_asc":
        stmt = stmt.order_by(Favorite.post_created_at.asc())
    elif order == "post_desc":
        stmt = stmt.order_by(Favorite.post_created_at.desc())
    elif order == "collected_asc":
        stmt = stmt.order_by(Favorite.collected_at.asc())
    else:  # collected_desc 默认
        stmt = stmt.order_by(Favorite.collected_at.desc())

    total = session.exec(count_stmt).one()
    items = session.exec(stmt.offset((page - 1) * size).limit(size)).all()

    return FavoriteListResponse(
        total=total,
        page=page,
        size=size,
        items=[FavoriteRead.from_orm(f) for f in items],
    )


@router.get("/authors", response_model=list[AuthorCount])
def list_authors(
    session: SessionDep,
    limit: int = Query(50, ge=1, le=500),
    platform: Optional[str] = Query(None, description="按 platform 过滤"),
):
    """按收藏条数降序返回作者，前端做筛选下拉用."""
    stmt = (
        select(
            Favorite.platform,
            Favorite.username,
            Favorite.screen_name,
            func.count(Favorite.id).label("c"),
        )
        .group_by(Favorite.platform, Favorite.username, Favorite.screen_name)
        .order_by(func.count(Favorite.id).desc())
        .limit(limit)
    )
    if platform:
        stmt = stmt.where(Favorite.platform == platform)
    rows = session.exec(stmt).all()
    return [
        AuthorCount(
            platform=p or "jike",
            username=u or "",
            screen_name=s or u or "",
            count=c,
        )
        for p, u, s, c in rows
    ]


@router.get("/{fav_id}", response_model=FavoriteRead)
def get_favorite(
    fav_id: int,
    session: SessionDep,
    include_raw: bool = Query(False, description="是否返回 raw_json（调试用）"),
):
    fav = session.get(Favorite, fav_id)
    if fav is None:
        raise HTTPException(status_code=404, detail=f"Favorite {fav_id} 不存在")
    return FavoriteRead.from_orm(fav, include_raw=include_raw)
