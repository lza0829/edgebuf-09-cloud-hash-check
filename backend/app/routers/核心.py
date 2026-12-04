from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from urllib.parse import quote

from app.db import 连接
from app.modules import 边缓栈, 云落哈希对拍 as 云哈

api = APIRouter()


class 灌入体(BaseModel):
    条数: int = Field(default=3, ge=1, le=16)
    环号: str = "环-节甲"


class 水位体(BaseModel):
    环号: str = "环-节甲"
    到序: int | None = None


class 溢策体(BaseModel):
    策略: str
    环号: str = "环-节甲"


class 窗体(BaseModel):
    环号: str = "环-节甲"
    窗号: str = ""


class 差分体(BaseModel):
    环号: str = "环-节甲"
    路号: str
    材料: str = ""
    起序: int | None = None
    止序: int | None = None
    差分号: str = ""


class 合并体(BaseModel):
    环号: str = "环-节甲"
    差分号A: str = ""
    差分号B: str = ""
    幂等键: str = ""


class 落号体(BaseModel):
    落号: str


class 清残体(BaseModel):
    环号: str = "环-节甲"


class 证料体(BaseModel):
    落号: str
    证号: str = ""
    哈希: str = ""


class 回放体(BaseModel):
    袋: str = "cloud_hash_torn"
    场景: str


def _run(fn, *a, **k):
    c = 连接()
    try:
        return fn(c, *a, **k)
    except 边缓栈.边缓异常 as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    finally:
        c.close()


@api.get("/api/情览")
def 情览():
    return _run(边缓栈.情览)


@api.post("/api/清场归零")
def 清场归零():
    return _run(边缓栈.清场归零)


@api.post("/api/灌一撮帧")
def 灌一撮帧(body: 灌入体):
    return _run(边缓栈.灌一撮帧, body.条数, body.环号)


@api.post("/api/钉确认水位")
def 钉确认水位(body: 水位体):
    return _run(边缓栈.钉确认水位, body.环号, body.到序)


@api.post("/api/改溢策")
def 改溢策(body: 溢策体):
    return _run(边缓栈.改溢策, body.策略, body.环号)


@api.post("/api/压满溢弃")
def 压满溢弃(body: 窗体):
    return _run(边缓栈.压满溢弃, body.环号)


@api.post("/api/开补传窗")
def 开补传窗(body: 窗体):
    return _run(边缓栈.开补传窗, body.环号)


@api.post("/api/冲补一截")
def 冲补一截(body: 窗体):
    return _run(边缓栈.冲补一截, body.窗号, body.环号)


@api.post("/api/半截清缓")
def 半截清缓(body: 窗体):
    return _run(边缓栈.半截清缓, body.环号)


@api.get("/api/缓核对")
def 缓核对():
    return _run(边缓栈.缓核对)


@api.get("/api/列表/{name}")
def 列表(name: str):
    return _run(边缓栈.列表, name)


# ---------------- 云落哈希对拍（09） ----------------

@api.post("/api/记差分")
def 记差分(body: 差分体):
    return _run(
        云哈.记差分,
        body.环号, body.路号, body.材料, body.起序, body.止序, body.差分号,
    )


@api.post("/api/合并差分")
def 合并差分(body: 合并体):
    return _run(
        云哈.合并差分,
        body.环号, body.差分号A, body.差分号B, body.幂等键,
    )


@api.get("/api/云哈对拍")
def 云哈对拍(落号: str = Query(default=""), 环号: str = Query(default="")):
    return _run(云哈.对拍行, 落号, 环号)


@api.get("/api/已落徽")
def 已落徽(环号: str = Query(default="环-节甲")):
    return _run(云哈.已落徽, 环号)


@api.post("/api/撕云哈证")
def 撕云哈证(body: 落号体):
    return _run(云哈.撕对拍证, body.落号)


@api.post("/api/抽证")
def 抽证(body: 落号体):
    return _run(云哈.抽对拍证, body.落号)


@api.post("/api/核证")
def 核证(body: 证料体):
    return _run(云哈.核验证料, body.落号, body.证号, body.哈希)


@api.post("/api/半截合并清残")
def 半截合并清残(body: 清残体):
    return _run(云哈.半截合并清残, body.环号)


@api.post("/api/巡检拉起")
def 巡检拉起():
    return _run(云哈.拉起巡检)


@api.post("/api/料袋回放")
def 料袋回放(body: 回放体):
    return _run(云哈.注入残迹, body.场景, body.袋)


@api.get("/api/料袋场景/{bag}")
def 料袋场景(bag: str):
    # 注意：Starlette 路径参数名只认 ASCII 标识符，模板变量必须用 {bag}；
    # 中文业务名放在查询/请求体字段与函数体里，不放在路径模板里。
    c = 连接()
    try:
        try:
            return 云哈.读料袋JSON(bag, "场景.json")
        except 云哈.云哈异常:
            p = 云哈.料袋路径(bag)
            return {"袋": bag, "文件": [x.name for x in p.iterdir() if x.is_file()]}
    finally:
        c.close()


@api.get("/api/对拍样张")
def 对拍样张(落号: str = Query(default=""), 环号: str = Query(default="")):
    c = 连接()
    try:
        名, 文本 = 云哈.对拍样张CSV(c, 落号, 环号)
    finally:
        c.close()
    # utf-8-sig 让 Excel 直接认出中文表头；中文文件名走 RFC5987，
    # 另给 ASCII 回退名兼容只认 filename= 的客户端。
    return Response(
        content=文本.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                "attachment; filename=\"yunha-duipai-yangzhang.csv\"; "
                f"filename*=UTF-8''{quote(名)}"
            ),
        },
    )
