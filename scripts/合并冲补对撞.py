#!/usr/bin/env python3
"""合并冲补对撞：合并线程风暴 × 冲补线程交错压测。

用法：
    python3 scripts/合并冲补对撞.py [--轮次 N]

直接驱动服务层（与 HTTP 路由同一个函数），每个线程独立连接。
不变量（任一破坏即退出码 1）：
1. 同一对两路差分被 8 个合并线程连点，只成一张云落、一张云哈证
   （所有线程拿到同一 落号/证号/哈希，其余为幂等重放）；
2. 与冲补线程交错后，合并云落的云摘要仍等于合并后差分哈希，不得漂；
3. 云哈证三元组可核、无红行、证号不串不重；
4. 冲补「再冲」失败被闭住（无开窗/窗已收），不留半闭；
5. 对撞后半截合并清残指针为空，且新两路差分可重新合并成绿。
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import traceback
from pathlib import Path

# 独立临时库，必须在 import app.db 前定好数据目录（连接时也会再读 env）
_临时数据 = Path(tempfile.mkdtemp(prefix="edgebuf-对撞-"))
os.environ["数据目录"] = str(_临时数据)

_BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(_BACKEND))

from app.db import 连接  # noqa: E402
from app.modules import 边缓栈, 云落哈希对拍 as 云哈  # noqa: E402

环号 = "环-节甲"
开始 = threading.Event()


def 合并风暴(甲号: str, 乙号: str, 同键: str, 报告: dict) -> None:
    c = 连接()
    try:
        开始.wait(timeout=30)
        try:
            r = 云哈.合并差分(c, 环号, 甲号, 乙号, 幂等键=同键)
            报告["合并结果"].append(
                {
                    "落号": r["落号"], "证号": r["证号"], "哈希": r["哈希"],
                    "重放": bool(r.get("重放")), "徽": r["徽"],
                }
            )
        except Exception as e:  # noqa: BLE001
            报告["合并错误"].append(repr(e))
    finally:
        c.close()


def 冲补工(轮次: int, 报告: dict) -> None:
    c = 连接()
    try:
        开始.wait(timeout=30)
        for rnd in range(轮次):
            try:
                if rnd == 0:
                    # 初始窗覆盖帧 1..6（与合并所用两路差分同段）
                    边缓栈.开补传窗(c, 环号)
                    出 = 边缓栈.冲补一截(c, "", 环号)
                    报告["冲补落"] += int(出["落数"])
                else:
                    灌 = 边缓栈.灌一撮帧(c, 2, 环号)
                    报告["灌入帧"] += len(灌["写入"])
                    边缓栈.开补传窗(c, 环号)
                    出 = 边缓栈.冲补一截(c, "", 环号)
                    报告["冲补落"] += int(出["落数"])
                # 再冲一次：窗已收 → 必须失败闭住
                try:
                    边缓栈.冲补一截(c, "", 环号)
                    报告["再冲意外成功"] += 1
                except 边缓栈.边缓异常:
                    报告["再冲失败闭"] += 1
            except 边缓栈.边缓异常 as e:
                报告["冲补异常"].append(str(e))
    finally:
        c.close()


def 断言(条件: bool, 消息: str, 失败: list[str]) -> None:
    print(("  ✓ " if 条件 else "  ✗ ") + 消息)
    if not 条件:
        失败.append(消息)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--轮次", type=int, default=8)
    ap.add_argument("--合并线程", type=int, default=8)
    args = ap.parse_args()

    print(f"[对撞] 临时库：{_临时数据}")
    c = 连接()
    边缓栈.清场归零(c)
    灌 = 边缓栈.灌一撮帧(c, 6, 环号)
    assert len(灌["写入"]) == 6
    # 同一环两条差分待合并：甲路帧1-3、乙路帧4-6
    甲 = 云哈.从帧段记差分(c, 环号, "甲路", 1, 3)
    乙 = 云哈.从帧段记差分(c, 环号, "乙路", 4, 6)
    c.close()

    报告 = {
        "合并结果": [], "合并错误": [], "冲补落": 0, "灌入帧": 0,
        "再冲失败闭": 0, "再冲意外成功": 0, "冲补异常": [],
    }
    线程 = [
        threading.Thread(
            target=合并风暴, args=(甲["差分号"], 乙["差分号"], "对撞-同键-001", 报告),
            name=f"合并-{i}",
        )
        for i in range(args.合并线程)
    ]
    冲 = threading.Thread(target=冲补工, args=(args.轮次, 报告), name="冲补")
    线程.append(冲)
    for t in 线程:
        t.start()
    开始.set()
    for t in 线程:
        t.join(timeout=120)
    存活 = [t.name for t in 线程 if t.is_alive()]
    if 存活:
        print(f"[对撞失败] 线程未结束：{存活}")
        return 1

    失败: list[str] = []
    print("[对撞] 线程全部收口，开始核 invariant")

    # ---- 合并侧：连点只成一证，哈希不漂 ----
    断言(not 报告["合并错误"], f"合并线程无异常（{报告['合并错误']}）", 失败)
    断言(len(报告["合并结果"]) == args.合并线程,
         f"{args.合并线程} 个合并线程均返回结果（实得 {len(报告['合并结果'])}）", 失败)
    落号们 = {r["落号"] for r in 报告["合并结果"]}
    证号们 = {r["证号"] for r in 报告["合并结果"]}
    哈希们 = {r["哈希"] for r in 报告["合并结果"]}
    断言(len(落号们) == 1, f"连点只成同一落（{落号们}）", 失败)
    断言(len(证号们) == 1, f"连点只出同一云哈证号（{证号们}）", 失败)
    断言(len(哈希们) == 1, "所有线程拿到同一合并哈希", 失败)
    断言(all(r["徽"] == "绿" for r in 报告["合并结果"]), "所有合并返回徽绿", 失败)

    核 = 连接()
    try:
        落号 = next(iter(落号们), "")
        证号 = next(iter(证号们), "")
        哈希 = next(iter(哈希们), "")

        流水 = 核.execute(
            "SELECT * FROM 合并流水 WHERE 幂等键=?", ("对撞-同键-001",)
        ).fetchall()
        断言(len(流水) == 1 and 流水[0]["态"] == "成",
             f"合并流水唯一且成（{[(r['合并号'], r['态'], r['落号']) for r in 流水]}）", 失败)

        行落 = 核.execute("SELECT * FROM 云落册 WHERE 落号=?", (落号,)).fetchone()
        断言(行落 is not None and 行落["落类"] == "合并", "合并云落行存在", 失败)
        甲行 = 核.execute("SELECT * FROM 差分册 WHERE 差分号=?", (甲["差分号"],)).fetchone()
        乙行 = 核.execute("SELECT * FROM 差分册 WHERE 差分号=?", (乙["差分号"],)).fetchone()
        期望 = 云哈.合并哈希值(环号, 甲行, 乙行)
        断言(哈希 == 期望, "线程返回哈希 == 重算合并哈希", 失败)
        断言(行落["云摘要"] == 期望 and 行落["并哈希"] == 期望,
             "云摘要栏与并哈希均等于合并后差分哈希（未漂成旧值）", 失败)
        断言(行落["证号"] == 证号 and 行落["对拍态"] == "已对拍",
             "云落册摘要列证号/态正确（唯一物化点）", 失败)

        对拍 = 云哈.对拍行(核, 落号=落号)
        断言(len(对拍) == 1 and 对拍[0]["徽"] == "绿" and 对拍[0]["错码"] == "",
             f"对拍行绿（{[(r['徽'], r['错码']) for r in 对拍]}）", 失败)
        验 = 云哈.核验证料(核, 落号, 证号, 期望)
        断言(验["通过"] is True, f"证料三元组可核（{验.get('错码')}）", 失败)

        全环 = 云哈.对拍行(核, 环号=环号)
        断言(all(r["徽"] == "绿" for r in 全环),
             f"环内全部合并对拍行绿（{[(r['落号'], r['徽'], r['错码']) for r in 全环]}）", 失败)
        证重 = 核.execute(
            "SELECT 证号, COUNT(*) n FROM 云落册 WHERE 落类='合并' AND 证号 IS NOT NULL "
            "GROUP BY 证号 HAVING n>1"
        ).fetchall()
        断言(not 证重, f"邻落证不串不重（重复证号 {[dict(r) for r in 证重]}）", 失败)
        巡 = 云哈.拉起巡检(核)
        断言(巡["红数"] == 0, f"拉起巡检无红残迹（{巡}）", 失败)

        k = 边缓栈.缓核对(核, 环号)
        断言(k["核对位"] == "通过" and k["云落齐"] is True,
             f"缓核对通过且云落齐（核对位={k['核对位']}，云落齐={k['云落齐']}）", 失败)
        断言(k["假落指针"] in (None, ""), f"无假落指针（{k['假落指针']}）", 失败)

        # ---- 冲补侧：帧数守恒、再冲失败闭 ----
        总帧 = 6 + 2 * (args.轮次 - 1)
        冲补行数 = 核.execute(
            "SELECT COUNT(*) FROM 云落册 WHERE 落类='冲补'"
        ).fetchone()[0]
        断言(冲补行数 == 总帧, f"冲补云落行数守恒 {冲补行数}=={总帧}", 失败)
        断言(报告["冲补异常"] == [], f"冲补线程无未闭异常（{报告['冲补异常'][:3]}）", 失败)
        断言(报告["再冲失败闭"] >= args.轮次,
             f"每轮再冲均失败闭（{报告['再冲失败闭']} 次）", 失败)
        断言(报告["再冲意外成功"] == 0, "再冲没有意外成功（未重复落）", 失败)

        # ---- 对撞后清残 + 新合并闭环 ----
        清 = 云哈.半截合并清残(核, 环号)
        断言(清["假落指针空"] is True and 清["假落指针"] is None,
             f"对撞后清残指针空（{清['假落指针']}）", 失败)
        新甲 = 云哈.记差分(核, 环号, "甲路", 材料="对撞收尾甲料")
        新乙 = 云哈.记差分(核, 环号, "乙路", 材料="对撞收尾乙料")
        新 = 云哈.合并差分(核, 环号, 新甲["差分号"], 新乙["差分号"])
        断言(新["徽"] == "绿" and 新["证号"].startswith("云哈-"),
             f"对撞后新两路差分可合并成绿（{新['徽']} {新['证号']}）", 失败)
    except Exception:  # noqa: BLE001
        失败.append("核验阶段异常：\n" + traceback.format_exc())
    finally:
        核.close()

    print("\n[对撞] 报告：")
    print(f"  合并线程={args.合并线程} 轮次={args.轮次}")
    print(f"  合并落号={next(iter(落号们), '')}")
    print(f"  云哈证号={next(iter(证号们), '')}")
    print(f"  云摘要  ={next(iter(哈希们), '')}")
    print(f"  冲补落={报告['冲补落']}（期望 {6 + 2 * (args.轮次 - 1)}）"
          f"  再冲失败闭={报告['再冲失败闭']}")
    if 失败:
        print(f"\n[对撞失败] {len(失败)} 项 invariant 被破坏：")
        for m in 失败:
            print(" - " + m)
        return 1
    print("\n[对撞通过] 合并线程与冲补对撞后云摘要未漂、证可核不串、失败闭、清残指针空。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
