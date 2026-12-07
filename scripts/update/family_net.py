"""FAM-12 网络与离线更新契约。

只依赖标准库，供九仓更新器/安装器共用：
- 更新源可配置，不硬编码唯一 GitHub 地址；
- 依次尝试主源与镜像；
- 支持环境代理与 Windows 系统代理；
- 离线包导入拒绝路径穿越；
- 失败返回可读诊断码，不吞异常。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_TIMEOUT = 20.0
PROXY_ENV_KEYS = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")


class NetworkError(RuntimeError):
    def __init__(self, code: str, message: str, *, url: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.url = url


@dataclass(frozen=True)
class UpdateSource:
    name: str
    base_url: str


@dataclass
class NetworkConfig:
    sources: list[UpdateSource] = field(default_factory=list)
    proxy: str | None = None
    timeout: float = DEFAULT_TIMEOUT
    offline_bundle: Path | None = None


def _split_env(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_sources(
    primary: str | None = None,
    mirrors: Iterable[str] | None = None,
    *,
    env: dict[str, str] | None = None,
) -> list[UpdateSource]:
    """解析主源与镜像，顺序固定为主源在前、镜像按配置顺序。"""
    env = os.environ if env is None else env
    primary = (primary or env.get("FAMILY_UPDATE_BASE_URL") or "").strip()
    mirror_values = list(mirrors or []) + _split_env(env.get("FAMILY_UPDATE_MIRRORS"))
    sources: list[UpdateSource] = []
    seen: set[str] = set()
    for index, raw in enumerate([primary, *mirror_values]):
        raw = (raw or "").strip().rstrip("/")
        if not raw or raw in seen:
            continue
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme not in ("http", "https", "file"):
            raise NetworkError("SOURCE_INVALID", f"不支持的更新源协议：{parsed.scheme or raw}", url=raw)
        seen.add(raw)
        sources.append(UpdateSource("primary" if index == 0 else f"mirror-{index}", raw))
    if not sources:
        raise NetworkError("SOURCE_MISSING", "未配置更新源，请设置 FAMILY_UPDATE_BASE_URL 或传入 primary")
    return sources


def detect_system_proxy(env: dict[str, str] | None = None) -> str | None:
    env = os.environ if env is None else env
    for key in PROXY_ENV_KEYS:
        value = (env.get(key) or "").strip()
        if value:
            return value
    if os.name != "nt":
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        ) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
        if enabled and server:
            return str(server)
    except OSError:
        return None
    return None


def build_opener(proxy: str | None = None) -> urllib.request.OpenerDirector:
    proxy = proxy if proxy is not None else detect_system_proxy()
    handlers: list[Any] = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _open(url: str, *, proxy: str | None, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": "Family-Updater/1"})
    try:
        return build_opener(proxy).open(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        raise NetworkError("HTTP_STATUS", f"HTTP {exc.code}：{url}", url=url) from exc
    except urllib.error.URLError as exc:
        raise NetworkError("NETWORK_UNREACHABLE", f"无法连接 {url}：{exc.reason}", url=url) from exc
    except TimeoutError as exc:
        raise NetworkError("NETWORK_TIMEOUT", f"连接超时：{url}", url=url) from exc


def fetch_bytes(config: NetworkConfig, relative_path: str) -> tuple[bytes, UpdateSource]:
    """按主源→镜像顺序读取文件；全部失败时汇总每个源的错误码。"""
    relative_path = relative_path.lstrip("/")
    failures: list[str] = []
    for source in config.sources:
        url = f"{source.base_url}/{relative_path}"
        try:
            with _open(url, proxy=config.proxy, timeout=config.timeout) as response:
                return response.read(), source
        except NetworkError as exc:
            failures.append(f"{source.name}:{exc.code}")
    raise NetworkError("ALL_SOURCES_FAILED", "所有更新源均失败：" + ", ".join(failures))


def fetch_json(config: NetworkConfig, relative_path: str) -> tuple[dict[str, Any], UpdateSource]:
    payload, source = fetch_bytes(config, relative_path)
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkError("JSON_INVALID", f"更新源返回非法 JSON：{relative_path}", url=source.base_url) from exc
    if not isinstance(data, dict):
        raise NetworkError("JSON_INVALID", f"更新源 JSON 不是对象：{relative_path}", url=source.base_url)
    return data, source


def safe_extract(zip_path: Path, destination: Path) -> list[Path]:
    """解压离线包，拒绝绝对路径、`..` 与符号链接。"""
    destination = destination.resolve()
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise NetworkError("OFFLINE_ESCAPE", f"离线包包含越界路径：{name}")
            target = (destination / name).resolve()
            if destination not in target.parents and target != destination:
                raise NetworkError("OFFLINE_ESCAPE", f"离线包包含越界路径：{name}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as handle:
                shutil.copyfileobj(source, handle)
            extracted.append(target)
    return extracted


def import_offline_bundle(zip_path: Path, destination: Path) -> dict[str, Any]:
    """导入离线更新包到目标目录，返回清单摘要。"""
    zip_path = Path(zip_path)
    if not zip_path.is_file():
        raise NetworkError("OFFLINE_MISSING", f"离线包不存在：{zip_path.name}")
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="family-offline-", dir=destination.parent))
    try:
        files = safe_extract(zip_path, staging)
        manifest = staging / "SHA256SUMS"
        summary = {
            "files": len(files),
            "manifest": manifest.is_file(),
            "bytes": sum(path.stat().st_size for path in files if path.is_file()),
        }
        for item in staging.iterdir():
            target = destination / item.name
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(item), str(target))
        return summary
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def diagnose(config: NetworkConfig) -> dict[str, Any]:
    """返回可读网络诊断，不抛异常，供 `doctor` 输出。"""
    result: dict[str, Any] = {
        "proxy": config.proxy or detect_system_proxy(),
        "sources": [source.base_url for source in config.sources],
        "checks": [],
    }
    for source in config.sources:
        entry: dict[str, Any] = {"name": source.name, "url": source.base_url, "ok": False}
        try:
            with _open(
                f"{source.base_url}/version.json", proxy=config.proxy, timeout=min(config.timeout, 5.0)
            ) as response:
                entry["status"] = getattr(response, "status", 200)
                entry["ok"] = 200 <= int(entry["status"]) < 400
        except NetworkError as exc:
            entry["error"] = exc.code
        result["checks"].append(entry)
    return result
