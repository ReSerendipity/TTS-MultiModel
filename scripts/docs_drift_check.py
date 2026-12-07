#!/usr/bin/env python3
"""FAM-17：README 文档漂移门禁。

检查项：
1. README 相对链接指向的文件存在；
2. version.json 与 pyproject.toml / Cargo.toml 的静态版本一致；
3. README 中 `python scripts/...` 命令引用的脚本存在；
4. 已知漂移规则（DocScan CI 说法、TTS Voicebox 旧命名、SeedVR2 占位能力登记）。

退出码：0 无漂移；1 有漂移；2 参数/IO 错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
PY_SCRIPT_RE = re.compile(r"`python\s+((?:scripts|app|src)/[^\s`]+\.py)")
VERSION_JSON_RE = re.compile(r'"version"\s*:\s*"([^"]+)"')
PYPROJECT_VERSION_RE = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)
CARGO_VERSION_RE = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    message: str


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def check_links(root: Path, readme: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for match in LINK_RE.finditer(text):
        raw = match.group(1).strip()
        target = raw.split("#", 1)[0].strip()
        if not target or target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        if target.startswith("<") or target.startswith("data:"):
            continue
        path = (readme.parent / target).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError:
            findings.append(
                Finding(
                    "README.md",
                    _line_of(text, match.start()),
                    "link-escape",
                    f"相对链接越出仓库：{raw}",
                )
            )
            continue
        if not path.exists():
            findings.append(
                Finding(
                    "README.md",
                    _line_of(text, match.start()),
                    "link-missing",
                    f"相对链接目标不存在：{raw}",
                )
            )
    return findings


def check_scripts(root: Path, readme: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for match in PY_SCRIPT_RE.finditer(text):
        rel = match.group(1).rstrip(".,;:)")
        if not (root / rel).exists():
            findings.append(
                Finding(
                    "README.md",
                    _line_of(text, match.start()),
                    "command-missing",
                    f"命令引用的脚本不存在：{rel}",
                )
            )
    return findings


def _static_version(root: Path) -> tuple[str | None, str]:
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        text = _read(pyproject)
        if "[project]" in text and "dynamic" not in text.split("[project]", 1)[1][:400]:
            section = text.split("[project]", 1)[1]
            match = PYPROJECT_VERSION_RE.search(section)
            if match:
                return match.group(1), "pyproject.toml"
    cargo = root / "desktop" / "src-tauri" / "Cargo.toml"
    if cargo.exists():
        section = _read(cargo).split("[package]", 1)[-1]
        match = CARGO_VERSION_RE.search(section)
        if match:
            return match.group(1), "desktop/src-tauri/Cargo.toml"
    return None, ""


def check_version(root: Path) -> list[Finding]:
    version_json = root / "version.json"
    if not version_json.exists():
        return []
    match = VERSION_JSON_RE.search(_read(version_json))
    if not match:
        return [Finding("version.json", 1, "version-json", "version.json 缺少 version 字段")]
    declared = match.group(1)
    static, source = _static_version(root)
    if static and static.lstrip("v") != declared.lstrip("v"):
        return [
            Finding(
                "version.json",
                1,
                "version-mismatch",
                f"version.json={declared} 与 {source}={static} 不一致",
            )
        ]
    return []


def check_known_rules(root: Path, readme: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    ci = root / ".github" / "workflows" / "ci.yml"
    if "未纳入 CI workflow" in text and ci.exists() and "pytest" in _read(ci):
        findings.append(
            Finding(
                "README.md",
                _line_of(text, text.index("未纳入 CI workflow")),
                "docscan-ci-claim",
                "README 仍称测试未纳入 CI，但 ci.yml 已运行 pytest",
            )
        )
    arch = root / "docs" / "ARCHITECTURE.md"
    if not arch.exists():
        findings.append(
            Finding(
                "README.md",
                1,
                "tts-architecture-missing",
                "TTS 缺少 docs/ARCHITECTURE.md（TTS-06 要求真实数据流/生命周期/失败模式）",
            )
        )
    else:
        doc = _read(arch)
        for required in ("Voicebox VC", "voicebox", "OpenVoice", "Breeze TTS 2"):
            if required not in doc:
                findings.append(
                    Finding(
                        "docs/ARCHITECTURE.md",
                        1,
                        "tts-naming-drift",
                        f"架构文档缺少命名基线: {required}",
                    )
                )
    if "SeedVR2" in root.name and "占位能力" not in text:
        findings.append(Finding("README.md", 1, "seedvr2-placeholder", "README 缺少『占位能力』登记段"))
    return findings


def run(root: Path) -> list[Finding]:
    readme = root / "README.md"
    if not readme.exists():
        return [Finding("README.md", 1, "readme-missing", "README.md 不存在")]
    text = _read(readme)
    findings: list[Finding] = []
    findings.extend(check_links(root, readme, text))
    findings.extend(check_scripts(root, readme, text))
    findings.extend(check_version(root))
    findings.extend(check_known_rules(root, readme, text))
    return sorted(findings, key=lambda item: (item.file, item.line, item.rule))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="README 文档漂移门禁")
    parser.add_argument("--root", default=".", help="仓库根目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"root 不是目录：{root}", file=sys.stderr)
        return 2
    try:
        findings = run(root)
    except OSError as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"root": str(root), "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        for finding in findings:
            print(f"{finding.file}:{finding.line}: [{finding.rule}] {finding.message}")
        print(f"共 {len(findings)} 处文档漂移")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
