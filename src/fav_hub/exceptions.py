"""自定义异常 —— 让 service / api 层能区分鉴权问题、上游错误和忙碌占用."""


class JikeError(Exception):
    """基类."""


class AuthError(JikeError):
    """Token / Cookie 失效，需要用户重新配置."""


class GraphQLError(JikeError):
    """即刻 GraphQL 接口返回业务错误."""

    def __init__(self, errors: list[dict]):
        super().__init__(str(errors))
        self.errors = errors


class CrawlBusyError(JikeError):
    """已经有一次爬取正在进行，拒绝重复触发."""
