"""Unit tests for routing.py: routing traffic through a peer and naming this device."""

from unittest.mock import patch

import routing


def _command(mock_run):
    return mock_run.call_args[0][0]


class TestConnectToPeer:
    def test_runs_peer_connect(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            routing.connect_to_peer("exit.nord")
        assert _command(mock_run) == ["nordvpn", "meshnet", "peer", "connect", "exit.nord"]

    def test_success_returns_cli_message(self):
        output = "You are connected to Meshnet exit node 'exit.nord'."
        with patch("nordvpn._run", return_value=(0, output, "")):
            assert routing.connect_to_peer("exit.nord") == (True, output)

    def test_failure_returns_cli_message(self):
        output = "Meshnet peer 'exit.nord' does not allow traffic routing."
        with patch("nordvpn._run", return_value=(1, output, "")):
            assert routing.connect_to_peer("exit.nord") == (False, output)

    def test_failure_message_falls_back_to_stderr(self):
        with patch("nordvpn._run", return_value=(1, "", "Command timed out")):
            assert routing.connect_to_peer("exit.nord") == (False, "Command timed out")

    def test_colour_codes_are_removed_from_the_message(self):
        with patch("nordvpn._run", return_value=(0, "\x1b[32mConnected.\x1b[0m", "")):
            assert routing.connect_to_peer("exit.nord") == (True, "Connected.")


class TestDisconnect:
    def test_runs_disconnect(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            routing.disconnect()
        assert _command(mock_run) == ["nordvpn", "disconnect"]

    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "You are disconnected from NordVPN.", "")):
            assert routing.disconnect() == (True, "You are disconnected from NordVPN.")

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "", "Cannot reach System Daemon.")):
            assert routing.disconnect() == (False, "Cannot reach System Daemon.")


class TestRoutingStatus:
    def _status(self, output, code=0):
        with patch("nordvpn._run", return_value=(code, output, "")):
            return routing.routing_status()

    def test_disconnected(self):
        status = self._status("Status: Disconnected")
        assert status == {"available": True, "connected": False, "state": "Disconnected", "hostname": "", "ip": ""}

    def test_connected_through_a_peer(self):
        status = self._status("Status: Connected\nHostname: exit.nord\nIP: 100.64.0.2\nUptime: 3 seconds")
        assert status["connected"] is True
        assert status["hostname"] == "exit.nord"
        assert status["ip"] == "100.64.0.2"

    def test_connecting_is_not_connected(self):
        status = self._status("Status: Connecting")
        assert status["connected"] is False
        assert status["state"] == "Connecting"

    def test_ignores_spinner_and_colour_codes(self):
        status = self._status("\r-\r  \r\x1b[1mStatus: Connected\x1b[0m\nHostname: exit.nord")
        assert status["connected"] is True
        assert status["hostname"] == "exit.nord"

    def test_missing_status_line_means_disconnected(self):
        assert self._status("")["connected"] is False

    def test_daemon_unreachable(self):
        status = self._status("Cannot reach System Daemon.", code=1)
        assert status == {"available": False, "connected": False, "state": "Unknown", "hostname": "", "ip": ""}

    def test_unknown_result_is_not_shared_between_calls(self):
        self._status("", code=1)["hostname"] = "changed"
        assert self._status("", code=1)["hostname"] == ""


class TestSetDeviceNickname:
    def test_sets_nickname(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            routing.set_device_nickname("living-room")
        assert _command(mock_run) == ["nordvpn", "meshnet", "set", "nickname", "living-room"]

    def test_empty_nickname_removes_it(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            routing.set_device_nickname("")
        assert _command(mock_run) == ["nordvpn", "meshnet", "remove", "nickname"]

    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "Nickname set.", "")):
            assert routing.set_device_nickname("pi") == (True, "Nickname set.")

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "Nickname is invalid.", "")):
            assert routing.set_device_nickname("bad name") == (False, "Nickname is invalid.")
