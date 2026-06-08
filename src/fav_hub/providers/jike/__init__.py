"""即刻 Provider 实例."""
from ...config import Settings
from ..base import Provider
from .client import JikeClient
from .parser import JikeParser


def _auth_configured(settings: Settings) -> bool:
    return bool(settings.jike_access_token.strip() or settings.jike_cookie.strip())


def _make_client(settings: Settings) -> JikeClient:
    return JikeClient(settings)


JIKE_PROVIDER = Provider(
    name="jike",
    label="即刻",
    color="amber",
    badge_text="即刻",
    parser=JikeParser(),
    auth_configured=_auth_configured,
    make_client=_make_client,
    incremental_dry_pages=2,
)
