"""FastAPI 入口 —— 启动时建表，挂载静态资源与全部路由."""
import logging
import shutil
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlmodel import Session, select

from .api import ai as ai_router
from .api import crawl as crawl_router
from .api import favorites as favorites_router
from .config import get_settings
from .database import create_db_and_tables, engine
from .models import CrawlJob
from .providers import ALL_PROVIDERS
from .web import routes as web_routes

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


def _reap_orphaned_running_jobs() -> None:
    """启动时把所有 status='running' 的 job 标 failed —— 上次进程留下的孤儿任务."""
    with Session(engine) as session:
        stale = session.exec(
            select(CrawlJob).where(CrawlJob.status == "running")
        ).all()
        for job in stale:
            job.status = "failed"
            job.stop_reason = "process_restart"
            job.error_message = "服务重启时该任务仍在 running 状态；已自动复位。"
            job.finished_at = datetime.utcnow()
            session.add(job)
        if stale:
            session.commit()
            log.warning(
                "启动时复位 %d 条遗留 running job：%s",
                len(stale), [(j.platform, j.id) for j in stale],
            )


def _ensure_jike_id_nullable() -> None:
    """v0.1 → v0.2 schema 修复：favorite.jike_id 改为 nullable 且去掉 UNIQUE.

    背景：v0.1 时 jike_id NOT NULL UNIQUE，多平台后微博条目 jike_id=NULL 会触发
    NOT NULL 约束失败。SQLite 不支持直接 ALTER COLUMN，需要 recreate table.
    幂等：检测到已是正确 schema 时直接返回，不重复重建.
    """
    with engine.connect() as conn:
        cols = list(conn.execute(text("PRAGMA table_info('favorite')")))
        jike_col = next((c for c in cols if c[1] == "jike_id"), None)
        if not jike_col:
            return  # 表里没 jike_id 列，无需修复
        # PRAGMA table_info 返回 (cid, name, type, notnull, dflt_value, pk)
        notnull = jike_col[3] == 1

        # 精确检测：是否存在「仅含 jike_id 的 UNIQUE 索引」
        has_unique_jike_only = False
        index_list = list(conn.execute(text("PRAGMA index_list('favorite')")))
        for row in index_list:
            # PRAGMA index_list 返回 (seq, name, unique, origin, partial)
            name, is_unique = row[1], row[2]
            if not is_unique:
                continue
            cols_in_idx = [
                r[2] for r in conn.execute(text(f"PRAGMA index_info('{name}')"))
            ]
            if cols_in_idx == ["jike_id"]:
                has_unique_jike_only = True
                break

        if not notnull and not has_unique_jike_only:
            return  # schema 已经正确，跳过

    log.warning("检测到旧 schema（jike_id NOT NULL / UNIQUE），开始一次性重建 favorite 表...")
    # 备份
    settings = get_settings()
    if settings.database_url.startswith("sqlite:///"):
        db_path = Path(settings.database_url.removeprefix("sqlite:///"))
        if db_path.exists():
            backup = db_path.with_suffix(
                f".bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
            )
            shutil.copy2(db_path, backup)
            log.warning("已备份原 db 到 %s", backup)

    with engine.begin() as conn:
        # 取当前 favorite 表所有列名（按顺序），用于 INSERT 列对齐
        col_rows = list(conn.execute(text("PRAGMA table_info('favorite')")))
        col_names = [c[1] for c in col_rows]
        cols_csv = ", ".join(col_names)

        # 创建新表：jike_id nullable + 非 UNIQUE（其他保持兼容当前模型）
        conn.execute(text("""
            CREATE TABLE favorite_new (
                id INTEGER NOT NULL PRIMARY KEY,
                platform TEXT NOT NULL,
                external_id TEXT NOT NULL,
                jike_id VARCHAR,
                type VARCHAR NOT NULL,
                content VARCHAR NOT NULL DEFAULT '',
                pictures JSON,
                urls_in_text JSON,
                video JSON,
                link_info JSON,
                repost_target JSON,
                topic JSON,
                platform_extra JSON,
                user_id VARCHAR NOT NULL,
                username VARCHAR NOT NULL DEFAULT '',
                screen_name VARCHAR NOT NULL DEFAULT '',
                user_avatar VARCHAR,
                like_count INTEGER NOT NULL DEFAULT 0,
                comment_count INTEGER NOT NULL DEFAULT 0,
                repost_count INTEGER NOT NULL DEFAULT 0,
                post_created_at DATETIME NOT NULL,
                collected_at DATETIME NOT NULL,
                summary VARCHAR,
                tags JSON,
                ai_model VARCHAR,
                ai_processed_at DATETIME,
                raw_json JSON,
                updated_at DATETIME NOT NULL
            )
        """))
        # 拷数据（只拷新旧都有的列；platform/external_id 若旧为空，platform 兜底 jike，external_id 兜底 jike_id）
        conn.execute(text(f"""
            INSERT INTO favorite_new ({cols_csv})
            SELECT {cols_csv} FROM favorite
        """))
        conn.execute(text(
            "UPDATE favorite_new SET platform='jike' WHERE platform IS NULL OR platform=''"
        ))
        conn.execute(text(
            "UPDATE favorite_new SET external_id=jike_id "
            "WHERE (external_id IS NULL OR external_id='') AND jike_id IS NOT NULL"
        ))
        conn.execute(text("DROP TABLE favorite"))
        conn.execute(text("ALTER TABLE favorite_new RENAME TO favorite"))
        # 重建索引
        conn.execute(text(
            "CREATE UNIQUE INDEX uq_platform_external ON favorite(platform, external_id)"
        ))
        conn.execute(text(
            "CREATE INDEX ix_fav_platform_collected ON favorite(platform, collected_at)"
        ))
        conn.execute(text("CREATE INDEX ix_fav_user_time ON favorite(user_id, post_created_at)"))
        conn.execute(text("CREATE INDEX ix_favorite_jike_id ON favorite(jike_id)"))
        conn.execute(text("CREATE INDEX ix_favorite_platform ON favorite(platform)"))
        conn.execute(text("CREATE INDEX ix_favorite_external_id ON favorite(external_id)"))
        conn.execute(text("CREATE INDEX ix_favorite_user_id ON favorite(user_id)"))
        conn.execute(text("CREATE INDEX ix_favorite_post_created_at ON favorite(post_created_at)"))
    log.warning("favorite 表 schema 重建完成（jike_id 已可空 + 去 UNIQUE）")


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    create_db_and_tables()
    _ensure_jike_id_nullable()
    _reap_orphaned_running_jobs()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="收藏聚合 fav-hub",
        description="多平台（即刻 / 微博）本地收藏整理工具",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web_routes.router)
    app.include_router(crawl_router.router)
    app.include_router(favorites_router.router)
    app.include_router(ai_router.router)

    @app.get("/healthz", tags=["meta"])
    def healthz():
        return {
            "ok": True,
            "enabled_providers": settings.enabled_providers(),
            "all_providers": [
                {
                    "name": p.name,
                    "label": p.label,
                    "color": p.color,
                    "configured": p.auth_configured(settings),
                }
                for p in ALL_PROVIDERS.values()
            ],
            "ai_provider": settings.ai_provider,
        }

    return app


app = create_app()
