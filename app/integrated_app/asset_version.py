"""静态资源版本串（P0-2）。

``?v=`` 之前是 ``str(int(time.time()))``（app_server 里 app.state.version 从未被赋值），
每次重启都变 → 浏览器缓存永远命中不了，静态资源每次启动都要重新下载。
这里改成「config.version + 静态资源指纹」：同一次构建内稳定（缓存能命中），
任何 css/js/字体/图标文件一改指纹就变（不会把旧文件钉死在浏览器里）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_ASSET_SUFFIXES = {".css", ".js", ".woff2", ".woff", ".ttf", ".svg", ".png", ".ico", ".json"}
_CACHE: str | None = None


def compute_asset_version() -> str:
    """Return ``<config.version>-<8 hex>``; 只算一次，进程内复用。"""
    global _CACHE
    if _CACHE is not None:
        return _CACHE

    digest = hashlib.sha1(usedforsecurity=False)  # 静态资源指纹，不用于安全校验
    for sub in ("css", "js", "fonts", "icons"):
        folder = _STATIC_DIR / sub
        if not folder.exists():
            continue
        for f in sorted(folder.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in _ASSET_SUFFIXES:
                continue
            try:
                st = f.stat()
            except OSError:
                continue
            digest.update(f"{f.relative_to(_STATIC_DIR).as_posix()}:{st.st_size}:{int(st.st_mtime)}".encode())

    try:
        from .config import get_config

        base = str(get_config().version)
    except Exception:  # noqa: BLE001 — 版本读不到不该拖垮首屏
        base = "0"

    _CACHE = f"{base}-{digest.hexdigest()[:8]}"
    return _CACHE
