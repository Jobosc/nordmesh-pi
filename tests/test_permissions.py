"""Unit tests for peer_permissions.py: granting and revoking what a peer may do."""

from unittest.mock import patch

import pytest

import peer_permissions

GRANTING = ["incoming", "routing", "local", "fileshare"]


def _command(change, perm):
    with patch("nordvpn._run", return_value=(0, "ok", "")) as mock_run:
        change("peer.nord", perm)
    return mock_run.call_args[0][0]


class TestGrantAndRevoke:
    @pytest.mark.parametrize("perm", GRANTING)
    def test_grant_uses_allow(self, perm):
        command = _command(peer_permissions.grant_permission, perm)
        assert command == ["nordvpn", "meshnet", "peer", perm, "allow", "peer.nord"]

    @pytest.mark.parametrize("perm", GRANTING)
    def test_revoke_uses_deny(self, perm):
        command = _command(peer_permissions.revoke_permission, perm)
        assert command == ["nordvpn", "meshnet", "peer", perm, "deny", "peer.nord"]

    def test_auto_accept_is_granted_with_enable(self):
        command = _command(peer_permissions.grant_permission, "auto-accept")
        assert command == ["nordvpn", "meshnet", "peer", "auto-accept", "enable", "peer.nord"]

    def test_auto_accept_is_revoked_with_disable(self):
        command = _command(peer_permissions.revoke_permission, "auto-accept")
        assert command == ["nordvpn", "meshnet", "peer", "auto-accept", "disable", "peer.nord"]

    def test_success_returns_the_cli_output(self):
        with patch("nordvpn._run", return_value=(0, "done", "")):
            assert peer_permissions.grant_permission("peer.nord", "incoming") == (True, "done")

    def test_failure_returns_the_cli_error(self):
        with patch("nordvpn._run", return_value=(1, "", "error")):
            assert peer_permissions.revoke_permission("peer.nord", "incoming") == (False, "error")


class TestSetAllPermissions:
    def test_each_permission_gets_its_own_command(self):
        with patch("nordvpn._run", return_value=(0, "ok", "")) as mock_run:
            results = peer_permissions.set_all_permissions("peer.nord", {"incoming": True, "auto-accept": False})
        assert results == [("incoming", True, "ok"), ("auto-accept", True, "ok")]
        assert [call[0][0][3:5] for call in mock_run.call_args_list] == [["incoming", "allow"], ["auto-accept", "disable"]]

    def test_partial_failure(self):
        outcomes = [(0, "ok", ""), (1, "", "error")]
        with patch("nordvpn._run", side_effect=outcomes):
            results = peer_permissions.set_all_permissions("peer.nord", {"incoming": True, "routing": True})
        assert [ok for _, ok, _ in results] == [True, False]

    def test_empty_perms(self):
        with patch("nordvpn._run") as mock_run:
            assert peer_permissions.set_all_permissions("peer.nord", {}) == []
        mock_run.assert_not_called()
