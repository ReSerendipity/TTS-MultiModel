#!/usr/bin/env python
"""安装前运行时预检：读取 runtimes/*/runtime.json 并报告可读错误。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from family_runtime import discover  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="校验本仓 runtimes/*/runtime.json")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--root", default="")
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    results = discover(root)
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
                print(f"[FAIL] {item.engine}: {item.error}")
                continue
            state = "PASS" if item.check and item.check.ok else "FAIL"
            print(f"[{state}] {item.engine} weights={item.check.checked_weights if item.check else 0}")
            for error in item.check.errors if item.check else []:
                print(f"  - {error['code']}: {error['message']}")
    return 0 if results and all(item.check and item.check.ok for item in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
