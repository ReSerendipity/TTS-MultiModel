/**
 * TTS MultiModel — 事件驱动观察器性能回归（jsdom）
 *
 * P1-3：engine_strip.js 曾每 3s 常驻 setInterval 并无脑重写 innerHTML，
 * 且把引擎名拼进内联 onclick 字面量；现改为事件驱动 + 签名比对 + data-* 委托。
 *
 * 验证：
 *   ① 状态未变时多次 tts-sse 事件不重建按钮节点（不丢焦点/不重复绑定）
 *   ② 切换按钮使用 data-switch-model 而非内联 onclick
 *   ③ 引擎状态变化后按签名更新 DOM
 *   ④ 加载 engine_strip.js 不创建常驻 setInterval
 *
 * Usage: node tests/frontend/performance_watchers.js
 */
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

let pass = 0;
let fail = 0;

function assert(cond, msg) {
  if (cond) {
    pass++;
    console.log("  ok - " + msg);
  } else {
    fail++;
    console.log("  FAIL - " + msg);
  }
}

const dom = new JSDOM(`<!doctype html><html><body>
  <button class="sidebar-item active" data-model="voxcpm2"></button>
  <div id="tab-content"><form id="f"></form></div>
</body></html>`, { url: "http://127.0.0.1:7869/", runScripts: "outside-only" });
const w = dom.window;
let intervalCount = 0;
const origSetInterval = w.setInterval.bind(w);
w.setInterval = (...args) => { intervalCount++; return origSetInterval(...args); };

const src = fs.readFileSync(
  path.join(__dirname, "..", "..", "app", "integrated_app", "static", "js", "engine_strip.js"),
  "utf-8",
);
w.eval(src);
w.document.dispatchEvent(new w.Event("DOMContentLoaded"));

function settle() {
  return new Promise((r) => setTimeout(r, 360));
}

function fire(name) {
  w.document.dispatchEvent(new w.Event(name, { bubbles: true }));
}

(async () => {
  await settle();
  const btn1 = w.document.querySelector("#engine-strip .engine-strip-btn");
  assert(!!btn1, "引擎条在引擎未加载时渲染切换按钮");
  assert(
    btn1.getAttribute("data-switch-model") === "voxcpm2" && !btn1.hasAttribute("onclick"),
    "② 按钮走 data-switch-model 委托，无内联 onclick 字面量",
  );

  fire("tts-sse");
  fire("tts-sse");
  await settle();
  const btn2 = w.document.querySelector("#engine-strip .engine-strip-btn");
  assert(btn1 === btn2, "① 状态未变时多次 SSE 事件不重建按钮节点");

  w.__CURRENT_ENGINE__ = "indextts2";
  fire("tts-sse");
  await settle();
  const btn3 = w.document.querySelector("#engine-strip .engine-strip-btn");
  assert(btn3 !== btn2 && btn3.getAttribute("data-switch-model") === "voxcpm2", "③ 引擎状态变化后按签名更新 DOM");

  assert(intervalCount === 0, "④ 加载 engine_strip.js 不创建常驻 setInterval");
  console.log(`\n=== RESULT: pass=${pass} fail=${fail} ===`);
  process.exit(fail ? 1 : 0);
})();
