#!/usr/bin/env python
"""CI 入口：校验 tag 与 version.json / 包 / 壳 / 安装器一致。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from family_version import _main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
