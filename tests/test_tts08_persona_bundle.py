"""TTS-08：persona bundle 互操作与 schema。"""

from __future__ import annotations

import json
import wave
import zipfile
from pathlib import Path

import pytest
from app.integrated_app.persona_bundle import BundleError, export_bundle, import_bundle, schema


def _wav(path: Path) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 160)


def test_export_import_roundtrip(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    _wav(src / "voice_a.wav")
    (src / "voice_a.txt").write_text("参考文本", encoding="utf-8")
    manifest = export_bundle(["voice_a"], src, tmp_path / "bundle.zip")
    assert manifest["schema"] == "tts-persona-bundle/1"
    with zipfile.ZipFile(tmp_path / "bundle.zip") as zf:
        assert json.loads(zf.read("manifest.json"))["personas"][0]["name"] == "voice_a"

    result = import_bundle(tmp_path / "bundle.zip", dst)
    assert result["imported"] == ["voice_a"]
    assert (dst / "voice_a.wav").is_file()
    assert (dst / "voice_a.txt").read_text(encoding="utf-8") == "参考文本"

    assert import_bundle(tmp_path / "bundle.zip", dst)["skipped"] == ["voice_a"]
    assert import_bundle(tmp_path / "bundle.zip", dst, overwrite=True)["imported"] == ["voice_a"]


def test_zip_slip_and_bad_schema_rejected(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"schema": "other/1", "personas": []}))
    with pytest.raises(BundleError, match="schema"):
        import_bundle(bad, tmp_path / "out")

    slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip, "w") as zf:
        zf.writestr(
            "manifest.json",
            json.dumps({"schema": "tts-persona-bundle/1", "personas": [{"name": "x", "files": ["../x.wav"]}]}),
        )
    with pytest.raises(BundleError):
        import_bundle(slip, tmp_path / "out")


def test_export_rejects_traversal_names_and_only_exports_listed_dir(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _wav(src / "voice_a.wav")
    _wav(tmp_path / "outside.wav")
    with pytest.raises(BundleError):
        export_bundle(["../outside"], src, tmp_path / "bad1.zip")
    with pytest.raises(BundleError):
        export_bundle(["voice_a/../outside"], src, tmp_path / "bad2.zip")
    with pytest.raises(BundleError, match="缺少 wav"):
        export_bundle(["voice_b"], src, tmp_path / "bad3.zip")
    manifest = export_bundle(["voice_a"], src, tmp_path / "ok.zip")
    assert manifest["personas"] == [{"name": "voice_a", "files": ["voice_a.wav"]}]
    with pytest.raises(BundleError, match="缺少 wav"):
        export_bundle(["voice_a"], tmp_path / "missing-dir", tmp_path / "missing.zip")


def test_schema_is_json_schema():
    data = schema()
    assert data["properties"]["schema"]["const"] == "tts-persona-bundle/1"
    assert data["required"] == ["schema", "personas"]
