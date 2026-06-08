"""共享依赖：按 platform 取 CrawlerService 单例、Summarizer 工厂."""
from typing import Annotated

from fastapi import Depends, HTTPException, Path

from ..ai import NoopSummarizer, Summarizer
from ..config import Settings, get_settings
from ..providers import ALL_PROVIDERS, Provider
from ..providers.service import CrawlerService

SettingsDep = Annotated[Settings, Depends(get_settings)]

# platform -> CrawlerService 单例（每个 provider 独立 lock，互不阻塞）
_services: dict[str, CrawlerService] = {}


def get_crawler_for(platform: str) -> CrawlerService:
    if platform not in ALL_PROVIDERS:
        raise HTTPException(status_code=404, detail=f"未知 platform: {platform}")
    settings = get_settings()
    if platform not in _services:
        _services[platform] = CrawlerService(ALL_PROVIDERS[platform], settings)
    return _services[platform]


def enabled_providers_dep(settings: SettingsDep) -> list[Provider]:
    names = settings.enabled_providers()
    return [ALL_PROVIDERS[n] for n in names if n in ALL_PROVIDERS]


EnabledProvidersDep = Annotated[list[Provider], Depends(enabled_providers_dep)]


def get_summarizer(settings: SettingsDep) -> Summarizer:
    # 未来按 settings.ai_provider 分支返回 ClaudeSummarizer / OpenAICompatSummarizer
    return NoopSummarizer()


SummarizerDep = Annotated[Summarizer, Depends(get_summarizer)]
