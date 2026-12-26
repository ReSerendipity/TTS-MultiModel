/* ===== Modal a11y helper (P1-4) =====
 * 统一给自建弹层补上「role=dialog + aria-modal + 焦点陷阱 + Esc 关闭 + 关闭后焦点归位」。
 * 只做最小职责，不接管弹层的显隐逻辑（各模块自己的 class/style 仍然自己管）。
 *
 *   TTSModalA11y.open(el, { label: '命令面板', initialFocus: inputEl, onEscape: fn });
 *   TTSModalA11y.close(el);
 */
(function () {
    'use strict';

    var FOCUSABLE = 'a[href], area[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), ' +
        'select:not([disabled]), textarea:not([disabled]), iframe, [tabindex]:not([tabindex="-1"]), ' +
        '[contenteditable="true"]';

    var stack = [];            // 栈顶才是当前生效的弹层
    var states = new WeakMap();

    function isVisible(node) {
        if (!node || node.nodeType !== 1) { return false; }
        if (node.offsetParent === null && node !== document.activeElement) {
            // 用 getClientRects 兜底：position:fixed 的元素 offsetParent 恒为 null
            if (!node.getClientRects().length) { return false; }
        }
        return true;
    }

    function focusables(el) {
        var nodes = el.querySelectorAll(FOCUSABLE);
        var out = [];
        for (var i = 0; i < nodes.length; i++) {
            var n = nodes[i];
            if (n.getAttribute('aria-hidden') === 'true') { continue; }
            if (!isVisible(n)) { continue; }
            out.push(n);
        }
        return out;
    }

    function _onKeydown(e) {
        if (!stack.length) { return; }
        var top = stack[stack.length - 1];
        var el = top.el;

        if (e.key === 'Escape') {
            if (top.onEscape) {
                e.preventDefault();
                e.stopPropagation();
                top.onEscape(e);
            }
            return;
        }
        if (e.key !== 'Tab') { return; }

        var items = focusables(el);
        if (!items.length) {
            e.preventDefault();
            if (el.focus) { el.focus(); }
            return;
        }
        var first = items[0];
        var last = items[items.length - 1];
        var active = document.activeElement;
        var inside = el.contains(active);

        if (e.shiftKey) {
            if (!inside || active === first) { e.preventDefault(); last.focus(); }
        } else if (!inside || active === last) {
            e.preventDefault();
            first.focus();
        }
    }

    document.addEventListener('keydown', _onKeydown, true);

    function open(el, opts) {
        if (!el) { return; }
        opts = opts || {};
        if (states.has(el)) { return; }

        if (!el.getAttribute('role')) { el.setAttribute('role', opts.role || 'dialog'); }
        el.setAttribute('aria-modal', 'true');
        if (opts.label && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby')) {
            el.setAttribute('aria-label', opts.label);
        }
        if (!el.hasAttribute('tabindex')) { el.setAttribute('tabindex', '-1'); }

        var state = {
            el: el,
            opener: document.activeElement,
            onEscape: opts.onEscape || null
        };
        states.set(el, state);
        stack.push(state);

        var target = opts.initialFocus || focusables(el)[0] || el;
        try { target.focus({ preventScroll: true }); } catch (e) { try { target.focus(); } catch (e2) {} }
    }

    function close(el) {
        if (!el) { return; }
        var state = states.get(el);
        if (!state) { return; }
        states.delete(el);
        var idx = stack.indexOf(state);
        if (idx >= 0) { stack.splice(idx, 1); }
        // 移除我们加的 tabindex（如果原本没有）
        if (el.getAttribute('tabindex') === '-1' && !el.hasAttribute('data-native-tabindex')) {
            el.removeAttribute('tabindex');
        }
        var opener = state.opener;
        if (opener && opener !== document.body && document.contains(opener) && typeof opener.focus === 'function') {
            try { opener.focus({ preventScroll: true }); } catch (e) { try { opener.focus(); } catch (e2) {} }
        }
    }

    function isOpen(el) { return states.has(el); }

    window.TTSModalA11y = {
        open: open,
        close: close,
        isOpen: isOpen,
        focusables: focusables
    };
})();
