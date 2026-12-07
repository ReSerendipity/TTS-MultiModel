"""FAM-12：九仓通用的镜像 / 离线更新 CLI。

定位：GUI/Tauri 更新器之外的**可脚本化更新路径**，用于 CI、内网镜像、离线包与故障诊断。
它复用 `family_net.py` 的多源回退、代理探测与离线导入，并使用与 GUI 相同的
Windows `ssh-keygen -Y verify -n family-release` 信任根。

用法（仓库根）::

    python scripts/update/family_update_cli.py check --current 0.1.0 --base-url https://mirror.example/family
    python scripts/update/family_update_cli.py download --version 0.2.0 --asset App-Setup-v0.2.0.exe -o updates
    python scripts/update/family_update_cli.py offline-import bundle.zip -o updates
    python scripts/update/family_update_cli.py apply-delta delta.zip --target C:\\App --target-version 0.2.0
    python scripts/update/family_update_cli.py diagnose

退出码：0 成功 / 1 业务失败 / 2 用法错误 / 3 无可用更新源或未就绪。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

_HERE = Path(__file__).resolve()
for _candidate in (_HERE.parent, *_HERE.parents):
    if (_candidate / "family_net.py").is_file():
        sys.path.insert(0, str(_candidate))
        break

import family_net  # noqa: E402

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_NOT_READY = 3


def _config(args: argparse.Namespace) -> family_net.NetworkConfig:
    primary = args.base_url or os.environ.get("FAMILY_UPDATE_BASE_URL", "")
    if not primary:
        raise family_net.NetworkError("SOURCE_MISSING", "未配置更新源：--base-url 或 FAMILY_UPDATE_BASE_URL")
    sources = family_net.resolve_sources(primary, args.mirror or [])
    proxy = "" if args.no_proxy else args.proxy
    return family_net.NetworkConfig(sources=sources, proxy=proxy, timeout=args.timeout)


def _version_tuple(text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(text).strip().lstrip("v").split(".")[:3]:
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def cmd_check(args: argparse.Namespace) -> int:
    config = _config(args)
    payload, source = family_net.fetch_json(config, "version.json")
    latest = str(payload.get("version") or "")
    if not latest:
        raise family_net.NetworkError("VERSION_MISSING", "version.json 缺少 version 字段")
    available = _version_tuple(latest) > _version_tuple(args.current)
    result = {
        "current": args.current,
        "latest": latest,
        "available": available,
        "source": source.name,
        "base_url": source.base_url,
    }
    print(
        json.dumps(result, ensure_ascii=False, sort_keys=True)
        if args.json
        else json.dumps(result, ensure_ascii=False, indent=2)
    )
    return EXIT_OK if not available or not args.fail_on_update else EXIT_FAILURE


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_hash(manifest: Path, asset: str) -> str:
    for line in manifest.read_text(encoding="utf-8", errors="ignore").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[-1].lstrip("*") == asset:
            return fields[0].lower()
    raise family_net.NetworkError("HASH_MISSING", f"SHA256SUMS 中未见 {asset}")


def _verify_signature(directory: Path, allowed_signers: Path | None) -> str:
    sig = directory / "SHA256SUMS.sig"
    sums = directory / "SHA256SUMS"
    if not sig.is_file():
        return "missing"
    if allowed_signers is None:
        return "not_checked"
    if not allowed_signers.is_file():
        raise family_net.NetworkError("SIGNER_MISSING", f"allowed_signers 不存在：{allowed_signers}")
    with sums.open("rb") as stdin:
        proc = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-f",
                str(allowed_signers),
                "-I",
                "family-release",
                "-n",
                "family-release",
                "-s",
                str(sig),
                "-",
            ],
            stdin=stdin,
            capture_output=True,
            text=True,
        )
    if proc.returncode != 0:
        raise family_net.NetworkError(
            "SIGNATURE_INVALID", f"SHA256SUMS 验签失败：{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return "verified"


def _fetch_to(config: family_net.NetworkConfig, relative: str, target: Path) -> dict[str, Any]:
    payload, source = family_net.fetch_bytes(config, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    return {"path": str(target), "bytes": len(payload), "source": source.name}


def cmd_download(args: argparse.Namespace) -> int:
    config = _config(args)
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    asset_path = out / args.asset
    files = [_fetch_to(config, args.asset, asset_path)]
    manifest_path = out / "SHA256SUMS"
    files.append(_fetch_to(config, "SHA256SUMS", manifest_path))
    sig_path = out / "SHA256SUMS.sig"
    try:
        files.append(_fetch_to(config, "SHA256SUMS.sig", sig_path))
    except family_net.NetworkError:
        if args.require_signature:
            raise
    expected = _expected_hash(manifest_path, args.asset)
    actual = _sha256(asset_path)
    if expected != actual:
        raise family_net.NetworkError(
            "HASH_MISMATCH", f"{args.asset} SHA256 不匹配：expected={expected} actual={actual}"
        )
    signature = _verify_signature(out, Path(args.allowed_signers) if args.allowed_signers else None)
    if args.require_signature and signature != "verified":
        raise family_net.NetworkError("SIGNATURE_MISSING", "要求验签但未提供可用的 --allowed-signers")
    result = {"version": args.version, "asset": args.asset, "sha256": actual, "signature": signature, "files": files}
    print(
        json.dumps(result, ensure_ascii=False, sort_keys=True)
        if args.json
        else json.dumps(result, ensure_ascii=False, indent=2)
    )
    return EXIT_OK


def cmd_offline_import(args: argparse.Namespace) -> int:
    summary = family_net.import_offline_bundle(Path(args.bundle), Path(args.output))
    print(
        json.dumps(summary, ensure_ascii=False, sort_keys=True)
        if args.json
        else json.dumps(summary, ensure_ascii=False, indent=2)
    )
    return EXIT_OK


def _safe_relative(raw: str) -> PurePosixPath:
    """拒绝绝对路径、盘符、``..`` 与反斜杠，返回 POSIX 相对路径。"""
    text = str(raw or "").replace("\\", "/").strip()
    path = PurePosixPath(text)
    if not text or path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
        raise family_net.NetworkError("DELTA_PATH_INVALID", f"增量包路径非法：{raw}")
    return path


def _read_delta_manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        payload = json.loads(archive.read("delta-manifest.json").decode("utf-8"))
    except KeyError as exc:
        raise family_net.NetworkError("DELTA_MANIFEST_MISSING", "增量包缺少 delta-manifest.json") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise family_net.NetworkError("DELTA_MANIFEST_INVALID", f"delta-manifest.json 无法解析：{exc}") from exc
    if payload.get("schema") != "family-delta/1":
        raise family_net.NetworkError("DELTA_MANIFEST_INVALID", "增量包 schema 必须是 family-delta/1")
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        raise family_net.NetworkError("DELTA_MANIFEST_INVALID", "增量包 files 不能为空")
    return payload


def _delta_source(entry: dict[str, Any], relative: PurePosixPath) -> str:
    source = str(entry.get("source") or f"files/{relative.as_posix()}")
    source_path = _safe_relative(source)
    return source_path.as_posix()


def _delta_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cmd_apply_delta(args: argparse.Namespace) -> int:
    """FAM-13：原子应用增量包，备份旧文件后逐文件校验 SHA256。"""
    delta = Path(args.delta).resolve()
    target = Path(args.target).resolve()
    if not delta.is_file():
        raise family_net.NetworkError("DELTA_MISSING", f"增量包不存在：{delta}")
    if not target.is_dir():
        raise family_net.NetworkError("TARGET_MISSING", f"目标目录不存在：{target}")
    backup_root = target / ".delta-backup" / args.target_version
    applied: list[str] = []
    deleted: list[str] = []
    with zipfile.ZipFile(delta) as archive:
        manifest = _read_delta_manifest(archive)
        base_version = str(manifest.get("base_version") or "")
        target_version = str(manifest.get("target_version") or "")
        if target_version and target_version != args.target_version:
            raise family_net.NetworkError(
                "DELTA_VERSION_MISMATCH",
                f"增量包目标版本 {target_version} 与 --target-version {args.target_version} 不一致",
            )
        current_version = ""
        current_file = target / "version.json"
        if current_file.is_file():
            try:
                current_version = str(json.loads(current_file.read_text(encoding="utf-8")).get("version") or "")
            except (OSError, json.JSONDecodeError):
                current_version = ""
        if base_version and current_version and base_version != current_version and not args.allow_base_mismatch:
            raise family_net.NetworkError(
                "DELTA_BASE_MISMATCH",
                f"增量包基线 {base_version} 与当前版本 {current_version} 不一致",
            )
        for entry in manifest["files"]:
            if not isinstance(entry, dict):
                raise family_net.NetworkError("DELTA_MANIFEST_INVALID", "files 项必须是对象")
            relative = _safe_relative(str(entry.get("path") or ""))
            source = _delta_source(entry, relative)
            try:
                data = archive.read(source)
            except KeyError as exc:
                raise family_net.NetworkError("DELTA_FILE_MISSING", f"增量包缺少文件：{source}") from exc
            expected = str(entry.get("sha256") or "").lower()
            if not expected or _delta_hash(data) != expected:
                raise family_net.NetworkError("DELTA_HASH_MISMATCH", f"{relative} SHA256 不匹配")
            expected_size = entry.get("size")
            if expected_size is not None and int(expected_size) != len(data):
                raise family_net.NetworkError("DELTA_SIZE_MISMATCH", f"{relative} 大小不匹配")
            destination = (target / relative).resolve()
            if target not in destination.parents and destination != target:
                raise family_net.NetworkError("DELTA_PATH_INVALID", f"增量包路径逃逸：{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.is_file():
                backup = backup_root / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
            temp = destination.with_name(destination.name + ".delta.tmp")
            temp.write_bytes(data)
            temp.replace(destination)
            applied.append(relative.as_posix())
        for raw in manifest.get("delete") or []:
            relative = _safe_relative(str(raw))
            destination = (target / relative).resolve()
            if target not in destination.parents and destination != target:
                raise family_net.NetworkError("DELTA_PATH_INVALID", f"删除路径逃逸：{relative}")
            if destination.is_file():
                backup = backup_root / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
                destination.unlink()
                deleted.append(relative.as_posix())
    result = {
        "ok": True,
        "base_version": base_version,
        "target_version": args.target_version,
        "applied": applied,
        "deleted": deleted,
        "backup": str(backup_root),
    }
    print(
        json.dumps(result, ensure_ascii=False, sort_keys=True)
        if args.json
        else json.dumps(result, ensure_ascii=False, indent=2)
    )
    return EXIT_OK


def cmd_diagnose(args: argparse.Namespace) -> int:
    config = _config(args)
    result = family_net.diagnose(config)
    print(
        json.dumps(result, ensure_ascii=False, sort_keys=True)
        if args.json
        else json.dumps(result, ensure_ascii=False, indent=2)
    )
    return EXIT_OK if any(item.get("ok") for item in result["checks"]) else EXIT_NOT_READY


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Family 镜像/离线更新 CLI（FAM-12）")
    parser.add_argument("--json", action="store_true", help="单行 JSON 输出")
    parser.add_argument("--base-url", default=None, help="主更新源（默认 FAMILY_UPDATE_BASE_URL）")
    parser.add_argument("--mirror", action="append", default=[], help="镜像源，可重复")
    parser.add_argument("--proxy", default=None, help="显式代理；默认环境/系统代理")
    parser.add_argument("--no-proxy", action="store_true", help="禁用代理")
    parser.add_argument("--timeout", type=float, default=family_net.DEFAULT_TIMEOUT)
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="检查最新版本")
    p_check.add_argument("--current", required=True, help="当前版本")
    p_check.add_argument("--fail-on-update", action="store_true", help="有更新时退出码 1（CI 门禁）")

    p_dl = sub.add_parser("download", help="下载安装包+清单+签名并校验")
    p_dl.add_argument("--version", required=True)
    p_dl.add_argument("--asset", required=True, help="安装包文件名")
    p_dl.add_argument("-o", "--output", default="updates")
    p_dl.add_argument("--allowed-signers", default=None, help="ssh-keygen allowed_signers 文件")
    p_dl.add_argument("--require-signature", action="store_true", help="签名缺失/未验证即失败")

    p_off = sub.add_parser("offline-import", help="导入离线更新包")
    p_off.add_argument("bundle")
    p_off.add_argument("-o", "--output", default="updates")

    p_delta = sub.add_parser("apply-delta", help="应用增量包（family-delta/1，原子写入并备份旧文件）")
    p_delta.add_argument("delta", help="增量 zip，根目录含 delta-manifest.json")
    p_delta.add_argument("--target", required=True, help="待更新的安装目录")
    p_delta.add_argument("--target-version", required=True, help="增量包声明的目标版本")
    p_delta.add_argument("--allow-base-mismatch", action="store_true", help="仅供人工排障：跳过基线校验")

    sub.add_parser("diagnose", help="逐源诊断，输出可读错误码")
    return parser


_GLOBAL_VALUE_FLAGS = {"--base-url", "--proxy", "--timeout", "--mirror"}
_GLOBAL_BOOL_FLAGS = {"--json", "--no-proxy"}


def _extract_globals(raw: list[str]) -> tuple[list[str], dict[str, Any]]:
    """全局选项允许写在子命令之后；--mirror 可重复。"""
    rest: list[str] = []
    found: dict[str, Any] = {"mirror": []}
    index = 0
    while index < len(raw):
        item = raw[index]
        if item in _GLOBAL_BOOL_FLAGS:
            found[item] = True
            index += 1
            continue
        name, separator, inline = item.partition("=")
        if name in _GLOBAL_VALUE_FLAGS:
            if separator:
                value = inline
                index += 1
            else:
                if index + 1 >= len(raw):
                    raise ValueError(f"{name} 缺少取值")
                value = raw[index + 1]
                index += 2
            if name == "--mirror":
                found["mirror"].append(value)
            else:
                found[name] = value
            continue
        rest.append(item)
        index += 1
    return rest, found


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    try:
        rest, globals_ = _extract_globals(raw)
    except ValueError as exc:
        print(f"ERROR [USAGE_ERROR] {exc}", file=sys.stderr)
        return EXIT_USAGE
    args = build_parser().parse_args(rest)
    args.json = bool(globals_.get("--json"))
    if "--base-url" in globals_:
        args.base_url = globals_["--base-url"]
    if "--proxy" in globals_:
        args.proxy = globals_["--proxy"]
    if "--timeout" in globals_:
        args.timeout = float(globals_["--timeout"])
    args.no_proxy = bool(globals_.get("--no-proxy"))
    if globals_["mirror"]:
        args.mirror = globals_["mirror"]
    try:
        if args.command == "check":
            return cmd_check(args)
        if args.command == "download":
            return cmd_download(args)
        if args.command == "offline-import":
            return cmd_offline_import(args)
        if args.command == "apply-delta":
            return cmd_apply_delta(args)
        return cmd_diagnose(args)
    except family_net.NetworkError as exc:
        payload = {"ok": False, "error_code": exc.code, "error": str(exc), "url": exc.url}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        else:
            print(f"ERROR [{exc.code}] {exc}", file=sys.stderr)
        return EXIT_NOT_READY if exc.code in {"SOURCE_MISSING", "ALL_SOURCES_FAILED"} else EXIT_FAILURE
    except Exception as exc:  # noqa: BLE001 - CLI 顶层统一收口
        payload = {"ok": False, "error_code": "RUNTIME_ERROR", "error": f"{type(exc).__name__}: {exc}"}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        else:
            print(f"ERROR [RUNTIME_ERROR] {exc}", file=sys.stderr)
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
