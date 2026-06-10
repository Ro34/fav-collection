"""微博节点解析 —— 实现 CrawlerParser Protocol."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..common import naive_utc


# 微博 created_at 格式：Sun May 24 03:15:57 +0800 2026
_WEIBO_DT_FMT = "%a %b %d %H:%M:%S %z %Y"


def _parse_weibo_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, _WEIBO_DT_FMT)
    except (ValueError, TypeError):
        return None


def _user_fields(user: dict | None) -> dict[str, Any]:
    user = user or {}
    return {
        "user_id": user.get("idstr") or str(user.get("id") or ""),
        "username": user.get("idstr") or str(user.get("id") or ""),
        "screen_name": user.get("screen_name") or "",
        "user_avatar": (
            user.get("avatar_hd")
            or user.get("avatar_large")
            or user.get("profile_image_url")
        ),
    }


def _flatten_pictures(node: dict[str, Any]) -> list[dict[str, str]]:
    """把 pic_infos dict 拉平成 [{picUrl, thumbnailUrl}, ...]，让前端模板复用."""
    pic_infos = node.get("pic_infos") or {}
    pic_ids = node.get("pic_ids") or list(pic_infos.keys())
    out: list[dict[str, str]] = []
    for pid in pic_ids:
        info = pic_infos.get(pid) or {}
        # 大图优先级：largest > original > large > mw2000
        large = (
            info.get("largest")
            or info.get("original")
            or info.get("large")
            or info.get("mw2000")
            or {}
        )
        thumb = info.get("thumbnail") or info.get("bmiddle") or {}
        out.append({
            "picUrl": large.get("url") or "",
            "thumbnailUrl": thumb.get("url") or large.get("url") or "",
            "width": large.get("width"),
            "height": large.get("height"),
        })
    return out


def _flatten_urls(node: dict[str, Any]) -> list[dict[str, str]]:
    """url_struct → [{url, originalUrl, title}, ...]"""
    out: list[dict[str, str]] = []
    for u in node.get("url_struct") or []:
        out.append({
            "url": u.get("short_url") or u.get("long_url") or "",
            "originalUrl": u.get("long_url") or u.get("ori_url") or "",
            "title": u.get("url_title") or "",
        })
    return out


def _video_info(node: dict[str, Any]) -> dict[str, Any] | None:
    """从 page_info 抽取视频信息（type=11 / object_type='video'）."""
    page = node.get("page_info") or {}
    if not page:
        return None
    obj_type = page.get("object_type")
    if obj_type != "video" and str(page.get("type")) != "11":
        return None
    media = page.get("media_info") or {}
    return {
        "title": page.get("page_title") or media.get("video_title") or "",
        "duration": media.get("duration"),
        "image": {"picUrl": page.get("page_pic") or ""},
        "stream_url": media.get("mp4_hd_url") or media.get("stream_url") or "",
    }


def _link_info(node: dict[str, Any]) -> dict[str, Any] | None:
    """非视频类 page_info 视为外链卡片."""
    page = node.get("page_info") or {}
    if not page:
        return None
    if page.get("object_type") == "video" or str(page.get("type")) == "11":
        return None
    page_url = page.get("page_url") or ""
    long_url = ""
    for u in node.get("url_struct") or []:
        if u.get("long_url"):
            long_url = u["long_url"]
            break
    return {
        "title": page.get("page_title") or page.get("content1") or "",
        "originalLinkUrl": long_url or page_url,
        "linkUrl": page_url,
        "pictureUrl": page.get("page_pic") or "",
    }


def _repost_target(node: dict[str, Any]) -> dict[str, Any] | None:
    """转发原微博 → 与 jike repost_target 一样的简化结构（前端模板复用）."""
    rt = node.get("retweeted_status")
    if not rt:
        return None
    user = rt.get("user") or {}
    return {
        "id": rt.get("idstr") or "",
        "type": "ORIGINAL_POST",
        "content": rt.get("text_raw") or rt.get("text") or "",
        "user": {"screenName": user.get("screen_name") or ""},
        "createdAt": rt.get("created_at"),
        "mblogid": rt.get("mblogid"),
    }


class WeiboParser:
    platform = "weibo"

    def parse(self, node: dict[str, Any]) -> dict[str, Any]:
        external_id = node.get("idstr") or str(node.get("id") or "")
        if not external_id:
            raise ValueError(f"weibo 节点缺少 id: {node!r}")

        # 已删除微博：只保留占位信息
        if node.get("deleted") == "1":
            content = "（这条微博已被作者删除或不可见）"
            user_fields = {
                "user_id": "deleted",
                "username": "deleted",
                "screen_name": "（已删除）",
                "user_avatar": None,
            }
        else:
            content = node.get("text_raw") or node.get("text") or ""
            user_fields = _user_fields(node.get("user"))

        post_created = naive_utc(_parse_weibo_dt(node.get("created_at"))) or datetime.utcnow()

        # WeiboClient 注入的相对收藏时间（越先爬到 = 收藏越近 = 时间越新）
        # 没注入时（如手动测试）兜底用 utcnow
        collected_iso = node.get("_collected_at_iso")
        if collected_iso:
            try:
                collected_at = naive_utc(datetime.fromisoformat(collected_iso))
            except (TypeError, ValueError):
                collected_at = None
            collected_at = collected_at or datetime.utcnow()
        else:
            collected_at = datetime.utcnow()

        is_repost = bool(node.get("retweeted_status"))
        type_ = "REPOST" if is_repost else "ORIGINAL_POST"

        fav_dict: dict[str, Any] = {
            "external_id": external_id,
            "jike_id": None,
            "type": type_,
            "content": content,
            "pictures": _flatten_pictures(node),
            "urls_in_text": _flatten_urls(node),
            "video": _video_info(node),
            "link_info": _link_info(node),
            "repost_target": _repost_target(node),
            "topic": None,
            "platform_extra": {
                "mblogid": node.get("mblogid"),
                "mid": node.get("mid"),
                "region_name": node.get("region_name"),
                "topic_struct": node.get("topic_struct"),
                "source": node.get("source"),
            },
            "like_count": node.get("attitudes_count") or 0,
            "comment_count": node.get("comments_count") or 0,
            "repost_count": node.get("reposts_count") or 0,
            "post_created_at": post_created,
            "collected_at": collected_at,
            "raw_json": node,
            "updated_at": datetime.utcnow(),
        }
        fav_dict.update(user_fields)
        return fav_dict

    def jump_url(self, fav_like: dict[str, Any]) -> str:
        """微博详情：https://weibo.com/{uid}/{mblogid}"""
        ext = fav_like.get("external_id")
        uid = fav_like.get("username") or fav_like.get("user_id")
        # platform_extra 里有 mblogid（字母编码，跳转 URL 更标准）
        extra = fav_like.get("platform_extra") or {}
        mblogid = extra.get("mblogid")
        if uid and mblogid:
            return f"https://weibo.com/{uid}/{mblogid}"
        if uid and ext:
            return f"https://weibo.com/{uid}/{ext}"
        if ext:
            return f"https://weibo.com/detail/{ext}"
        return "https://weibo.com/"
