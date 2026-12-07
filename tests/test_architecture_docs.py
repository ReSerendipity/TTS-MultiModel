"""TTS-06：架构文档与引擎命名基线不漂移。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_architecture_document_covers_naming_and_failure_modes():
    doc = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    for required in (
        "Voicebox VC",
        "voicebox",
        "OpenVoice",
        "Breeze TTS 2",
        "引擎生命周期",
        "失败模式",
    ):
        assert required in doc


def test_readme_uses_canonical_voicebox_name():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Voicebox VC（OpenVoice）" in readme
    assert "Voicebox VC (OpenVoice)" in readme


def test_docs_drift_gate_no_longer_forbids_voicebox():
    script = (ROOT / "scripts" / "docs_drift_check.py").read_text(encoding="utf-8")
    assert "不要写 Voicebox" not in script
    assert "ARCHITECTURE.md" in script
