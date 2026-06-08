"""微博 Provider 实例."""
from ...config import Settings
from ..base import Provider
from .client import WeiboClient
from .parser import WeiboParser


def _auth_configured(settings: Settings) -> bool:
    return bool(settings.weibo_cookie.strip() and settings.weibo_uid.strip())


def _make_client(settings: Settings) -> WeiboClient:
    return WeiboClient(settings)


WEIBO_PROVIDER = Provider(
    name="weibo",
    label="微博",
    color="red",
    badge_text="微博",
    parser=WeiboParser(),
    auth_configured=_auth_configured,
    make_client=_make_client,
    incremental_dry_pages=2,
)
