"""TTS-05：显存预检可读失败原因。"""

from __future__ import annotations

import pytest
from app.integrated_app import vram_preflight


def test_insufficient_vram_has_actionable_message(monkeypatch):
    monkeypatch.setattr(vram_preflight, "read_vram", lambda: (5.0, 12.0))
    with pytest.raises(MemoryError) as exc:
        vram_preflight.assert_vram(7.0, reserve_gb=1.5)
    text = str(exc.value)
    assert "显存不足" in text
    assert "卸载其他推理引擎" in text


def test_cpu_environment_is_not_blocked(monkeypatch):
    monkeypatch.setattr(vram_preflight, "read_vram", lambda: None)
    budget = vram_preflight.assert_vram(7.0)
    assert budget.free_gb == 0.0
