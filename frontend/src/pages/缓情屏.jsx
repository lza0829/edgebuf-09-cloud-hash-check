import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function 缓情屏() {
  const [情, set情] = useState(null);
  const [徽, set徽] = useState(null);
  const [错, set错] = useState("");
  const 刷 = async () => {
    const [q, h] = await Promise.all([
      api("/api/情览"),
      api("/api/已落徽").catch(() => null),
    ]);
    set情(q);
    set徽(h);
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);
  const 跑 = async (path, body) => {
    set错("");
    try {
      const r = await api(path, { method: "POST", body: body ? JSON.stringify(body) : "{}" });
      set情(r.情览 || (await api("/api/情览")));
      await 刷();
    } catch (e) { set错(e.message); }
  };
  const 清残 = () => 跑("/api/半截合并清残", { 环号: "环-节甲" });

  return (
    <div className="卡">
      <h2>缓情屏</h2>
      <div className="行">
        <button className="次" onClick={() => 跑("/api/清场归零")}>清场归零</button>
        <button className="珀" onClick={() => 跑("/api/灌一撮帧", { 条数: 3 })}>灌一撮帧</button>
        <button onClick={刷}>刷新</button>
        <Link className="钮链" to="/云哈对拍">云哈对拍 →</Link>
      </div>
      {错 && <div className="错">{错}</div>}

      {徽 && (
        <div className="对拍总览">
          <div className={`徽牌 ${徽.徽 === "绿" ? "绿" : 徽.徽 === "红" ? "红" : "空"}`}>
            <b>已落徽：{徽.徽 === "绿" ? "绿 · 云落齐且对拍可核" : 徽.徽 === "红" ? "红 · 无对拍证/证残/串证" : "空 · 暂无合并落"}</b>
            <span>合并落 {徽.合并落数} ｜ 绿证 {徽.绿证数} ｜ 红证 {徽.红证数}</span>
          </div>
          <button
            className={`指针钮 ${徽.假落指针 ? "有指针" : "指针空"}`}
            title="半截合并残留的假落指针；空态也可点击执行清残"
            onClick={清残}
          >
            假落指针：{徽.假落指针 || "空（点击清残）"}
          </button>
        </div>
      )}

      {情 && (
        <ul className="徽">
          {Object.entries(情).map(([k, v]) => (
            <li key={k} className={k === "对拍红数" && Number(v) > 0 ? "徽红项" : ""}>
              <b className={k === "对拍红数" && Number(v) > 0 ? "字红" : ""}>{String(v)}</b>
              <span>{k}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
