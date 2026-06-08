"""即刻 REST API 路径常量（接口变更只动这里）.

历史：2024 起即刻已从 GraphQL 迁移到 REST，旧的 web-api.okjike.com/api/graphql 已 404.
"""

BASE_URL = "https://api.ruguoapp.com"

# 收藏列表：POST，body = {"loadMoreKey": <上一页返回的 key 或 null>}
COLLECTIONS_LIST = "/1.0/collections/list"
