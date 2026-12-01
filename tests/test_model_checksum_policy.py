# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""模型权重校验的 fail-closed 策略测试（仅使用 tmp_path，不读取真实 model/）。"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_NAME = "test-model"
MODEL_ENTRY = {"key": MODEL_NAME, "local_dir": MODEL_NAME, "required": ["weights.bin"]}
MODEL_REL_PATH = f"{MODEL_NAME}/weights.bin"


def _load_script(name: str, relative_path: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / relative_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


download_models = _load_script("download_models_checksum_policy", "scripts/download_models.py")
checksum_tool = _load_script("verify_model_checksums_policy", "scripts/verify_model_checksums.py")


@dataclass(frozen=True)
class ChecksumLayout:
    checksum_file: Path
    models_dir: Path
    model_dir: Path
    model_file: Path


@pytest.fixture
def checksum_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ChecksumLayout:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    models_dir = tmp_path / "model"
    model_dir = models_dir / MODEL_NAME
    model_dir.mkdir(parents=True)

    checksum_file = docs_dir / "SHA256SUMS.models"
    monkeypatch.setattr(download_models, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(download_models, "MODELS_DIR", models_dir)
    monkeypatch.setattr(checksum_tool, "_CHECKSUM_FILE", checksum_file)
    monkeypatch.setattr(checksum_tool, "_MODELS_DIR", models_dir)
    return ChecksumLayout(checksum_file, models_dir, model_dir, model_dir / "weights.bin")


def _write_checksum(checksum_file: Path, rel_path: str, content: bytes) -> None:
    digest = hashlib.sha256(content).hexdigest()
    checksum_file.write_text(f"{digest}  {rel_path}\n", encoding="utf-8")


def _verify_download(layout: ChecksumLayout, *, do_verify: bool = True) -> bool:
    return download_models._verify_model(MODEL_NAME, MODEL_ENTRY, layout.model_dir, do_verify)


def _assert_error_log(caplog: pytest.LogCaptureFixture, message: str) -> None:
    assert any(record.levelno == logging.ERROR and message in record.getMessage() for record in caplog.records)


def test_missing_manifest_fails_closed(checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture) -> None:
    checksum_layout.model_file.write_bytes(b"weights")

    assert checksum_tool.verify_checksums() is False
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "校验清单不存在")


def test_empty_manifest_fails_closed(checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture) -> None:
    checksum_layout.model_file.write_bytes(b"weights")
    checksum_layout.checksum_file.write_text("# no checksums yet\n\n", encoding="utf-8")

    assert checksum_tool.verify_checksums() is False
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "校验清单为空或无有效哈希条目")


def test_manifest_without_valid_entries_fails_closed(
    checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture
) -> None:
    checksum_layout.model_file.write_bytes(b"weights")
    checksum_layout.checksum_file.write_text(
        "not-a-hash  test-model/weights.bin\n"
        f"{'0' * 63}  test-model/weights.bin\n"
        f"{'g' * 64}  test-model/weights.bin\n"
        f"{'0' * 64}\n",
        encoding="utf-8",
    )

    assert checksum_tool.verify_checksums() is False
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "校验清单为空或无有效哈希条目")


def test_download_fails_when_model_has_no_checksum_entry(
    checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture
) -> None:
    checksum_layout.model_file.write_bytes(b"weights")
    other_content = b"other model"
    other_file = checksum_layout.models_dir / "other-model" / "weights.bin"
    other_file.parent.mkdir()
    other_file.write_bytes(other_content)
    _write_checksum(checksum_layout.checksum_file, "other-model/weights.bin", other_content)

    assert checksum_tool.verify_checksums() is True
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "暂无该模型的有效哈希条目")


def test_valid_checksum_passes_both_verifiers(checksum_layout: ChecksumLayout) -> None:
    content = b"trusted weights"
    checksum_layout.model_file.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest().upper()
    checksum_layout.checksum_file.write_text(f"{digest}  {MODEL_REL_PATH}\n", encoding="utf-8")

    assert checksum_tool.verify_checksums() is True
    assert _verify_download(checksum_layout) is True


def test_hash_mismatch_fails_both_verifiers(checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture) -> None:
    original = b"trusted weights"
    checksum_layout.model_file.write_bytes(original)
    _write_checksum(checksum_layout.checksum_file, MODEL_REL_PATH, original)
    checksum_layout.model_file.write_bytes(b"tampered weights")

    assert checksum_tool.verify_checksums() is False
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "哈希不匹配")


def test_missing_file_fails_both_verifiers(checksum_layout: ChecksumLayout, caplog: pytest.LogCaptureFixture) -> None:
    _write_checksum(checksum_layout.checksum_file, MODEL_REL_PATH, b"missing weights")

    assert checksum_tool.verify_checksums() is False
    assert _verify_download(checksum_layout) is False
    _assert_error_log(caplog, "文件缺失")


def test_no_verify_skips_missing_manifest(checksum_layout: ChecksumLayout) -> None:
    checksum_layout.model_file.write_bytes(b"x")

    assert _verify_download(checksum_layout, do_verify=False) is True


def test_no_verify_still_requires_core_files(checksum_layout: ChecksumLayout) -> None:
    assert _verify_download(checksum_layout, do_verify=False) is False


def test_valid_checksum_still_requires_core_files(checksum_layout: ChecksumLayout) -> None:
    optional_content = b"optional file"
    optional_file = checksum_layout.model_dir / "optional.txt"
    optional_file.write_bytes(optional_content)
    _write_checksum(checksum_layout.checksum_file, f"{MODEL_NAME}/optional.txt", optional_content)

    assert checksum_tool.verify_checksums() is True
    assert _verify_download(checksum_layout) is False
