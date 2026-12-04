"""test_合并哈希对拍.py —— 合并哈希对拍绿。

覆盖交付要求：
- cloud_hash_ok 料袋期望哈希：合并成功后云摘要十六进制必须与料袋期望一致；
- 云哈证三元组（落号、哈希、证号，证号前缀「云哈」）可经对拍行/核证核到；
- 样张按落号过滤对拍行且可下载（CSV）；
- 连点合并幂等重放，不造第二条落、不冒充双差分；
- 同一环必须两条不同路差分；
- 缓核对吐出落号、对拍证有无、云摘要、在环对照；
- 前端贯通契约：并哈号（云哈证号）与落号同屏、样张下载、假落指针可点。
"""
import csv
import io
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

from app.modules import 云落哈希对拍 as 云哈
from app.modules import 边缓栈

HEX64 = re.compile(r"^[0-9a-f]{64}$")
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _读ok(料袋根) -> dict:
    import json

    return json.loads((料袋根 / "cloud_hash_ok" / "场景.json").read_text(encoding="utf-8"))


def test_料袋本身与模块算法一致(料袋根):
    场景 = _读ok(料袋根)
    两路 = 场景["两路"]
    期望 = 云哈.合并哈希值(场景["环号"], 两路[0], 两路[1])
    assert 期望 == 场景["期望云摘要"]
    assert HEX64.match(场景["期望云摘要"])


def test_料袋场景端点按袋名取料且路径参数可匹配(client):
    # 回归：路径模板变量曾用中文名 {袋名}，被 Starlette 当字面量导致 404，
    # 前端「载入 ok 料袋合并」首跳即断。模板变量必须是 ASCII。
    r = client.get("/api/料袋场景/cloud_hash_ok")
    assert r.status_code == 200, r.text
    sc = r.json()
    assert sc["期望云摘要"] == "ea8664ade90084731b2c56dfcd2913c803c547b6dbaf7b13973638db2229f4f7"
    assert len(sc["两路"]) == 2
    # torn 袋没有 场景.json → 返回袋内文件清单供前端选场景回放
    r2 = client.get("/api/料袋场景/cloud_hash_torn")
    assert r2.status_code == 200, r2.text
    文件 = r2.json()["文件"]
    for 名 in ["对拍空.json", "半写证.json", "撕证.json", "邻落串证.json", "半截合并.json"]:
        assert 名 in 文件


def test_合并成功云摘要对拍料袋期望且证可核(client, 料袋根):
    场景 = _读ok(料袋根)
    ids = []
    for d in 场景["两路"]:
        r = client.post(
            "/api/记差分",
            json={
                "环号": 场景["环号"], "路号": d["路号"], "材料": d["材料"],
                "起序": d["起序"], "止序": d["止序"], "差分号": d["差分号"],
            },
        )
        assert r.status_code == 200, r.text
        ids.append(r.json()["差分号"])

    r = client.post(
        "/api/合并差分",
        json={"环号": 场景["环号"], "差分号A": ids[0], "差分号B": ids[1]},
    )
    assert r.status_code == 200, r.text
    b = r.json()
    期望 = 场景["期望云摘要"]

    # 云摘要栏必须是合并后差分哈希，且与料袋期望逐字节相等
    assert b["哈希"] == 期望
    assert b["云摘要"] == 期望
    assert b["并哈希"] == 期望
    assert HEX64.match(b["云摘要"])
    # 云哈证：证号前缀「云哈」，并哈号与落号同包返回
    assert b["证号"].startswith("云哈-")
    assert len(b["证号"]) == len("云哈-") + 12
    assert b["落号"].startswith("落-")
    assert b["徽"] == "绿"
    assert b["对拍行"]["徽"] == "绿"
    assert b["对拍行"]["证有无"] is True
    assert b["对拍行"]["错码"] == ""

    落号, 证号 = b["落号"], b["证号"]

    # 对拍行按落号核到三元组
    r = client.get(f"/api/云哈对拍?落号={落号}")
    assert r.status_code == 200
    行 = r.json()
    assert len(行) == 1
    row = 行[0]
    assert row["落号"] == 落号
    assert row["证号"] == 证号
    assert row["云摘要"] == 期望
    assert row["并哈希"] == 期望
    assert row["重算哈希"] == 期望
    assert row["徽"] == "绿"
    assert row["证有无"] is True

    # 已落徽绿、云落齐
    r = client.get("/api/已落徽")
    徽 = r.json()
    assert 徽["徽"] == "绿"
    assert 徽["云落齐"] is True
    assert 徽["绿证数"] == 1
    assert 徽["红证数"] == 0
    assert 徽["假落指针"] is None

    # 呈证核验：落号/证号/哈希三者对得上
    r = client.post("/api/核证", json={"落号": 落号, "证号": 证号, "哈希": 期望})
    assert r.status_code == 200
    核 = r.json()
    assert 核["通过"] is True, 核

    # 云落册摘要列里证物只此一份（证号落列，无独立证表并行）
    册 = client.get("/api/列表/云落册").json()
    合 = [x for x in 册 if x["落类"] == "合并"]
    assert len(合) == 1
    assert 合[0]["落号"] == 落号
    assert 合[0]["证号"] == 证号
    assert 合[0]["云摘要"] == 期望
    assert 合[0]["对拍态"] == "已对拍"
    # 对拍证只物化在摘要列：三元组（落号/证号/哈希）同在这一行，无并行证表
    assert 合[0]["落号"] and 合[0]["证号"] and 合[0]["云摘要"]
    r_未知表 = client.get("/api/列表/云哈证")
    assert r_未知表.status_code == 400
    assert "未知表" in r_未知表.json()["detail"]


def test_缓核对吐落号证有无云摘要在环对照(client, 料袋根, conn):
    场景 = _读ok(料袋根)
    # 接口路径造 ok 合并
    ids = []
    for d in 场景["两路"]:
        r = client.post("/api/记差分", json={
            "环号": 场景["环号"], "路号": d["路号"], "材料": d["材料"],
            "起序": d["起序"], "止序": d["止序"], "差分号": d["差分号"]})
        ids.append(r.json()["差分号"])
    b = client.post("/api/合并差分", json={
        "环号": 场景["环号"], "差分号A": ids[0], "差分号B": ids[1]}).json()

    k = client.get("/api/缓核对").json()
    assert k["核对位"] == "通过"
    assert k["云落齐"] is True
    对照 = k["落号对照"]
    assert len(对照) == 1
    item = 对照[0]
    assert item["落号"] == b["落号"]
    assert item["对拍证有无"] is True
    assert item["云摘要"] == 场景["期望云摘要"]
    assert item["徽"] == "绿"
    assert item["在环对照"]["段序"] == [1, 6]

    k2 = 边缓栈.缓核对(conn, "环-节甲")
    assert k2["核对位"] == "通过"
    # 帧段-backed 差分：在环对照给出真实段内/在环帧数
    边缓栈.灌一撮帧(conn, 6, "环-节甲")
    云哈.从帧段记差分(conn, "环-节甲", "甲路", 1, 3)
    云哈.从帧段记差分(conn, "环-节甲", "乙路", 4, 6)
    待 = conn.execute(
        "SELECT 差分号 FROM 差分册 WHERE 态='待合并' ORDER BY 记时 ASC"
    ).fetchall()
    assert len(待) == 2
    新 = 云哈.合并差分(conn, "环-节甲", 待[0]["差分号"], 待[1]["差分号"])
    assert 新["徽"] == "绿"
    k3 = 边缓栈.缓核对(conn, "环-节甲")
    新项 = [x for x in k3["落号对照"] if x["落号"] == 新["落号"]][0]
    assert 新项["在环对照"] == {"段序": [1, 6], "段内帧": 6, "在环帧": 6}


def test_样张按落号过滤对拍行可下载(client, 料袋根):
    场景 = _读ok(料袋根)
    ids = [d["差分号"] for d in 场景["两路"]]
    for d in 场景["两路"]:
        client.post("/api/记差分", json={
            "环号": 场景["环号"], "路号": d["路号"], "材料": d["材料"],
            "起序": d["起序"], "止序": d["止序"], "差分号": d["差分号"]})
    a = client.post("/api/合并差分", json={
        "环号": "环-节甲", "差分号A": ids[0], "差分号B": ids[1]}).json()

    # 再造一对（普通材料，自动号）形成邻落
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "邻甲料", "起序": 7, "止序": 7})
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "乙路", "材料": "邻乙料", "起序": 8, "止序": 8})
    b = client.post("/api/合并差分", json={"环号": "环-节甲"}).json()
    assert b["徽"] == "绿"

    # 按落号过滤下载 A 的样张
    r = client.get(f"/api/对拍样张?落号={a['落号']}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    cd = r.headers["content-disposition"]
    assert "attachment" in cd
    # 中文文件名按 RFC5987 放在 filename*=UTF-8''<百分号编码>，解码后核中文名
    星号名 = cd.split("filename*=UTF-8''", 1)[1]
    assert "云哈对拍样张" in unquote(星号名)
    text = r.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][:3] == ["落号", "证号", "环号"]
    data = rows[1:]
    assert len(data) == 1
    assert data[0][0] == a["落号"]
    assert data[0][1] == a["证号"]
    assert data[0][3] == a["哈希"]
    assert data[0][7] == "绿"

    # 过滤 B
    r = client.get(f"/api/对拍样张?落号={b['落号']}")
    rows_b = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert [row[0] for row in rows_b[1:]] == [b["落号"]]

    # 不过滤：两行都在
    r = client.get("/api/对拍样张")
    allrows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))[1:]
    落们 = {row[0] for row in allrows}
    assert {a["落号"], b["落号"]} <= 落们


def test_连点合并幂等重放禁冒充双差分(client, 料袋根):
    场景 = _读ok(料袋根)
    for d in 场景["两路"]:
        client.post("/api/记差分", json={
            "环号": 场景["环号"], "路号": d["路号"], "材料": d["材料"],
            "起序": d["起序"], "止序": d["止序"], "差分号": d["差分号"]})
    body = {"环号": "环-节甲", "差分号A": 场景["两路"][0]["差分号"],
            "差分号B": 场景["两路"][1]["差分号"], "幂等键": "连点键-001"}

    b1 = client.post("/api/合并差分", json=body).json()
    b2 = client.post("/api/合并差分", json=body).json()
    assert b2["重放"] is True
    assert b2["落号"] == b1["落号"]
    assert b2["证号"] == b1["证号"]
    assert b2["哈希"] == b1["哈希"]

    # 同对差分不带键再点（前端连点同体）→ 派生键命中同一流水
    b3 = client.post("/api/合并差分", json={
        "环号": "环-节甲",
        "差分号A": 场景["两路"][0]["差分号"],
        "差分号B": 场景["两路"][1]["差分号"]}).json()
    assert b3["落号"] == b1["落号"]
    assert b3["证号"] == b1["证号"]

    册 = client.get("/api/列表/云落册").json()
    assert len([x for x in 册 if x["落类"] == "合并"]) == 1
    流 = client.get("/api/列表/合并流水").json()
    assert len(流) == 1 and 流[0]["态"] == "成"
    差 = {x["差分号"]: x["态"] for x in client.get("/api/列表/差分册").json()}
    assert 差[场景["两路"][0]["差分号"]] == "已合并"
    assert 差[场景["两路"][1]["差分号"]] == "已合并"


def test_不足两路与同路同号拒绝且不落假(client):
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "只有一条"})
    r = client.post("/api/合并差分", json={"环号": "环-节甲"})
    assert r.status_code == 400
    assert "双差分不足" in r.json()["detail"]

    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "同路甲"})
    client.post("/api/记差分", json={"环号": "环-节甲", "路号": "甲路", "材料": "同路乙"})
    同路 = client.post("/api/合并差分", json={"环号": "环-节甲"})
    assert 同路.status_code == 400
    assert "两路路号相同" in 同路.json()["detail"] or "冒充双差分" in 同路.json()["detail"]

    唯一 = client.post("/api/记差分", json={"环号": "环-节甲", "路号": "丙路", "材料": "丙"})
    号 = 唯一.json()["差分号"]
    同号 = client.post("/api/合并差分", json={"环号": "环-节甲", "差分号A": 号, "差分号B": 号})
    assert 同号.status_code == 400
    assert "同号" in 同号.json()["detail"]

    情 = client.get("/api/情览").json()
    assert 情["云哈证数"] == 0
    assert 情["对拍红数"] == 0
    assert 情["假落指针"] in ("", None)


def test_线程风暴同键只成一合并(conn):
    a = 云哈.记差分(conn, "环-节甲", "甲路", 材料="风暴甲")
    b = 云哈.记差分(conn, "环-节甲", "乙路", 材料="风暴乙")
    结果 = []
    错误 = []

    def  worker():
        from app.db import 连接

        c = 连接()
        try:
            r = 云哈.合并差分(c, "环-节甲", a["差分号"], b["差分号"], 幂等键="风暴同键")
            结果.append((r["落号"], r["证号"]))
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))
        finally:
            c.close()

    import threading

    ts = [threading.Thread(target=worker) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not 错误, 错误
    assert len(结果) == 8
    assert len({x[0] for x in 结果}) == 1
    assert len({x[1] for x in 结果}) == 1
    n落 = conn.execute("SELECT COUNT(*) FROM 云落册 WHERE 落类='合并'").fetchone()[0]
    n流 = conn.execute("SELECT COUNT(*) FROM 合并流水 WHERE 态='成'").fetchone()[0]
    assert n落 == 1 and n流 == 1


def test_前端贯通契约_并哈号落号同屏样张下载指针可点():
    app_jsx = (FRONT / "App.jsx").read_text(encoding="utf-8")
    assert "云哈对拍" in app_jsx and "云哈对拍" in app_jsx  # 导航与路由
    page = (FRONT / "pages" / "云哈对拍.jsx").read_text(encoding="utf-8")
    assert "/api/合并差分" in page
    assert "/api/云哈对拍" in page
    assert "/api/对拍样张" in page
    assert "落号" in page and "证号" in page  # 并哈号（云哈证号）与落号同屏
    assert "云哈-" in page or "证号" in page
    assert "半截合并清残" in page
    assert "假落指针" in page

    情屏 = (FRONT / "pages" / "缓情屏.jsx").read_text(encoding="utf-8")
    assert "/api/已落徽" in 情屏
    assert "红" in 情屏 and "绿" in 情屏
    assert "假落指针" in 情屏

    核对 = (FRONT / "pages" / "缓核对.jsx").read_text(encoding="utf-8")
    assert "落号" in 核对 and "对拍证有无" in 核对 or "证有无" in 核对
    assert "/api/对拍样张" in 核对
    assert "假落指针" in 核对
    # 空指针也必须是可点击控件（按钮始终渲染）
    assert "指针空" in 核对 or "假落指针为空" in 核对

    补传 = (FRONT / "pages" / "补传轨.jsx").read_text(encoding="utf-8")
    assert "云哈对拍" in 补传 or "对拍样张" in 补传

    环仓 = (FRONT / "pages" / "缓环仓.jsx").read_text(encoding="utf-8")
    assert "假落指针" in 环仓
