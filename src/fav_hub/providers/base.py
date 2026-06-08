"""Provider 抽象 —— 每个平台的 client + parser + 元数据打包成一个 Provider 实例.

调用方（service.py、api/）通过 Provider 拿到平台特定行为，不再硬编码任何平台.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol


class CrawlerClient(Protocol):
    """平台 HTTP 客户端抽象."""

    async def fetch_page(
        self, load_more_key: Any | None
    ) -> tuple[list[dict[str, Any]], Any | None]:
        """拉取一页节点；返回 (nodes, next_load_more_key)；末页 next_key=None."""
        ...

    async def close(self) -> None: ...

    async def __aenter__(self) -> "CrawlerClient": ...

    async def __aexit__(self, exc_type, exc, tb) -> None: ...


class CrawlerParser(Protocol):
    """平台数据解析抽象 —— 把原始节点转成 Favorite 入参 dict."""

    platform: str   # "jike" / "weibo"

    def parse(self, node: dict[str, Any]) -> dict[str, Any]:
        """返回 Favorite 入参 dict（不含 id / 已含 external_id、platform）.

        平台专属嵌套字段统一放进 ``platform_extra`` dict 内（如 jike topic / weibo retweeted_status）.
        """
        ...

    def jump_url(self, fav_like: dict[str, Any]) -> str:
        """生成跳回原平台的 URL.

        ``fav_like`` 可能是 ORM Favorite 的字典化表示，也可能是 parse() 输出.
        至少含 external_id 和 type/platform_extra 用于区分子类型（如 jike REPOST / ORIGINAL_POST）.
        """
        ...


@dataclass(frozen=True)
class Provider:
    """一个平台的全部配置打包."""
    name: str                                       # "jike"
    label: str                                      # "即刻"
    color: str                                      # 前端徽章用 tailwind 颜色（如 "amber"）
    badge_text: str                                 # 徽章显示文字（如 "即刻"）
    parser: CrawlerParser
    auth_configured: Callable[[Any], bool]          # (settings) -> bool
    make_client: Callable[[Any], CrawlerClient]     # (settings) -> CrawlerClient
    incremental_dry_pages: int = 2                  # 连续 N 页 0 新增即停增量

    def __repr__(self) -> str:  # 简化日志
        return f"Provider({self.name})"
