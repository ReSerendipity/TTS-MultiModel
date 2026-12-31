/**
 * TTS MultiModel — tts_form.js 提交状态作用域与幂等初始化测试（jsdom）
 *
 * 背景（P1-1）：initSubmitState 曾在 document 上为每个表单注册
 * htmx:afterRequest / responseError / sendError 三个全局监听，且后两者
 * 完全不按发起元素过滤；配合 Tab 缓存保留离屏 DOM 与重复 init，
 * 任一请求失败都会让全部表单一起弹错误块/Toast，监听器也逐次累积。
 *
 * 验证：
 *   ① responseError 只影响发起请求所属表单，不污染其它表单状态区
 *   ② sendError 同样按发起元素隔离
 *   ③ 同一表单重复 initSubmitState 幂等（不重复注册监听）
 *   ④ initReadinessGate 重复 init 幂等
 *
 * Usage: node tests/frontend/tts_form_submit_state.js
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

function freshDom() {
  const dom = new JSDOM(`<!doctype html><html><body>
    <div id="tab-content">
      <form id="fa"><textarea name="text"></textarea><button type="submit" id="ba">生成</button></form>
      <div id="sa" class="status-message"></div>
      <form id="fb"><textarea name="text"></textarea><button type="submit" id="bb">生成</button></form>
      <div id="sb" class="status-message"></div>
    </div>
  </body></html>`, { url: "http://127.0.0.1:7869/", runScripts: "outside-only" });
  const w = dom.window;
  const calls = { toasts: [] };
  w.Toast = { show: (msg, type) => calls.toasts.push({ msg, type }) };
  const src = fs.readFileSync(
    path.join(__dirname, "..", "..", "app", "integrated_app", "static", "js", "tts_form.js"),
    "utf-8",
  );
  w.eval(src);
  return { w, calls };
}

function fire(w, name, elt, detailExtra) {
  const detail = Object.assign({ elt }, detailExtra || {});
  const evt = new w.Event(name, { bubbles: true });
  Object.defineProperty(evt, "detail", { value: detail });
  elt.dispatchEvent(evt);
}

{
  const { w, calls } = freshDom();
  w.TTSForm.initSubmitState({ formId: "fa", statusId: "sa", resultId: "ra" });
  w.TTSForm.initSubmitState({ formId: "fb", statusId: "sb", resultId: "rb" });
  const btnA = w.document.getElementById("ba");

  fire(w, "htmx:responseError", btnA, { xhr: { status: 500, responseText: "boom" } });
  assert(
    w.document.getElementById("sa").querySelectorAll(".tts-error-block").length === 1,
    "① responseError 在发起表单状态区渲染 1 个错误块",
  );
  assert(
    w.document.getElementById("sb").querySelectorAll(".tts-error-block").length === 0,
    "① responseError 不污染其它表单状态区",
  );
  assert(calls.toasts.length === 1, "① responseError 只弹 1 次 Toast（非每表单一次）");

  fire(w, "htmx:sendError", btnA, {});
  assert(
    w.document.getElementById("sb").querySelectorAll(".tts-error-block").length === 0,
    "② sendError 同样不污染其它表单状态区",
  );
}

{
  const { w, calls } = freshDom();
  const cfg = { formId: "fa", statusId: "sa", resultId: "ra" };
  w.TTSForm.initSubmitState(cfg);
  w.TTSForm.initSubmitState(cfg);
  w.TTSForm.initSubmitState(cfg);

  fire(w, "htmx:responseError", w.document.getElementById("ba"), {
    xhr: { status: 403, responseText: "forbidden" },
  });
  assert(
    w.document.getElementById("sa").querySelectorAll(".tts-error-block").length === 1,
    "③ 重复 initSubmitState 幂等：仅 1 个错误块、无重复监听",
  );
  assert(calls.toasts.length === 1, "③ 重复 init 后仅 1 次 Toast");
}

{
  const { w } = freshDom();
  const cfg = { formId: "fa", statusId: "sa", resultId: "ra" };
  w.TTSForm.initReadinessGate(cfg);
  w.TTSForm.initReadinessGate(cfg);
  const btn = w.document.getElementById("ba");
  assert(
    !!w.document.getElementById("fa").__ttsFormReadinessBound,
    "④ initReadinessGate 幂等标记已设置",
  );
  assert(btn.classList.contains("is-locked"), "④ 空文本时提交按钮处于未就绪锁定态");
}

{
  // P2-7：错误 HTML 片段中的内联事件与 script 必须被剥离后才进入页面 DOM
  const { w } = freshDom();
  w.TTSForm.initSubmitState({ formId: "fa", statusId: "sa", resultId: "ra" });
  const payload = '<div class="tts-error-block"><div class="error-message">失败</div>' +
    '<button type="button" onclick="window.__xss=1">重试</button>' +
    '<img src="x" onerror="window.__xss=2"><script>window.__xss=3</script></div>';
  fire(w, "htmx:responseError", w.document.getElementById("ba"), {
    xhr: { status: 500, responseText: payload },
  });
  const status = w.document.getElementById("sa");
  assert(!!status.querySelector(".tts-error-block button"), "P2-7 服务端错误块按钮被保留");
  assert(!status.querySelector("[onclick],[onerror],script"), "P2-7 内联事件与 script 被剥离");
  assert(!w.__xss, "P2-7 错误片段未执行任何内联脚本");
}

console.log(`\n=== RESULT: pass=${pass} fail=${fail} ===`);
process.exit(fail ? 1 : 0);
