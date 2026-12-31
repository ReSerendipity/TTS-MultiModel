/**
 * Alpine.js global stores for TTS MultiModel
 * Registers reactive stores for theme, language, and sidebar collapse state.
 */
document.addEventListener('alpine:init', function() {
    'use strict';

    var savedTheme = (window.getThemePref ? window.getThemePref() : (window.safeStorage.get('app_theme') || 'system'));
    var savedLang = window.safeStorage.get('app_lang') || 'zh-CN';
    var savedCollapsed = window.safeStorage.get('app_sidebar_collapsed') === 'true';

    // 主题偏好 light | dark | system，统一委托给 theme_lang.js（P0-6）
    Alpine.store('theme', {
        value: savedTheme,
        isDark: function() { return (window.getResolvedTheme ? window.getResolvedTheme() : this.value) === 'dark'; },
        toggle: function() {
            if (window.toggleTheme) {
                window.toggleTheme();
                this.value = window.getThemePref();
                return;
            }
            this.value = this.value === 'dark' ? 'light' : 'dark';
            window.safeStorage.set('app_theme', this.value);
            document.documentElement.classList.remove('dark', 'light');
            document.documentElement.classList.add(this.value);
            document.documentElement.style.colorScheme = this.value;
        },
        set: function(theme) {
            if (theme !== 'dark' && theme !== 'light' && theme !== 'system') return;
            if (window.setThemePref) {
                window.setThemePref(theme);
                this.value = theme;
                return;
            }
            this.value = theme;
            window.safeStorage.set('app_theme', theme);
            document.documentElement.classList.remove('dark', 'light');
            document.documentElement.classList.add(theme === 'system' ? 'light' : theme);
            document.documentElement.style.colorScheme = theme === 'system' ? 'light' : theme;
        }
    });

    Alpine.store('lang', {
        value: savedLang,
        set: function(lang) {
            this.value = lang;
            window.safeStorage.set('app_lang', lang);
            document.documentElement.setAttribute('lang', lang);
        }
    });

    Alpine.store('sidebar', {
        collapsed: savedCollapsed,
        toggle: function() {
            this.collapsed = !this.collapsed;
            window.safeStorage.set('app_sidebar_collapsed', this.collapsed ? 'true' : 'false');
        },
        setCollapsed: function(collapsed) {
            this.collapsed = !!collapsed;
            window.safeStorage.set('app_sidebar_collapsed', this.collapsed ? 'true' : 'false');
        }
    });
});
