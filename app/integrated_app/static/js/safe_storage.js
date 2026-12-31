/**
 * safeStorage — localStorage 安全访问封装（P1-4）
 *
 * WebView2 / 浏览器隐私模式或禁用站点数据时，localStorage.getItem/setItem
 * 会抛 SecurityError。此前 theme_lang.js 在 <head> 同步首屏脚本顶部无保护读取
 * localStorage，抛错会中断后续主题/语言 API 定义，并连带 Alpine stores 注册失败。
 *
 * 所有模块统一通过 window.safeStorage 访问 localStorage；异常时返回 null，
 * 功能退化为「不持久化」而非中断主流程。
 */
(function () {
    'use strict';
    function safe(fn) {
        try { return fn(); } catch (e) { return null; }
    }
    window.safeStorage = {
        get: function (key) { return safe(function () { return localStorage.getItem(key); }); },
        set: function (key, value) { return safe(function () { localStorage.setItem(key, value); }); },
        remove: function (key) { return safe(function () { localStorage.removeItem(key); }); }
    };
})();
