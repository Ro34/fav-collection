# fav-hub — 多平台收藏本地整理

把你在不同社交平台的「我的收藏」拉到本地 SQLite，用一个简洁的 Web 页面浏览、搜索、筛选。AI 总结接口预留中。

**当前支持**：
- ✅ 即刻（jike）
- 🟡 微博（weibo）—— 架构已完成，接口实现待用户提供 DevTools 抓包数据
- ⏸ 小红书（xhs）—— 暂不支持（高维护成本）

## 特性

- 多平台聚合：一个页面浏览所有平台收藏，按平台 / 作者 / 关键词 / 时间 / 类型 / 是否含图筛选
- 卡片显示平台徽章（即刻=黄色、微博=红色），跳转回原平台
- 各平台独立爬取按钮 + 独立锁，互不阻塞
- 鉴权失效按平台分别红条提示
- 数据 100% 留在本地 SQLite，零外发
- `Summarizer` Protocol 已预留 AI 总结，未来接 Claude / OpenAI 兼容无需改主流程

## 快速开始

```bash
# 1. 安装依赖
uv sync

# 2. 准备配置
cp .env.example .env
```

打开 `.env`，至少填一个平台的鉴权（详见各平台的「Token 获取」小节）。

### 即刻 Token 获取

1. 浏览器登录 <https://web.okjike.com/>
2. 打开 DevTools（F12）→ Network 面板
3. 在网页上做任何操作（如刷新「我的收藏」），找到一个发往 `api.ruguoapp.com/1.0/...` 的请求
4. 在 Request Headers 里复制 `x-jike-access-token` 的完整值
5. 粘贴到 `.env` 的 `JIKE_ACCESS_TOKEN=` 后

### 微博 Cookie 获取（待实现）

骨架已就绪，但 `WeiboClient.fetch_page` 还没有真实接口路径。需要您：

1. 浏览器登录 <https://weibo.com> 打开「我的收藏」页面
2. DevTools → Network → 过滤 `xhr`
3. 滚动收藏列表加载下一页
4. 找到 1~2 个明显是「列表数据」的请求（URL 含 `fav` / `favorites` / `getIndex`）
5. 右键「Copy → Copy as cURL (bash)」+ 在 Preview 里展开第一条 → Copy Object，把这两份贴给项目维护者

我会据此完成 `providers/weibo/{endpoints,client,parser}.py`。

### 启动

```bash
uv run uvicorn fav_hub.main:app --host 127.0.0.1 --port 8000 --reload
```

访问 <http://127.0.0.1:8000/>，顶部对应平台的 `⤓` 按钮开始全量爬取，`⟳` 是增量。

## 从旧版（jike-fav v0.1）升级

v0.2 改名为 fav-hub，数据库结构有变化。**老用户必须跑一次迁移**：

```bash
uv sync
uv run python scripts/migrate_multi_platform.py
```

迁移会：
- 把 `data/jike.db` 改名为 `data/fav.db`
- 给 `favorite` 表加 `platform` / `external_id` / `platform_extra` 列
- 老 1803 条数据自动填 `platform='jike'`
- `jike_id` 列保留用于兼容，可放心使用

## 主要 API

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/crawl?platform=jike` | 触发该平台爬取 |
| GET  | `/api/crawl/status?platform=jike` | 该平台最近一次状态 |
| GET  | `/api/crawl/statuses` | 所有平台最近状态 dict |
| GET  | `/api/favorites` | 列表筛选；支持 `platforms=jike,weibo` 多选 + 其他过滤 |
| GET  | `/api/favorites/{id}` | 详情，可选 `?include_raw=true` |
| GET  | `/api/favorites/authors?platform=jike` | 作者聚合（按 platform 可选过滤） |
| POST | `/api/favorites/{id}/summarize` | AI 总结占位（返回 501） |
| GET  | `/healthz` | 含 enabled_providers / all_providers |

完整 OpenAPI 文档：<http://127.0.0.1:8000/docs>

## 项目结构

```
src/fav_hub/
├── main.py                    # FastAPI 入口
├── config.py                  # 多 provider 配置 + enabled_providers()
├── database.py
├── exceptions.py
├── models/
│   ├── favorite.py            # 含 platform + external_id 联合唯一键
│   └── crawl_job.py           # 含 platform 字段
├── schemas/favorite.py        # FavoriteRead 含 platform / external_id / platform_extra
├── providers/                 # ⭐ Provider 抽象层
│   ├── base.py                # CrawlerClient / CrawlerParser Protocol + Provider 数据类
│   ├── common.py              # 时间解析、按 (platform, external_id) upsert
│   ├── service.py             # 爬取编排（平台无关）
│   ├── __init__.py            # registry: ALL_PROVIDERS
│   ├── jike/                  # 即刻实现
│   │   ├── endpoints.py
│   │   ├── client.py
│   │   ├── parser.py
│   │   └── __init__.py
│   └── weibo/                 # 微博骨架（待填实现）
│       └── ...
├── api/
│   ├── deps.py                # platform→CrawlerService 工厂
│   ├── crawl.py               # POST /api/crawl?platform=... 
│   ├── favorites.py           # 列表+platforms CSV 过滤
│   └── ai.py
├── ai/                        # Summarizer Protocol + Noop
├── web/routes.py              # GET /
├── templates/
│   ├── base.html
│   ├── index.html             # 顶部多平台按钮、侧边平台多选
│   └── partials/
│       ├── favorite_card.html  # 平台徽章
│       └── platform_badge.html
└── static/{app.css?v=5, app.js?v=5}
scripts/{reset_db.py, migrate_multi_platform.py}
```

## 数据库重置

```bash
uv run python scripts/reset_db.py        # 删除 data/fav.db
# 下次启动会自动建表，但不会自动迁移老数据
```

## 启用 AI 总结（未来）

1. 在 `.env` 配置 `JIKE_AI_PROVIDER=anthropic` 与 `JIKE_AI_API_KEY=...`
2. 在 `src/fav_hub/ai/` 下新增 `claude.py`，实现 `Summarizer` 协议
3. 修改 `src/fav_hub/api/deps.py::get_summarizer`，按 `settings.ai_provider` 返回新实现
4. 其它代码与前端不动；POST `/api/favorites/{id}/summarize` 自然生效

## 注意

- 即刻 Token 大约几天到几周过期；微博 Cookie 同样。失效时前端会显示红色横幅。
- 默认每页爬取间隔 1 秒，全量爬取上限 200 页（`JIKE_REQUEST_INTERVAL_MS` / `JIKE_MAX_PAGES_FULL`）。
- 程序只监听 `127.0.0.1`，不要暴露公网；数据库未加密，请勿提交 `.env` 与 `data/`。
- SOCKS 代理用户：如启动报 `socksio` 缺失，已在依赖中包含 `httpx[socks]`，`uv sync` 自动装。
