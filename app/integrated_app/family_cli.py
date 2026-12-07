"""Family CLI 公共契约（FAM-11）：`help --json` / `doctor` / 稳定退出码。

设计目标：九个仓库的 argparse CLI 不再各写一套帮助与自检逻辑，只需在 `main()`
最前面调用一次 :func:`handle_meta_command`，即可获得：

- `help`：人类可读的完整命令树；
- `help --json`：机器可读契约（命令、参数、默认值、choices、退出码）；
- `doctor` / `doctor --json`：Python、版本源、数据目录、磁盘、端口、发布工具链自检。

本模块只依赖标准库，复制进各仓包目录即可使用（与 `family_health.py` 同一分发方式）。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "1.0"

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_USAGE = 2
EXIT_NOT_READY = 3

EXIT_CODES = {
    "0": "成功",
    "1": "运行时/业务错误",
    "2": "用法错误",
    "3": "未就绪（模型/依赖/端口）",
}

_DISK_MIN_FREE = 1024**3  # 1 GiB


# ---------------------------------------------------------------------------
# help 契约
# ---------------------------------------------------------------------------


def _jsonable_default(value: Any) -> Any:
    if value is argparse.SUPPRESS or value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return str(value)


def _action_record(action: argparse.Action) -> dict[str, Any]:
    record: dict[str, Any] = {
        "flags": list(action.option_strings),
        "dest": action.dest,
        "required": bool(getattr(action, "required", False)),
        "help": (getattr(action, "help", "") or "").replace("argparse.SUPPRESS", ""),
    }
    if isinstance(action, argparse._HelpAction):
        record["help"] = record["help"] or "显示帮助并退出"
        return record
    default = _jsonable_default(getattr(action, "default", None))
    if default is not None:
        record["default"] = default
    choices = getattr(action, "choices", None)
    if choices:
        record["choices"] = [str(item) for item in choices]
    nargs = getattr(action, "nargs", None)
    if nargs is not None:
        record["nargs"] = str(nargs)
    metavar = getattr(action, "metavar", None)
    if metavar:
        record["metavar"] = str(metavar)
    return record


def _parser_node(parser: argparse.ArgumentParser, name: str | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {
        "name": name or parser.prog,
        "prog": parser.prog,
        "description": parser.description or "",
        "options": [],
        "commands": [],
    }
    subparsers: argparse._SubParsersAction | None = None
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            subparsers = action
            continue
        node["options"].append(_action_record(action))
    if subparsers is not None:
        seen: set[int] = set()
        for _choice, child in subparsers.choices.items():
            if id(child) in seen:
                continue
            seen.add(id(child))
            aliases = [key for key, value in subparsers.choices.items() if value is child]
            child_node = _parser_node(child, name=aliases[0])
            if len(aliases) > 1:
                child_node["aliases"] = aliases[1:]
            node["commands"].append(child_node)
    return node


def help_payload(
    parser: argparse.ArgumentParser,
    *,
    prog: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """把 argparse 解析器序列化为稳定 JSON 契约。"""
    root = _parser_node(parser, name=prog or parser.prog)
    return {
        "contract": CONTRACT_VERSION,
        "prog": prog or parser.prog,
        "version": version,
        "exit_codes": EXIT_CODES,
        "description": root["description"],
        "options": root["options"],
        "commands": root["commands"],
    }


def _render_options(options: Iterable[dict[str, Any]], indent: str) -> list[str]:
    lines: list[str] = []
    for option in options:
        flags = ", ".join(option["flags"]) or option["dest"]
        suffix = ""
        if option.get("required"):
            suffix += " [必填]"
        if option.get("default") is not None:
            suffix += f" [默认: {option['default']}]"
        if option.get("choices"):
            suffix += f" [可选: {'/'.join(option['choices'])}]"
        help_text = option.get("help") or ""
        lines.append(f"{indent}{flags}{suffix}" + (f"  {help_text}" if help_text else ""))
    return lines


def render_help_text(payload: dict[str, Any], max_depth: int = 4, _depth: int = 0) -> str:
    """把 help_payload 渲染为缩进命令树。"""
    indent = "  " * _depth
    label = payload.get("name") or payload.get("prog") or "cli"
    lines = [f"{indent}{label}" + (f" — {payload['description']}" if payload.get("description") else "")]
    if payload.get("options"):
        lines.extend(_render_options(payload["options"], indent + "  "))
    if _depth >= max_depth and payload.get("commands"):
        lines.append(f"{indent}  ...（更深层级请用 help --json）")
        return "\n".join(lines)
    for command in payload.get("commands", []):
        lines.append(render_help_text(command, max_depth=max_depth, _depth=_depth + 1))
    return "\n".join(lines)


def _find_subparser(parser: argparse.ArgumentParser, path: list[str]) -> argparse.ArgumentParser | None:
    current = parser
    for token in path:
        subparsers = next(
            (action for action in current._actions if isinstance(action, argparse._SubParsersAction)),
            None,
        )
        if subparsers is None or token not in subparsers.choices:
            return None
        current = subparsers.choices[token]
    return current


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------


def _check(
    checks: list[dict[str, Any]],
    check_id: str,
    status: str,
    detail: str,
    *,
    required: bool = False,
) -> None:
    checks.append({"id": check_id, "status": status, "detail": detail, "required": required})


def _read_version(version_path: str | os.PathLike[str] | None) -> tuple[str | None, str | None]:
    candidates: list[Path] = []
    if version_path:
        candidates.append(Path(version_path))
    cwd = Path.cwd()
    for base in (cwd, *cwd.parents):
        candidate = base / "version.json"
        if candidate.is_file():
            candidates.append(candidate)
            break
    for candidate in candidates:
        if candidate and candidate.is_file():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                return None, f"{candidate} 无法解析：{exc}"
            version = data.get("version") or (data.get("versions") or {}).get("python")
            return (str(version) if version else None), None
    return None, "未找到 version.json"


def _port_available(host: str, port: int) -> tuple[bool, str]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError as exc:
            return False, str(exc)
    return True, f"{host}:{port} 可绑定"


def doctor_report(
    *,
    prog: str,
    version_path: str | os.PathLike[str] | None = None,
    data_dir: str | os.PathLike[str] | None = None,
    port: int | None = None,
    host: str = "127.0.0.1",
    env_prefix: str = "FAMILY",
    extra_checks: Callable[[], Iterable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """执行只读自检；返回稳定 JSON 结构，不修改任何用户数据。"""
    checks: list[dict[str, Any]] = []

    py_ok = sys.version_info >= (3, 10)
    _check(
        checks,
        "python",
        "ok" if py_ok else "fail",
        f"{sys.version.split()[0]}（要求 >= 3.10）",
        required=True,
    )

    version, version_error = _read_version(version_path)
    if version:
        _check(checks, "version_source", "ok", f"version.json = {version}", required=False)
    else:
        _check(checks, "version_source", "warn", version_error or "未找到版本源", required=False)

    explicit_dir = data_dir is not None
    target_dir = Path(data_dir).expanduser() if data_dir is not None else Path.cwd()
    try:
        if explicit_dir:
            target_dir.mkdir(parents=True, exist_ok=True)
        probe = target_dir / f".doctor-{os.getpid()}.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        _check(checks, "data_dir", "ok", f"{target_dir} 可写", required=True)
    except OSError as exc:
        _check(checks, "data_dir", "fail", f"{target_dir} 不可写：{exc}", required=True)

    try:
        free = shutil.disk_usage(str(target_dir)).free
        status = "ok" if free >= _DISK_MIN_FREE else "warn"
        _check(checks, "disk_free", status, f"{free / 1024**3:.1f} GiB 可用", required=False)
    except OSError as exc:
        _check(checks, "disk_free", "warn", f"无法读取磁盘信息：{exc}", required=False)

    if port is None:
        _check(checks, "port", "skipped", "未指定端口", required=False)
    else:
        available, detail = _port_available(host, int(port))
        _check(checks, "port", "ok" if available else "warn", detail, required=False)

    for tool in ("ssh-keygen", "makensis"):
        path = shutil.which(tool)
        _check(
            checks,
            f"tool:{tool}",
            "ok" if path else "warn",
            path or "未安装（发布链需要时安装）",
            required=False,
        )

    base_url = os.environ.get(f"{env_prefix}_UPDATE_BASE_URL", "")
    mirrors = os.environ.get(f"{env_prefix}_UPDATE_MIRRORS", "")
    _check(
        checks,
        "update_sources",
        "ok" if (base_url or mirrors) else "skipped",
        f"base={'set' if base_url else '未设置'} mirrors={len([m for m in mirrors.split(';') if m.strip()])}",
        required=False,
    )

    if extra_checks is not None:
        try:
            checks.extend(list(extra_checks()))
        except Exception as exc:  # noqa: BLE001 - 自检不能因单仓实现崩溃
            _check(checks, "extra", "warn", f"{type(exc).__name__}: {exc}", required=False)

    if any(item["status"] == "fail" and item["required"] for item in checks):
        status = "blocked"
    elif any(item["status"] in {"fail", "warn"} for item in checks):
        status = "degraded"
    else:
        status = "ok"
    return {
        "contract": CONTRACT_VERSION,
        "prog": prog,
        "status": status,
        "version": version,
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "checks": checks,
    }


def render_doctor_text(report: dict[str, Any]) -> str:
    lines = [f"{report['prog']} doctor: {report['status']} (v{report.get('version') or 'dev'})"]
    for item in report["checks"]:
        mark = {"ok": "[OK]", "warn": "[WARN]", "fail": "[FAIL]", "skipped": "[SKIP]"}[item["status"]]
        lines.append(f"  {mark} {item['id']}: {item['detail']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 元命令入口
# ---------------------------------------------------------------------------


def handle_meta_command(
    raw: list[str],
    parser: argparse.ArgumentParser,
    *,
    prog: str | None = None,
    version_path: str | os.PathLike[str] | None = None,
    data_dir: str | os.PathLike[str] | None = None,
    port: int | None = None,
) -> int | None:
    """处理 `help` / `doctor`；非元命令返回 None，调用方继续原有流程。"""
    if not raw or raw[0] not in {"help", "doctor"}:
        return None
    as_json = "--json" in raw[1:]
    args = [item for item in raw[1:] if item != "--json"]
    if raw[0] == "help":
        if args:
            target = _find_subparser(parser, args)
            if target is None:
                message = f"未知命令：{' '.join(args)}"
                if as_json:
                    print(
                        json.dumps(
                            {"success": False, "error": {"code": "USAGE_ERROR", "message": message}}, ensure_ascii=False
                        )
                    )
                else:
                    print(f"ERROR: {message}", file=sys.stderr)
                return EXIT_USAGE
            print(target.format_help(), end="")
            return EXIT_OK
        payload = help_payload(parser, prog=prog)
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        else:
            print(render_help_text(payload))
        return EXIT_OK

    report = doctor_report(prog=prog or parser.prog, version_path=version_path, data_dir=data_dir, port=port)
    if as_json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print(render_doctor_text(report))
    return EXIT_OK if report["status"] in {"ok", "degraded"} else EXIT_NOT_READY


__all__ = [
    "CONTRACT_VERSION",
    "EXIT_CODES",
    "EXIT_NOT_READY",
    "EXIT_OK",
    "EXIT_RUNTIME",
    "EXIT_USAGE",
    "doctor_report",
    "handle_meta_command",
    "help_payload",
    "render_doctor_text",
    "render_help_text",
]
