"""test_抽证假落红.py —— 抽证/撕证/半写/邻落串证 必须红。

叙事顺序：先把证抽掉/撕掉/半写/贴邻落证，系统任何重读都不得再显示
「已落绿」；随后 test_合并哈希对拍.py 再验证正常合并对拍绿。
"""
import csv
import io
import json
from pathlib import Path

import pytest

from app.modules import 云落哈希对拍 as 云哈


def _读(料袋根: Path, 袋: str, 名: str) -> dict:
    return json.loads((料袋根 / 袋 / f"{名}.json").read_text(encoding="utf-8"))


def _造绿合并(client, 料袋根):
    场景 = _读(料袋根, "cloud_hash_ok", "场景")
    for d in 场景["两路"]:
        r = client.post("/api/记差分", json={
            "环号": 场景["环号"], "路号": d["路号"], "材料": d["材料"],
            "起序": d["起序"], "止序": d["止序"], "差分号": d["差分号"]})
        assert r.status_code == 200, r.text
    b = client.post("/api/合并差分", json={
        "环号": 场景["环号"],
        "差分号A": 场景["两路"][0]["差分号"],
        "差分号B": 场景["两路"][1]["差分号"]}).json()
    assert b["徽"] == "绿", b
    return 场景, b


def test_01_抽证后再读已落徽必须红(client, 料袋根):
    _, b = _造绿合并(client, 料袋根)
    落号, 证号 = b["落号"], b["证号"]

    assert client.get("/api/已落徽").json()["徽"] == "绿"

    # 抽证：证号从摘要列抽离
    r = client.post("/api/抽证", json={"落号": 落号})
    assert r.status_code == 200, r.text
    抽 = r.json()
    assert 抽["徽"] == "红"
    assert 抽["错码"] == "证已撕"
    assert 抽["抽离证号"] == 证号

    # 撕证后再读已落徽——必须红，不得假已落绿
    徽 = client.get("/api/已落徽?环号=环-节甲").json()
    assert 徽["徽"] == "红"
    assert 徽["云落齐"] is False
    assert 徽["绿证数"] == 0
    assert 徽["红证数"] == 1

    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "未过"
    assert k["云落齐"] is False
    item = [x for x in k["落号对照"] if x["落号"] == 落号][0]
    assert item["对拍证有无"] is False
    assert item["徽"] == "红"

    # 旧证料再核也不认
    r = client.post("/api/核证", json={"落号": 落号, "证号": 证号, "哈希": b["哈希"]})
    assert r.json()["通过"] is False


def test_02_撕证接口留墓碑同样红(client, 料袋根):
    场景 = _读(料袋根, "cloud_hash_ok", "场景")
    # 用第二对材料造第二条绿落
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "撕证甲料"})
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "乙路", "材料": "撕证乙料"})
    b = client.post("/api/合并差分", json={"环号": "环-节甲"}).json()
    assert b["徽"] == "绿"

    r = client.post("/api/撕云哈证", json={"落号": b["落号"]})
    assert r.status_code == 200
    assert r.json()["徽"] == "红"
    assert r.json()["错码"] == "证已撕"

    row = client.get(f"/api/云哈对拍?落号={b['落号']}").json()[0]
    assert row["徽"] == "红"
    assert row["证有无"] is False
    assert row["错码"] == "证已撕"
    # 证号墓碑仍在，但态为撕
    assert row["证号"]

    # 样张里该行标红带错码
    resp = client.get(f"/api/对拍样张?落号={b['落号']}")
    rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
    data = rows[1]
    assert data[7] == "红"
    assert data[8] == "无"
    assert data[9] == "证已撕"


def test_03_半写证与空证拉起巡检禁假绿(client, 料袋根):
    for 场景名, 期望码 in (("半写证", "对拍证半写"), ("对拍空", "合并对拍空")):
        r = client.post("/api/料袋回放", json={"袋": "cloud_hash_torn", "场景": 场景名})
        assert r.status_code == 200, r.text
        包 = r.json()
        行 = 包["对拍行"][0]
        assert 行["徽"] == "红", (场景名, 行)
        assert 行["错码"] == 期望码, (场景名, 行["错码"])
        assert 行["证有无"] is False

        # 模拟进程拉起巡检：残迹只许被标红，不许转绿
        r = client.post("/api/巡检拉起")
        assert r.status_code == 200
        巡 = r.json()
        assert 巡["红数"] >= 1

        徽 = client.get("/api/已落徽").json()
        assert 徽["徽"] == "红"
        assert 徽["云落齐"] is False

        k = client.get("/api/缓核对").json()
        assert k["云落齐"] is False
        对应 = [x for x in k["落号对照"] if x["落号"] == 行["落号"]][0]
        assert 对应["对拍证有无"] is False

    # 对拍空场景的错码字面量即「合并对拍空」
    空 = _读(料袋根, "cloud_hash_torn", "对拍空")
    assert 空["期望错码"] == "合并对拍空"


def test_04_邻落证贴本落必须切开(client, 料袋根):
    _, a = _造绿合并(client, 料袋根)  # 落甲（ok 料袋）
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "邻串甲料"})
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "乙路", "材料": "邻串乙料"})
    b = client.post("/api/合并差分", json={"环号": "环-节甲"}).json()  # 落乙
    assert b["徽"] == "绿"

    # 把邻落乙的证料贴到本落甲上核 → 邻落证串，切开不认
    r = client.post("/api/核证", json={
        "落号": a["落号"], "证号": b["证号"], "哈希": b["哈希"]})
    assert r.status_code == 200
    核 = r.json()
    assert 核["通过"] is False
    assert 核["错码"] == "邻落证串"
    assert 核["证料归属落号"] == b["落号"]

    # 本落自己的证仍然绿（切开不伤及本落）
    r = client.post("/api/核证", json={"落号": a["落号"], "证号": a["证号"], "哈希": a["哈希"]})
    assert r.json()["通过"] is True

    # 料袋里的持久化串证残迹同样红
    r = client.post("/api/料袋回放", json={"袋": "cloud_hash_torn", "场景": "邻落串证"})
    行 = r.json()["对拍行"][0]
    assert 行["徽"] == "红"
    assert 行["错码"] == "邻落证串"


def test_05_无对拍证却宣称云落齐即错(client):
    r = client.post("/api/料袋回放", json={"袋": "cloud_hash_torn", "场景": "对拍空"})
    落号 = r.json()["落号"]
    徽 = client.get("/api/已落徽").json()
    assert 徽["徽"] == "红"
    assert 徽["假落指针"] == "落-对拍空0001"

    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "未过"
    assert k["云落齐"] is False
    item = [x for x in k["落号对照"] if x["落号"] == 落号][0]
    assert item["对拍证有无"] is False
    assert item["云摘要"] == ""
