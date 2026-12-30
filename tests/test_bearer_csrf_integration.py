"""P0-1：Bearer Token 与 Double-Submit CSRF 双轨解耦的 HTTP 层回归。

按 app_server.create_app 的真实中间件顺序（CSRF 内、APIAuth 外）装配最小应用，
锁住「浏览器走 CSRF、脚本/SDK 走 Bearer」两条路径互不干扰：
  - 合法 Bearer 的 POST 无需 CSRF Cookie/Header 即可到达 handler；
  - 非法/缺失 Bearer 仍被 401 拒绝；
  - 未启用 Bearer 的浏览器写请求仍受 CSRF 403 保护，带合法 CSRF 头放行。
"""

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

_APP_DIR = str(Path(__file__).resolve().parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from app.integrated_app.auth import APIAuthMiddleware  # noqa: E402
from app.integrated_app.middleware.csrf import CSRFMiddleware  # noqa: E402


def _build_client(auth_enabled: bool) -> TestClient:
    app = FastAPI()
    # 与 create_app 一致：先注册 CSRF（内层），再注册 APIAuth（外层）
    app.add_middleware(CSRFMiddleware, secret_key="test-csrf-hmac-key")
    app.add_middleware(APIAuthMiddleware, enabled=auth_enabled, token="test-bearer-token")

    @app.post("/api/generate/demo")
    async def demo():
        return {"status": "ok"}

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client():
    """启用 Bearer 的程序化客户端。"""
    return _build_client(auth_enabled=True)


@pytest.fixture
def browser_client():
    """本地 WebUI 形态（api_auth 关闭），仅 CSRF 防护。"""
    return _build_client(auth_enabled=False)


def test_bearer_post_bypasses_csrf(client):
    resp = client.post("/api/generate/demo", headers={"Authorization": "Bearer test-bearer-token"})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ok"}


def test_bearer_post_ignores_invalid_csrf_header(client):
    resp = client.post(
        "/api/generate/demo",
        headers={"Authorization": "Bearer test-bearer-token", "X-CSRF-Token": "garbage"},
    )
    assert resp.status_code == 200, resp.text


def test_wrong_bearer_still_401(client):
    resp = client.post(
        "/api/generate/demo",
        headers={"Authorization": "Bearer wrong-token", "X-CSRF-Token": "anything"},
    )
    assert resp.status_code == 401, resp.text


def test_browser_post_without_csrf_still_403(browser_client):
    # 浏览器路径：GET 拿 CSRF Cookie，但不带 X-CSRF-Token
    browser_client.get("/")
    resp = browser_client.post("/api/generate/demo")
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "CSRF_MISSING"


def test_browser_post_with_csrf_still_allowed(browser_client):
    browser_client.get("/")
    token = browser_client.cookies.get("csrf_token")
    assert token
    resp = browser_client.post("/api/generate/demo", headers={"X-CSRF-Token": token})
    assert resp.status_code == 200, resp.text
