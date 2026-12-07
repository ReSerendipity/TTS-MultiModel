"""TTS-04：能力驱动参数 schema。"""

from __future__ import annotations

from app.integrated_app.capability_schema import parameters_for, unsupported_features


def test_clone_engine_exposes_reference_audio_only_when_supported():
    clone = {p["name"]: p for p in parameters_for(["clone", "streaming"])}
    assert clone["ref_audio"]["enabled"] is True
    assert clone["chunk_size"]["enabled"] is True
    assert clone["emotion"]["enabled"] is False
    assert "emotion_control" in clone["emotion"]["reason"]

    design = {p["name"]: p for p in parameters_for(["voice_design"])}
    assert design["prompt"]["enabled"] is True
    assert design["ref_audio"]["enabled"] is False


def test_unknown_capabilities_are_explained():
    missing = unsupported_features(["clone"])
    assert "streaming" in missing
    assert "不支持" in missing["streaming"]
