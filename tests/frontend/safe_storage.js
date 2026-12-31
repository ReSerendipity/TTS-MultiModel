/**
 * TTS MultiModel — localStorage 受限环境降级测试（jsdom）
 *
 * P1-4：theme_lang.js 曾在 <head> 同步脚本顶部无保护读取 localStorage，
 * 隐私模式 / 禁用站点数据时 SecurityError 会中断主题与语言 API 定义。
 *
 * 验证：
 *   ① localStorage 抛 SecurityError 时，safe_storage.js + theme_lang.js 正常执行
 *   ② safeStorage.get/set/remove 均返回 null 且不抛异常
 *   ③ window.toggleTheme / setThemePref 仍被定义且可调用
 *
 * Usage: node tests/frontend/safe_storage.js
 */
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

let pass = 0;
let fail = 0;
function assert(cond, msg) {
  if (cond) { pass++; console.log("  ok - " + msg); }
  else { fail++; console.log("  FAIL - " + msg); }
}

const dom = new JSDOM("<!doctype html><html lang=\"zh-CN\"><head></head><body></body></html>", {
  url: "http://127.0.0.1:7869/",
  runScripts: "outside-only",
});
const w = dom.window;
Object.defineProperty(w, "localStorage", {
  configurable: true,
  get() { throw new Error("SecurityError: storage disabled"); },
});

const dir = path.join(__dirname, "..", "..", "app", "integrated_app", "static", "js");
w.eval(fs.readFileSync(path.join(dir, "safe_storage.js"), "utf-8"));
w.eval(fs.readFileSync(path.join(dir, "theme_lang.js"), "utf-8"));

assert(!!w.safeStorage, "① safeStorage 在存储不可用时仍完成定义");
assert(w.safeStorage.get("app_theme") === null, "② safeStorage.get 返回 null 不抛异常");
assert(w.safeStorage.set("app_theme", "dark") === null, "② safeStorage.set 返回 null 不抛异常");
assert(w.safeStorage.remove("app_theme") === null, "② safeStorage.remove 返回 null 不抛异常");
assert(typeof w.toggleTheme === "function" && typeof w.setThemePref === "function", "③ 主题/语言 API 未因存储异常而中断");
assert(w.setThemePref("dark") === "dark", "③ 无持久化时主题切换仍生效");

console.log(`\n=== RESULT: pass=${pass} fail=${fail} ===`);
process.exit(fail ? 1 : 0);
