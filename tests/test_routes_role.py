"""Unit tests for the role routes: GET /api/role, POST /api/role, and the role in GET /api/status."""

from unittest.mock import patch

import pytest

import app as flask_app
import role


@pytest.fixture
def client():
    flask_app.app.config["TESTING"] = True
    with flask_app.app.test_client() as c:
        yield c


class TestAPIGetRole:
    def test_no_role_chosen_yet(self, client):
        data = client.get("/api/role").get_json()
        assert data == {"role": None, "roles": ["host", "client"]}

    def test_returns_chosen_role(self, client):
        role.set_role("client")
        assert client.get("/api/role").get_json()["role"] == "client"


class TestAPISetRole:
    @pytest.mark.parametrize("chosen", ["host", "client"])
    def test_stores_the_role(self, client, chosen):
        resp = client.post("/api/role", json={"role": chosen})
        assert resp.status_code == 200
        assert resp.get_json()["success"] is True
        assert resp.get_json()["role"] == chosen
        assert role.get_role() == chosen

    def test_role_is_case_insensitive(self, client):
        client.post("/api/role", json={"role": " Client "})
        assert role.get_role() == "client"

    @pytest.mark.parametrize("body", [{"role": "admin"}, {"role": ""}, {"role": None}, {}])
    def test_rejects_unknown_role(self, client, body):
        resp = client.post("/api/role", json=body)
        assert resp.status_code == 400
        assert resp.get_json()["success"] is False
        assert role.get_role() is None

    def test_rejects_missing_body(self, client):
        resp = client.post("/api/role")
        assert resp.status_code == 400
        assert resp.get_json()["message"]

    def test_reports_storage_failure(self, client):
        with patch("role.set_role", side_effect=OSError("disk full")):
            resp = client.post("/api/role", json={"role": "host"})
        assert resp.status_code == 500
        assert "disk full" in resp.get_json()["message"]


class TestStatusIncludesRole:
    def _status(self, client):
        with patch("nordvpn.get_status", return_value={"installed": True, "logged_in": True}):
            return client.get("/api/status").get_json()

    def test_role_is_null_until_chosen(self, client):
        assert self._status(client)["role"] is None

    def test_role_follows_the_stored_choice(self, client):
        role.set_role("host")
        assert self._status(client)["role"] == "host"

    def test_status_fields_are_kept(self, client):
        assert self._status(client)["logged_in"] is True
