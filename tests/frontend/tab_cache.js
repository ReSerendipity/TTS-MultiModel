/**
 * TTS MultiModel — Tab DOM Cache test (jsdom)  [P1-2 / P1-6]
 *
 * Usage:
 *   node tests/frontend/tab_cache.js
 *
 * 覆盖：
 *   ① 切页前把当前页搬进离屏容器（#tab-content 被清空，缓存里多一条）
 *   ② 命中缓存时直接搬回来，不再依赖 htmx 请求
 *   ③ 写操作按路径定向失效（POST /api/settings → 只清 settings）
 *   ④ 引擎切换（window.switchModel）→ 全部失效
 */
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const SRC = path.join(
  __dirname, "..", "..", "app", "integrated_app", "static", "js", "tab_cache.js"
);

let pass = 0;
let fail = 0;
function assert(cond, msg) {
  if (cond) { pass++; console.log("  ok - " + msg); }
  else { fail++; console.log("  FAIL - " + msg); }
}

const html = `<!doctype html><html><body>
  <button class="sidebar-item" data-tab="voice_design" hx-get="/tab/voice_design">vd</button>
  <button class="sidebar-item" data-tab="settings" hx-get="/tab/settings">st</button>
  <div id="tab-content"><div id="page-vd">voice design</div></div>
</body></html>`;

const dom = new JSDOM(html, { runScripts: "outside-only" });
const win = dom.window;
const doc = win.document;

// 供 tab_cache.js 依赖的外部钩子
win.__ACTIVE_TAB_ID__ = "voice_design";
win.switchModel = function () { win.__switchCalls = (win.__switchCalls || 0) + 1; };
win.TTSApp = {
  sidebar: {
    activateTab: function (btn) {
      doc.querySelectorAll(".sidebar-item").forEach(function (s) {
        s.classList.toggle("active", s === btn);
      });
    }
  }
};

win.eval(fs.readFileSync(SRC, "utf-8"));

const cache = win.TTSTabCache;
const content = doc.getElementById("tab-content");

function fire(name, detail) {
  doc.body.dispatchEvent(new win.CustomEvent(name, { detail: detail, bubbles: true }));
}

assert(!!cache, "TTSTabCache 已挂载");

// ① 切页前 stash
fire("htmx:beforeSwap", { target: content });
assert(cache.stats().size === 1, "beforeSwap 后缓存里有 1 条快照");
assert(cache.stats().tabs.indexOf("voice_design") >= 0, "快照 key 为当前 tab");
assert(content.children.length === 0, "#tab-content 已被搬空（交给 htmx 换新内容）");

// 换入新页（settings）并标记当前 tab
content.innerHTML = '<div id="page-st">settings</div>';
fire("htmx:afterSettle", {
  target: content,
  requestConfig: { elt: doc.querySelector('.sidebar-item[data-tab="settings"]') }
});
assert(cache.stats().current === "settings", "afterSettle 后 current 指向新 tab");

// ② 命中缓存：点回 voice_design 不应依赖 htmx
let prevented = false;
doc.querySelector('.sidebar-item[data-tab="voice_design"]').addEventListener("click", function (e) {
  prevented = e.defaultPrevented;
});
doc.querySelector('.sidebar-item[data-tab="voice_design"]').click();
assert(!!content.querySelector("#page-vd"), "缓存命中：voice_design 的 DOM 被原样搬回");
assert(cache.stats().restores === 1, "restores 计数 +1");
assert(cache.stats().current === "voice_design", "current 切回 voice_design");
assert(cache.stats().size === 2, "settings 也进了缓存（双向缓存）");

// ③ 写操作定向失效
fire("htmx:afterRequest", {
  requestConfig: { verb: "post", path: "/api/settings" },
  pathInfo: { requestPath: "/api/settings" }
});
assert(cache.has("settings") === false, "POST /api/settings 后 settings 快照被清掉");
assert(cache.has("voice_design") === true, "其它 tab 的快照不受影响（定向失效）");

// ④ 引擎切换 → 全部失效
win.switchModel();
assert(win.__switchCalls === 1, "switchModel 仍被正常调用（只是包了一层）");
assert(cache.stats().size === 0, "引擎切换后缓存全部失效");

// 骨架屏不该被当成页面内容缓存
content.innerHTML = '<div id="page-initial-skeleton">skeleton</div>';
fire("htmx:beforeSwap", { target: content });
assert(cache.stats().size === 0, "首屏骨架不会被缓存");

console.log(`\n=== RESULT: pass=${pass} fail=${fail} ===`);
process.exit(fail ? 1 : 0);
