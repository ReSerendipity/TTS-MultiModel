/* ===== Tab DOM Cache (P1-2) =====
 * 切换侧栏 tab 时不再销毁上一页 DOM：把当前 #tab-content 的子节点整体搬进离屏容器，
 * 切回来时原样搬回。与「缓存 HTML 字符串再重放」相比，这种做法保留了节点上的事件监听、
 * 输入框值、滚动位置和已经渲染好的结果面板，也不需要重新执行片段内的 <script>。
 *
 * 失效规则（避免看到过期数据）：
 *   - 引擎切换（SSE engine_switch_cleanup）→ 全部失效
 *   - POST/PUT/DELETE 请求：/api/persona* → persona；/api/setting|config* → settings；
 *     其他（生成、训练、导入…）→ history（生成会改历史记录）
 *   - 语言切换本身整页重载，缓存自然清空
 *   - 手动：window.TTSTabCache.invalidate(tabId) / .invalidateAll()
 */
(function () {
    'use strict';

    var MAX_ENTRIES = 3;
    var cache = new Map();          // tabId -> { node: HTMLDivElement, scrollTop: number, ts: number }
    var currentTab = null;
    var restores = 0;
    var fetches = 0;
    var lastScrollTop = 0;   // #tab-content 的滚动位置快照（sidebar.activateTab 会在切页前把它清零）

    function getContent() { return document.getElementById('tab-content'); }

    // currentTab 的兜底解析：app_init.js 在 DOMContentLoaded 里才写 __ACTIVE_TAB_ID__，
    // 而 tab_cache.js 的 defer 顺序在它前面，所以初始化那一刻可能还拿不到，改为按需解析。
    function resolveTab() {
        if (currentTab) { return currentTab; }
        if (window.__ACTIVE_TAB_ID__) { return window.__ACTIVE_TAB_ID__; }
        var active = document.querySelector('.sidebar-item.active[data-tab]');
        if (active) { return active.getAttribute('data-tab'); }
        try { return localStorage.getItem('app_current_tab') || null; } catch (_) { return null; }
    }

    function stash(tabId) {
        var c = getContent();
        if (!c || !tabId) { return; }
        if (!c.firstElementChild && !c.firstChild) { return; }
        if (c.querySelector('#page-initial-skeleton')) { return; }   // 首屏骨架不算页面内容
        if (cache.has(tabId)) { return; }          // 同一 tab 已有快照，不覆盖
        var holder = document.createElement('div');
        holder.className = 'tab-cache-holder';
        holder.hidden = true;
        holder.setAttribute('aria-hidden', 'true');
        while (c.firstChild) { holder.appendChild(c.firstChild); }
        var st = c.scrollTop || lastScrollTop || 0;
        cache.set(tabId, { node: holder, scrollTop: st, ts: Date.now() });
        lastScrollTop = 0;
        // LRU：超限淘汰最久未用的
        while (cache.size > MAX_ENTRIES) {
            var oldest = null;
            var oldestTs = Infinity;
            cache.forEach(function (v, k) { if (v.ts < oldestTs) { oldestTs = v.ts; oldest = k; } });
            if (oldest === null) { break; }
            cache.delete(oldest);
        }
    }

    function restore(tabId) {
        var entry = cache.get(tabId);
        var c = getContent();
        if (!entry || !c) { return false; }
        c.innerHTML = '';
        while (entry.node.firstChild) { c.appendChild(entry.node.firstChild); }
        entry.ts = Date.now();                     // LRU touch
        c.scrollTop = entry.scrollTop || 0;
        restores++;
        return true;
    }

    // 0) 记录 #tab-content 的滚动位置：sidebar.activateTab 在切页前会把 scrollTop 归零，
    //    等到 htmx:beforeSwap 再读就已经是 0 了，所以提前记下来。
    document.addEventListener('scroll', function (e) {
        var t = e.target;
        if (t && t.id === 'tab-content') { lastScrollTop = t.scrollTop || 0; }
    }, true);

    // 1) 捕获阶段拦截点击：命中缓存就不让 htmx 发请求
    document.addEventListener('click', function (e) {
        var t = e.target;
        var btn = (t && t.closest) ? t.closest('.sidebar-item[data-tab]') : null;
        if (!btn) { return; }
        var tabId = btn.getAttribute('data-tab');
        if (!tabId || !cache.has(tabId)) { fetches++; return; }   // 未命中：交给 htmx
        if (tabId === currentTab) { e.preventDefault(); e.stopImmediatePropagation(); return; }
        stash(resolveTab());
        var keepScroll = cache.get(tabId) ? cache.get(tabId).scrollTop : 0;
        if (!restore(tabId)) { return; }
        e.preventDefault();
        e.stopImmediatePropagation();               // 阻止 htmx 的元素级监听
        currentTab = tabId;
        window.__ACTIVE_TAB_ID__ = tabId;
        if (window.TTSApp && window.TTSApp.sidebar && window.TTSApp.sidebar.activateTab) {
            window.TTSApp.sidebar.activateTab(btn);   // 注意：它会把 scrollTop 归零，之后再还原
        }
        var _c = getContent();
        if (_c) { _c.scrollTop = keepScroll || 0; lastScrollTop = keepScroll || 0; }
        document.dispatchEvent(new CustomEvent('tts:tab-restored', { detail: { tabId: tabId } }));
        if (window.htmx && window.htmx.process) { window.htmx.process(getContent()); }
    }, true);

    // 2) htmx 即将替换 #tab-content：先把当前页存起来
    document.body.addEventListener('htmx:beforeSwap', function (e) {
        if (e.detail && e.detail.target && e.detail.target.id === 'tab-content') {
            stash(resolveTab());
        }
    });

    // 3) htmx 换入新内容后记录当前 tab
    document.body.addEventListener('htmx:afterSettle', function (e) {
        if (!(e.detail && e.detail.target && e.detail.target.id === 'tab-content')) { return; }
        var elt = e.detail.requestConfig && e.detail.requestConfig.elt;
        var tabId = elt && elt.getAttribute ? elt.getAttribute('data-tab') : null;
        if (!tabId) { tabId = resolveTab(); }
        if (tabId) { currentTab = tabId; window.__ACTIVE_TAB_ID__ = tabId; }
        lastScrollTop = 0;
    });

    function invalidate(tabId) { if (tabId) { cache.delete(tabId); } }
    function invalidateAll() { cache.clear(); }

    // 引擎切换：整个页面结构/可用 tab 都可能变，全部失效。
    // 注意不要监听 engine_switch_cleanup —— 那个事件在 SSE 空闲/失败时也会派发（见 sse_manager），
    // 会把缓存清得一次不剩。这里直接包一层用户触发的 switchModel。
    if (typeof window.switchModel === 'function' && !window.switchModel.__tabCacheWrapped) {
        var _origSwitchModel = window.switchModel;
        var _wrapped = function () {
            var ret = _origSwitchModel.apply(this, arguments);
            invalidateAll();
            return ret;
        };
        _wrapped.__tabCacheWrapped = true;
        window.switchModel = _wrapped;
        if (window.TTSApp && window.TTSApp.model) { window.TTSApp.model.switch = _wrapped; }
    }

    // 写操作后按目标失效
    document.body.addEventListener('htmx:afterRequest', function (e) {
        var d = e.detail || {};
        var cfg = d.requestConfig || {};
        var verb = String(cfg.verb || 'get').toLowerCase();
        if (verb === 'get') { return; }
        var path = (d.pathInfo && d.pathInfo.requestPath) || cfg.path || '';
        if (/persona/i.test(path)) { invalidate('persona'); }
        else if (/setting|config/i.test(path)) { invalidate('settings'); }
        else if (/generat|tts|synth|reprocess/i.test(path)) { invalidate('history'); }
        else { invalidateAll(); }
    });

    window.TTSTabCache = {
        invalidate: invalidate,
        invalidateAll: invalidateAll,
        has: function (tabId) { return cache.has(tabId); },
        stats: function () {
            return { size: cache.size, tabs: Array.from(cache.keys()), current: currentTab, restores: restores, fetches: fetches };
        }
    };

    document.addEventListener('DOMContentLoaded', function () {
        currentTab = resolveTab();
    });
})();
