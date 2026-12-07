"""FAM-09：TTS-MultiModel 许可版本化、接受记录与许可页。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import HTMLResponse


@dataclass(frozen=True)
class Acceptance:
    product: str
    license_version: str
    eula_version: str
    matrix_hash: str
    user: str
    accepted_at: str


def matrix_hash(product: dict[str, Any]) -> str:
    canonical = json.dumps(product, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class LicenseStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "license_acceptances.sqlite3"
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS acceptances (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product TEXT NOT NULL,
                    license_version TEXT NOT NULL,
                    eula_version TEXT NOT NULL,
                    matrix_hash TEXT NOT NULL,
                    user TEXT NOT NULL,
                    accepted_at TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    # 注：sqlite3.Row 迭代产生的是值而非键，故必须用 row.keys()（SIM118 的 dict 简化不适用于 Row）。
    def latest(self, product: str) -> Acceptance | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM acceptances WHERE product=? ORDER BY id DESC LIMIT 1", (product,)
            ).fetchone()
        return Acceptance(**{k: row[k] for k in row.keys() if k != "id"}) if row else None  # noqa: SIM118

    def needs_acceptance(self, product: dict[str, Any]) -> bool:
        latest = self.latest(product["id"])
        if latest is None:
            return True
        return (
            latest.license_version != product["license_version"]
            or latest.eula_version != product["eula_version"]
            or latest.matrix_hash != matrix_hash(product)
        )

    def accept(self, product: dict[str, Any], user: str = "local") -> Acceptance:
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO acceptances(product, license_version, eula_version, matrix_hash, user) VALUES (?,?,?,?,?)",
                (product["id"], product["license_version"], product["eula_version"], matrix_hash(product), user),
            )
            row = conn.execute("SELECT * FROM acceptances WHERE id=?", (cursor.lastrowid,)).fetchone()
        return Acceptance(**{k: row[k] for k in row.keys() if k != "id"})  # noqa: SIM118

    def history(self, product: str) -> list[Acceptance]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM acceptances WHERE product=? ORDER BY id DESC", (product,)).fetchall()
        return [Acceptance(**{k: row[k] for k in row.keys() if k != "id"}) for row in rows]  # noqa: SIM118


def load_product(repo_root: Path) -> tuple[dict[str, Any], str]:
    payload = json.loads((repo_root / "LICENSES" / "model-licenses.json").read_text(encoding="utf-8"))
    return payload["product"], payload["matrix_version"]


def _payload(record: Acceptance | None) -> dict[str, Any] | None:
    return asdict(record) if record else None


def register_license_routes(app, repo_root: Path, data_dir: Path) -> None:
    router = APIRouter()

    try:
        product, matrix_version = load_product(repo_root)
        store = LicenseStore(data_dir)
    except (OSError, KeyError, ValueError):
        product, matrix_version, store = None, None, None

    @router.get("/api/license/status")
    def license_status():
        if product is None or store is None:
            return {"available": False, "reason": "LICENSES 未安装"}
        return {
            "available": True,
            "product": product,
            "matrix_version": matrix_version,
            "needs_acceptance": store.needs_acceptance(product),
            "latest": _payload(store.latest(product["id"])),
        }

    @router.get("/api/license/history")
    def license_history():
        if product is None or store is None:
            return {"available": False, "history": []}
        return {"available": True, "history": [_payload(r) for r in store.history(product["id"])]}

    @router.post("/api/license/accept")
    def license_accept(body: dict = Body(default={})):
        if product is None or store is None:
            return {"ok": False, "error": "LICENSES 未安装"}
        record = store.accept(product, user=str(body.get("user") or "local"))
        return {"ok": True, "acceptance": _payload(record)}

    @router.get("/license", response_class=HTMLResponse)
    def license_page():
        if product is None:
            return HTMLResponse("<h1>许可文件未安装</h1>", status_code=503)
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>TTSMultiModel 许可</title>"
            "<h1>TTSMultiModel 许可</h1>"
            f"<p>许可版本 {product['license_version']} / EULA {product['eula_version']}</p>"
            "<p>完整许可文件见安装目录 LICENSES/。</p>"
        )

    app.include_router(router)
