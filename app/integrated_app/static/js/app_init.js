/* ===== App Initialization Module ===== */
(function() {
// Initial tab load with correct language parameter - restore from localStorage if available
document.addEventListener('DOMContentLoaded', function() {
    // 下载管理是独立整页（content 渲染在 #tab-content 内），不能再用首页标签页
    // 的 htmx 恢复逻辑覆盖它，否则用户点进 /downloads 几秒后会被“弹回”首页。
    var currentPath = window.location.pathname.replace(/\/+$/, '');
    if (currentPath === '/downloads') {
        // 整页不跑 tab 恢复，但侧栏高亮要跟上（否则用户看不出自己在哪一页）
        var current = document.querySelector('.sidebar-item[aria-current="page"]');
        if (current) current.classList.add('active');
        return;
    }
    var tabContent = document.getElementById('tab-content');
    if (tabContent && window.CURRENT_LANG) {
        // URL query 参数优先级最高，其次是 localStorage，最后是默认值
        // P2-3：与后端 TAB_ALLOWLIST 同口径做前端白名单校验，白名单从侧栏真实入口动态推导
        var validTabs = {};
        document.querySelectorAll('.sidebar-item[data-tab]').forEach(function(el) {
            validTabs[el.getAttribute('data-tab')] = true;
        });
        function isValidTab(t) { return !!t && Object.prototype.hasOwnProperty.call(validTabs, t); }
        var urlParams = new URLSearchParams(window.location.search);
        var urlTab = urlParams.get('tab');
        var savedTab = window.safeStorage.get('app_current_tab');
        var savedModel = window.safeStorage.get('app_current_model');
        var targetTab = isValidTab(urlTab) ? urlTab : (isValidTab(savedTab) ? savedTab : 'voice_design');

        // Load saved or default tab
        htmx.ajax('GET', '/tab/' + targetTab + '?lang=' + window.CURRENT_LANG, {
            target: '#tab-content',
            swap: 'innerHTML'
        });

        // Restore sidebar active state
        if (targetTab) {
            // 同步"当前显示的是哪一页"的真值：_syncTabToEngine() 靠它判断
            // 自动切引擎后要不要挪页面，不知道就宁可不动（否则会把这里恢复出来的
            // 那一页顶成引擎的首个标签页）
            window.__ACTIVE_TAB_ID__ = targetTab;
            var sidebarItem = document.querySelector('.sidebar-item[data-tab="' + targetTab + '"]');
            if (sidebarItem) {
                document.querySelectorAll('.sidebar-item').forEach(function(s) {
                    s.classList.remove('active');
                });
                sidebarItem.classList.add('active');
            }
            // 如果是合法 URL 传参，更新 localStorage
            if (isValidTab(urlTab)) {
                window.safeStorage.set('app_current_tab', urlTab);
            }
        }

        // Restore model selection state - delay to ensure page is fully loaded
        if (savedModel && savedModel !== 'all') {
            setTimeout(function() {
                if (window.switchModel) {
                    window.switchModel(savedModel);
                }
            }, 1000);
        }
    }
});

// ===== HTMX Global Error Handling =====
// Prevent "Cannot read properties of null (reading 'insertBefore')" errors
document.addEventListener('DOMContentLoaded', function() {
    // Ensure #tab-content always exists in DOM
    var ensureTabContent = function() {
        var tabContent = document.getElementById('tab-content');
        if (!tabContent) {
            var mainInner = document.querySelector('.main-content-inner');
            if (mainInner) {
                tabContent = document.createElement('div');
                tabContent.id = 'tab-content';
                tabContent.setAttribute('role', 'tabpanel');
                tabContent.setAttribute('aria-label', '内容区域');
                mainInner.appendChild(tabContent);
                console.warn('[HTMX] Recreated missing #tab-content element');
            }
        }
        return tabContent;
    };

    // Handle HTMX swap errors (e.g. insertBefore on null)
    document.body.addEventListener('htmx:error', function(evt) {
        console.warn('[HTMX] Swap error handled:', evt.detail);
        ensureTabContent();
    });

    // Handle HTMX response errors
    document.body.addEventListener('htmx:responseError', function(evt) {
        console.warn('[HTMX] Response error:', evt.detail.xhr ? evt.detail.xhr.status : 'unknown');
        // Reset generating state on error to re-enable generate buttons
        if (typeof window._setGeneratingState === 'function') {
            window._setGeneratingState(false);
        }
    });

    // Validate target exists in DOM before swap - prevent insertBefore on null
    document.body.addEventListener('htmx:beforeSwap', function(evt) {
        var target = evt.detail.target;
        if (!target || !document.body.contains(target)) {
            console.warn('[HTMX] Target element not in DOM, skipping swap');
            evt.detail.shouldSwap = false;
            // Try to recover by ensuring tab-content exists
            if (evt.detail.pathInfo && evt.detail.pathInfo.requestPath && evt.detail.pathInfo.requestPath.indexOf('/tab/') !== -1) {
                var tabContent = ensureTabContent();
                if (tabContent) {
                    evt.detail.target = tabContent;
                    evt.detail.shouldSwap = true;
                }
            }
            return;
        }
    });

    // Handle HTMX config request - validate target exists
    document.body.addEventListener('htmx:configRequest', function(evt) {
        var target = evt.detail.target;
        if (target && typeof target === 'string') {
            var targetEl = document.querySelector(target);
            if (!targetEl && target === '#tab-content') {
                ensureTabContent();
            }
        }
    });

    // After any HTMX request completes, verify tab content integrity
    document.body.addEventListener('htmx:afterRequest', function() {
        ensureTabContent();
    });
});

// ===== HTMX Audio State Preservation =====
// Save audio state before tab switch, restore after
var savedAudioState = { src: '', currentTime: 0, title: '', wasPlaying: false };

document.addEventListener('DOMContentLoaded', function() {
    document.body.addEventListener('htmx:beforeSwap', function(evt) {
        var target = evt.detail.target;
        if (target && target.id === 'tab-content') {
            var audioEl = document.getElementById('global-audio-element');
            if (audioEl && audioEl.src) {
                savedAudioState = {
                    src: audioEl.src,
                    currentTime: audioEl.currentTime,
                    title: (document.getElementById('gap-title') || {}).textContent || '',
                    wasPlaying: !audioEl.paused
                };
                console.log('[HTMX Audio] State saved before swap:', savedAudioState.src, 'playing:', savedAudioState.wasPlaying);
            }
        }
    });

    document.body.addEventListener('htmx:afterSettle', function() {
        if (savedAudioState.src) {
            console.log('[HTMX Audio] Restoring state after settle:', savedAudioState.src);
            var audioEl = document.getElementById('global-audio-element');
            var playerEl = document.getElementById('global-audio-player');

            if (!audioEl || !playerEl) {
                console.warn('[HTMX Audio] Player elements not found, retrying...');
                setTimeout(function() {
                    if (savedAudioState.src) restoreAudioState();
                }, 100);
                return;
            }

            restoreAudioState();
        }
    });
});

function restoreAudioState() {
    var audioEl = document.getElementById('global-audio-element');
    var playerEl = document.getElementById('global-audio-player');
    var titleEl = document.getElementById('gap-title');

    if (!audioEl || !playerEl || !savedAudioState.src) return;

    // Show the player
    playerEl.classList.add('visible');
    var mainContent = document.querySelector('.main-content');
    if (mainContent) mainContent.classList.add('has-audio');

    // Restore audio source if needed
    if (audioEl.src !== savedAudioState.src) {
        audioEl.src = savedAudioState.src;
    }

    // Restore title
    if (titleEl) titleEl.textContent = savedAudioState.title || '播放中...';

    // Restore playback position
    try {
        audioEl.currentTime = savedAudioState.currentTime;
    } catch(e) {
        console.warn('[HTMX Audio] Could not set currentTime:', e);
    }

    // Resume playing if it was playing before
    if (savedAudioState.wasPlaying) {
        audioEl.play().then(function() {
            var playBtn = document.getElementById('gap-play-btn');
            if (playBtn) {
                playBtn.innerHTML = '\u275A\u275A';
                playBtn.classList.add('playing');
            }
        }).catch(function(e) {
            console.warn('[HTMX Audio] Resume play failed:', e);
        });
    }

    console.log('[HTMX Audio] State restored successfully');
    savedAudioState = { src: '', currentTime: 0, title: '', wasPlaying: false };
}

// ===== Tab Switch Transition Animation =====
// Add tab-switching class on sidebar item click (fade out)
document.addEventListener('DOMContentLoaded', function() {
    var sidebarNav = document.querySelector('.sidebar-nav');
    if (sidebarNav) {
        sidebarNav.addEventListener('click', function(e) {
            var item = e.target.closest('.sidebar-item[data-tab]');
            if (item) {
                var tabContent = document.getElementById('tab-content');
                if (tabContent) {
                    tabContent.classList.remove('tab-enter');
                    tabContent.classList.add('tab-switching');
                }
            }
        });
    }

    // After HTMX swaps new content, remove tab-switching and add tab-enter (fade in)
    document.body.addEventListener('htmx:afterSwap', function(evt) {
        var target = evt.detail.target;
        if (target && target.id === 'tab-content') {
            target.classList.remove('tab-switching');
            target.classList.add('tab-enter');

            // Clean up tab-enter class after animation completes
            target.addEventListener('animationend', function handler() {
                target.classList.remove('tab-enter');
                target.removeEventListener('animationend', handler);
            });
        }
    });

    // ===== Sync sidebar active state with loaded content =====
    function syncSidebarActiveState(tabId) {
        if (!tabId) return;
        var allItems = document.querySelectorAll('.sidebar-item[data-tab]');
        var matchedItem = null;
        allItems.forEach(function(item) {
            var isActive = item.getAttribute('data-tab') === tabId;
            item.classList.toggle('active', isActive);
            if (isActive) matchedItem = item;
        });
        // Save to localStorage
        window.safeStorage.set('app_current_tab', tabId);
        // Update page title
        var pageTitle = document.getElementById('top-page-title');
        if (pageTitle && window.getPageTitles) {
            pageTitle.textContent = window.getPageTitles()[tabId] || 'TTS MultiModel';
        }
    }

    // Listen for HTMX requests to tab endpoints to sync active state
    document.body.addEventListener('htmx:beforeRequest', function(evt) {
        var path = evt.detail.pathInfo ? evt.detail.pathInfo.requestPath : '';
        if (path && path.indexOf('/tab/') !== -1) {
            var tabId = path.split('/tab/')[1].split('?')[0];
            syncSidebarActiveState(tabId);
        }
    });

    // Also sync after successful swap as a fallback
    document.body.addEventListener('htmx:afterSettle', function(evt) {
        var target = evt.detail.target;
        if (target && target.id === 'tab-content') {
            var path = evt.detail.pathInfo ? evt.detail.pathInfo.requestPath : '';
            if (path && path.indexOf('/tab/') !== -1) {
                var tabId = path.split('/tab/')[1].split('?')[0];
                syncSidebarActiveState(tabId);
            }
        }
    });
});

// ===== Persona 保存：重名覆盖确认 =====
// 状态容器（#vd-status / #vc-status / #uc-status）位于 <form> 之外，
// 服务端在其内渲染的「确认覆盖」按钮拿不到表单里的参考音频文件，
// 因此改为：后端在需要确认时回 X-Persona-Confirm 头，前端把同一个 form 内的
// 隐藏字段 overwrite 翻成 true，用户再点一次原保存按钮即覆盖。
document.body.addEventListener('htmx:afterRequest', function(evt) {
    var detail = evt.detail;
    var path = detail && detail.pathInfo ? detail.pathInfo.requestPath : '';
    if (!path || path.indexOf('/api/persona/save') === -1) return;
    if (!detail.xhr || detail.xhr.getResponseHeader('X-Persona-Confirm') !== '1') return;
    var form = detail.elt && detail.elt.closest ? detail.elt.closest('form') : null;
    var field = form ? form.querySelector('input[name="overwrite"]') : null;
    if (field) field.value = 'true';
});

// ===== 生成成功后统一接线（htmx 与 SSE 流式两条路径共用）=====
// WHY 抽成公共函数：htmx 路径（afterSwap）与 SSE 流式路径（done 事件）此前各自
// 手写「显示后处理折叠区 + 回填保存表单的结果文件名」，流式分支两次漏写，导致
// 流式生成完成后后处理区不出现、点「保存为音色」被后端判为"缺少音频"：
//   · voice_clone.html 流式：漏显示 vc-pp-section（后处理区永不出现）
//   · voice_design.html 流式：漏回填 vd-result-audio（保存时 result_audio 为空）
// 任何新增的结果渲染路径都必须调用本函数，不要再各写一份。
//
// 命名约定（与 partials/post_processing.html 一致）：结果容器 id 为
// `<prefix>-result`，配套元素为 `<prefix>-pp-section`（后处理折叠区）与
// `<prefix>-result-audio`（保存表单隐藏字段，可缺省）。
window.wireGenerationResult = function (rootEl) {
    if (!rootEl || !rootEl.id || !/-result$/.test(rootEl.id)) return;
    var holder = rootEl.querySelector('[data-audio-filename]');
    if (!holder) return; // 错误块等「本次没有生成结果」的场景 → 不接线
    var prefix = rootEl.id.slice(0, -'-result'.length);
    var ppSection = document.getElementById(prefix + '-pp-section');
    if (ppSection) ppSection.style.display = '';
    var field = document.getElementById(prefix + '-result-audio');
    if (field) field.value = holder.getAttribute('data-audio-filename') || '';
};

// 语音设计页：设计页没有参考音频可上传，可固化的只有生成结果；后端结果片段已带
// data-audio-filename，这里取出写入隐藏字段，避免新增一个暴露服务端路径的接口。
// 所有把结果 swap 进 `<prefix>-result` 的页面共用这一条钩子。
// 原来只认 'vd-result'，导致 ultimate_clone / script / prompt_continue 三个
// 同样带 pp-section + result-audio 的页面生成成功后后处理区不出现、
// "保存为音色"被判缺少音频（GOTCHAS #91 的同一失效形态）。
// wireGenerationResult 自身已经会校验 id 后缀与 data-audio-filename，
// 没有结果块的 tab（纯错误片段）会直接 return，所以放宽匹配是安全的。
document.body.addEventListener('htmx:afterSwap', function(evt) {
    var target = evt.detail && evt.detail.target;
    if (!target || !/-result$/.test(target.id)) return;
    window.wireGenerationResult(target);
});

// Auto-switch tab for engine
window.autoSwitchTabForEngine = function(engine) {
    var key = (engine || '').toLowerCase();
    var activeItem = document.querySelector('.sidebar-item.active');
    if (!activeItem) return;
    // 侧栏项上的引擎标记是 data-model（历史上误读 data-engine，该属性不存在），
    // 导致 isActiveVisible 恒为 false、任何引擎切换都强制跳回默认 tab。
    var activeModel = activeItem.getAttribute('data-model') || '';
    var isVisible = activeModel === 'all' || activeModel === key;
    if (!isVisible) {
        // 必须先判 indextts20：'indextts20'.indexOf('indextts2') 同样命中
        var defaultTab = key.indexOf('voxcpm2') !== -1
            ? 'voice_design'
            : (key.indexOf('indextts20') !== -1 ? 'indextts20_clone' : 'indextts2_clone');
        var targetItem = document.querySelector('.sidebar-item[data-tab="' + defaultTab + '"]');
        if (targetItem) {
            targetItem.click();
        }
    }
};

// ===== Anchor Link Scroll Offset Handling =====
document.addEventListener('DOMContentLoaded', function() {
    function getScrollOffset() {
        var topBar = document.querySelector('.top-bar');
        var progressContainer = document.querySelector('.progress-container.active');
        var formatSelector = document.querySelector('.format-selector');
        var offset = 20; // Base padding

        if (topBar) offset += topBar.offsetHeight;
        if (formatSelector) offset += formatSelector.offsetHeight;
        if (progressContainer) offset += progressContainer.offsetHeight;

        return offset;
    }

    function scrollToAnchor(anchor) {
        if (!anchor) return;
        // getElementById 已覆盖 #tab-content 内节点；不再用未转义的 querySelector('#'+anchor)
        // （非法 hash 如 #123 / #a:b 会抛 DOMException，P2-3）
        var element = document.getElementById(anchor);
        if (!element) return;

        var tabContent = document.getElementById('tab-content');
        var scrollContainer = tabContent || document.documentElement;

        var elementRect = element.getBoundingClientRect();
        var containerRect = scrollContainer.getBoundingClientRect ? scrollContainer.getBoundingClientRect() : { top: 0 };

        var currentScrollTop = scrollContainer === document.documentElement ? window.pageYOffset : scrollContainer.scrollTop;
        var targetY = currentScrollTop + elementRect.top - containerRect.top - getScrollOffset();

        scrollContainer.scrollTo({
            top: Math.max(0, targetY),
            behavior: 'smooth'
        });
    }

    // Handle anchor clicks
    document.body.addEventListener('click', function(e) {
        var link = e.target.closest('a[href^="#"]');
        if (!link) return;

        var href = link.getAttribute('href');
        if (!href || href === '#') return;

        var anchor = href.substring(1);
        if (anchor === 'main-content') return; // Skip skip link

        e.preventDefault();
        scrollToAnchor(anchor);

        // Update URL hash without jumping
        history.pushState(null, '', '#' + anchor);
    });

    // Handle initial hash on page load
    if (window.location.hash) {
        var initialAnchor = window.location.hash.substring(1);
        setTimeout(function() {
            scrollToAnchor(initialAnchor);
        }, 500); // Wait for content to load
    }

    // Handle hash after HTMX content loads
    document.body.addEventListener('htmx:afterSettle', function() {
        if (window.location.hash) {
            var anchor = window.location.hash.substring(1);
            setTimeout(function() {
                scrollToAnchor(anchor);
            }, 100);
        }
        // Sync generate button disabled state after new tab content loads
        if (typeof window._syncGenerateButtons === 'function') {
            setTimeout(window._syncGenerateButtons, 50);
        }
    });
});

// Expose module API
// @deprecated 使用 TTSApp.init 替代，此 window 挂载点将在未来版本移除
window.AppInit = {
    restoreAudioState: restoreAudioState
};
})();
