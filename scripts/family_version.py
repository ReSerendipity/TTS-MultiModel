"""FAM-06: one version source per repository.

``version.json`` is the source of truth. The checker compares it with the Python
package, Tauri shell, NSIS installer and release tag so a release cannot drift
between the tag, app, shell and installer.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
PY_VERSION_RE = re.compile(r"(?m)^version\s*=\s*[\"']([^\"']+)[\"']")
NSIS_VERSION_RE = re.compile(r'(?m)^\s*!define\s+APP_VERSION\s+"([^"]+)"')
INIT_VERSION_RE = re.compile(r"(?m)^__version__\s*=\s*[\"']([^\"']+)[\"']")
SETTINGS_VERSION_RE = re.compile(r"(?m)^VERSION\s*=\s*[\"']([^\"']+)[\"']")


@dataclass
class VersionError:
    code: str
    message: str
    source: str = ""

    def to_dict(self) -> dict[str, str]:
        data = {"code": self.code, "message": self.message}
        if self.source:
            data["source"] = self.source
        return data


@dataclass
class VersionCheck:
    name: str
    version: str
    ok: bool
    errors: list[VersionError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "ok": self.ok,
            "errors": [item.to_dict() for item in self.errors],
            "warnings": list(self.warnings),
            "sources": dict(self.sources),
        }


def _semver(value: str) -> tuple[int, int, int] | None:
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def load_version(root: Path) -> dict:
    path = root / "version.json"
    if not path.is_file():
        raise ValueError("version.json 不存在")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("version"), str):
        raise ValueError("version.json 缺少 version")
    if not VERSION_RE.match(data["version"]):
        raise ValueError(f"version.json version 格式非法：{data['version']}")
    return data


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _first(pattern: re.Pattern[str], text: str | None) -> str | None:
    if text is None:
        return None
    match = pattern.search(text)
    return match.group(1) if match else None


def check_repository(root: Path | str, *, tag: str | None = None) -> VersionCheck:
    repo = Path(root)
    data = load_version(repo)
    version = data["version"]
    shell_version = (data.get("versions") or {}).get("shell") or version
    installer_version = (data.get("versions") or {}).get("installer") or version
    python_version = (data.get("versions") or {}).get("python") or version
    check = VersionCheck(name=str(data.get("name") or repo.name), version=version, ok=True)
    check.sources["version.json"] = version

    def compare(source: str, actual: str | None, expected: str) -> None:
        if actual is None:
            return
        check.sources[source] = actual
        if actual != expected:
            check.errors.append(
                VersionError("VERSION_DRIFT", f"{source}={actual} 与 version.json {expected} 不一致", source)
            )

    pyproject = _read(repo / "pyproject.toml")
    compare("pyproject.toml", _first(PY_VERSION_RE, pyproject), python_version)

    for candidate in (
        repo / "app" / "__init__.py",
        repo / "docscan_swift" / "__init__.py",
        repo / "subtitle_flash" / "__init__.py",
    ):
        text = _read(candidate)
        if text is not None:
            compare(candidate.relative_to(repo).as_posix(), _first(INIT_VERSION_RE, text), python_version)
            break
    settings = repo / "triposr_lite" / "settings.py"
    compare("triposr_lite/settings.py", _first(SETTINGS_VERSION_RE, _read(settings)), python_version)

    tauri_path = repo / "desktop" / "src-tauri" / "tauri.conf.json"
    if tauri_path.is_file():
        try:
            tauri = json.loads(tauri_path.read_text(encoding="utf-8"))
            compare("desktop/src-tauri/tauri.conf.json", str(tauri.get("version")), shell_version)
        except (json.JSONDecodeError, OSError) as exc:
            check.errors.append(VersionError("VERSION_PARSE", f"tauri.conf.json 解析失败：{exc}", "tauri"))

    nsis_path = repo / "scripts" / "installer" / "setup.nsi"
    compare("scripts/installer/setup.nsi", _first(NSIS_VERSION_RE, _read(nsis_path)), installer_version)

    cargo_path = repo / "desktop" / "src-tauri" / "Cargo.toml"
    compare("desktop/src-tauri/Cargo.toml", _first(PY_VERSION_RE, _read(cargo_path)), shell_version)

    package_path = repo / "desktop" / "package.json"
    if package_path.is_file():
        try:
            package = json.loads(package_path.read_text(encoding="utf-8"))
            compare("desktop/package.json", str(package.get("version")), shell_version)
        except (json.JSONDecodeError, OSError) as exc:
            check.errors.append(VersionError("VERSION_PARSE", f"package.json 解析失败：{exc}", "package"))

    minimum = data.get("minimum_shell_version")
    if minimum:
        shell_sem = _semver(str(shell_version))
        min_sem = _semver(str(minimum))
        if not shell_sem or not min_sem:
            check.errors.append(VersionError("VERSION_FORMAT", "shell 或 minimum_shell_version 不是语义化版本"))
        elif shell_sem < min_sem:
            check.errors.append(
                VersionError(
                    "SHELL_TOO_OLD",
                    f"shell {shell_version} 低于 minimum_shell_version {minimum}",
                    "version.json",
                )
            )

    if tag:
        expected_tag = tag[1:] if tag.startswith("v") else tag
        if expected_tag != version:
            check.errors.append(VersionError("TAG_DRIFT", f"tag {tag} 与 version.json {version} 不一致", "tag"))

    check.ok = not check.errors
    return check


def _main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 version.json 与包/壳/安装器/tag 一致")
    parser.add_argument("root", nargs="?", default=".", help="仓库根目录")
    parser.add_argument("--tag", default="", help="发布 tag，如 v0.1.0")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        check = check_repository(Path(args.root), tag=args.tag or None)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        payload = {"ok": False, "errors": [{"code": "VERSION_READ", "message": str(exc)}]}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[FAIL] {exc}")
        return 2
    if args.json:
        print(json.dumps(check.to_dict(), ensure_ascii=False, indent=2))
    else:
        state = "PASS" if check.ok else "FAIL"
        print(f"[{state}] {check.name} version={check.version}")
        for error in check.errors:
            print(f"  - {error.code}: {error.message}")
    return 0 if check.ok else 2


if __name__ == "__main__":
    sys.exit(_main())
