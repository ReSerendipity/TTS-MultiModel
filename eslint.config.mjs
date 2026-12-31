/**
 * 前端静态检查配置（ESLint flat config，P3-1）
 *
 * 范围：自研 JS 模块 + Tauri 桌面桥接；排除第三方压缩库。
 * 规则聚焦真实运行时缺陷（未定义变量、重复键、不可达代码等），
 * 不强制风格重构，避免存量 8k 行代码一次性大改。
 *
 * 用法：cd tests && npx eslint -c ../eslint.config.mjs ../app/integrated_app/static/js ../desktop/src/desktop-bridge.js
 */
// 依赖装在 tests/node_modules（本仓刻意不设根 package.json），用相对路径导入
import js from "./tests/node_modules/@eslint/js/src/index.js";
import globals from "./tests/node_modules/globals/index.js";

const appGlobals = {
  TTSApp: "readonly",
  TTSConfig: "readonly",
  I18N: "readonly",
  CURRENT_LANG: "readonly",
  Toast: "readonly",
  showToast: "readonly",
  ConfirmDialog: "readonly",
  TTSModalA11y: "readonly",
  TTSForm: "readonly",
  TTSTabSwitcher: "readonly",
  TTSFileUpload: "readonly",
  TTSTabCache: "readonly",
  ApiCache: "readonly",
  apiFetchJson: "readonly",
  safeStorage: "readonly",
  SSEManager: "readonly",
  ModelSwitcher: "readonly",
  GlobalAudioPlayer: "readonly",
  globalAudioPlayer: "readonly",
  EmbeddedPlayer: "readonly",
  CommandPalette: "readonly",
  Reprocess: "readonly",
  CharCounter: "readonly",
  AutoResize: "readonly",
  HelpDrawer: "readonly",
  HealthMonitor: "readonly",
  IconConverter: "readonly",
  SkeletonManager: "readonly",
  AppInit: "readonly",
  TTSLang: "readonly",
  TTSTheme: "readonly",
  keyboardManager: "readonly",
  htmx: "readonly",
  Alpine: "readonly",
  __TAURI_INTERNALS__: "readonly",
  __TAURI__: "readonly",
  __TTS_MULTIMODEL_BRIDGE__: "writable",
  __tts_multimodelShell: "writable",
  g_globalState: "writable",
  appState: "readonly",
  // 由 base.html / 模板内联脚本定义的全局函数（ESLint 只扫描外部 JS 模块）
  closeHelpDrawer: "readonly",
  toggleHelpDrawer: "readonly",
  hideShortcutHelp: "readonly",
  showShortcutHelp: "readonly",
  getCsrfToken: "readonly",
  ttsRetryGeneration: "readonly",
  cancelGeneration: "readonly",
  toggleTheme: "readonly",
  switchTheme: "readonly",
  setThemePref: "readonly",
  getThemePref: "readonly",
  getResolvedTheme: "readonly",
  toggleLang: "readonly",
  setLang: "readonly",
  toggleSidebar: "readonly",
  openMobileSidebar: "readonly",
  closeSidebar: "readonly",
  toggleSidebarCollapse: "readonly",
  openHealthPanel: "readonly",
  closeHealthPanel: "readonly",
  refreshHealthLogs: "readonly",
  filterHealthLogs: "readonly",
  loadModel: "readonly",
  unloadModel: "readonly",
  switchModel: "readonly",
  updateEngineStatus: "readonly",
  initTTSUI: "readonly",
  initMiniMonitor: "readonly",
  updateProgressDetail: "readonly",
  autoSwitchTabForEngine: "readonly",
  wireGenerationResult: "readonly",
  gapExportClip: "readonly",
  _syncGenerateButtons: "readonly",
  _syncGenerateButtonsState: "readonly",
};

export default [
  {
    ignores: [
      "**/*.min.js",
      "**/node_modules/**",
      "**/tests/frontend/_rendered/**",
    ],
  },
  js.configs.recommended,
  {
    files: [
      "app/integrated_app/static/js/**/*.js",
      "desktop/src/desktop-bridge.js",
    ],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "script",
      globals: { ...globals.browser, ...appGlobals },
    },
    rules: {
      "no-unused-vars": "off",
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-constant-condition": ["error", { checkLoops: false }],
      "no-console": "off",
      "no-prototype-builtins": "off",
      "no-var": "off",
      "prefer-const": "off",
      "no-undef": "error",
      "no-redeclare": ["error", { builtinGlobals: false }],
    },
  },
];
