"""FAM-14: minimal healthz payload shared by the local services."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI

logger = logging.getLogger("family.health")


def _gpu() -> dict:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"available": False, "reason": "nvidia-smi-not-found"}
    try:
        result = subprocess.run(
            [executable, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "reason": type(exc).__name__}
    if result.returncode != 0 or not result.stdout.strip():
        return {"available": False, "reason": "nvidia-smi-failed"}
    devices = []
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 3:
            continue
        try:
            devices.append({"name": parts[0], "total_mib": int(parts[1]), "free_mib": int(parts[2])})
        except ValueError:
            continue
    return {"available": bool(devices), "devices": devices}


def collect_health(
    service: str,
    version: str,
    *,
    disk_path: Path | str | None = None,
    model_state: str = "unknown",
    probe_gpu: bool = True,
) -> dict:
    path = Path(disk_path) if disk_path else Path.cwd()
    try:
        usage = shutil.disk_usage(path)
        disk = {"free_bytes": usage.free, "total_bytes": usage.total}
        disk_ok = usage.free >= 1024 * 1024 * 1024
    except OSError:
        disk: dict[str, int | None] = {"free_bytes": None, "total_bytes": None}
        disk_ok = False
    payload = {
        "status": "ok" if disk_ok else "degraded",
        "service": service,
        "version": version,
        "time": datetime.now(timezone.utc).isoformat(),
        "process": {"pid": os.getpid(), "state": "running"},
        "model": {"state": model_state},
        "disk": disk,
        "gpu": _gpu() if probe_gpu else {"available": False, "reason": "probe-disabled"},
    }
    if not disk_ok:
        payload["warnings"] = ["disk-free-below-1GiB"]
    return payload


def install_healthz(
    app: FastAPI,
    service: str,
    version: str,
    *,
    disk_path: Path | str | None = None,
    model_state: str | Callable[[], str] = "unknown",
    probe_gpu: bool = True,
) -> None:
    if any(getattr(route, "path", None) == "/healthz" for route in app.routes):
        return

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        state = model_state() if callable(model_state) else model_state
        return collect_health(service, version, disk_path=disk_path, model_state=state, probe_gpu=probe_gpu)


def log_task_event(event: str, **fields) -> None:
    """Emit one JSON line so task transitions can be parsed without a formatter."""
    payload = {"event": event, **fields}
    logger.info(json.dumps(payload, ensure_ascii=False, default=str))


__all__ = ["collect_health", "install_healthz", "log_task_event"]
