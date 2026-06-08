"""删除 SQLite 数据库文件 —— 用法：uv run python scripts/reset_db.py."""
from __future__ import annotations

import sys
from pathlib import Path

# 让脚本能 import fav_hub
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fav_hub.config import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    url = settings.database_url
    if not url.startswith("sqlite:///"):
        print(f"不是 SQLite，跳过：{url}")
        return 0
    db_path = Path(url.removeprefix("sqlite:///"))
    if db_path.exists():
        db_path.unlink()
        print(f"已删除 {db_path}")
    else:
        print(f"文件不存在，无需删除：{db_path}")
    print("下次启动 fav_hub 时会自动重建表。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
