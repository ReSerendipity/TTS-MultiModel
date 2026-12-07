"""FAM-05: runtime manifest contract for external inference engines.

A manifest lives at ``runtimes/<engine>/runtime.json`` inside a product repo and
describes the interpreter, entry point, weights and capabilities of one engine.
The desktop app only discovers capabilities; the installer/preflight verifies
the manifest before the first launch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
WEIGHT_KINDS = frozenset({"file", "directory"})
ENTRY_TYPES = frozenset({"script", "module", "binary"})


class RuntimeManifestError(ValueError):
    def __init__(self, code: str, message: str, field: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field

    def to_dict(self) -> dict[str, str]:
        data = {"code": self.code, "message": self.message}
        if self.field:
            data["field"] = self.field
        return data


@dataclass(frozen=True)
class WeightSpec:
    id: str
    kind: str
    path: str
    required: bool = True
    marker: str | None = None
    env: str | None = None
    base_env: str | None = None
    base_default: str | None = None
    size_bytes: int | None = None
    sha256: str | None = None


@dataclass(frozen=True)
class RuntimeManifest:
    engine: str
    project: str
    display_name: str
    entry_path: str
    entry_type: str = "script"
    python_version: str = ""
    packages: tuple[str, ...] = ()
    weights: tuple[WeightSpec, ...] = ()
    capabilities: tuple[str, ...] = ()
    min_vram_gb: float | None = None
    manifest_path: Path | None = None


@dataclass
class RuntimeCheck:
    engine: str
    ok: bool
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_weights: int = 0

    def to_dict(self) -> dict:
        return {
            "engine": self.engine,
            "ok": self.ok,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checked_weights": self.checked_weights,
        }


@dataclass
class Discovery:
    engine: str
    manifest: RuntimeManifest | None
    check: RuntimeCheck | None
    error: str | None = None


def _require_text(data: Mapping, key: str, field_name: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise RuntimeManifestError("MANIFEST_FIELD", f"缺少或为空的字段：{field_name}", field_name)
    return value.strip()


def _safe_relative(value: str, field_name: str) -> str:
    text = value.replace("\\", "/")
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise RuntimeManifestError("MANIFEST_PATH", f"{field_name} 必须是相对路径", field_name)
    parts = text.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise RuntimeManifestError("MANIFEST_PATH", f"{field_name} 不允许 . 或 .. 片段", field_name)
    return text


def _optional_int(data: Mapping, key: str, field_name: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise RuntimeManifestError("MANIFEST_FIELD", f"{field_name} 必须是非负整数", field_name)
    return value


def load_manifest(path: Path | str) -> RuntimeManifest:
    manifest_path = Path(path)
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeManifestError("MANIFEST_MISSING", "runtime.json 不存在") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeManifestError("MANIFEST_JSON", f"runtime.json 不是合法 JSON：{exc.msg}") from exc
    if not isinstance(data, dict):
        raise RuntimeManifestError("MANIFEST_JSON", "runtime.json 顶层必须是对象")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeManifestError("MANIFEST_VERSION", f"schema_version 必须为 {SCHEMA_VERSION}", "schema_version")

    engine = _require_text(data, "engine", "engine")
    project = _require_text(data, "project", "project")
    display_name = _require_text(data, "display_name", "display_name")
    entry = data.get("entry")
    if not isinstance(entry, dict):
        raise RuntimeManifestError("MANIFEST_FIELD", "缺少 entry 对象", "entry")
    entry_path = _safe_relative(_require_text(entry, "path", "entry.path"), "entry.path")
    entry_type = entry.get("type", "script")
    if entry_type not in ENTRY_TYPES:
        raise RuntimeManifestError("MANIFEST_FIELD", "entry.type 必须是 script/module/binary", "entry.type")

    python = data.get("python") or {}
    if not isinstance(python, dict):
        raise RuntimeManifestError("MANIFEST_FIELD", "python 必须是对象", "python")
    packages = python.get("packages") or []
    if not isinstance(packages, list) or any(not isinstance(item, str) or not item for item in packages):
        raise RuntimeManifestError("MANIFEST_FIELD", "python.packages 必须是字符串数组", "python.packages")

    raw_weights = data.get("weights") or []
    if not isinstance(raw_weights, list):
        raise RuntimeManifestError("MANIFEST_FIELD", "weights 必须是数组", "weights")
    weights: list[WeightSpec] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_weights):
        if not isinstance(item, dict):
            raise RuntimeManifestError("MANIFEST_FIELD", f"weights[{index}] 必须是对象", "weights")
        weight_id = _require_text(item, "id", f"weights[{index}].id")
        if weight_id in seen:
            raise RuntimeManifestError("MANIFEST_FIELD", f"权重 id 重复：{weight_id}", "weights")
        seen.add(weight_id)
        kind = item.get("kind", "directory")
        if kind not in WEIGHT_KINDS:
            raise RuntimeManifestError("MANIFEST_FIELD", f"weights[{index}].kind 必须是 file/directory", "weights")
        weight_path = _safe_relative(_require_text(item, "path", f"weights[{index}].path"), f"weights[{index}].path")
        marker = item.get("marker")
        if marker is not None:
            marker = _safe_relative(str(marker), f"weights[{index}].marker")
        env = item.get("env")
        if env is not None and (not isinstance(env, str) or not env):
            raise RuntimeManifestError("MANIFEST_FIELD", f"weights[{index}].env 必须是非空字符串", "weights")
        base_env = item.get("base_env")
        if base_env is not None and (not isinstance(base_env, str) or not base_env):
            raise RuntimeManifestError("MANIFEST_FIELD", f"weights[{index}].base_env 必须是非空字符串", "weights")
        base_default = item.get("base_default")
        if base_default is not None:
            base_default = _safe_relative(str(base_default), f"weights[{index}].base_default")
        sha256 = item.get("sha256")
        if sha256 is not None:
            sha256 = str(sha256).lower()
            if not SHA256_RE.match(sha256):
                raise RuntimeManifestError("MANIFEST_FIELD", f"weights[{index}].sha256 必须是 64 位十六进制", "weights")
        weights.append(
            WeightSpec(
                id=weight_id,
                kind=kind,
                path=weight_path,
                required=bool(item.get("required", True)),
                marker=marker,
                env=env,
                base_env=base_env,
                base_default=base_default,
                size_bytes=_optional_int(item, "size_bytes", f"weights[{index}].size_bytes"),
                sha256=sha256,
            )
        )

    capabilities = data.get("capabilities") or []
    if not isinstance(capabilities, list) or any(not isinstance(item, str) or not item for item in capabilities):
        raise RuntimeManifestError("MANIFEST_FIELD", "capabilities 必须是字符串数组", "capabilities")
    min_vram = data.get("min_vram_gb")
    if min_vram is not None and (not isinstance(min_vram, (int, float)) or min_vram < 0):
        raise RuntimeManifestError("MANIFEST_FIELD", "min_vram_gb 必须是非负数", "min_vram_gb")

    return RuntimeManifest(
        engine=engine,
        project=project,
        display_name=display_name,
        entry_path=entry_path,
        entry_type=entry_type,
        python_version=str(python.get("version", "")),
        packages=tuple(packages),
        weights=tuple(weights),
        capabilities=tuple(capabilities),
        min_vram_gb=float(min_vram) if min_vram is not None else None,
        manifest_path=manifest_path,
    )


def default_root(manifest_path: Path) -> Path:
    return manifest_path.resolve().parent.parent.parent


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_weight(root: Path, spec: WeightSpec, env: Mapping[str, str]) -> Path:
    override = env.get(spec.env) if spec.env else None
    if override:
        return Path(override).expanduser()
    if spec.base_env:
        base = env.get(spec.base_env) or spec.base_default
        if base:
            base_path = Path(base).expanduser()
            if not base_path.is_absolute():
                base_path = root / base_path
            return base_path / spec.path
    candidate = root / spec.path
    try:
        resolved = candidate.resolve()
        root_resolved = root.resolve()
        resolved.relative_to(root_resolved)
    except (OSError, ValueError) as exc:
        raise RuntimeManifestError("WEIGHT_ESCAPE", f"权重 {spec.id} 路径越出仓库根") from exc
    return candidate


def validate_manifest(
    manifest: RuntimeManifest,
    *,
    root: Path | None = None,
    env: Mapping[str, str] | None = None,
    check_hashes: bool = False,
) -> RuntimeCheck:
    env_map: Mapping[str, str] = os.environ if env is None else env
    repo_root = root or default_root(manifest.manifest_path or Path("."))
    result = RuntimeCheck(engine=manifest.engine, ok=True)

    entry = repo_root / manifest.entry_path
    if not entry.exists():
        result.errors.append(
            {"code": "ENTRY_MISSING", "message": f"缺少入口：{manifest.entry_path}", "field": "entry.path"}
        )

    for spec in manifest.weights:
        if not spec.required:
            continue
        try:
            path = _resolve_weight(repo_root, spec, env_map)
        except RuntimeManifestError as exc:
            result.errors.append(exc.to_dict())
            continue
        result.checked_weights += 1
        if not path.exists():
            result.errors.append(
                {"code": "WEIGHT_MISSING", "message": f"缺少权重 {spec.id}：{spec.path}", "field": f"weights.{spec.id}"}
            )
            continue
        if spec.kind == "file" and not path.is_file():
            result.errors.append(
                {
                    "code": "WEIGHT_TYPE",
                    "message": f"权重 {spec.id} 应为文件：{spec.path}",
                    "field": f"weights.{spec.id}",
                }
            )
            continue
        if spec.kind == "directory":
            if not path.is_dir():
                result.errors.append(
                    {
                        "code": "WEIGHT_TYPE",
                        "message": f"权重 {spec.id} 应为目录：{spec.path}",
                        "field": f"weights.{spec.id}",
                    }
                )
                continue
            if spec.marker and not (path / spec.marker).is_file():
                result.errors.append(
                    {
                        "code": "WEIGHT_MARKER",
                        "message": f"权重 {spec.id} 缺少标记文件 {spec.marker}",
                        "field": f"weights.{spec.id}",
                    }
                )
                continue
        if spec.kind == "file" and spec.size_bytes is not None:
            actual = path.stat().st_size
            if actual != spec.size_bytes:
                result.errors.append(
                    {
                        "code": "WEIGHT_SIZE",
                        "message": f"权重 {spec.id} 大小不符：期望 {spec.size_bytes}，实际 {actual}",
                        "field": f"weights.{spec.id}",
                    }
                )
                continue
        if check_hashes and spec.sha256 and spec.kind == "file":
            actual_hash = _hash_file(path)
            if actual_hash != spec.sha256:
                result.errors.append(
                    {
                        "code": "WEIGHT_HASH",
                        "message": f"权重 {spec.id} SHA256 不符",
                        "field": f"weights.{spec.id}",
                    }
                )

    result.ok = not result.errors
    return result


def discover(root: Path | str, *, env: Mapping[str, str] | None = None) -> list[Discovery]:
    repo_root = Path(root)
    found: list[Discovery] = []
    for manifest_path in sorted((repo_root / "runtimes").glob("*/runtime.json")):
        engine = manifest_path.parent.name
        try:
            manifest = load_manifest(manifest_path)
            check = validate_manifest(manifest, root=repo_root, env=env)
        except RuntimeManifestError as exc:
            found.append(Discovery(engine=engine, manifest=None, check=None, error=exc.message))
            continue
        found.append(Discovery(engine=manifest.engine, manifest=manifest, check=check))
    return found


def _main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 runtimes/*/runtime.json")
    parser.add_argument("root", nargs="?", default=".", help="仓库根目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(list(argv) if argv is not None else None)
    results = discover(Path(args.root))
    payload = [
        {
            "engine": item.engine,
            "ok": bool(item.check and item.check.ok),
            "error": item.error,
            "check": item.check.to_dict() if item.check else None,
        }
        for item in results
    ]
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if not results:
            print("未发现 runtimes/*/runtime.json")
        for item in results:
            if item.error:
                print(f"FAIL {item.engine}: {item.error}")
            else:
                state = "PASS" if item.check and item.check.ok else "FAIL"
                print(f"{state} {item.engine}: checked={item.check.checked_weights if item.check else 0}")
                for error in item.check.errors if item.check else []:
                    print(f"  - {error['code']}: {error['message']}")
    return 0 if results and all(item.check and item.check.ok for item in results) else 1


if __name__ == "__main__":
    sys.exit(_main())
