"""P0-4 / P0-5 回归：内容安全入口无绕过 + 运行时设置白名单。

不依赖 GPU：用最小 ASGI Request 与 monkeypatch 锁定三条流式路由及
OpenAI 批量路由都经过统一内容安全网关，且 settings PUT 拒绝任意安全开关热改。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException, Request

_APP_DIR = str(Path(__file__).resolve().parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from integrated_app import openai_api  # noqa: E402
from integrated_app.routes.generate.voxcpm2 import streaming as streaming_module  # noqa: E402
from integrated_app.routes.system import settings as settings_module  # noqa: E402

_BLOCKED_TEXT = "杀人"


def _dummy_request() -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "POST",
        "path": "/",
        "headers": [],
        "query_string": b"",
        "state": {},
    }
    return Request(scope)


def test_settings_allowlist_accepts_declared_fields():
    assert settings_module._check_allowlist({"ui": {"sidebar_width": 300}}) is None
    assert settings_module._check_allowlist({"generation": {"cfg_value": 2.0}, "ui": {"theme": "dark"}}) is None


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"security": {"content_safety_enabled": False}}, "security"),
        ({"security": {"audio_watermark_enabled": False}}, "security"),
        ({"ui": {"theme": {"nested": "evil"}}}, "ui.theme"),
        ({"api_auth": {"enabled": False}}, "api_auth"),
        ({"arbitrary_new_section": {"x": 1}}, "arbitrary_new_section"),
    ],
)
def test_settings_allowlist_rejects_security_and_unknown_keys(payload, expected):
    assert settings_module._check_allowlist(payload) == expected


def test_settings_apply_patch_uses_pydantic_validation(monkeypatch):
    from integrated_app.config import get_config

    cfg = get_config().pydantic_config
    original = cfg.ui.sidebar_width
    try:
        settings_module._apply_patch_to_runtime({"ui": {"sidebar_width": 321}})
        assert cfg.ui.sidebar_width == 321
    finally:
        settings_module._apply_patch_to_runtime({"ui": {"sidebar_width": original}})


def test_batch_content_safety_blocks_unsafe_text(monkeypatch):
    from integrated_app.config import get_config

    monkeypatch.setattr(get_config().pydantic_config.security, "content_safety_enabled", True)
    with pytest.raises(HTTPException) as exc:
        openai_api._ensure_batch_content_safe(["正常文本", _BLOCKED_TEXT])
    assert exc.value.status_code == 400
    assert "内容安全检测未通过" in str(exc.value.detail)


def test_batch_content_safety_allows_safe_text(monkeypatch):
    from integrated_app.config import get_config

    monkeypatch.setattr(get_config().pydantic_config.security, "content_safety_enabled", True)
    openai_api._ensure_batch_content_safe(["你好，欢迎使用语音合成平台"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "endpoint_name",
    ["streaming_sse_generation", "streaming_generation", "streaming_audio_generation"],
)
async def test_all_streaming_routes_call_content_safety(monkeypatch, endpoint_name):
    """三条流式路由在 pre_validate 之后均执行内容安全检测，命中即拦截。"""
    from integrated_app.config import get_config

    monkeypatch.setattr(get_config().pydantic_config.security, "content_safety_enabled", True)
    called = {"count": 0}

    def _fake_pre_validate(*_args, **_kwargs):
        return None

    def _fake_safety(request, text):
        called["count"] += 1
        assert text == _BLOCKED_TEXT
        from integrated_app.routes.generate.utils_core import _error_html

        return _error_html(request, "⚠️ 内容安全检测未通过：拦截测试")

    monkeypatch.setattr(streaming_module, "pre_validate", _fake_pre_validate)
    monkeypatch.setattr(streaming_module, "_ensure_content_safe", _fake_safety)

    req = _dummy_request()
    fn = getattr(streaming_module, endpoint_name)
    resp = await fn(req, text=_BLOCKED_TEXT)

    if hasattr(resp, "body_iterator"):
        chunks = [chunk async for chunk in resp.body_iterator]
        text = "".join(c.decode("utf-8", errors="replace") if isinstance(c, bytes) else str(c) for c in chunks)
    else:
        text = resp.body.decode("utf-8", errors="replace")
    assert called["count"] == 1
    assert resp.status_code == 400
    assert "内容安全检测未通过" in text
