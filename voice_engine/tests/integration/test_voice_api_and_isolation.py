"""FastAPI integration tests for Voice Engine endpoints, auth, and cross-tenant isolation."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

_BACKEND_DIR = str(Path(__file__).resolve().parents[3] / "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.permissions import get_platform_admin
from app.main import app


class _InMemoryTable:
    def __init__(self, rows: list[dict]):
        self._rows = rows
        self._filters: list[tuple[str, str]] = []
        self._op = "select"
        self._payload: dict | None = None
        self._single = False

    def select(self, *args, **kwargs):
        self._op = "select"
        return self

    def insert(self, payload: dict):
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict):
        self._op = "update"
        self._payload = payload
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, col: str, val):
        self._filters.append((col, str(val)))
        return self

    def order(self, *args, **kwargs):
        return self

    def range(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def single(self):
        self._single = True
        return self

    def execute(self):
        res = MagicMock()
        if self._op == "insert":
            row = {"id": str(uuid4()), **(self._payload or {})}
            self._rows.append(row)
            res.data = [row]
            return res

        matched = [
            r for r in self._rows
            if all(str(r.get(k)) == v for k, v in self._filters)
        ]
        if self._op == "update":
            for r in matched:
                r.update(self._payload or {})
            res.data = matched
            return res
        if self._op == "delete":
            for r in matched:
                self._rows.remove(r)
            res.data = matched
            return res

        res.data = matched[0] if self._single and matched else (None if self._single else matched)
        return res


class _InMemoryDB:
    def __init__(self):
        self._tables: dict[str, list[dict]] = {
            "voice_platform_controls": [{"id": 1, "global_outbound_kill_switch": False}],
        }

    def table(self, name: str):
        return _InMemoryTable(self._tables.setdefault(name, []))


def test_cross_tenant_isolation_and_auth_enforcement():
    org_a = str(uuid4())
    org_b = str(uuid4())
    db = _InMemoryDB()

    # 1. Unauthenticated request must fail with 401
    client = TestClient(app)
    resp_unauth = client.get("/api/v1/voice/agents")
    assert resp_unauth.status_code == 401

    # 2. Company A creates an agent
    user_a = AuthenticatedUser(user_id=str(uuid4()), organization_id=org_a, role="OWNER", email="a@companya.com")
    app.dependency_overrides[get_current_user] = lambda: user_a

    try:
        with patch("app.api.v1.voice.get_admin_client", return_value=db):
            create_resp = client.post("/api/v1/voice/agents", json={
                "name": "Company A SDR",
                "identity_config": {"agent_name": "Aarav", "company_identity": "Company A"},
            })
            assert create_resp.status_code == 201
            agent_id = create_resp.json()["agent"]["id"]

            pub_resp = client.post(f"/api/v1/voice/agents/{agent_id}/publish")
            assert pub_resp.status_code == 200
            assert pub_resp.json()["agent"]["status"] == "ACTIVE"

            # Company B tries to access Company A's agent -> MUST FAIL (404)
            user_b = AuthenticatedUser(user_id=str(uuid4()), organization_id=org_b, role="OWNER", email="b@companyb.com")
            app.dependency_overrides[get_current_user] = lambda: user_b

            list_b = client.get("/api/v1/voice/agents")
            assert list_b.status_code == 200
            assert list_b.json()["items"] == []

            get_b = client.get(f"/api/v1/voice/agents/{agent_id}")
            assert get_b.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_admin_voice_requires_platform_admin_and_kill_switch():
    db = _InMemoryDB()
    client = TestClient(app)

    # Customer cannot access /api/v1/admin/voice/overview
    resp_denied = client.get("/api/v1/admin/voice/overview")
    assert resp_denied.status_code in (401, 403)

    app.dependency_overrides[get_platform_admin] = lambda: MagicMock(user_id=str(uuid4()))
    try:
        with patch("app.api.v1.voice_admin.get_admin_client", return_value=db):
            r1 = client.post("/api/v1/admin/voice/kill-switch", json={"engaged": True, "reason": "Audit drill"})
            assert r1.status_code == 200
            assert r1.json()["global_outbound_kill_switch"] is True

            r2 = client.get("/api/v1/admin/voice/overview")
            assert r2.status_code == 200
            assert r2.json()["global_kill_switch"]["engaged"] is True
    finally:
        app.dependency_overrides.clear()


def test_webhook_signature_validation():
    client = TestClient(app)
    bad = client.post("/api/v1/voice/webhooks/sandbox", headers={"x-sandbox-signature": "wrong"})
    assert bad.status_code == 401

    good = client.post("/api/v1/voice/webhooks/sandbox", headers={"x-sandbox-signature": "sandbox-valid-signature"})
    assert good.status_code == 200
    assert good.json()["received"] is True
