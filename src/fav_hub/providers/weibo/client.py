"""微博 REST 客户端 —— 实现 CrawlerClient Protocol."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx

from ...config import Settings
from ...exceptions import AuthError
from .endpoints import BASE_URL, FAVORITES_LIST, ORIGIN, REFERER_TEMPLATE

log = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
)

# 微博接口不提供真实收藏时间。但接口默认按「收藏顺序倒序」返回 ——
# 越早爬到的越近收藏。我们给每条注入一个递减的相对时间，让前端按 collected_at 排序时
# 「最近收藏」对应实际最近收藏的条目，且条目之间间隔可见.
_FAV_TIME_STEP = timedelta(seconds=1)

# 提取 cookie 中的 XSRF-TOKEN 作为 x-xsrf-token header 兜底
def _extract_xsrf_from_cookie(cookie: str) -> str:
    for part in cookie.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "XSRF-TOKEN":
            return v
    return ""


class WeiboClient:
    """通过 page 数字翻页 + total_number 判断末页."""

    def __init__(self, settings: Settings, *, timeout: float = 30.0):
        self._settings = settings
        self._uid = settings.weibo_uid.strip()
        if not self._uid:
            raise RuntimeError("WEIBO_UID 未配置；请在 .env 填入您的微博数字 UID")
        if not settings.weibo_cookie.strip():
            raise RuntimeError("WEIBO_COOKIE 未配置；请在 .env 填入整段 Cookie")
        # 给本次爬取的所有条目一个起算时间（越先爬到 = 收藏越近 = 时间越新）
        self._fav_t0 = datetime.utcnow()
        self._fav_counter = 0
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=timeout,
            headers=self._build_headers(),
            http2=False,
        )

    def _build_headers(self) -> dict[str, str]:
        cookie = self._settings.weibo_cookie.strip()
        xsrf = (
            self._settings.weibo_xsrf_token.strip()
            or _extract_xsrf_from_cookie(cookie)
        )
        headers = {
            "accept": "application/json, text/plain, */*",
            "client-version": "3.0.0",
            "x-requested-with": "XMLHttpRequest",
            "origin": ORIGIN,
            "referer": REFERER_TEMPLATE.format(uid=self._uid),
            "user-agent": DEFAULT_USER_AGENT,
            "cookie": cookie,
        }
        if xsrf:
            headers["x-xsrf-token"] = xsrf
        return headers

    async def __aenter__(self) -> "WeiboClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        await self._http.aclose()

    async def fetch_page(
        self, load_more_key: dict | None = None
    ) -> tuple[list[dict[str, Any]], dict | None]:
        """翻页：load_more_key={'page': N, 'fetched': M, 'total': T}.

        返回 (nodes, next_key)；next_key=None 表示已到末页.
        """
        if load_more_key is None:
            page = 1
            fetched = 0
            total = None
        else:
            page = load_more_key.get("page", 1)
            fetched = load_more_key.get("fetched", 0)
            total = load_more_key.get("total")

        params = {"uid": self._uid, "page": page, "with_total": "true"}
        try:
            resp = await self._http.get(FAVORITES_LIST, params=params)
        except httpx.RequestError as e:
            raise RuntimeError(f"微博请求失败: {e}") from e

        if resp.status_code in (401, 403):
            raise AuthError(
                f"微博鉴权失败（HTTP {resp.status_code}），请更新 WEIBO_COOKIE / WEIBO_XSRF_TOKEN"
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"微博接口 HTTP {resp.status_code}：{resp.text[:200]}")

        try:
            payload = resp.json()
        except ValueError as e:
            raise RuntimeError(f"微博接口返回非 JSON：{resp.text[:200]}") from e

        ok = payload.get("ok")
        if ok == -100 or ok == 0:
            # ok=-100 通常是未登录；ok=0 也可能是错误
            msg = payload.get("msg") or payload.get("url") or "未知错误"
            raise AuthError(f"微博业务错误（ok={ok}）：{msg}")

        data = payload.get("data") or {}
        nodes = data.get("status") or []
        total_now = data.get("total_number")
        if total is None and total_now is not None:
            total = total_now

        # 注入相对收藏时间（ISO 字符串，可被 JSON 序列化进 raw_json）
        for n in nodes:
            ts = self._fav_t0 - self._fav_counter * _FAV_TIME_STEP
            n["_collected_at_iso"] = ts.isoformat()
            self._fav_counter += 1

        fetched_new = fetched + len(nodes)
        # 判断是否还有下一页
        has_more = bool(nodes) and (total is None or fetched_new < total)
        next_key = (
            {"page": page + 1, "fetched": fetched_new, "total": total}
            if has_more
            else None
        )
        return nodes, next_key
