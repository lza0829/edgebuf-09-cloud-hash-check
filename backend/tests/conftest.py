"""pytest 公共夹具：每个用例独立临时库，互不污染。"""
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import 连接  # noqa: E402
from app.main import app  # noqa: E402
from app.modules import 边缓栈  # noqa: E402


@pytest.fixture
def 料袋根() -> Path:
    from app.modules.云落哈希对拍 import 料袋根目录

    return 料袋根目录()


@pytest.fixture
def db_env(tmp_path, monkeypatch):
    d = tmp_path / "边缓数据"
    d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("数据目录", str(d))
    return d


@pytest.fixture
def client(db_env):
    with TestClient(app) as c:
        r = c.post("/api/清场归零")
        assert r.status_code == 200, r.text
        yield c


@pytest.fixture
def conn(db_env):
    c = 连接()
    边缓栈.清场归零(c)
    try:
        yield c
    finally:
        c.close()


def 造ok两路(client, 场景: dict) -> list[str]:
    """按 cloud_hash_ok/场景.json 把两路差分登记进库，返回差分号。"""
    ids = []
    for d in 场景["两路"]:
        r = client.post(
            "/api/记差分",
            json={
                "环号": 场景["环号"],
                "路号": d["路号"],
                "材料": d["材料"],
                "起序": d["起序"],
                "止序": d["止序"],
                "差分号": d["差分号"],
            },
        )
        assert r.status_code == 200, r.text
        ids.append(r.json()["差分号"])
    return ids


def 合ok(client, 场景: dict, ids: list[str] | None = None, key: str = "") -> dict:
    if ids is None:
        ids = [d["差分号"] for d in 场景["两路"]]
    body = {"环号": 场景["环号"], "差分号A": ids[0], "差分号B": ids[1]}
    if key:
        body["幂等键"] = key
    r = client.post("/api/合并差分", json=body)
    assert r.status_code == 200, r.text
    return r.json()
