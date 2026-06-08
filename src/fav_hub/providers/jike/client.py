"""即刻 REST API 客户端（实现 CrawlerClient Protocol）.

device_id 持久化到 data/.device_id，避免每次启动换 UUID 触发即刻风控.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

import httpx

from ...config import Settings
from ...exceptions import AuthError
from .endpoints import BASE_URL, COLLECTIONS_LIST

log = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _device_id_file() -> Path:
    return Path("data") / ".device_id"


def get_or_create_device_id() -> str:
    f = _device_id_file()
    if f.exists():
        v = f.read_text().strip()
        if v:
            return v
    v = str(uuid.uuid4())
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(v)
    log.info("生成新的 jike device_id 并写入 %s", f)
    return v


class JikeClient:
    def __init__(self, settings: Settings, *, timeout: float = 30.0):
        self._settings = settings
        self._device_id = get_or_create_device_id()
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=timeout,
            headers=self._build_headers(),
            http2=False,
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {
            "content-type": "application/json",
            "origin": "https://web.okjike.com",
            "referer": "https://web.okjike.com/",
            "user-agent": DEFAULT_USER_AGENT,
            "x-jike-device-id": self._device_id,
        }
        if self._settings.jike_access_token:
            headers["x-jike-access-token"] = self._settings.jike_access_token.strip()
        if self._settings.jike_cookie:
            headers["cookie"] = self._settings.jike_cookie.strip()
        return headers

    async def __aenter__(self) -> "JikeClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        await self._http.aclose()

    async def fetch_page(
        self, load_more_key: dict | None = None
    ) -> tuple[list[dict[str, Any]], dict | None]:
        payload: dict[str, Any] = {"loadMoreKey": load_more_key}
        try:
            resp = await self._http.post(COLLECTIONS_LIST, json=payload)
        except httpx.RequestError as e:
            raise RuntimeError(f"即刻请求失败: {e}") from e

        if resp.status_code in (401, 403):
            raise AuthError(
                f"即刻鉴权失败（HTTP {resp.status_code}），请更新 JIKE_ACCESS_TOKEN"
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"即刻接口 HTTP {resp.status_code}：{resp.text[:200]}")

        try:
            data = resp.json()
        except ValueError as e:
            raise RuntimeError(f"即刻接口返回非 JSON：{resp.text[:200]}") from e

        if isinstance(data, dict):
            err_code = data.get("error")
            if err_code:
                msg = data.get("errorMessage") or data.get("toast") or str(err_code)
                if err_code in ("E_INVALID_ACCESS_TOKEN", "E_LOGIN_REQUIRED", "E_USER_DELETED"):
                    raise AuthError(f"即刻鉴权失败：{msg}")
                raise RuntimeError(f"即刻业务错误（code={err_code}）：{msg}")

        nodes = data.get("data") or []
        next_key = data.get("loadMoreKey")
        return nodes, next_key
