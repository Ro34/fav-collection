"""Provider registry —— 所有已实现的 Provider 都在这里登记.

是否「启用」取决于 settings 是否配齐鉴权（auth_configured(settings)）.
"""
from __future__ import annotations

from .base import Provider
from .jike import JIKE_PROVIDER
from .weibo import WEIBO_PROVIDER

# 全量登记表：按 platform 名查找 Provider
ALL_PROVIDERS: dict[str, Provider] = {
    JIKE_PROVIDER.name: JIKE_PROVIDER,
    WEIBO_PROVIDER.name: WEIBO_PROVIDER,
}


def list_providers() -> list[Provider]:
    return list(ALL_PROVIDERS.values())


def get_provider(name: str) -> Provider:
    if name not in ALL_PROVIDERS:
        raise KeyError(f"未知 platform: {name}（已注册：{list(ALL_PROVIDERS)}）")
    return ALL_PROVIDERS[name]


__all__ = ["ALL_PROVIDERS", "Provider", "list_providers", "get_provider"]
