import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function 补传轨() {
  const [窗, set窗] = useState([]);
  const [云, set云] = useState([]);
  const [对拍, set对拍] = useState([]);
  const [落号过滤, set落号过滤] = useState("");
  const [错, set错] = useState("");
  const 刷 = async () => {
    set窗(await api("/api/列表/补传轨"));
    set云(await api("/api/列表/云落册"));
    set对拍(await api("/api/云哈对拍"));
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);
  const 跑 = async (path) => {
    set错("");
    try {
      await api(path, { method: "POST", body: "{}" });
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const colsW = 窗[0] ? Object.keys(窗[0]) : [];
  const colsC = 云[0] ? Object.keys(云[0]) : [];
  const 可见对拍 = 落号过滤 ? 对拍.filter((r) => r.落号.includes(落号过滤.trim())) : 对拍;
  const 下载 = `/api/对拍样张${落号过滤 ? `?落号=${encodeURIComponent(落号过滤.trim())}` : ""}`;

  return (
    <div className="卡">
      <h2>补传轨</h2>
      <div className="行">
        <button className="珀" onClick={() => 跑("/api/开补传窗")}>开补传窗</button>
        <button onClick={() => 跑("/api/冲补一截")}>冲补一截（冲补入口）</button>
        <button className="次" onClick={() => 刷().catch((e) => set错(e.message))}>刷新</button>
        <Link className="钮链" to="/云哈对拍">两路差分合并入口 →</Link>
        <a className="钮链" href={下载}>下载对拍样张{落号过滤 ? `（${落号过滤}）` : ""}</a>
      </div>
      <div className="行">
        <label className="滤标">对拍行按落号过滤：
          <input value={落号过滤} onChange={(e) => set落号过滤(e.target.value)} placeholder="落-…" />
        </label>
      </div>
      {错 && <div className="错">{错}</div>}

      <h2>云哈对拍（云落册摘要列证物）</h2>
      <table>
        <thead><tr><th>落号</th><th>云哈证号</th><th>云摘要</th><th>徽</th><th>错码</th><th>证有无</th></tr></thead>
        <tbody>
          {可见对拍.length === 0 && <tr><td colSpan={6} className="空行">暂无合并对拍行。</td></tr>}
          {可见对拍.map((r) => (
            <tr key={r.落号} className={r.徽 === "绿" ? "行绿" : "行红"}>
              <td className="mono">{r.落号}</td>
              <td className="mono">{r.证号 || "—"}</td>
              <td className="mono 哈希" title={r.云摘要}>{r.云摘要 ? r.云摘要.slice(0, 20) + "…" : "（空）"}</td>
              <td><span className={`状态徽 ${r.徽 === "绿" ? "绿" : "红"}`}>{r.徽}</span></td>
              <td>{r.错码 || ""}</td>
              <td>{r.证有无 ? "有" : "无"}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>窗（补传轨）</h2>
      <table>
        <thead><tr>{colsW.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {窗.map((r, i) => (
            <tr key={i}>{colsW.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <h2>云落册（含 落类/证号/并哈希/对拍态/假落指针等新列）</h2>
      <table>
        <thead><tr>{colsC.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {云.map((r, i) => (
            <tr key={i} className={r.对拍态 && r.对拍态 !== "无对拍" && r.对拍态 !== "已对拍" ? "行红" : ""}>
              {colsC.map((c) => <td key={c} className={c === "云摘要" || c === "证号" || c === "并哈希" ? "mono 哈希" : ""} title={String(r[c] ?? "")}>{String(r[c] ?? "")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
