# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""TTS-01：许可矩阵与商用模式过滤契约。"""

from __future__ import annotations

import asyncio

from integrated_app.licensing import (
    LICENSE_MATRIX_VERSION,
    commercial_allowed,
    filter_engine_ids,
    license_for,
)


def test_indextts_requires_written_permission():
    info = license_for("indextts2")
    assert info["commercial_allowed"] is False
    assert info["requires_written_permission"] is True
    assert "bilibili" in info["license"]


def test_breeze_is_research_only():
    info = license_for("breeze-tts2")
    assert info["commercial_allowed"] is False
    assert "Non-Commercial" in info["license"]
    assert info["matrix_version"] == LICENSE_MATRIX_VERSION


def test_commercial_mode_filters(monkeypatch):
    monkeypatch.setenv("TTS_COMMERCIAL_MODE", "1")
    visible, hidden = filter_engine_ids(["voxcpm2", "indextts2", "breeze-tts2", "edge-tts"])
    assert visible == ["voxcpm2"]
    assert set(hidden) == {"indextts2", "breeze-tts2", "edge-tts"}


def test_default_mode_keeps_all_engines(monkeypatch):
    monkeypatch.delenv("TTS_COMMERCIAL_MODE", raising=False)
    visible, hidden = filter_engine_ids(["indextts2", "voxcpm2"])
    assert visible == ["indextts2", "voxcpm2"]
    assert hidden == []
    assert commercial_allowed("voxcpm2") is True


def test_generation_guard_blocks_noncommercial_engine(monkeypatch):
    """TTS-01 回归：直连 /api/generate/* 也必须被商用闸门拦住，而非只过滤引擎列表。"""
    from starlette.applications import Starlette
    from starlette.requests import Request

    from integrated_app.routes.generate.utils_engine import _check_engine_ready

    monkeypatch.setenv("TTS_COMMERCIAL_MODE", "1")
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/generate/indextts2",
        "headers": [],
        "app": Starlette(),
    }
    resp = _check_engine_ready(Request(scope), "indextts2")
    assert resp is not None
    assert resp.status_code == 403

    resp_allowed = _check_engine_ready(Request(scope), "voxcpm2")
    assert resp_allowed is None or resp_allowed.status_code != 403


def test_edge_tts_direct_route_blocked_in_commercial_mode(monkeypatch):
    """TTS-01 回归：Edge-TTS 直连端点也必须在商用模式下返回 403。"""
    from integrated_app.routes.generate.edge_tts import edge_tts_tts

    monkeypatch.setenv("TTS_COMMERCIAL_MODE", "1")
    resp = asyncio.run(edge_tts_tts("hello", "zh"))
    assert resp.status_code == 403
    assert b"license_blocked" in resp.body


def test_edge_tts_fallback_blocked_only_when_main_unavailable(monkeypatch):
    """TTS-01 回归：主引擎可用时不得误伤；主引擎不可用时禁止商用降级。"""
    from integrated_app.routes.generate import utils_engine

    monkeypatch.setenv("TTS_COMMERCIAL_MODE", "1")
    monkeypatch.setattr(utils_engine, "_main_engine_unavailable", lambda _need: False)
    assert asyncio.run(utils_engine._maybe_edge_tts_fallback("voxcpm2", "hello")) is None

    monkeypatch.setattr(utils_engine, "_main_engine_unavailable", lambda _need: True)
    resp = asyncio.run(utils_engine._maybe_edge_tts_fallback("voxcpm2", "hello"))
    assert resp is not None
    assert resp.status_code == 403
    assert b"license_blocked" in resp.body
