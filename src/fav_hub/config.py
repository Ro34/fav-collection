"""集中加载本地配置.

从 .env 读取多 provider 配置。字段名小写带 provider 前缀（如 jike_access_token），
.env 里写大写带下划线（JIKE_ACCESS_TOKEN）即可自动映射 —— pydantic-settings 字段匹配大小写不敏感.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ===== 通用 =====
    database_url: str = "sqlite:///./data/fav.db"
    request_interval_ms: int = 1000
    max_pages_full: int = 200

    # ===== AI（本期未启用，留接口）=====
    ai_provider: str = "noop"
    ai_api_key: str = ""
    ai_model: str = ""

    # ===== 即刻 =====
    jike_access_token: str = ""     # .env: JIKE_ACCESS_TOKEN=...
    jike_cookie: str = ""           # .env: JIKE_COOKIE=...

    # ===== 微博 =====
    weibo_cookie: str = ""          # .env: WEIBO_COOKIE=...  整段 Cookie（含 SUB / SUBP / XSRF-TOKEN）
    weibo_xsrf_token: str = ""      # .env: WEIBO_XSRF_TOKEN=... 部分接口要 header 单独传
    weibo_uid: str = ""             # .env: WEIBO_UID=...  您自己的微博 UID（从 weibo.com/u/xxxxx 取数字）

    def enabled_providers(self) -> list[str]:
        """返回当前已配置（鉴权字段非空）的 provider 列表."""
        out: list[str] = []
        if self.jike_access_token.strip() or self.jike_cookie.strip():
            out.append("jike")
        if self.weibo_cookie.strip() and self.weibo_uid.strip():
            out.append("weibo")
        return out

    @property
    def has_auth(self) -> bool:
        return bool(self.enabled_providers())


@lru_cache
def get_settings() -> Settings:
    return Settings()
