"""Integration tests: the web API driven end to end against a fake NordVPN CLI.

Nothing is mocked here. Every request runs the real command line through
tests/fake_nordvpn/nordvpn, which prints the real CLI's output formats and
rejects flags the real CLI does not know.
"""

import json
import os

import pytest

import app as flask_app

FAKE_CLI_DIR = os.path.join(os.path.dirname(__file__), "fake_nordvpn")
NO_PERMISSIONS = {"incoming": False, "routing": False, "local": False, "fileshare": False}


def _peer(hostname, ip, **allows):
    return {"hostname": hostname, "ip": ip, "status": "connected", "external": True, "permissions": allows}


INITIAL_STATE = {
    "meshnet": True,
    "self": {"hostname": "me-alps.nord", "ip": "100.64.0.1", "nickname": ""},
    "sent": [],
    "received": [{"email": "friend@example.com", "os": "linux"}],
    "peers": [
        _peer("exit-everest.nord", "100.64.0.2", allows_routing=True),
        _peer("locked-atlas.nord", "100.64.0.3", allows_routing=False),
    ],
    "connected_to": None,
}


@pytest.fixture
def cli_state(tmp_path, monkeypatch):
    """Put the fake CLI first on PATH; return a function that reads its state."""
    state_file = tmp_path / "nordvpn-state.json"
    state_file.write_text(json.dumps(INITIAL_STATE))
    monkeypatch.setenv("FAKE_NORDVPN_STATE", str(state_file))
    monkeypatch.setenv("PATH", FAKE_CLI_DIR + os.pathsep + os.environ["PATH"])
    return lambda: json.loads(state_file.read_text())


@pytest.fixture
def client(cli_state):
    flask_app.app.config["TESTING"] = True
    with flask_app.app.test_client() as c:
        yield c


def _peers(client):
    return {peer["hostname"]: peer for peer in client.get("/api/peers").get_json()}


class TestSetup:
    def test_status_before_a_role_is_chosen(self, client):
        status = client.get("/api/status").get_json()
        assert status["installed"] is True
        assert status["logged_in"] is True
        assert status["meshnet_enabled"] is True
        assert status["role"] is None

    def test_chosen_role_shows_up_in_status(self, client):
        client.post("/api/role", json={"role": "client"})
        assert client.get("/api/status").get_json()["role"] == "client"

    def test_health_is_ok(self, client):
        assert client.get("/api/health").get_json()["state"] == "ok"

    def test_meshnet_can_be_turned_off_and_on(self, client):
        client.post("/api/meshnet/disable")
        assert client.get("/api/status").get_json()["meshnet_enabled"] is False
        client.post("/api/meshnet/enable")
        assert client.get("/api/status").get_json()["meshnet_enabled"] is True


class TestClientAcceptsInvitation:
    def test_received_invitation_is_listed(self, client):
        assert client.get("/api/invitations").get_json() == {"sent": [], "received": ["friend@example.com"]}

    def test_accepting_adds_the_inviter_as_peer(self, client):
        body = {"email": "friend@example.com", "permissions": {**NO_PERMISSIONS, "incoming": True}}
        assert client.post("/api/invitations/accept", json=body).get_json()["success"] is True
        assert client.get("/api/invitations").get_json()["received"] == []
        assert "friend-everest.nord" in _peers(client)

    def test_only_the_selected_permissions_are_granted(self, client):
        body = {"email": "friend@example.com", "permissions": {**NO_PERMISSIONS, "fileshare": True}}
        client.post("/api/invitations/accept", json=body)
        granted = _peers(client)["friend-everest.nord"]["permissions"]
        assert granted["fileshare"] is True
        assert (granted["incoming"], granted["routing"], granted["local_network"]) == (False, False, False)

    def test_local_network_permission_is_accepted_by_the_cli(self, client):
        body = {"email": "friend@example.com", "permissions": {**NO_PERMISSIONS, "local": True}}
        assert client.post("/api/invitations/accept", json=body).get_json()["success"] is True
        assert _peers(client)["friend-everest.nord"]["permissions"]["local_network"] is True

    def test_accepting_an_unknown_invitation_fails(self, client):
        result = client.post("/api/invitations/accept", json={"email": "nobody@example.com", "permissions": {}}).get_json()
        assert result["success"] is False
        assert "no invitation" in result["message"]

    def test_denying_removes_the_invitation(self, client):
        assert client.post("/api/invitations/deny", json={"email": "friend@example.com"}).get_json()["success"] is True
        assert client.get("/api/invitations").get_json()["received"] == []
        assert "friend-everest.nord" not in _peers(client)


class TestClientRoutesTraffic:
    def test_not_routed_at_first(self, client):
        assert client.get("/api/routing").get_json()["connected"] is False

    def test_peer_list_tells_who_allows_routing(self, client):
        peers = _peers(client)
        assert peers["exit-everest.nord"]["permissions"]["allows_routing"] is True
        assert peers["locked-atlas.nord"]["permissions"]["allows_routing"] is False

    def test_route_through_a_peer_and_stop(self, client):
        assert client.post("/api/peers/exit-everest.nord/connect").get_json()["success"] is True
        routing = client.get("/api/routing").get_json()
        assert (routing["connected"], routing["hostname"], routing["ip"]) == (True, "exit-everest.nord", "100.64.0.2")
        assert client.post("/api/routing/disconnect").get_json()["success"] is True
        assert client.get("/api/routing").get_json()["connected"] is False

    def test_peer_that_forbids_routing_is_refused(self, client):
        result = client.post("/api/peers/locked-atlas.nord/connect").get_json()
        assert result["success"] is False
        assert "does not allow traffic routing" in result["message"]
        assert client.get("/api/routing").get_json()["connected"] is False


class TestDeviceAndPeerSettings:
    def test_this_device_is_marked_in_the_peer_list(self, client):
        assert _peers(client)["me-alps.nord"]["is_self"] is True

    def test_device_nickname_can_be_set_and_removed(self, client):
        client.post("/api/device/nickname", json={"nickname": "living-room"})
        assert _peers(client)["me-alps.nord"]["nickname"] == "living-room"
        client.post("/api/device/nickname", json={"nickname": ""})
        assert "nickname" not in _peers(client)["me-alps.nord"]

    def test_peer_permission_can_be_toggled(self, client):
        result = client.post("/api/peers/exit-everest.nord/permissions", json={"local": True}).get_json()
        assert result[0]["success"] is True
        assert _peers(client)["exit-everest.nord"]["permissions"]["local_network"] is True

    def test_auto_accept_can_be_switched_on_and_off(self, client):
        url = "/api/peers/exit-everest.nord/permissions"
        assert client.post(url, json={"auto-accept": True}).get_json()[0]["success"] is True
        assert _peers(client)["exit-everest.nord"]["permissions"]["auto_accept"] is True
        assert client.post(url, json={"auto-accept": False}).get_json()[0]["success"] is True
        assert _peers(client)["exit-everest.nord"]["permissions"]["auto_accept"] is False

    def test_peer_can_be_nicknamed_and_removed(self, client):
        client.post("/api/peers/exit-everest.nord/nickname", json={"nickname": "gateway"})
        assert _peers(client)["exit-everest.nord"]["nickname"] == "gateway"
        client.post("/api/peers/exit-everest.nord/remove")
        assert "exit-everest.nord" not in _peers(client)


class TestHostInvites:
    def test_sent_invitation_is_listed_and_can_be_revoked(self, client):
        body = {"email": "guest@example.com", "permissions": NO_PERMISSIONS}
        assert client.post("/api/invitations/send", json=body).get_json()["success"] is True
        assert client.get("/api/invitations").get_json()["sent"] == ["guest@example.com"]
        client.post("/api/invitations/revoke", json={"email": "guest@example.com"})
        assert client.get("/api/invitations").get_json()["sent"] == []

    def test_invitation_carries_exactly_the_selected_permissions(self, client, cli_state):
        body = {"email": "guest@example.com", "permissions": {**NO_PERMISSIONS, "routing": True, "local": True}}
        client.post("/api/invitations/send", json=body)
        expected = {"incoming": False, "routing": True, "local_network": True, "fileshare": False}
        assert cli_state()["sent_permissions"] == expected

    def test_sending_twice_reports_the_cli_error(self, client):
        body = {"email": "guest@example.com", "permissions": NO_PERMISSIONS}
        client.post("/api/invitations/send", json=body)
        result = client.post("/api/invitations/send", json=body).get_json()
        assert result["success"] is False
        assert "already exists" in result["message"]
