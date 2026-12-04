import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";

export default function 云哈对拍() {
  const [徽, set徽] = useState(null);
  const [行, set行] = useState([]);
  const [过滤落号, set过滤落号] = useState("");
  const [错, set错] = useState("");
  const [提示, set提示] = useState("");
  const [忙, set忙] = useState(false);

  const 刷 = useCallback(async () => {
    const [h, rows] = await Promise.all([
      api("/api/已落徽"),
      api("/api/云哈对拍"),
    ]);
    set徽(h);
    set行(rows);
  }, []);

  useEffect(() => {
    刷().catch((e) => set错(e.message));
  }, [刷]);

  const 跑 = async (path, body, 成功提示) => {
    set错("");
    set提示("");
    set忙(true);
    try {
      const r = await api(path, { method: "POST", body: JSON.stringify(body || {}) });
      if (成功提示) set提示(成功提示(r));
      await 刷();
      return r;
    } catch (e) {
      set错(e.message);
      return null;
    } finally {
      set忙(false);
    }
  };

  const 载入ok料袋合并 = async () => {
    set错("");
    set提示("");
    set忙(true);
    try {
      const 场景 = await api("/api/料袋场景/cloud_hash_ok");
      for (const d of 场景.两路 || []) {
        await api("/api/记差分", {
          method: "POST",
          body: JSON.stringify({
            环号: 场景.环号, 路号: d.路号, 材料: d.材料,
            起序: d.起序, 止序: d.止序, 差分号: d.差分号,
          }),
        });
      }
      const b = await api("/api/合并差分", {
        method: "POST",
        body: JSON.stringify({
          环号: 场景.环号,
          差分号A: 场景.两路[0].差分号,
          差分号B: 场景.两路[1].差分号,
        }),
      });
      set过滤落号(b.落号 || "");
      set提示(`合并成功：${b.落号} / ${b.证号} / ${(b.哈希 || "").slice(0, 16)}… 对拍${b.徽 === "绿" ? "绿" : "红"}`);
      await 刷();
    } catch (e) {
      set错(e.message);
    } finally {
      set忙(false);
    }
  };

  const 撕证 = async (落号) => {
    const r = await 跑("/api/抽证", { 落号 }, (x) => `已抽证 ${落号}，徽=${x.徽}`);
    if (r) set过滤落号(落号);
  };

  const 清残 = () => 跑("/api/半截合并清残", { 环号: "环-节甲" }, (x) =>
    x.假落指针空 ? "半截合并清残完成，假落指针已空" : `清残完成：${(x.清残落号 || []).join(",") || "无残迹"}`);

  const 回放 = (场景名) =>
    跑("/api/料袋回放", { 袋: "cloud_hash_torn", 场景: 场景名 }, (x) =>
      `料袋残迹已回放：${x.场景} → ${(x.对拍行 || [])[0]?.徽 || "?"}`);

  const 可见行 = 过滤落号 ? 行.filter((r) => r.落号 === 过滤落号.trim()) : 行;
  const 下载href = `/api/对拍样张${过滤落号 ? `?落号=${encodeURIComponent(过滤落号.trim())}` : ""}`;

  return (
    <div className="卡">
      <h2>云哈对拍（两路差分合并 · 云落哈希对拍）</h2>
      <div className="行">
        <button className="珀" disabled={忙} onClick={载入ok料袋合并}>载入 ok 料袋 · 两路合并</button>
        <button className="次" disabled={忙} onClick={() => 刷().catch((e) => set错(e.message))}>刷新对拍</button>
        <button className="次" disabled={忙} onClick={清残}>半截合并清残</button>
        <a className="钮链" href={下载href}>下载对拍样张{过滤落号 ? `（${过滤落号}）` : "（全量）"}</a>
      </div>

      <div className="行">
        <label className="滤标">按落号过滤对拍行：
          <input value={过滤落号} onChange={(e) => set过滤落号(e.target.value)} placeholder="落-…" />
        </label>
        {过滤落号 && <button className="次" onClick={() => set过滤落号("")}>清除过滤</button>}
      </div>

      {错 && <div className="错">{错}</div>}
      {提示 && <div className="提绿">{提示}</div>}

      {徽 && (
        <div className="对拍总览">
          <div className={`徽牌 ${徽.徽 === "绿" ? "绿" : 徽.徽 === "红" ? "红" : "空"}`}>
            <b>{徽.徽 === "绿" ? "已落 · 对拍绿" : 徽.徽 === "红" ? "假落/失证 · 红" : "暂无合并落"}</b>
            <span>已落徽（撕证/半写/串证即红）</span>
          </div>
          <ul className="徽">
            <li><b>{徽.合并落数}</b><span>合并落数</span></li>
            <li><b className="字绿">{徽.绿证数}</b><span>绿证</span></li>
            <li><b className="字红">{徽.红证数}</b><span>红证</span></li>
          </ul>
          <button
            className={`指针钮 ${徽.假落指针 ? "有指针" : "指针空"}`}
            title="半截合并残留的假落指针；点击执行清残"
            onClick={清残}
            disabled={忙}
          >
            假落指针：{徽.假落指针 || "空（点击清残）"}
          </button>
        </div>
      )}

      <h2>对拍行（并哈号=云哈证号 与 落号同屏）</h2>
      <table className="对拍表">
        <thead>
          <tr>
            <th>落号</th><th>云哈证号（并哈号）</th><th>云摘要/合并哈希</th>
            <th>徽</th><th>对拍态/错码</th><th>证有无</th><th>在环对照</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          {可见行.length === 0 && (
            <tr><td colSpan={8} className="空行">暂无对拍行——点「载入 ok 料袋 · 两路合并」造一条绿对拍。</td></tr>
          )}
          {可见行.map((r) => (
            <tr key={r.落号} className={r.徽 === "绿" ? "行绿" : "行红"}>
              <td className=" mono">{r.落号}</td>
              <td className="mono">{r.证号 || "—"}</td>
              <td className="mono 哈希" title={r.云摘要}>{r.云摘要 ? r.云摘要.slice(0, 20) + "…" : "（空）"}</td>
              <td><span className={`状态徽 ${r.徽 === "绿" ? "绿" : "红"}`}>{r.徽}</span></td>
              <td>{r.对拍态}{r.错码 ? <div className="字红">{r.错码}</div> : null}</td>
              <td>{r.证有无 ? "有" : "无"}</td>
              <td>{r.在环对照?.段序 ? `${r.在环对照.段序[0]}-${r.在环对照.段序[1]}｜段内${r.在环对照.段内帧}/在环${r.在环对照.在环帧}` : "—"}</td>
              <td>{r.徽 === "绿" && <button className="小钮" disabled={忙} onClick={() => 撕证(r.落号)}>抽证</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>料袋残迹回放（cloud_hash_torn）</h2>
      <div className="行">
        <button className="次" disabled={忙} onClick={() => 回放("半写证")}>回放 半写证</button>
        <button className="次" disabled={忙} onClick={() => 回放("对拍空")}>回放 对拍空（错码）</button>
        <button className="次" disabled={忙} onClick={() => 回放("撕证")}>回放 撕证</button>
        <button className="次" disabled={忙} onClick={() => 回放("邻落串证")}>回放 邻落串证</button>
        <button className="次" disabled={忙} onClick={() => 回放("半截合并")}>回放 半截合并</button>
      </div>
    </div>
  );
}
