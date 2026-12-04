import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 缓核对() {
  const [k, setK] = useState(null);
  const [错, set错] = useState("");
  const [落号过滤, set落号过滤] = useState("");
  const 刷 = () => api("/api/缓核对").then(setK).catch((e) => set错(e.message));
  useEffect(() => { 刷(); }, []);
  const 半截 = async () => {
    set错("");
    try {
      await api("/api/半截清缓", { method: "POST", body: "{}" });
      刷();
    } catch (e) { set错(e.message); }
  };
  const 清残合并 = async () => {
    set错("");
    try {
      await api("/api/半截合并清残", { method: "POST", body: JSON.stringify({ 环号: "环-节甲" }) });
      刷();
    } catch (e) { set错(e.message); }
  };

  const 对照 = (k?.落号对照 || []).filter((r) => !落号过滤 || r.落号.includes(落号过滤.trim()));
  const 下载 = `/api/对拍样张${落号过滤 ? `?落号=${encodeURIComponent(落号过滤.trim())}` : ""}`;

  return (
    <div className="卡">
      <h2>缓核对</h2>
      <div className="行">
        <button className="珀" onClick={刷}>再核一次</button>
        <button className="次" onClick={半截}>半截清缓</button>
        <button className="次" onClick={清残合并}>半截合并清残</button>
        <a className="钮链" href={下载}>下载对拍样张{落号过滤 ? `（按落号 ${落号过滤}）` : ""}</a>
      </div>
      <div className="行">
        <label className="滤标">按落号过滤对照：
          <input value={落号过滤} onChange={(e) => set落号过滤(e.target.value)} placeholder="落-…" />
        </label>
      </div>
      {错 && <div className="错">{错}</div>}
      {k && (
        <>
          <ul className="徽">
            <li><b>{k.核对位}</b><span>核对位</span></li>
            <li><b>{String(k.环占用对齐)}</b><span>环占用对齐</span></li>
            <li><b>{String(k.水位未越尾)}</b><span>水位未越尾</span></li>
            <li><b>{String(k.半截脏)}</b><span>半截脏</span></li>
            <li><b>{k.云落行}</b><span>云落行</span></li>
            <li><b className={k.云落齐 ? "字绿" : "字红"}>{String(k.云落齐)}</b><span>云落齐（对拍证）</span></li>
          </ul>

          <button
            className={`指针钮 ${k.假落指针 ? "有指针" : "指针空"}`}
            title="假落指针：半截合并残留的落号；空态可点击执行半截合并清残"
            onClick={清残合并}
          >
            假落指针：{k.假落指针 || "空（点击清残）"}
          </button>
          <div className="指针空注">假落指针为空时此处仍是可点控件，点击即调 /api/半截合并清残。</div>

          <h2>云哈对拍 · 落号对照（落号 / 对拍证有无 / 云摘要 / 在环对照）</h2>
          <table>
            <thead>
              <tr>
                <th>落号</th><th>云哈证号</th><th>对拍证有无</th><th>云摘要</th>
                <th>徽</th><th>错码</th><th>在环对照</th>
              </tr>
            </thead>
            <tbody>
              {对照.length === 0 && (
                <tr><td colSpan={7} className="空行">暂无合并对拍行（去「云哈对拍」页载入料袋合并）。</td></tr>
              )}
              {对照.map((r) => (
                <tr key={r.落号} className={r.徽 === "绿" ? "行绿" : "行红"}>
                  <td className="mono">{r.落号}</td>
                  <td className="mono">{r.证号 || "—"}</td>
                  <td>{r.对拍证有无 ? "有" : "无"}</td>
                  <td className="mono 哈希" title={r.云摘要}>{r.云摘要 ? r.云摘要.slice(0, 20) + "…" : "（空）"}</td>
                  <td><span className={`状态徽 ${r.徽 === "绿" ? "绿" : "红"}`}>{r.徽}</span></td>
                  <td>{r.错码 || ""}</td>
                  <td>{r.在环对照?.段序 ? `${r.在环对照.段序[0]}-${r.在环对照.段序[1]}｜段内${r.在环对照.段内帧}/在环${r.在环对照.在环帧}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
