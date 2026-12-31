/* SPDX-FileCopyrightText: 2026 ReSerendipity
 * SPDX-License-Identifier: Apache-2.0
 * TTS-01：商用模式下隐藏非商用引擎入口，并在控制台留痕。
 *
 * P2-6 说明：本文件仅做 UI 层入口收敛，不是许可控制点；
 * 服务端强制校验在 routes/generate/utils_engine.py:187 与 engine_discovery.py:188。
 */
(function () {
  'use strict';

  function normalize(value) {
    return String(value || '')
      .toLowerCase()
      .replace(/[\s._-]+/g, '');
  }

  function hideEngine(displayName, license) {
    var target = normalize(displayName);
    if (!target) return;
    document.querySelectorAll('[data-engine-name]').forEach(function (node) {
      var name = normalize(node.getAttribute('data-engine-name'));
      if (name === target || name.indexOf(target) !== -1 || target.indexOf(name) !== -1) {
        node.hidden = true;
        node.setAttribute('aria-hidden', 'true');
        node.setAttribute('data-license-hidden', '1');
        node.title = '商用模式已隐藏：' + (license && license.license ? license.license : '非商用许可');
      }
    });
  }

  fetch('/api/engines/list', { credentials: 'same-origin' })
    .then(function (response) { return response.ok ? response.json() : null; })
    .then(function (payload) {
      if (!payload || !payload.commercial_mode) return;
      (payload.hidden_engines || []).forEach(function (engine) {
        hideEngine(engine.display_name, engine.license);
      });
      console.info('[license] commercial mode; hidden engines:', (payload.hidden_engines || []).map(function (e) { return e.name; }));
    })
    .catch(function (error) { console.warn('[license] engine list unavailable:', error); });
})();
