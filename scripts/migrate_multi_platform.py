"""把 v0.1（单平台 jike）数据库迁移到 v0.2（多 provider fav-hub）.

变更概览：
- data/jike.db → data/fav.db（重命名）
- favorite 表加 platform / external_id / platform_extra 列
- 老数据自动填 platform='jike', external_id=jike_id
- crawl_job 表加 platform 列，老任务填 'jike'
- 建立 UNIQUE(platform, external_id) 索引

幂等：列已存在则跳过；可重复运行。
事务：失败时回滚，不会留下半成品。

用法：
    uv run python scripts/migrate_multi_platform.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_DB = ROOT / "data" / "jike.db"
NEW_DB = ROOT / "data" / "fav.db"


def col_exists(cur: sqlite3.Cursor, table: str, col: str) -> bool:
    cur.execute(f"PRAGMA table_info({table})")
    return any(row[1] == col for row in cur.fetchall())


def index_exists(cur: sqlite3.Cursor, name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (name,))
    return cur.fetchone() is not None


def step_rename_db() -> Path:
    """把 jike.db 改名为 fav.db；若 fav.db 已存在则跳过，提示用户."""
    if NEW_DB.exists():
        if OLD_DB.exists():
            print(f"⚠️  {NEW_DB.name} 已存在；{OLD_DB.name} 还在原位。")
            print("   如果是首次迁移失败需要重做，请先手动删除其中一个。")
        else:
            print(f"✓ 已是 {NEW_DB.name}")
        return NEW_DB
    if not OLD_DB.exists():
        print(f"❌ 找不到 {OLD_DB} 也找不到 {NEW_DB}，无可迁移")
        sys.exit(1)
    OLD_DB.rename(NEW_DB)
    print(f"✓ {OLD_DB.name} → {NEW_DB.name}")
    return NEW_DB


def step_alter_favorite(cur: sqlite3.Cursor) -> dict[str, int]:
    """加 platform / external_id / platform_extra；老数据回填."""
    added = []
    if not col_exists(cur, "favorite", "platform"):
        cur.execute("ALTER TABLE favorite ADD COLUMN platform TEXT")
        added.append("platform")
    if not col_exists(cur, "favorite", "external_id"):
        cur.execute("ALTER TABLE favorite ADD COLUMN external_id TEXT")
        added.append("external_id")
    if not col_exists(cur, "favorite", "platform_extra"):
        cur.execute("ALTER TABLE favorite ADD COLUMN platform_extra JSON")
        added.append("platform_extra")
    print(f"✓ favorite 新增列：{added or '（无，已全部存在）'}")

    # 回填：老数据全部是 jike
    cur.execute("UPDATE favorite SET platform='jike' WHERE platform IS NULL OR platform=''")
    p_filled = cur.rowcount
    cur.execute(
        "UPDATE favorite SET external_id=jike_id "
        "WHERE (external_id IS NULL OR external_id='') AND jike_id IS NOT NULL"
    )
    e_filled = cur.rowcount
    return {"platform_filled": p_filled, "external_id_filled": e_filled}


def step_create_indexes(cur: sqlite3.Cursor) -> None:
    if not index_exists(cur, "uq_platform_external"):
        cur.execute(
            "CREATE UNIQUE INDEX uq_platform_external ON favorite(platform, external_id)"
        )
        print("✓ 创建 UNIQUE INDEX uq_platform_external")
    else:
        print("✓ UNIQUE INDEX uq_platform_external 已存在")

    if not index_exists(cur, "ix_fav_platform_collected"):
        cur.execute(
            "CREATE INDEX ix_fav_platform_collected ON favorite(platform, collected_at)"
        )
        print("✓ 创建 INDEX ix_fav_platform_collected")


def step_alter_crawl_job(cur: sqlite3.Cursor) -> int:
    if not col_exists(cur, "crawl_job", "platform"):
        cur.execute("ALTER TABLE crawl_job ADD COLUMN platform TEXT")
        print("✓ crawl_job 新增列：platform")
    cur.execute("UPDATE crawl_job SET platform='jike' WHERE platform IS NULL OR platform=''")
    return cur.rowcount


def main() -> int:
    print(f"[migrate] 目标 DB：{NEW_DB}\n")
    db_path = step_rename_db()

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("BEGIN")
        fav_result = step_alter_favorite(cur)
        step_create_indexes(cur)
        cj_filled = step_alter_crawl_job(cur)
        conn.commit()
        print()
        print("=== 迁移成功 ===")
        print(f"favorite.platform 回填 {fav_result['platform_filled']} 行")
        print(f"favorite.external_id 回填 {fav_result['external_id_filled']} 行")
        print(f"crawl_job.platform 回填 {cj_filled} 行")

        # 汇总
        cur.execute("SELECT platform, COUNT(*) FROM favorite GROUP BY platform")
        for plat, cnt in cur.fetchall():
            print(f"  · platform={plat}: {cnt} 条收藏")
        return 0
    except Exception as e:
        conn.rollback()
        print(f"\n❌ 迁移失败已回滚：{type(e).__name__}: {e}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
