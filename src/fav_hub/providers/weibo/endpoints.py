"""微博接口路径常量."""

BASE_URL = "https://weibo.com"

# 收藏列表：GET /ajax/favorites/all_fav?uid={uid}&page={page}&with_total=true
# 返回 {ok:1, data:{status:[...], total_number:N}}
FAVORITES_LIST = "/ajax/favorites/all_fav"

ORIGIN = "https://weibo.com"
# referer 必须形如 https://weibo.com/u/page/fav/{uid} 才不会触发 403
REFERER_TEMPLATE = "https://weibo.com/u/page/fav/{uid}"
