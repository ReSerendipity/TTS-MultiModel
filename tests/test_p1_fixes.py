"""P1 回归：音色包越权覆盖、限流前缀、参数边界与流式 URL 契约。"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

_APP_DIR = str(Path(__file__).resolve().parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from integrated_app import persona_bundle  # noqa: E402
from integrated_app.middleware.rate_limit import _RATE_LIMITED_PREFIXES  # noqa: E402
from integrated_app.routes.generate.utils_core import write_history_and_save_audio  # noqa: E402


def _make_bundle(entries: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps({"schema": persona_bundle.SCHEMA, "personas": entries}))
        for entry in entries:
            for name in entry["files"]:
                zf.writestr(f"personas/{name}", b"RIFF" + b"\x00" * 64)
    return buf.getvalue()


def test_bundle_rejects_cross_persona_file_overwrite(tmp_path):
    """音色 a 的清单包含 ab.wav 时，不得覆盖另一音色 ab 的音频。"""
    persona_dir = tmp_path / "personas"
    persona_dir.mkdir()
    (persona_dir / "ab.wav").write_bytes(b"ORIGINAL")

    bundle = _make_bundle([{"name": "a", "files": ["a.wav", "ab.wav"]}])
    zip_path = tmp_path / "evil.zip"
    zip_path.write_bytes(bundle)

    with pytest.raises(persona_bundle.BundleError, match="文件不属于该音色"):
        persona_bundle.import_bundle(zip_path, persona_dir, overwrite=True)
    assert (persona_dir / "ab.wav").read_bytes() == b"ORIGINAL"


def test_bundle_rejects_high_compression_ratio(tmp_path):
    persona_dir = tmp_path / "personas"
    persona_dir.mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "manifest.json",
            json.dumps({"schema": persona_bundle.SCHEMA, "personas": [{"name": "a", "files": ["a.wav"]}]}),
        )
        zf.writestr("personas/a.wav", b"\x00" * (2 * 1024 * 1024))
    zip_path = tmp_path / "bomb.zip"
    zip_path.write_bytes(buf.getvalue())

    with pytest.raises(persona_bundle.BundleError, match="压缩比异常"):
        persona_bundle.import_bundle(zip_path, persona_dir)


def test_rate_limit_covers_actual_upload_route():
    assert "/api/upload/audio" in _RATE_LIMITED_PREFIXES
    assert "/api/audio/upload" not in _RATE_LIMITED_PREFIXES


def test_history_audio_url_matches_route():
    # 直接验证源码返回模板（不发磁盘 I/O）
    import inspect

    src = inspect.getsource(write_history_and_save_audio)
    assert 'return f"/api/audio/{filename}"' in src
