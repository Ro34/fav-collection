"""即刻数据解析（实现 CrawlerParser Protocol）.

字段缺失时回退 None / 空数组 —— 保证即刻接口加字段不破坏现有逻辑.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..common import naive_utc, parse_dt


def _user_fields(user: dict | None) -> dict[str, Any]:
    user = user or {}
    avatar = user.get("avatarImage") or {}
    return {
        "user_id": user.get("username") or user.get("id") or "",
        "username": user.get("username") or "",
        "screen_name": user.get("screenName") or "",
        "user_avatar": (
            avatar.get("thumbnailUrl")
            or avatar.get("smallPicUrl")
            or avatar.get("picUrl")
        ),
    }


class JikeParser:
    platform = "jike"

    def parse(self, node: dict[str, Any]) -> dict[str, Any]:
        post_created = naive_utc(parse_dt(node.get("createdAt"))) or datetime.utcnow()
        collected = naive_utc(parse_dt(node.get("collectTime"))) or datetime.utcnow()

        fav_dict: dict[str, Any] = {
            "external_id": node.get("id") or "",
            "jike_id": node.get("id") or "",         # 兼容旧列
            "type": node.get("type") or "UNKNOWN",
            "content": node.get("content") or "",
            "pictures": node.get("pictures") or [],
            "urls_in_text": node.get("urlsInText") or [],
            "video": node.get("video"),
            "link_info": node.get("linkInfo"),
            "repost_target": node.get("target"),     # 兼容旧列 + 平台专属信息
            "topic": node.get("topic"),              # 兼容旧列
            "platform_extra": {
                # 真正归属 platform_extra 的就是这两个嵌套结构，但同时也写到顶层兼容列
                "topic": node.get("topic"),
                "target": node.get("target"),
            },
            "like_count": node.get("likeCount") or 0,
            "comment_count": node.get("commentCount") or 0,
            "repost_count": node.get("repostCount") or 0,
            "post_created_at": post_created,
            "collected_at": collected,
            "raw_json": node,
            "updated_at": datetime.utcnow(),
        }
        fav_dict.update(_user_fields(node.get("user")))
        return fav_dict

    def jump_url(self, fav_like: dict[str, Any]) -> str:
        """ORIGINAL_POST → /originalPost/{id}；REPOST → /repost/{id}.

        即刻 web 端的路由按 type 分两条，弄错就 404 / 显示加载失败.
        """
        ext_id = fav_like.get("external_id") or fav_like.get("jike_id")
        if not ext_id:
            return "https://web.okjike.com/"
        type_ = (fav_like.get("type") or "").upper()
        path = "repost" if type_ == "REPOST" else "originalPost"
        return f"https://web.okjike.com/{path}/{ext_id}"
