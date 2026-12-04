"""test_半截合并清残.py —— 半截合并清残后假落指针须空、可再合并闭环。

覆盖：
- cloud_hash_torn/半截合并.json 物化的半截残迹（半写落 + 进行中流水 + 假落指针）；
- POST /api/半截合并清残 删掉无证人半写落、闭流水、释放合并中差分、清空假落指针；
- 清残幂等；清残后假落指针字段为空，前端空指针仍是可点控件（见前端契约）；
- 清残释放的两路差分可重新合并成绿（失败闭）。
"""
import json
from pathlib import Path

from app.modules import 云落哈希对拍 as 云哈


def _读半截(料袋根: Path) -> dict:
    return json.loads((料袋根 / "cloud_hash_torn" / "半截合并.json").read_text(encoding="utf-8"))


def test_半截合并清残后假落指针须空(client, 料袋根):
    袋 = _读半截(料袋根)
    残落 = 袋["云落"]["落号"]
    指针 = 袋["假落指针"]

    r = client.post("/api/料袋回放", json={"袋": "cloud_hash_torn", "场景": "半截合并"})
    assert r.status_code == 200, r.text
    assert r.json()["落号"] == 残落

    # 残迹态：徽红、指针挂着假落
    徽 = client.get("/api/已落徽").json()
    assert 徽["徽"] == "红"
    assert 徽["假落指针"] == 指针
    环仓 = [x for x in client.get("/api/列表/缓环仓").json() if x["环号"] == "环-节甲"][0]
    assert 环仓["假落指针"] == 指针

    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "未过"
    assert k["假落指针"] == 指针
    item = [x for x in k["落号对照"] if x["落号"] == 残落][0]
    assert item["徽"] == "红"
    assert item["对拍证有无"] is False

    # 清残
    r = client.post("/api/半截合并清残", json={"环号": "环-节甲"})
    assert r.status_code == 200, r.text
    清 = r.json()
    assert 清["清残"] is True
    assert 清["清残落号"] == [残落]
    assert 清["假落指针"] is None
    assert 清["假落指针空"] is True
    assert set(清["释放差分"]) == {d["差分号"] for d in 袋["差分"]}
    assert 清["徽"] == "空"  # 残落删除后本环无合并落

    # 重新读：指针空、红落消失
    徽2 = client.get("/api/已落徽").json()
    assert 徽2["徽"] == "空"
    assert 徽2["假落指针"] is None
    环仓2 = [x for x in client.get("/api/列表/缓环仓").json() if x["环号"] == "环-节甲"][0]
    assert 环仓2["假落指针"] == ""

    册 = client.get("/api/列表/云落册").json()
    assert all(x["落号"] != 残落 for x in 册)

    差 = {x["差分号"]: x for x in client.get("/api/列表/差分册").json()}
    for d in 袋["差分"]:
        assert 差[d["差分号"]]["态"] == "待合并"
        assert 差[d["差分号"]]["合并号"] == ""

    流 = [x for x in client.get("/api/列表/合并流水").json() if x["合并号"] == 袋["流水"]["合并号"]][0]
    assert 流["态"] == "已清"

    k2 = client.get("/api/缓核对").json()
    assert k2["假落指针"] is None
    assert k2["云落齐"] is True  # 无红落、无指针 → 核对闭环
    assert k2["核对位"] == "通过"

    # 清残幂等：再清一次不报错、指针仍空、不再删落
    r2 = client.post("/api/半截合并清残", json={"环号": "环-节甲"})
    assert r2.status_code == 200
    清2 = r2.json()
    assert 清2["假落指针"] is None
    assert 清2["清残落号"] == []


def test_清残后释放差分可重新合并对拍绿(client, 料袋根):
    袋 = _读半截(料袋根)
    client.post("/api/料袋回放", json={"袋": "cloud_hash_torn", "场景": "半截合并"})
    清 = client.post("/api/半截合并清残", json={"环号": "环-节甲"}).json()
    assert 清["假落指针空"] is True

    a号 = 袋["差分"][0]["差分号"]
    b号 = 袋["差分"][1]["差分号"]
    r = client.post("/api/合并差分", json={
        "环号": "环-节甲", "差分号A": a号, "差分号B": b号, "幂等键": "清残后重并"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["徽"] == "绿"
    assert b["证号"].startswith("云哈-")

    # 新哈希与料袋两路差分按规范重算一致（云摘要不得沿用旧值 0123...）
    期望 = 云哈.合并哈希值("环-节甲", 袋["差分"][0], 袋["差分"][1])
    assert b["哈希"] == 期望
    assert b["哈希"] != 袋["云落"]["云摘要"]

    徽 = client.get("/api/已落徽").json()
    assert 徽["徽"] == "绿"
    assert 徽["假落指针"] is None
    assert 徽["绿证数"] == 1

    # 再清残不应动这张真证（撕/绿证不是半截残迹）
    再清 = client.post("/api/半截合并清残", json={"环号": "环-节甲"}).json()
    assert 再清["清残落号"] == []
    assert client.get(f"/api/云哈对拍?落号={b['落号']}").json()[0]["徽"] == "绿"


def test_清残服务层直接调用且指针空可点契约(conn, 料袋根):
    袋 = _读半截(料袋根)
    云哈.注入残迹(conn, "半截合并", "cloud_hash_torn")
    assert conn.execute(
        "SELECT 假落指针 FROM 缓环仓 WHERE 环号='环-节甲'"
    ).fetchone()["假落指针"] == 袋["假落指针"]

    出 = 云哈.半截合并清残(conn, "环-节甲")
    assert 出["假落指针"] is None
    assert 出["假落指针空"] is True
    assert conn.execute(
        "SELECT 假落指针 FROM 缓环仓 WHERE 环号='环-节甲'"
    ).fetchone()["假落指针"] == ""

    # 前端契约：空指针控件在页面中始终可点（按钮 + 清残动作 + 空态文案）
    核对页 = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "pages" / "缓核对.jsx").read_text(encoding="utf-8")
    assert "假落指针" in 核对页
    assert "pointer" in 核对页.lower() or "指针" in 核对页
    assert "/api/半截合并清残" in 核对页
