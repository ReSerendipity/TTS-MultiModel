#!/usr/bin/env python3
"""生成模型权重期望 SHA256 清单（C2 整改）。

扫描 ``model/`` 下所有模型文件（排除目录/缓存/临时文件），默认输出
``docs/SHA256SUMS.models``，格式与 ``scripts/verify_model_checksums.py``
的解析器一致：

    <64 位 SHA256>  <相对 model/ 的路径>

用法：
    python scripts/generate_model_checksums.py
    python scripts/generate_model_checksums.py --out docs/SHA256SUMS.models
    python scripts/generate_model_checksums.py --format json --out model_checksums.json

生成的清单应提交到仓库，供下载脚本与 ``verify_model_checksums.py`` 做
fail-closed 校验。注意：model/ 为权重禁区，本脚本只读扫描，不修改任何权重。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

_SKIP_DIRS = {".git", ".cache", "__pycache__", "cache"}
_SKIP_EXT = {".tmp", ".lock", ".DS_Store"}
_DEFAULT_OUT = os.path.join("docs", "SHA256SUMS.models")


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect(model_dir: str) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(model_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fn in sorted(filenames):
            if os.path.splitext(fn)[1].lower() in _SKIP_EXT:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, model_dir).replace(os.sep, "/")
            try:
                manifest[rel] = sha256_file(full)
            except OSError as exc:
                print(f"[WARN] 跳过 {rel}: {exc}", file=sys.stderr)
    return dict(sorted(manifest.items()))


def _write_sha256sum(path: str, manifest: dict[str, str]) -> None:
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# TTS_MultiModel — 模型权重 SHA256 校验清单\n")
        f.write("#\n")
        f.write("# 用途：防止模型权重在传输 / 存储过程中被篡改（中间人、镜像站替换、磁盘损坏）。\n")
        f.write("# 下载脚本（scripts/download_models.py）与 scripts/verify_model_checksums.py 均比对本文件。\n")
        f.write("#\n")
        f.write("# 格式：<SHA256哈希>  <相对路径>\n")
        f.write("# 路径相对于 model/ 目录。\n")
        f.write(f"# 生成时间：{generated_at}\n")
        f.write("# 生成命令：python scripts/generate_model_checksums.py\n\n")
        for rel, digest in manifest.items():
            f.write(f"{digest}  {rel}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="生成模型权重 SHA256 清单")
    parser.add_argument("--root", default=_project_root(), help="项目根目录")
    parser.add_argument(
        "--out",
        default=_DEFAULT_OUT,
        help=f"输出路径（默认 {_DEFAULT_OUT}；相对 --root）",
    )
    parser.add_argument(
        "--format",
        choices=("sha256sum", "json"),
        default="sha256sum",
        help="输出格式：sha256sum（默认，verify_model_checksums.py 可读）或 json",
    )
    args = parser.parse_args()

    model_dir = os.path.join(args.root, "model")
    if not os.path.isdir(model_dir):
        print(f"[WARN] 未找到 model/ 目录: {model_dir}", file=sys.stderr)
        return 0

    manifest = _collect(model_dir)
    out_path = args.out if os.path.isabs(args.out) else os.path.join(args.root, args.out)

    if args.format == "json":
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            f.write("\n")
    else:
        _write_sha256sum(out_path, manifest)

    print(f"[OK] 已写入 {len(manifest)} 条权重哈希到 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
