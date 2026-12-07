"""FAM-09：TTS-MultiModel 许可状态/接受/历史契约。"""

from __future__ import annotations

from pathlib import Path

from app.integrated_app.family_licensing import register_license_routes
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]


def _client(tmp_path):
    app = FastAPI()
    register_license_routes(app, REPO_ROOT, tmp_path / "licenses")
    return TestClient(app, base_url="http://127.0.0.1")


def test_license_status_requires_first_acceptance(tmp_path):
    status = _client(tmp_path).get("/api/license/status").json()
    assert status["available"] is True
    assert status["product"]["id"] == "tts-multimodel"
    assert status["needs_acceptance"] is True


def test_accept_and_history_are_queryable(tmp_path):
    client = _client(tmp_path)
    accepted = client.post("/api/license/accept", json={"user": "tester"})
    assert accepted.status_code == 200
    assert accepted.json()["acceptance"]["user"] == "tester"
    assert client.get("/api/license/status").json()["needs_acceptance"] is False
    assert len(client.get("/api/license/history").json()["history"]) == 1
