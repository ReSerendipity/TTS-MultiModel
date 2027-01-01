#!/usr/bin/env python3
"""TTS-08：统一 persona/音色库导入导出格式（tts-persona-bundle/1）。

ZIP 布局::

    manifest.json
    personas/<name>.wav
    personas/<name>.txt            # 可选，兼容旧版三行文本
    personas/<name>.metadata.json  # 可选，结构化元数据
    personas/<name>.pt             # 可选，预计算嵌入

manifest.json::

    {"schema": "tts-persona-bundle/1", "created_at": "...",
     "personas": [{"name": "...", "files": ["<name>.wav", ...]}]}
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

SCHEMA = "tts-persona-bundle/1"
_NAME_RE = re.compile(r"^[\w\u4e00-\u9fff-]{1,50}$")
_ALLOWED_SUFFIXES = {".wav", ".txt", ".metadata.json", ".pt", ".json"}
#: P1-1：ZIP 解压炸弹防护（单成员 / 累计解压上限 / 压缩比上限）
_MAX_MEMBER_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
_MAX_TOTAL_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
_MAX_COMPRESSION_RATIO = 100


class BundleError(ValueError):
    pass


def _safe_name(name: str) -> str:
    if not _NAME_RE.fullmatch(name):
        raise BundleError(f"非法音色名: {name!r}")
    return name


def export_bundle(names: list[str], persona_dir: str | Path, output_path: str | Path) -> dict:
    root = Path(persona_dir)
    selected = [_safe_name(name) for name in names]
    # 只从 persona_dir 实际列出的文件里按文件名查表：name 经 _safe_name 校验后仅作为键，
    # 不再拼进文件系统路径（路径全部来自目录枚举，导出范围也自然局限在音色目录内）。
    available: dict[str, Path] = {}
    if root.is_dir():
        available = {entry.name: entry for entry in root.iterdir() if entry.is_file()}
    manifest: dict[str, Any] = {"schema": SCHEMA, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "personas": []}
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in selected:
            files = []
            for suffix in (".wav", ".txt", ".metadata.json", ".pt"):
                path = available.get(f"{name}{suffix}")
                if path is not None:
                    arc = f"personas/{path.name}"
                    zf.write(path, arc)
                    files.append(path.name)
            if not any(f.endswith(".wav") for f in files):
                raise BundleError(f"音色缺少 wav: {name}")
            manifest["personas"].append({"name": name, "files": files})
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def import_bundle(zip_path: str | Path, persona_dir: str | Path, *, overwrite: bool = False) -> dict:
    root = Path(persona_dir)
    root.mkdir(parents=True, exist_ok=True)
    imported: list[str] = []
    skipped: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        try:
            manifest = json.loads(zf.read("manifest.json"))
        except KeyError as exc:
            raise BundleError("缺少 manifest.json") from exc
        if manifest.get("schema") != SCHEMA:
            raise BundleError(f"不支持的 bundle schema: {manifest.get('schema')!r}")
        entries = manifest.get("personas")
        if not isinstance(entries, list):
            raise BundleError("manifest.personas 必须是数组")

        total_uncompressed = 0
        for entry in entries:
            name = _safe_name(str(entry.get("name", "")))
            files = entry.get("files") or []
            if not isinstance(files, list) or not any(str(f).endswith(".wav") for f in files):
                raise BundleError(f"{name}: files 缺少 wav")
            existing = root / f"{name}.wav"
            if existing.exists() and not overwrite:
                skipped.append(name)
                continue
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                for filename in files:
                    safe = os.path.basename(str(filename))
                    if safe != str(filename) or Path(safe).suffix.lower() not in _ALLOWED_SUFFIXES:
                        raise BundleError(f"{name}: 非法文件名 {filename!r}")
                    # P1-1：严格匹配 <name>.<allowed>，禁止 startswith(name) 放过
                    # name="a" 时 "ab.wav" 覆盖其他音色文件的跨音色越权写。
                    allowed_names = {f"{name}{suffix}" for suffix in (".wav", ".txt", ".metadata.json", ".pt")}
                    if safe not in allowed_names:
                        raise BundleError(f"{name}: 文件不属于该音色 {safe!r}")
                    member = f"personas/{safe}"
                    try:
                        info = zf.getinfo(member)
                    except KeyError as exc:
                        raise BundleError(f"{name}: 包内缺少 {member}") from exc
                    if info.file_size > _MAX_MEMBER_UNCOMPRESSED_BYTES:
                        raise BundleError(
                            f"{name}: 文件解压后超过单文件上限 {_MAX_MEMBER_UNCOMPRESSED_BYTES // (1024 * 1024)}MB"
                        )
                    if info.compress_size > 0 and info.file_size / info.compress_size > _MAX_COMPRESSION_RATIO:
                        raise BundleError(f"{name}: 压缩比异常，疑似 ZIP 炸弹: {safe!r}")
                    try:
                        data = zf.read(info)
                    except (KeyError, zipfile.BadZipFile, RuntimeError, OSError) as exc:
                        raise BundleError(f"{name}: 读取包内文件失败 {member}: {exc}") from exc
                    if len(data) > _MAX_MEMBER_UNCOMPRESSED_BYTES:
                        raise BundleError(f"{name}: 文件解压后超过单文件上限")
                    total_uncompressed += len(data)
                    if total_uncompressed > _MAX_TOTAL_UNCOMPRESSED_BYTES:
                        raise BundleError(
                            f"{name}: 解压总量超过 {_MAX_TOTAL_UNCOMPRESSED_BYTES // (1024 * 1024)}MB 上限"
                        )
                    (Path(tmp) / safe).write_bytes(data)
                for item in Path(tmp).iterdir():
                    os.replace(item, root / item.name)
            imported.append(name)
    return {"schema": SCHEMA, "imported": imported, "skipped": skipped}


def schema() -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://tts-multimodel.local/schema/persona-bundle-1.json",
        "title": "TTS Persona Bundle",
        "type": "object",
        "required": ["schema", "personas"],
        "properties": {
            "schema": {"const": SCHEMA},
            "created_at": {"type": "string"},
            "personas": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["name", "files"],
                    "properties": {
                        "name": {"type": "string", "pattern": _NAME_RE.pattern},
                        "files": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
        },
    }
