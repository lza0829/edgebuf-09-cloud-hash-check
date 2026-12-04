import os
import sqlite3
from pathlib import Path

数据目录 = Path(os.environ.get("数据目录", Path(__file__).resolve().parent.parent / "data"))
预置目录 = Path(
    os.environ.get("预置目录")
    or (Path(__file__).resolve().parent.parent.parent / "fixtures")
)
库路径 = 数据目录 / "边缓.db"


def 当前库路径() -> Path:
    """每次连接时解析，保证测试用 monkeypatch 改 数据目录 即时生效。"""
    return Path(os.environ.get("数据目录", str(数据目录))) / "边缓.db"


def 连接() -> sqlite3.Connection:
    路径 = 当前库路径()
    路径.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(路径, timeout=5.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    c.execute("PRAGMA busy_timeout = 5000")
    return c
