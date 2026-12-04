import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 缓环仓() {
  const [rows, setRows] = useState([]);
  const [情, set情] = useState(null);
  const [错, set错] = useState("");
  const 刷 = async () => {
    setRows(await api("/api/列表/缓环仓"));
    set情(await api("/api/情览"));
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);
  const 清残 = async () => {
    set错("");
    try {
      await api("/api/半截合并清残", { method: "POST", body: JSON.stringify({ 环号: "环-节甲" }) });
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const cols = rows[0] ? Object.keys(rows[0]) : [];
  const 指针 = 情?.假落指针 || "";
  return (
    <div className="卡">
      <h2>缓环仓</h2>
      <div className="行">
        <button className="次" onClick={() => 刷().catch((e) => set错(e.message))}>刷新</button>
        <button className="珀" onClick={清残}>半截合并清残（清空假落指针）</button>
      </div>
      {错 && <div className="错">{错}</div>}
      <button
        className={`指针钮 ${指针 ? "有指针" : "指针空"}`}
        title="缓环仓.假落指针；空态可点击执行清残"
        onClick={清残}
      >
        假落指针：{指针 || "空（点击清残）"}
      </button>
      <table>
        <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className={r["假落指针"] ? "行红" : ""}>
              {cols.map((c) => (
                <td key={c} className={c === "假落指针" && r[c] ? "字红" : c.includes("序") ? "mono" : ""}>
                  {String(r[c] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
