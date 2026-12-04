"""云落哈希对拍（edgebuf 09）。

场景：同一环上两路差分（甲路/乙路）各自待合并；合并入口把两路差分
合并成**同一云落**（云落册一行、一个落号），云摘要栏必须落合并后差分
的十六进制哈希，并随一张「云哈证」可核到三元组：落号、哈希、证号
（证号前缀「云哈」）。

证物物化约定（只许一种物化）：
- 对拍证只物化在 **云落册摘要列**：一条合并云落行即一张云哈证——
  落号 = 云落册.落号，哈希 = 云落册.云摘要（与 并哈希、重算合并哈希
  三者一致），证号 = 云落册.证号（``云哈-xxxxxxxxxxxx``）。
- ``合并流水`` 只记合并过程（幂等键、两路差分号、落号指针、态），
  不另存证体；因此不会出现「流水与列并行各挂一证」。
- 半写/撕证/邻落串证/空证一律在核验时判红；拉起巡检只把残迹显式标红，
  绝不把无对拍证的落写成已落绿。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import threading
import uuid
from pathlib import Path

from app.modules import 边缓栈

证号前缀 = "云哈"
算法版本 = "云哈合并v1"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

# 合并临界区：同进程内连点/对撞线程串行化，配合 SQLite busy_timeout。
_合并锁 = threading.RLock()


class 云哈异常(边缓栈.边缓异常):
    """云落哈希对拍业务错；str 即对外错码。"""


# ---------------------------------------------------------------- 料袋

def 料袋根目录() -> Path:
    """定位 ``料袋/``（内含 cloud_hash_ok、cloud_hash_torn）。

    依次查环境变量 ``云哈料袋目录``、仓库根 ``料袋``、
    ``backend/tests/料袋``、``backend/料袋``。
    """
    env = os.environ.get("云哈料袋目录")
    if env:
        p = Path(env)
        if p.is_dir():
            return p
    here = Path(__file__).resolve()
    candidates = [
        here.parents[4] / "料袋",              # /workspace/料袋
        here.parents[3] / "tests" / "料袋",    # /workspace/backend/tests/料袋
        here.parents[3] / "料袋",              # /workspace/backend/料袋
    ]
    for p in candidates:
        if p.is_dir():
            return p
    return candidates[0]


def 料袋路径(袋名: str) -> Path:
    p = 料袋根目录() / 袋名
    if not p.is_dir():
        raise 云哈异常(f"料袋缺失：{袋名}（{p}）")
    return p


def 读料袋JSON(袋名: str, 文件名: str) -> dict:
    fp = 料袋路径(袋名) / 文件名
    if not fp.is_file():
        raise 云哈异常(f"料袋文件缺失：{fp}")
    return json.loads(fp.read_text(encoding="utf-8"))


def 读ok场景() -> dict:
    return 读料袋JSON("cloud_hash_ok", "场景.json")


# ---------------------------------------------------------------- 哈希

def _sha256_hex(文本: str) -> str:
    return hashlib.sha256(文本.encode("utf-8")).hexdigest()


def 规范差分文本(环号: str, 路号: str, 起序, 止序, 材料: str) -> str:
    起 = "" if 起序 is None else str(起序)
    止 = "" if 止序 is None else str(止序)
    return (
        f"差分|{算法版本}|环={环号}|路={路号}|"
        f"序={起}-{止}|料={材料 or ''}"
    )


def 差分哈希值(环号: str, 路号: str, 起序, 止序, 材料: str) -> str:
    return _sha256_hex(规范差分文本(环号, 路号, 起序, 止序, 材料))


def _行取(r, key: str, default=None):
    if r is None:
        return default
    try:
        return r[key]
    except (IndexError, KeyError):
        return dict(r).get(key, default)


def 合并规范文本(环号: str, 差A, 差B) -> str:
    """两路差分按（路号, 差分号）固定排序后规范化，保证同对结果唯一。"""
    a, b = sorted(
        [差A, 差B],
        key=lambda r: (_行取(r, "路号", ""), _行取(r, "差分号", "")),
    )
    return "\n".join(
        [
            f"合并|{算法版本}|环={环号}",
            (
                f"差A|号={_行取(a, '差分号')}|路={_行取(a, '路号')}"
                f"|哈希={_行取(a, '差分哈希')}"
                f"|起={_行取(a, '起序') if _行取(a, '起序') is not None else ''}"
                f"|止={_行取(a, '止序') if _行取(a, '止序') is not None else ''}"
                f"|料={_行取(a, '材料', '') or ''}"
            ),
            (
                f"差B|号={_行取(b, '差分号')}|路={_行取(b, '路号')}"
                f"|哈希={_行取(b, '差分哈希')}"
                f"|起={_行取(b, '起序') if _行取(b, '起序') is not None else ''}"
                f"|止={_行取(b, '止序') if _行取(b, '止序') is not None else ''}"
                f"|料={_行取(b, '材料', '') or ''}"
            ),
        ]
    )


def 合并哈希值(环号: str, 差A, 差B) -> str:
    return _sha256_hex(合并规范文本(环号, 差A, 差B))


def 造证号() -> str:
    return f"{证号前缀}-{uuid.uuid4().hex[:12]}"


def 是云哈证号(证号: str | None) -> bool:
    return bool(证号) and str(证号).startswith(证号前缀 + "-") and len(str(证号)) == len(证号前缀) + 13


# ---------------------------------------------------------------- 差分登记

def 记差分(
    c,
    环号: str = "环-节甲",
    路号: str = "",
    材料: str = "",
    起序: int | None = None,
    止序: int | None = None,
    差分号: str = "",
) -> dict:
    边缓栈.初始化(c)
    if not str(路号 or "").strip():
        raise 云哈异常("差分路号为空")
    if 起序 is not None and 止序 is not None and int(起序) > int(止序):
        raise 云哈异常("差分序段颠倒")
    环 = c.execute("SELECT 1 FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    if not 环:
        raise 云哈异常("缓环不存在")
    差分号 = 差分号 or 边缓栈.新号("差")
    if c.execute("SELECT 1 FROM 差分册 WHERE 差分号=?", (差分号,)).fetchone():
        raise 云哈异常(f"差分号已存在：{差分号}")
    h = 差分哈希值(环号, 路号, 起序, 止序, 材料 or "")
    ts = 边缓栈.现在()
    c.execute(
        "INSERT INTO 差分册(差分号,环号,路号,起序,止序,材料,差分哈希,态,合并号,记时) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (差分号, 环号, 路号, 起序, 止序, 材料 or "", h, "待合并", "", ts),
    )
    c.commit()
    return dict(
        c.execute("SELECT * FROM 差分册 WHERE 差分号=?", (差分号,)).fetchone()
    )


def 从帧段记差分(c, 环号: str, 路号: str, 起序: int, 止序: int) -> dict:
    """把环上一段在环帧的载荷摘要串成差分材料（差分冲补入口的原料）。"""
    帧们 = c.execute(
        "SELECT 序,载荷摘要 FROM 入帧簿 WHERE 环号=? AND 序>=? AND 序<=? ORDER BY 序",
        (环号, 起序, 止序),
    ).fetchall()
    材料 = ";".join(f"{f['序']}:{f['载荷摘要']}" for f in 帧们)
    return 记差分(c, 环号, 路号, 材料=材料, 起序=起序, 止序=止序)


def _取差分(c, 差分号: str):
    r = c.execute("SELECT * FROM 差分册 WHERE 差分号=?", (差分号,)).fetchone()
    if not r:
        raise 云哈异常(f"差分不存在：{差分号}")
    return r


# ---------------------------------------------------------------- 核验

def _在环对照(c, 环号: str, a, b) -> dict:
    段 = [
        (x, y)
        for x, y in (
            (_行取(a, "起序"), _行取(a, "止序")),
            (_行取(b, "起序"), _行取(b, "止序")),
        )
        if x is not None and y is not None
    ]
    if not 段:
        return {"段序": None, "段内帧": 0, "在环帧": 0, "说明": "差分未带序段"}
    lo = min(x for x, _ in 段)
    hi = max(y for _, y in 段)
    段内 = c.execute(
        "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 序>=? AND 序<=?",
        (环号, lo, hi),
    ).fetchone()[0]
    在环 = c.execute(
        "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 序>=? AND 序<=? AND 态='在环'",
        (环号, lo, hi),
    ).fetchone()[0]
    return {"段序": [lo, hi], "段内帧": 段内, "在环帧": 在环}


def 核一行(c, r) -> dict:
    """对一条云落册合并行做对拍，返回可核的行视图与红/绿徽。"""
    落号 = r["落号"]
    环号 = r["环号"]
    证号 = r["证号"]
    存态 = r["对拍态"] or "无对拍"
    摘要 = r["云摘要"] or ""
    并哈 = r["并哈希"] or ""
    a = b = None
    期望 = None
    差分缺失 = False
    号A = r["差分A"] or ""
    号B = r["差分B"] or ""
    if 号A and 号B:
        a = c.execute("SELECT * FROM 差分册 WHERE 差分号=?", (号A,)).fetchone()
        b = c.execute("SELECT * FROM 差分册 WHERE 差分号=?", (号B,)).fetchone()
        if a is not None and b is not None:
            期望 = 合并哈希值(环号, a, b)
        else:
            差分缺失 = True

    证格式 = 是云哈证号(证号)
    哈希齐 = bool(摘要) and bool(并哈) and bool(_HEX64.match(摘要)) and bool(_HEX64.match(并哈))
    哈希对 = bool(哈希齐) and 摘要 == 并哈 and (期望 is None or 摘要 == 期望)

    if 存态 == "撕":
        错码 = "证已撕"
    elif 存态 == "串证":
        错码 = "邻落证串"
    elif 存态 == "错配":
        错码 = "哈希错配"
    elif 存态 == "半写":
        错码 = "合并对拍空" if (not 证号 or not 摘要 or not 并哈) else "对拍证半写"
    elif not 证号 or not 摘要 or not 并哈:
        错码 = "合并对拍空"
    elif not 证格式:
        错码 = "证号格式错"
    elif 差分缺失:
        错码 = "差分缺失"
    elif not 哈希齐:
        错码 = "哈希格式错"
    elif 期望 is not None and 摘要 != 期望:
        错码 = "哈希错配"
    elif 摘要 != 并哈:
        错码 = "摘要列与并哈希不一致"
    else:
        错码 = ""

    绿 = 错码 == "" and 存态 == "已对拍" and 证格式 and 哈希对
    return {
        "落号": 落号,
        "证号": 证号 or "",
        "环号": 环号,
        "云摘要": 摘要,
        "并哈希": 并哈,
        "重算哈希": 期望 or "",
        "对拍态": 存态,
        "错码": 错码,
        "徽": "绿" if 绿 else "红",
        "证有无": bool(证号) and 证格式 and 存态 == "已对拍" and 错码 == "",
        "哈希对拍一致": 绿,
        "差分A": 号A,
        "差分B": 号B,
        "合并号": r["合并号"] or "",
        "落时": r["落时"],
        "证时": r["证时"] or "",
        "在环对照": _在环对照(c, 环号, a, b) if a is not None and b is not None else {},
    }


def 对拍行(c, 落号: str = "", 环号: str = "") -> list[dict]:
    边缓栈.初始化(c)
    sql = "SELECT * FROM 云落册 WHERE 落类='合并'"
    args: list = []
    if 落号:
        sql += " AND 落号=?"
        args.append(落号)
    if 环号:
        sql += " AND 环号=?"
        args.append(环号)
    sql += " ORDER BY 落时 ASC, 落号 ASC"
    return [核一行(c, r) for r in c.execute(sql, args).fetchall()]


def 已落徽(c, 环号: str = "环-节甲") -> dict:
    环 = c.execute("SELECT * FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone()
    指针 = (环["假落指针"] if 环 is not None and "假落指针" in 环.keys() else "") or ""
    行们 = 对拍行(c, 环号=环号)
    绿数 = sum(1 for r in 行们 if r["徽"] == "绿")
    红数 = len(行们) - 绿数
    if not 行们:
        徽 = "空"
        云落齐 = False
    elif 红数 == 0 and not 指针:
        徽 = "绿"
        云落齐 = True
    else:
        徽 = "红"
        云落齐 = False
    return {
        "徽": 徽,
        "云落齐": 云落齐,
        "合并落数": len(行们),
        "绿证数": 绿数,
        "红证数": 红数,
        "假落指针": 指针 or None,
        "对拍行": 行们,
    }


def 核验证料(c, 落号: str, 证号: str, 哈希: str) -> dict:
    """拿一张外部呈来的证（落号/证号/哈希）贴到本落上核。

    若证料实际归属邻落，直接判 ``邻落证串`` 并切开，绝不认贴。
    """
    边缓栈.初始化(c)
    r = c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone()
    if not r:
        return {"通过": False, "错码": "落号不存在", "落号": 落号}
    他 = c.execute(
        "SELECT 落号,证号 FROM 云落册 WHERE 落类='合并' AND 落号<>? "
        "AND (证号=? OR 云摘要=?)",
        (落号, 证号 or "", 哈希 or ""),
    ).fetchone()
    if 他 is not None:
        return {
            "通过": False,
            "错码": "邻落证串",
            "本落": 落号,
            "证料归属落号": 他["落号"],
            "证料归属证号": 他["证号"] or "",
        }
    行 = 核一行(c, r)
    if 证号 == (r["证号"] or "") and 哈希 == (r["云摘要"] or "") and 行["徽"] == "绿":
        return {
            "通过": True,
            "错码": "",
            "落号": 落号,
            "证号": 证号,
            "哈希": 哈希,
            "行": 行,
        }
    if 证号 != (r["证号"] or ""):
        码 = "证号不符"
    elif 哈希 != (r["云摘要"] or ""):
        码 = "哈希不符"
    else:
        码 = 行["错码"] or "对拍未过"
    return {"通过": False, "错码": 码, "落号": 落号, "行": 行}


# ---------------------------------------------------------------- 合并

def _合并结果包(c, 合并号: str, 落号: str, 重放: bool = False) -> dict:
    r = c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone()
    行 = 核一行(c, r) if r is not None else None
    流水 = c.execute("SELECT * FROM 合并流水 WHERE 合并号=?", (合并号,)).fetchone()
    return {
        "合并号": 合并号,
        "落号": 落号,
        "证号": r["证号"] if r else "",
        "哈希": r["云摘要"] if r else "",
        "云摘要": r["云摘要"] if r else "",
        "并哈希": r["并哈希"] if r else "",
        "对拍态": r["对拍态"] if r else "",
        "徽": 行["徽"] if 行 else "红",
        "重放": 重放,
        "对拍行": 行,
        "流水态": 流水["态"] if 流水 else "",
        "情览": 边缓栈.情览(c),
    }


def 合并差分(
    c,
    环号: str = "环-节甲",
    差分号A: str = "",
    差分号B: str = "",
    幂等键: str = "",
) -> dict:
    """合并同一环的两条待合并差分，落同一云落并出云哈证。

    - 必须是两条**不同号、不同路**的待合并差分；连点复用同一幂等键/
      同一对差分时原样重放，不造第二条落、不冒充双差分。
    - 合并成功后云落册.云摘要 == 并哈希 == 重算合并哈希（64 位十六进制），
      证号前缀「云哈」，三元组可经 对拍行/核验证料 核到。
    """
    with _合并锁:
        边缓栈.初始化(c)
        # 0) 显式幂等键优先：同键已成功 → 原样重放（连点/线程风暴/重试），
        #    必须先于「差分待合并态」守卫，否则赢者提交后连点会被误拒。
        if 幂等键:
            旧键 = c.execute(
                "SELECT * FROM 合并流水 WHERE 幂等键=?", (幂等键,)
            ).fetchone()
            if 旧键 is not None:
                if 旧键["态"] == "成" and 旧键["落号"]:
                    return _合并结果包(c, 旧键["合并号"], 旧键["落号"], 重放=True)
                raise 云哈异常(
                    f"合并流水{旧键['合并号']}未闭（态={旧键['态']}），请先半截合并清残"
                )

        if 差分号A and 差分号B:
            a = _取差分(c, 差分号A)
            b = _取差分(c, 差分号B)
        else:
            待 = c.execute(
                "SELECT * FROM 差分册 WHERE 环号=? AND 态='待合并' "
                "ORDER BY 记时 ASC, 差分号 ASC",
                (环号,),
            ).fetchall()
            if len(待) < 2:
                raise 云哈异常(
                    f"双差分不足：同一环需两条待合并差分（现有{len(待)}条）"
                )
            a, b = 待[0], 待[1]

        if a["差分号"] == b["差分号"]:
            raise 云哈异常("连点合并禁冒充双差分：两条差分同号")
        if (a["路号"] or "") == (b["路号"] or ""):
            raise 云哈异常("连点合并禁冒充双差分：两路路号相同")
        if a["环号"] != 环号 or b["环号"] != 环号:
            raise 云哈异常("差分不属于本环，禁止跨环合并")

        if not 幂等键:
            幂等键 = "并键|{}|{}|{}".format(
                环号, min(a["差分号"], b["差分号"]), max(a["差分号"], b["差分号"])
            )
            旧 = c.execute(
                "SELECT * FROM 合并流水 WHERE 幂等键=?", (幂等键,)
            ).fetchone()
            if 旧 is not None:
                if 旧["态"] == "成" and 旧["落号"]:
                    return _合并结果包(c, 旧["合并号"], 旧["落号"], 重放=True)
                raise 云哈异常(
                    f"合并流水{旧['合并号']}未闭（态={旧['态']}），请先半截合并清残"
                )

        # 同环同对差分已有「成」流水：即便本次连点带的键与首点不同
        # （首点用显式键、再点不带键，或换键重试），也重放同一云落，
        # 禁造第二条落冒充双差分。清残后的流水为「已清」，不在此列。
        同对 = c.execute(
            "SELECT * FROM 合并流水 WHERE 环号=? AND 态='成' AND "
            "((差分A=? AND 差分B=?) OR (差分A=? AND 差分B=?)) "
            "ORDER BY 记时 ASC LIMIT 1",
            (环号, a["差分号"], b["差分号"], b["差分号"], a["差分号"]),
        ).fetchone()
        if 同对 is not None and 同对["落号"]:
            return _合并结果包(c, 同对["合并号"], 同对["落号"], 重放=True)

        if a["态"] != "待合并" or b["态"] != "待合并":
            raise 云哈异常(f"差分非待合并态（{a['态']}/{b['态']}）")

        ts = 边缓栈.现在()
        合并号 = 边缓栈.新号("并")
        哈希 = 合并哈希值(环号, a, b)
        证号 = 造证号()
        if not _HEX64.match(哈希) or not 是云哈证号(证号):
            # 证体为空/非法：对外即「合并对拍空」，且不落任何假落。
            raise 云哈异常("合并对拍空")
        落号 = 边缓栈.新号("落")

        # 1) 合并流水：只记过程与指针（不存证体）
        c.execute(
            "INSERT INTO 合并流水(合并号,环号,差分A,差分B,落号,幂等键,态,错码,记时,成时) "
            "VALUES(?,?,?,?,?,?, '进行中','',?, '')",
            (合并号, 环号, a["差分号"], b["差分号"], 落号, 幂等键, ts),
        )
        # 2) 云落册摘要列：对拍证的唯一物化点（落号/哈希/证号三元组）
        c.execute(
            "INSERT INTO 云落册("
            "落号,帧号,环号,序,云摘要,落时,落类,证号,并哈希,对拍态,差分A,差分B,合并号,证时"
            ") VALUES(?,?,?,?,?,?, '合并', ?, ?, '已对拍', ?, ?, ?, ?)",
            (落号, "", 环号, 0, 哈希, ts, 证号, 哈希,
             a["差分号"], b["差分号"], 合并号, ts),
        )
        # 3) 两路差分收口
        c.execute(
            "UPDATE 差分册 SET 态='已合并', 合并号=? WHERE 差分号 IN (?,?)",
            (合并号, a["差分号"], b["差分号"]),
        )
        c.execute(
            "UPDATE 合并流水 SET 态='成', 成时=? WHERE 合并号=?",
            (ts, 合并号),
        )
        # 正常合并不留假落指针
        c.execute("UPDATE 缓环仓 SET 假落指针='' WHERE 环号=?", (环号,))
        c.commit()
        return _合并结果包(c, 合并号, 落号, 重放=False)


# ---------------------------------------------------------------- 撕证 / 巡检 / 清残

def 撕对拍证(c, 落号: str) -> dict:
    """撕证：证号留作墓碑、态置「撕」，再读已落徽必红。"""
    r = c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone()
    if not r:
        raise 云哈异常(f"落号不存在：{落号}")
    if r["落类"] != "合并":
        raise 云哈异常("冲补落无云哈证，不可撕")
    c.execute("UPDATE 云落册 SET 对拍态='撕' WHERE 落号=?", (落号,))
    c.commit()
    行 = 核一行(c, c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone())
    return {"落号": 落号, "对拍态": "撕", "徽": 行["徽"], "错码": 行["错码"], "对拍行": 行}


def 抽对拍证(c, 落号: str) -> dict:
    """抽证：把证号从摘要列抽离（证物消失），已落徽必红。"""
    r = c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone()
    if not r:
        raise 云哈异常(f"落号不存在：{落号}")
    if r["落类"] != "合并":
        raise 云哈异常("冲补落无云哈证，不可抽")
    旧证号 = r["证号"] or ""
    c.execute(
        "UPDATE 云落册 SET 证号=NULL, 对拍态='撕' WHERE 落号=?", (落号,)
    )
    c.commit()
    行 = 核一行(c, c.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone())
    return {
        "落号": 落号,
        "抽离证号": 旧证号,
        "对拍态": "撕",
        "徽": 行["徽"],
        "错码": 行["错码"],
        "对拍行": 行,
    }


def 拉起巡检(c) -> dict:
    """应用拉起时巡检：半写/空证/错配残迹显式标红，杜绝假已落绿。"""
    with _合并锁:
        边缓栈.初始化(c)
        红落 = []
        for r in c.execute(
            "SELECT * FROM 云落册 WHERE 落类='合并'"
        ).fetchall():
            行 = 核一行(c, r)
            if 行["徽"] == "绿":
                continue
            红落.append(r["落号"])
            if r["对拍态"] == "已对拍":
                新态 = "错配" if 行["错码"] == "哈希错配" else "半写"
                c.execute(
                    "UPDATE 云落册 SET 对拍态=? WHERE 落号=?",
                    (新态, r["落号"]),
                )
        c.commit()
        return {"巡检红落": 红落, "红数": len(红落)}


def 半截合并清残(c, 环号: str = "环-节甲") -> dict:
    """清掉半截合并残迹：删无证人半写落、闭未闭流水、释放差分、清空假落指针。

    撕证/串证属于已成立合并的证据事故，不在清残删除范围（保持红可核）。
    """
    with _合并锁:
        环 = 边缓栈._环(c, 环号)  # noqa: SLF001
        清残落号: list[str] = []
        释放差分: list[str] = []

        # 1) 未闭流水挂着的半写/无对拍落
        for f in c.execute(
            "SELECT * FROM 合并流水 WHERE 环号=? AND 态<>'成'", (环号,)
        ).fetchall():
            落号 = f["落号"] or ""
            if 落号:
                r = c.execute(
                    "SELECT * FROM 云落册 WHERE 落号=?", (落号,)
                ).fetchone()
                if (
                    r is not None
                    and r["落类"] == "合并"
                    and r["对拍态"] in ("半写", "无对拍")
                ):
                    c.execute("DELETE FROM 云落册 WHERE 落号=?", (落号,))
                    清残落号.append(落号)
            for d in (f["差分A"], f["差分B"]):
                if d and c.execute(
                    "SELECT 1 FROM 差分册 WHERE 差分号=? AND 态='合并中'", (d,)
                ).fetchone():
                    c.execute(
                        "UPDATE 差分册 SET 态='待合并', 合并号='' WHERE 差分号=?",
                        (d,),
                    )
                    释放差分.append(d)
            c.execute(
                "UPDATE 合并流水 SET 态='已清', 错码='半截合并清残' WHERE 合并号=?",
                (f["合并号"],),
            )

        # 2) 指针/库里残留的半写合并落（无流水也清）
        for r in c.execute(
            "SELECT * FROM 云落册 WHERE 环号=? AND 落类='合并' AND 对拍态='半写'",
            (环号,),
        ).fetchall():
            if r["落号"] not in 清残落号:
                c.execute("DELETE FROM 云落册 WHERE 落号=?", (r["落号"],))
                清残落号.append(r["落号"])
        for d in c.execute(
            "SELECT 差分号 FROM 差分册 WHERE 环号=? AND 态='合并中'", (环号,)
        ).fetchall():
            c.execute(
                "UPDATE 差分册 SET 态='待合并', 合并号='' WHERE 差分号=?",
                (d["差分号"],),
            )
            释放差分.append(d["差分号"])

        # 3) 假落指针必须空
        c.execute("UPDATE 缓环仓 SET 假落指针='' WHERE 环号=?", (环号,))
        c.commit()
        指针 = c.execute(
            "SELECT 假落指针 FROM 缓环仓 WHERE 环号=?", (环号,)
        ).fetchone()["假落指针"]
        return {
            "清残": True,
            "清残落号": 清残落号,
            "清流水": len(
                c.execute(
                    "SELECT COUNT(*) FROM 合并流水 WHERE 环号=? AND 态='已清'",
                    (环号,),
                ).fetchone()
            ),
            "释放差分": sorted(set(释放差分)),
            "假落指针": 指针 or None,
            "假落指针空": not (指针 or ""),
            "徽": 已落徽(c, 环号)["徽"],
        }


# ---------------------------------------------------------------- 料袋残迹回放

def 注入残迹(c, 场景: str, 袋名: str = "cloud_hash_torn") -> dict:
    """把料袋里的残迹场景（半写证/撕证/邻落串证/对拍空/半截合并）物化进库。

    仅供测试、对撞脚本与料袋回放接口使用：它模拟崩溃/错写后留下的状态，
    好让巡检、核验、清残三条路都有真东西可查。
    """
    料 = 读料袋JSON(袋名, f"{场景}.json")
    环号 = 料.get("环号", "环-节甲")
    边缓栈.初始化(c)
    if not c.execute("SELECT 1 FROM 缓环仓 WHERE 环号=?", (环号,)).fetchone():
        边缓栈.清场归零(c)
    # 两路差分（残迹自带原料/哈希，保持与袋面一致）
    for d in 料.get("差分", []):
        c.execute(
            "INSERT OR REPLACE INTO 差分册("
            "差分号,环号,路号,起序,止序,材料,差分哈希,态,合并号,记时"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                d["差分号"], 环号, d.get("路号", "甲路"),
                d.get("起序"), d.get("止序"), d.get("材料", ""),
                d["差分哈希"], d.get("态", "待合并"), d.get("合并号", ""),
                边缓栈.现在(),
            ),
        )
    落 = 料.get("云落", {})
    if 落:
        c.execute("DELETE FROM 云落册 WHERE 落号=?", (落["落号"],))
        c.execute(
            "INSERT INTO 云落册("
            "落号,帧号,环号,序,云摘要,落时,落类,证号,并哈希,对拍态,差分A,差分B,合并号,证时"
            ") VALUES(?,?,?,?,?,?, '合并', ?, ?, ?, ?, ?, ?, ?)",
            (
                落["落号"], 落.get("帧号", ""), 环号, 落.get("序", 0),
                落.get("云摘要", ""), 边缓栈.现在(),
                落.get("证号"), 落.get("并哈希", ""),
                落.get("对拍态", "半写"),
                落.get("差分A", ""), 落.get("差分B", ""),
                落.get("合并号", ""), 边缓栈.现在(),
            ),
        )
    流 = 料.get("流水", {})
    if 流:
        c.execute("DELETE FROM 合并流水 WHERE 合并号=?", (流["合并号"],))
        c.execute(
            "INSERT INTO 合并流水("
            "合并号,环号,差分A,差分B,落号,幂等键,态,错码,记时,成时"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                流["合并号"], 环号, 流.get("差分A", ""), 流.get("差分B", ""),
                流.get("落号", 落.get("落号", "")),
                流.get("幂等键", f"残键|{流['合并号']}"),
                流.get("态", "进行中"), 流.get("错码", ""),
                边缓栈.现在(), 流.get("成时", ""),
            ),
        )
    if "假落指针" in 料:
        c.execute(
            "UPDATE 缓环仓 SET 假落指针=? WHERE 环号=?",
            (料["假落指针"] or "", 环号),
        )
    c.commit()
    return {"场景": 场景, "环号": 环号, "落号": 落.get("落号", ""),
            "对拍行": 对拍行(c, 落号=落.get("落号", ""), 环号=环号)}


# ---------------------------------------------------------------- 样张 CSV

CSV列 = [
    "落号", "证号", "环号", "云摘要", "并哈希", "重算哈希",
    "对拍态", "徽", "证有无", "错码", "差分A", "差分B", "合并号", "落时",
]


def 对拍样张CSV(c, 落号: str = "", 环号: str = "") -> tuple[str, str]:
    """按落号（可再按环号）过滤对拍行，生成可下载 CSV 样张。"""
    行们 = 对拍行(c, 落号=落号, 环号=环号)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV列)
    for r in 行们:
        w.writerow([
            r["落号"], r["证号"], r["环号"], r["云摘要"], r["并哈希"],
            r["重算哈希"], r["对拍态"], r["徽"],
            "是" if r["证有无"] else "无", r["错码"],
            r["差分A"], r["差分B"], r["合并号"], r["落时"],
        ])
    名 = f"云哈对拍样张_{落号 or ('全环' + (环号 or '全部'))}.csv"
    return 名, buf.getvalue()
