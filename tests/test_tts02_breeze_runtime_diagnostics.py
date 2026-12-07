"""TTS-02：Breeze 隔离运行时诊断与 /api/engines 可用性字段。"""

from __future__ import annotations

from app.integrated_app import breeze_runtime
from app.integrated_app.routes.generate import engine_discovery


def test_diagnose_reports_missing_venv_for_transformers5(monkeypatch):
    monkeypatch.setattr(breeze_runtime, "transformers_major", lambda: 5)
    monkeypatch.setattr(breeze_runtime, "breeze_venv_python", lambda: None)
    result = breeze_runtime.diagnose(use_cache=False)
    assert result["engine"] == "breeze-tts2"
    assert result["mode"] == "isolated-venv"
    assert result["ready"] is False
    assert "隔离 venv" in result["detail"]
    assert "setup_breeze_venv.py" in result["hint"]


def test_diagnose_probes_versions_without_loading_weights(monkeypatch, tmp_path):
    fake_python = tmp_path / "python.exe"
    fake_python.write_text("", encoding="utf-8")
    fake_cli = tmp_path / "cli.py"
    fake_cli.write_text("", encoding="utf-8")

    class Completed:
        returncode = 0
        stdout = '{"transformers": "4.57.3", "qwen_tts": "0.1.1"}\n'
        stderr = ""

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        assert "import json,transformers,qwen_tts" in cmd[-1]
        assert kwargs["check"] is False
        return Completed()

    monkeypatch.setattr(breeze_runtime, "transformers_major", lambda: 5)
    monkeypatch.setattr(breeze_runtime, "breeze_venv_python", lambda: fake_python)
    monkeypatch.setattr(breeze_runtime, "_APP_DIR", tmp_path)
    monkeypatch.setattr(breeze_runtime.subprocess, "run", fake_run)

    result = breeze_runtime.diagnose(use_cache=False)
    assert result["ready"] is True
    assert result["dependency_versions"]["transformers"] == "4.57.3"
    assert "qwen-tts=0.1.1" in result["detail"]
    assert calls and calls[0][0] == str(fake_python)


def test_engine_discovery_exposes_availability(monkeypatch):
    monkeypatch.setattr(
        engine_discovery,
        "_engine_availability",
        lambda name, cls: {"ready": True, "mode": "test", "detail": "ok", "hint": ""},
    )
    assert engine_discovery._engine_availability("voxcpm2", object())["ready"] is True
