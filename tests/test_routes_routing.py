"""Unit tests for the client routes: GET /api/routing, POST /api/peers/<peer>/connect, POST /api/routing/disconnect, POST /api/device/nickname."""

from unittest.mock import patch

import pytest

import app as flask_app


@pytest.fixture
def client():
    flask_app.app.config["TESTING"] = True
    with flask_app.app.test_client() as c:
        yield c


class TestAPIRoutingStatus:
    def test_returns_routing_status(self, client):
        status = {"available": True, "connected": True, "state": "Connected", "hostname": "exit.nord", "ip": "100.64.0.2"}
        with patch("routing.routing_status", return_value=status):
            assert client.get("/api/routing").get_json() == status


class TestAPIConnectToPeer:
    def test_success(self, client):
        with patch("routing.connect_to_peer", return_value=(True, "Connected.")):
            data = client.post("/api/peers/exit.nord/connect").get_json()
        assert data == {"success": True, "message": "Connected."}

    def test_peer_forwarded(self, client):
        with patch("routing.connect_to_peer", return_value=(True, "ok")) as mock_fn:
            client.post("/api/peers/exit.nord/connect")
        mock_fn.assert_called_once_with("exit.nord")

    def test_failure(self, client):
        with patch("routing.connect_to_peer", return_value=(False, "Peer does not allow routing.")):
            data = client.post("/api/peers/exit.nord/connect").get_json()
        assert data == {"success": False, "message": "Peer does not allow routing."}

    def test_get_is_not_allowed(self, client):
        assert client.get("/api/peers/exit.nord/connect").status_code == 405


class TestAPIDisconnect:
    def test_success(self, client):
        with patch("routing.disconnect", return_value=(True, "Disconnected.")):
            data = client.post("/api/routing/disconnect").get_json()
        assert data == {"success": True, "message": "Disconnected."}

    def test_failure(self, client):
        with patch("routing.disconnect", return_value=(False, "error")):
            assert client.post("/api/routing/disconnect").get_json()["success"] is False


class TestAPISetDeviceNickname:
    def _post(self, client, **kwargs):
        with patch("routing.set_device_nickname", return_value=(True, "ok")) as mock_fn:
            resp = client.post("/api/device/nickname", **kwargs)
        return resp, mock_fn

    def test_nickname_forwarded(self, client):
        resp, mock_fn = self._post(client, json={"nickname": "living-room"})
        assert resp.get_json()["success"] is True
        mock_fn.assert_called_once_with("living-room")

    def test_nickname_is_trimmed(self, client):
        _, mock_fn = self._post(client, json={"nickname": "  pi  "})
        mock_fn.assert_called_once_with("pi")

    @pytest.mark.parametrize("body", [{"nickname": ""}, {"nickname": None}, {}])
    def test_missing_nickname_removes_it(self, client, body):
        _, mock_fn = self._post(client, json=body)
        mock_fn.assert_called_once_with("")

    def test_missing_body_removes_it(self, client):
        _, mock_fn = self._post(client)
        mock_fn.assert_called_once_with("")

    def test_failure(self, client):
        with patch("routing.set_device_nickname", return_value=(False, "Nickname is invalid.")):
            data = client.post("/api/device/nickname", json={"nickname": "bad name"}).get_json()
        assert data == {"success": False, "message": "Nickname is invalid."}
