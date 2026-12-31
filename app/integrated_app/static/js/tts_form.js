/**
 * TTS Form Utilities - Shared form validation, submit state management, and auto-play
 * Extracted from duplicate code across tab templates
 */
window.TTSForm = (function() {
    'use strict';

    function _escHtml(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    /**
     * 把失败信息渲染进状态区。
     * 服务端已经把「可读中文 + 立即加载/重试按钮」拼成 HTML 片段返回了，优先整块采用；
     * 以前这里只抠 `.error-message` 的文字，于是**按钮被丢掉**——而 htmx 默认不 swap 4xx，
     * 用户看到的错误永远只剩一行字，没有下一步可做（GOTCHAS #133 第二面）。
     * 回退路径的文案统一转义：errorMsg 可能含用户上传的文件名等外部输入。
     */
    // P2-7：用 DOMParser 解析为 inert 文档（不会触发 <img onerror> 等资源加载），
    // 并剥离脚本/内联事件属性后再导入，避免错误 HTML 片段成为 XSS 放大面。
    function _sanitizeFragment(root) {
        var dangerous = root.querySelectorAll('script, iframe, object, embed, link, style, meta, base');
        for (var i = dangerous.length - 1; i >= 0; i--) {
            if (dangerous[i].parentNode) dangerous[i].parentNode.removeChild(dangerous[i]);
        }
        var nodes = root.querySelectorAll('*');
        for (var j = 0; j < nodes.length; j++) {
            var attrs = nodes[j].attributes;
            for (var k = attrs.length - 1; k >= 0; k--) {
                var name = attrs[k].name.toLowerCase();
                if (name.indexOf('on') === 0 || name === 'srcdoc' || name === 'formaction') {
                    nodes[j].removeAttribute(attrs[k].name);
                }
            }
        }
        return root;
    }

    function _renderErrorBlock(statusEl, responseText, fallbackMsg) {
        var frag = null;
        try {
            var doc = new DOMParser().parseFromString(responseText || '', 'text/html');
            frag = doc.body ? doc.body.querySelector('.tts-error-block') : null;
        } catch (e) {
            frag = null;
        }
        if (frag && frag.querySelector('button')) {
            _sanitizeFragment(frag);
            statusEl.innerHTML = '';
            statusEl.appendChild(document.importNode(frag, true));
            return true;
        }
        statusEl.innerHTML = '<div class="tts-error-block" role="alert"><div class="error-title">'
            + _escHtml((window.I18N && window.I18N['gen_failed']) || '生成失败')
            + '</div><div class="error-message">' + _escHtml(fallbackMsg || '请求失败') + '</div></div>';
        return false;
    }

    /**
     * Initialize form validation for TTS generation forms
     * @param {Object} config
     * @param {string} config.formId - Form element ID
     * @param {string} config.statusId - Status message element ID
     * @param {string} config.submitBtnId - Submit button ID (optional)
     * @param {string} config.textInputName - Name of the text input/textarea (default: 'text')
     * @param {string} config.emptyTextMsg - Message when text is empty
     * @param {Function} config.validate - Optional validate callback (return false to block submit)
     */
    function initValidation(config) {
        var form = document.getElementById(config.formId);
        if (!form || form.__ttsFormValidationBound) return;
        form.__ttsFormValidationBound = true;

        var emptyMsg = config.emptyTextMsg || (window.I18N && window.I18N['enter_text']) || '请输入文本';
        var textInputName = config.textInputName || 'text';

        form.addEventListener('submit', function(e) {
            if (typeof config.validate === 'function') {
                var result = config.validate(this);
                if (result === false) {
                    e.preventDefault();
                    return false;
                }
            }

            var textarea = this.querySelector('textarea[name="' + textInputName + '"]');
            var input = this.querySelector('input[name="' + textInputName + '"]');
            var textEl = textarea || input;
            if (textEl && !textEl.value.trim()) {
                e.preventDefault();
                var statusEl = document.getElementById(config.statusId);
                if (statusEl) {
                    statusEl.className = 'status-message error';
                    statusEl.textContent = emptyMsg;
                }
                return false;
            }
        });
    }

    /**
     * Manage submit button state (disable during generation, restore after)
     * @param {Object} config
     * @param {string} config.formId - Form element ID
     * @param {string} config.resultId - Result container ID
     * @param {string} config.submitBtnId / config.submitId - Submit button ID (optional)
     * @param {boolean} config.disableSubmit - Whether to disable the button during requests (default: true)
     */
    function initSubmitState(config) {
        var form = document.getElementById(config.formId);
        // Tab 缓存会保留离屏 DOM，HTMX 换页后同一表单可能被重复 init；
        // 幂等标记避免 document 级监听逐次累积（P1-1）。
        if (!form || form.__ttsFormSubmitStateBound) return;
        form.__ttsFormSubmitStateBound = true;

        // 全局 htmx 事件必须按发起元素过滤：否则任一表单/按钮的请求失败
        // 都会触发所有已注册表单的错误块、Toast 与定时解锁。
        function belongsToForm(evt) {
            var detail = evt && evt.detail;
            var elt = detail && (detail.elt || (detail.requestConfig && detail.requestConfig.elt));
            if (!elt) return false;
            return elt === form || (typeof elt.closest === 'function' && elt.closest('form') === form);
        }

        var submitBtn = config.submitBtnId || config.submitId
            ? document.getElementById(config.submitBtnId || config.submitId)
            : form.querySelector('button[type="submit"], .generate-btn');
        if (!submitBtn) return;

        // Ensure button text is wrapped in span.btn-text for spinner replacement
        var btnTextEl = submitBtn.querySelector('.btn-text');
        if (!btnTextEl) {
            var textContent = submitBtn.textContent.trim();
            submitBtn.innerHTML = '<span class="btn-text">' + textContent + '</span>';
        }

        var originalHtml = submitBtn.innerHTML;

        // U1: 按钮在 busy（生成中）被原生禁用时，原生 disabled 按钮在多数浏览器
        // 不响应鼠标事件、title 也不显示。这里在禁用瞬间挂一个"生成中"提示，
        // 恢复时还原原 title。未就绪（未选音色/未输入文本）的锁定提示由
        // initReadinessGate 负责（用 class 而非原生 disabled，保证 tooltip 可见）。
        var busyTip = config.busyTip || ((window.I18N && window.I18N['gen_in_progress']) || '正在生成，请稍候…');

        function setBtnState(state) {
            submitBtn.classList.remove('btn-loading', 'btn-success', 'btn-error');
            if (state) {
                submitBtn.classList.add(state);
            }
        }

        function applyBusyTip(on) {
            if (on) {
                submitBtn.dataset.prevTitle = submitBtn.getAttribute('title') || '';
                submitBtn.setAttribute('title', busyTip);
            } else {
                var prev = submitBtn.dataset.prevTitle || '';
                if (prev) {
                    submitBtn.setAttribute('title', prev);
                } else {
                    submitBtn.removeAttribute('title');
                }
                delete submitBtn.dataset.prevTitle;
            }
        }

        var shouldDisable = config.disableSubmit !== false;

        if (shouldDisable) {
            form.addEventListener('htmx:beforeRequest', function() {
                submitBtn.disabled = true;
                setBtnState('btn-loading');
                applyBusyTip(true);
            });

            document.addEventListener('htmx:afterRequest', function(evt) {
                if (!belongsToForm(evt)) return;
                if (evt.detail && evt.detail.target) {
                    var targetId = (typeof evt.detail.target === 'string') ? evt.detail.target : (evt.detail.target.id || '');
                    // Normalize selector like '#vd-result' to 'vd-result'
                    if (targetId && targetId.charAt(0) === '#') {
                        targetId = targetId.substring(1);
                    }
                    var domTargetId = (evt.detail.target.getAttribute && evt.detail.target.getAttribute('id')) || '';
                    if (targetId === config.resultId || domTargetId === config.resultId) {
                        setBtnState(null);
                        if (window.__genCancelRequested) {
                            // 用户主动取消：请求被 htmx:abort 中断，
                            // 不能按“生成失败”处理（否则会弹错误提示 + 按钮残留 error 态）
                            window.__genCancelRequested = false;
                            setBtnState(null);
                            applyBusyTip(false);
                            submitBtn.disabled = false;
                            return;
                        }
                        var isSuccessful = evt.detail.successful !== false && !(evt.detail.xhr && evt.detail.xhr.status >= 400);
                        if (isSuccessful) {
                            setBtnState('btn-success');
                            setTimeout(function() {
                                setBtnState(null);
                                applyBusyTip(false);
                                submitBtn.disabled = false;
                            }, 1500);
                        } else {
                            setBtnState('btn-error');
                            // Show error feedback in status area
                            var statusEl = document.getElementById(config.statusId);
                            if (statusEl) {
                                var xhr = evt.detail.xhr;
                                var errorMsg = '';
                                if (xhr) {
                                    if (xhr.status === 403) {
                                        errorMsg = (window.I18N && window.I18N['csrf_error']) || '安全验证失败，请刷新页面后重试';
                                    } else {
                                        try {
                                            var resp = JSON.parse(xhr.responseText);
                                            errorMsg = resp.message || resp.detail || ('HTTP ' + xhr.status);
                                        } catch(e) {
                                            // Try to extract error message from HTML error fragment
                                            try {
                                                var tmp = new DOMParser().parseFromString(xhr.responseText || '', 'text/html');
                                                var htmlErr = tmp.querySelector('.error-message, .status-message.error');
                                                if (htmlErr && htmlErr.textContent.trim()) {
                                                    errorMsg = htmlErr.textContent.trim();
                                                } else {
                                                    errorMsg = 'HTTP ' + xhr.status;
                                                }
                                            } catch(htmlE) {
                                                errorMsg = 'HTTP ' + xhr.status;
                                            }
                                        }
                                    }
                                } else {
                                    errorMsg = (window.I18N && window.I18N['request_failed']) || '请求失败';
                                }
                                _renderErrorBlock(statusEl, xhr ? xhr.responseText : '', errorMsg);
                            }
                            if (window.Toast) Toast.show(errorMsg || ((window.I18N && window.I18N['gen_failed']) || '生成失败'), 'error');
                            setTimeout(function() {
                                setBtnState(null);
                                applyBusyTip(false);
                                submitBtn.disabled = false;
                            }, 2000);
                        }
                    }
                }
            });

            document.addEventListener('htmx:responseError', function(evt) {
                if (!belongsToForm(evt)) return;
                setBtnState(null);
                setBtnState('btn-error');
                var statusEl = document.getElementById(config.statusId);
                var errorMsg = (window.I18N && window.I18N['network_error']) || '网络错误，请检查连接';
                if (evt.detail && evt.detail.xhr) {
                    if (evt.detail.xhr.status === 403) {
                        errorMsg = (window.I18N && window.I18N['csrf_error']) || '安全验证失败，请刷新页面后重试';
                    } else {
                        try {
                            var resp = JSON.parse(evt.detail.xhr.responseText);
                            errorMsg = resp.message || resp.detail || errorMsg;
                        } catch(e) {
                            try {
                                var tmp = new DOMParser().parseFromString(evt.detail.xhr.responseText || '', 'text/html');
                                var htmlErr = tmp.querySelector('.error-message, .status-message.error');
                                if (htmlErr && htmlErr.textContent.trim()) {
                                    errorMsg = htmlErr.textContent.trim();
                                }
                            } catch(htmlE) {}
                        }
                    }
                }
                if (statusEl) {
                    _renderErrorBlock(statusEl, evt.detail && evt.detail.xhr ? evt.detail.xhr.responseText : '', errorMsg);
                }
                if (window.Toast) Toast.show(errorMsg, 'error');
                setTimeout(function() {
                    setBtnState(null);
                    applyBusyTip(false);
                    submitBtn.disabled = false;
                }, 2000);
            });

            document.addEventListener('htmx:sendError', function(evt) {
                if (!belongsToForm(evt)) return;
                setBtnState(null);
                setBtnState('btn-error');
                var statusEl = document.getElementById(config.statusId);
                var errorMsg = (window.I18N && window.I18N['network_error']) || '网络错误，请检查连接';
                if (statusEl) {
                    // sendError 没有响应体，只能走回退形态
                    _renderErrorBlock(statusEl, '', errorMsg);
                }
                if (window.Toast) Toast.show(errorMsg, 'error');
                setTimeout(function() {
                    setBtnState(null);
                    applyBusyTip(false);
                    submitBtn.disabled = false;
                }, 2000);
            });
        }
    }

    /**
     * U1: 未就绪锁定提示。
     * 当表单未满足生成前提（未输入文本 / 未选择可见音色下拉框中的音色）时，
     * 给提交按钮加 `.is-locked` 视觉降级并在 title 里写明原因；hover 即可看到，
     * 点击/提交时再弹出对应提示。使用 class 而非原生 disabled，避免：
     *   1) 原生 disabled 按钮在 Chrome 不显示 title；
     *   2) 禁用原生 submit 按钮会导致 form.requestSubmit()（快捷"重新生成"按钮调用）失效。
     * 注意：busy（生成中）状态由 initSubmitState 用原生 disabled 接管，这里会让路。
     */
    function initReadinessGate(config) {
        var form = document.getElementById(config.formId);
        if (!form || form.__ttsFormReadinessBound) return;
        form.__ttsFormReadinessBound = true;
        var buttons;
        if (config.submitBtnId || config.submitId) {
            var one = document.getElementById(config.submitBtnId || config.submitId);
            buttons = one ? [one] : [];
        } else {
            buttons = Array.prototype.slice.call(
                form.querySelectorAll('button[type="submit"], .generate-btn, .btn-generate')
            );
        }
        if (buttons.length === 0) return;

        var textSel = config.textareaSelector || ('textarea[name="' + (config.textInputName || 'text') + '"]');
        var voiceSel = config.voiceSelector || 'select[name="persona_name"], select[name="voice_id"], select[name="speaker"]';

        var emptyTextMsg = config.emptyTextMsg || ((window.I18N && window.I18N['enter_text']) || '请先输入要生成的文本');
        var noVoiceMsg = config.noVoiceMsg || ((window.I18N && window.I18N['please_select_voice']) || '请先选择一个音色');

        function isVisible(el) {
            if (!el) return false;
            if (el.type === 'hidden') return false;
            if (el.offsetParent === null) return false;
            var cs = window.getComputedStyle(el);
            return cs.display !== 'none' && cs.visibility !== 'hidden';
        }

        function anyBusy() {
            // 只检查 btn-loading（生成中），不检查原生 disabled。
            // 原因：disabled 可能被 model_switcher 因"模型未加载"而长期持有，
            // 若此处也检查 disabled，会导致 refresh() 永远不执行、is-locked 死锁。
            for (var i = 0; i < buttons.length; i++) {
                if (buttons[i].classList.contains('btn-loading')) return true;
            }
            return false;
        }

        // 返回 '' 表示就绪；否则返回最关键的一条原因（优先文本为空）
        function reason() {
            var ta = form.querySelector(textSel);
            if (ta && !ta.value.trim()) {
                return emptyTextMsg;
            }
            // 只在音色下拉框可见且未选择时才要求选音色
            var vs = form.querySelector(voiceSel);
            if (vs && isVisible(vs) && !vs.value) {
                return noVoiceMsg;
            }
            // 扩展校验：各页面可传入 extraCheck() 返回额外的未就绪原因
            // （如声音设计页要求"描述创建"模式下必须有 instruction 或选中标签）
            if (typeof config.extraCheck === 'function') {
                try {
                    var extra = config.extraCheck();
                    if (extra) return extra;
                } catch (e) { /* extraCheck 抛错不阻断主流程 */ }
            }
            return '';
        }

        function refresh() {
            // busy 时让路给 initSubmitState
            if (anyBusy()) return;
            var r = reason();
            buttons.forEach(function(btn) {
                if (r) {
                    btn.classList.add('is-locked');
                    btn.setAttribute('title', r);
                    btn.setAttribute('aria-disabled', 'true');
                } else {
                    btn.classList.remove('is-locked');
                    btn.removeAttribute('title');
                    btn.removeAttribute('aria-disabled');
                }
            });
        }

        // 捕获阶段拦截未就绪的提交，给出提示而不是静默发请求/触发后端 400
        form.addEventListener('submit', function(e) {
            if (anyBusy()) return;
            var r = reason();
            if (r) {
                e.preventDefault();
                e.stopImmediatePropagation();
                if (window.Toast) Toast.show(r, 'warning');
                return false;
            }
        }, true);

        form.addEventListener('input', refresh);
        form.addEventListener('change', refresh);
        form.addEventListener('click', refresh);  // Alpine子标签切换等点击操作需重算可见性
        // HTMX 事件冒泡经过 form，挂在 form 上避免逐次 init 累积全局监听
        form.addEventListener('htmx:afterRequest', refresh);
        form.addEventListener('htmx:afterSettle', refresh);
        // Alpine / 内联 tab 切换后下拉框可见性会变，延迟重算
        setTimeout(function() { if (form.isConnected) refresh(); }, 300);
        setTimeout(function() { if (form.isConnected) refresh(); }, 800);
        refresh();
    }

    /**
     * 生成完成后的结果处理（原"自动播放"逻辑已废弃）：
     * 结果卡内嵌播放器（window.EmbeddedPlayer）负责试听，这里不再调用
     * 全局播放器自动播放，避免"生成后隐形播放 / 双音源叠加"问题
     * （见 AGENTS.md（本地维护、不随仓库分发） Known Gotchas #9）。
     * @param {Object} config
     * @param {string} config.formId - Form element ID
     * @param {string} config.resultId - Result container ID
     * @param {string} config.audioElementId - Audio element ID (optional)
     */
    function initAutoPlay(config) {
        var form = document.getElementById(config.formId);
        if (!form || form.__ttsFormAutoPlayBound) return;
        form.__ttsFormAutoPlayBound = true;

        form.addEventListener('htmx:afterSettle', function(e) {
            if (e.detail && e.detail.successful) {
                if (config.audioElementId) {
                    var audioEl = document.getElementById(config.audioElementId);
                    if (audioEl) audioEl.classList.remove('audio-hidden');
                }
            }
        });
    }

    /**
     * Initialize character counter and auto-resize for a textarea.
     * Reads data-* attributes from the textarea when config values are absent.
     * @param {Object} config
     * @param {string} config.textareaId - Textarea element ID
     * @param {string} config.counterId - Counter element ID (optional)
     * @param {number} config.maxChars - Maximum character count (optional)
     * @param {number} config.segmentMaxChars - Per-segment max chars (optional)
     * @param {string} config.counterClass - CSS class for counter (optional)
     */
    function initCharCounter(config) {
        var textarea = document.getElementById(config.textareaId);
        if (!textarea) return;

        var maxChars = config.maxChars || parseInt(textarea.getAttribute('data-max-chars'), 10) || 8192;
        var segmentMaxChars = config.segmentMaxChars || parseInt(textarea.getAttribute('data-segment-max-chars'), 10) || 200;
        var counterId = config.counterId || textarea.getAttribute('data-char-counter') || (config.textareaId.replace('-text', '-char-counter'));
        var counterClass = config.counterClass || textarea.getAttribute('data-counter-class') || 'tts-char-counter';

        if (window.CharCounter) {
            window.CharCounter.init({
                textareaId: config.textareaId,
                counterId: counterId,
                maxChars: maxChars,
                segmentMaxChars: segmentMaxChars,
                counterClass: counterClass
            });
        }

        var autoResize = config.autoResize !== false &&
            (textarea.classList.contains('tts-auto-resize') || textarea.hasAttribute('data-auto-resize'));
        if (autoResize && window.AutoResize) {
            window.AutoResize.init(config.textareaId);
        }
    }

    /**
     * Initialize all TTS form features at once
     * @param {Object} config
     * @param {string} config.formId - Form element ID
     * @param {string} config.resultId - Result container ID
     * @param {string} config.submitBtnId / config.submitId - Submit button ID (optional)
     * @param {string} config.statusId - Status message element ID (optional)
     * @param {Function} config.validate - Optional validate callback (return false to block submit)
     * @param {boolean} config.disableSubmit - Disable submit button during requests (default: true)
     * @param {string} config.textareaId - Textarea element ID (optional, auto-detected from form)
     * @param {string} config.textInputName - Name of the text input/textarea (default: 'text')
     */
    function init(config) {
        if (config.formId) {
            initValidation(config);
            initSubmitState(config);
            initAutoPlay(config);
            // U1: 默认启用未就绪锁定提示；如需关闭传 readinessGate: false
            if (config.readinessGate !== false) {
                initReadinessGate(config);
            }

            if (!config.textareaId) {
                var form = document.getElementById(config.formId);
                if (form) {
                    var textInputName = config.textInputName || 'text';
                    var ta = form.querySelector('textarea[name="' + textInputName + '"]');
                    if (ta && ta.id) {
                        config.textareaId = ta.id;
                    }
                }
            }
        }

        if (config.textareaId) {
            initCharCounter(config);
        }
    }

    return {
        init: init,
        initValidation: initValidation,
        initSubmitState: initSubmitState,
        initAutoPlay: initAutoPlay,
        initCharCounter: initCharCounter,
        initReadinessGate: initReadinessGate
    };
})();

/**
 * TTS Tab Switcher - Shared inner tab switching logic
 */
window.TTSTabSwitcher = (function() {
    'use strict';

    /**
     * Initialize inner tab switching
     * @param {Object} config
     * @param {string} config.formId - Form container ID
     * @param {string} config.prefix - Prefix for tab panel IDs (e.g., 'vc', 'vd', 'it2')
     * @param {string} config.panelClass - CSS class for tab panels (default: 'inner-tab-panel')
     * @param {string} config.btnClass - CSS class for tab buttons (default: 'sub-tab-btn')
     */
    function init(config) {
        var prefix = config.prefix;
        var formEl = document.getElementById(config.formId);
        if (!formEl) return;

        var panelClass = config.panelClass || 'inner-tab-panel';
        var btnClass = config.btnClass || 'sub-tab-btn';

        window['switch' + prefix.charAt(0).toUpperCase() + prefix.slice(1) + 'InnerTab'] = function(tab, btn) {
            formEl.querySelectorAll('.' + panelClass).forEach(function(p) { p.classList.add('panel-hidden'); });
            formEl.querySelectorAll('.' + btnClass).forEach(function(b) { b.classList.remove('active'); });
            var panel = document.getElementById(prefix + '-tab-' + tab);
            if (panel) panel.classList.remove('panel-hidden');
            if (btn) btn.classList.add('active');
        };
    }

    return { init: init };
})();

/**
 * TTS File Upload - Shared file upload feedback logic
 */
window.TTSFileUpload = (function() {
    'use strict';

    /**
     * Initialize file upload feedback
     * @param {Object} config
     * @param {string} config.inputId - File input element ID
     * @param {string} config.nameId - File name display element ID
     * @param {string} config.uploadAreaId - Upload area element ID (optional)
     */
    function init(config) {
        var input = document.getElementById(config.inputId);
        var nameEl = document.getElementById(config.nameId);
        if (!input || !nameEl) return;

        input.addEventListener('change', function() {
            if (this.files && this.files.length > 0) {
                nameEl.textContent = this.files[0].name;
                nameEl.classList.add('file-selected');
            } else {
                nameEl.textContent = (window.I18N && window.I18N['supported_formats']) || '支持 WAV/MP3/FLAC/OGG';
                nameEl.classList.remove('file-selected');
            }
        });

        if (config.uploadAreaId) {
            var uploadArea = document.getElementById(config.uploadAreaId);
            if (uploadArea) {
                uploadArea.addEventListener('click', function(e) {
                    if (e.target.tagName !== 'INPUT') {
                        input.click();
                    }
                });
            }
        }
    }

    return { init: init };
})();

// Add spin animation if not already defined
(function() {
    var existing = document.getElementById('tts-spin-style');
    if (!existing) {
        var style = document.createElement('style');
        style.id = 'tts-spin-style';
        style.textContent = '@keyframes tts-spin { to { transform: rotate(360deg); } }';
        document.head.appendChild(style);
    }
})();

(function UXFixFormDirtyDetection() {
    'use strict';
    const DIRTY_FORMS = new WeakMap();
    const LONG_TEXT_THRESHOLD = 200;

    function getTabContent() {
        return document.getElementById('tab-content');
    }

    function getTargetContainer(el) {
        var form = el.closest('form');
        if (form) return form;
        var tabContentParent = el.closest('[data-tab-content]');
        if (tabContentParent) return tabContentParent;
        var tc = getTabContent();
        return tc || document.body;
    }

    function markDirty(el, isSuper) {
        var container = getTargetContainer(el);
        if (!container) return;
        if (container.tagName === 'FORM') {
            DIRTY_FORMS.set(container, true);
            container.dataset.dirty = 'true';
            if (isSuper) {
                container.dataset.superDirty = 'true';
            } else {
                delete container.dataset.superDirty;
            }
        } else {
            DIRTY_FORMS.set(container, true);
            container.dataset.dirty = 'true';
            if (isSuper) {
                container.dataset.superDirty = 'true';
            } else {
                delete container.dataset.superDirty;
            }
        }
    }

    function isDirty(container) {
        if (!container) return false;
        if (DIRTY_FORMS.get(container)) return true;
        if (container.dataset && container.dataset.dirty === 'true') return true;
        return false;
    }

    function isSuperDirty(container) {
        if (!container || !container.dataset) return false;
        return container.dataset.superDirty === 'true';
    }

    function hasAnyDirty() {
        var tc = getTabContent();
        if (!tc) return false;
        var forms = tc.querySelectorAll('form');
        for (var i = 0; i < forms.length; i++) {
            if (isDirty(forms[i])) return true;
        }
        if (forms.length === 0) {
            var namedInputs = tc.querySelectorAll('[name]');
            for (var j = 0; j < namedInputs.length; j++) {
                var c = getTargetContainer(namedInputs[j]);
                if (isDirty(c)) return true;
            }
        }
        if (isDirty(tc)) return true;
        return false;
    }

    function hasLongDirty() {
        var tc = getTabContent();
        if (!tc) return false;
        var textareas = tc.querySelectorAll('textarea');
        for (var i = 0; i < textareas.length; i++) {
            if (textareas[i].value && textareas[i].value.length > LONG_TEXT_THRESHOLD) {
                var c = getTargetContainer(textareas[i]);
                if (isDirty(c)) return true;
            }
        }
        var forms = tc.querySelectorAll('form');
        for (var j = 0; j < forms.length; j++) {
            if (isSuperDirty(forms[j])) return true;
        }
        if (isSuperDirty(tc)) return true;
        return false;
    }

    function clearDirtyFromContainer(container) {
        if (!container) return;
        DIRTY_FORMS.delete(container);
        if (container.dataset) {
            delete container.dataset.dirty;
            delete container.dataset.superDirty;
        }
    }

    function clearDirtyFromSubmit(btn) {
        var form = btn.closest('form');
        if (form) {
            clearDirtyFromContainer(form);
            return;
        }
        var parentContainer = btn.closest('[data-tab-content]');
        if (parentContainer) {
            clearDirtyFromContainer(parentContainer);
            return;
        }
        var tc = getTabContent();
        if (tc) {
            var forms = tc.querySelectorAll('form');
            for (var i = 0; i < forms.length; i++) {
                clearDirtyFromContainer(forms[i]);
            }
            clearDirtyFromContainer(tc);
        }
    }

    function onInput(e) {
        var target = e.target;
        if (!target) return;
        var tc = getTabContent();
        if (!tc) return;
        if (!tc.contains(target)) return;

        var tagName = target.tagName;
        var isFormElement = (tagName === 'INPUT' || tagName === 'SELECT' || tagName === 'TEXTAREA');
        if (!isFormElement) return;

        var hasName = target.hasAttribute('name');
        var isInsideForm = !!target.closest('form');
        if (!isInsideForm && !hasName) return;

        var isSuper = false;
        if (tagName === 'TEXTAREA' && target.value && target.value.length > LONG_TEXT_THRESHOLD) {
            isSuper = true;
        }
        markDirty(target, isSuper);
    }

    var SWITCH_DIRTY_MSG = '当前表单有未生成的修改，切换页面将丢失内容。\n\n确定继续切换吗？';

    function clearAllDirtyInTab() {
        var tc = getTabContent();
        if (!tc) return;
        var forms = tc.querySelectorAll('form');
        for (var i = 0; i < forms.length; i++) clearDirtyFromContainer(forms[i]);
        clearDirtyFromContainer(tc);
    }

    function retryTabSwitch(requestConfig) {
        if (!window.htmx || !requestConfig || !requestConfig.path) return false;
        try {
            window.htmx.ajax((requestConfig.verb || 'get').toLowerCase(), requestConfig.path, '#tab-content');
            return true;
        } catch (err) {
            return false;
        }
    }

    function onHtmxSwap(e) {
        // 只拦「切页」请求（/tab/...）：生成请求的响应交换不算切换页面。
        // （生成点击已被 onGenerateClick 清脏，但按钮类名不匹配时会漏清，
        //  此处按 path 收窄语义，避免把生成结果交换误判成切页。）
        var cfg = (e.detail && e.detail.requestConfig) || null;
        var path = cfg ? String(cfg.path || '') : '';
        if (!hasAnyDirty() || path.indexOf('/tab/') !== 0) return;
        // 页内 ConfirmDialog 取代 window.confirm：原生对话框渲染在宿主层、
        // 不属于页面 DOM（桌面壳/内嵌浏览器里无法定制，也会卡住无头自动化）。
        // 确认后用 htmx.ajax 重发被拦下的原请求。
        if (e.preventDefault) e.preventDefault();
        if (e.stopPropagation) e.stopPropagation();
        if (window.ConfirmDialog && typeof window.ConfirmDialog.show === 'function') {
            window.ConfirmDialog.show(SWITCH_DIRTY_MSG, function() {
                clearAllDirtyInTab();
                retryTabSwitch(cfg);
            });
        } else if (window.confirm(SWITCH_DIRTY_MSG)) { // NATIVE-CONFIRM-FALLBACK
            clearAllDirtyInTab();
            retryTabSwitch(cfg);
        }
    }

    function onBeforeUnload(e) {
        if (hasAnyDirty() && hasLongDirty()) {
            var msg = '您有未保存的生成参数修改，离开将丢失内容';
            if (e) {
                e.returnValue = msg;
            }
            return msg;
        }
    }

    function onGenerateClick(e) {
        var target = e.target;
        if (!target) return;
        var btn = target.closest('.btn-primary, button[name="generate"]');
        if (!btn) return;
        clearDirtyFromSubmit(btn);
    }

    document.addEventListener('input', onInput, true);
    document.addEventListener('change', onInput, true);
    document.addEventListener('htmx:beforeSwap', onHtmxSwap);
    window.addEventListener('beforeunload', onBeforeUnload);
    document.addEventListener('click', onGenerateClick, true);
})();
