"""Unit tests for nordvpn.py invitation management: _parse_invitations, list_invitations, send_invitation, revoke_invitation, accept_invitation, deny_invitation."""

from unittest.mock import patch

import pytest

import nordvpn

ALL_DENIED = [
    "--allow-incoming-traffic=false",
    "--allow-traffic-routing=false",
    "--allow-local-network-access=false",
    "--allow-peer-send-files=false",
]
ALL_GRANTED = [flag.replace("=false", "=true") for flag in ALL_DENIED]
EVERY_PERMISSION = {"incoming": True, "routing": True, "local": True, "fileshare": True}

# What `nordvpn meshnet inv list` prints (cli/cli_mesh_invite.go in nordvpn-linux).
CLI_OUTPUT = """\
Sent Invites:
Email: outgoing@example.com
Email: second@example.com

Received Invites:
Email: incoming@example.com (linux)
Email: no-os@example.com \n"""


# ---------------------------------------------------------------------------
# _parse_invitations
# ---------------------------------------------------------------------------

class TestParseInvitations:
    def test_empty_output(self):
        assert nordvpn._parse_invitations("") == {"sent": [], "received": []}

    def test_cli_output(self):
        result = nordvpn._parse_invitations(CLI_OUTPUT)
        assert result["sent"] == ["outgoing@example.com", "second@example.com"]
        assert result["received"] == ["incoming@example.com", "no-os@example.com"]

    def test_no_invites_placeholder_is_not_an_invitation(self):
        raw = "Sent Invites:\n[no invites]\n\nReceived Invites:\n[no invites]\n"
        assert nordvpn._parse_invitations(raw) == {"sent": [], "received": []}

    def test_only_received(self):
        raw = "Sent Invites:\n[no invites]\n\nReceived Invites:\nEmail: sender@example.com (android)\n"
        result = nordvpn._parse_invitations(raw)
        assert result == {"sent": [], "received": ["sender@example.com"]}

    def test_colour_codes_are_ignored(self):
        raw = "\x1b[1mSent Invites:\x1b[0m\n\x1b[33mEmail\x1b[0m: \x1b[33muser@example.com\x1b[0m\n"
        assert nordvpn._parse_invitations(raw)["sent"] == ["user@example.com"]

    def test_older_header_and_bare_email_lines(self):
        raw = "Sent Invitations:\n--------------\nuser@example.com\n\nReceived Invitations:\nsender@example.com\n"
        result = nordvpn._parse_invitations(raw)
        assert result == {"sent": ["user@example.com"], "received": ["sender@example.com"]}

    def test_lines_before_the_first_header_are_ignored(self):
        raw = "New feature - contact support@example.com\nSent Invites:\nEmail: user@example.com\n"
        assert nordvpn._parse_invitations(raw)["sent"] == ["user@example.com"]

    def test_lines_without_an_email_are_ignored(self):
        raw = "Received Invites:\nEmail: sender@example.com (linux)\nExpires in: 3 days\n"
        assert nordvpn._parse_invitations(raw)["received"] == ["sender@example.com"]


# ---------------------------------------------------------------------------
# list_invitations
# ---------------------------------------------------------------------------

class TestListInvitations:
    def test_returns_empty_on_error(self):
        with patch("nordvpn._run", return_value=(1, "", "error")):
            result = nordvpn.list_invitations()
        assert result == {"sent": [], "received": []}

    def test_parses_cli_output(self):
        with patch("nordvpn._run", return_value=(0, CLI_OUTPUT.strip(), "")):
            result = nordvpn.list_invitations()
        assert result["received"] == ["incoming@example.com", "no-os@example.com"]


# ---------------------------------------------------------------------------
# send_invitation / accept_invitation
# ---------------------------------------------------------------------------

@pytest.fixture(params=[("send", nordvpn.send_invitation), ("accept", nordvpn.accept_invitation)], ids=["send", "accept"])
def invitation_action(request):
    """Sending and accepting take the same permissions, so they share these tests."""
    return request.param


def _command(action, permissions):
    with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
        action("user@example.com", permissions=permissions)
    return mock_run.call_args[0][0]


class TestInvitationPermissions:
    def test_command_and_email(self, invitation_action):
        subcommand, action = invitation_action
        command = _command(action, {})
        assert command[:4] == ["nordvpn", "meshnet", "inv", subcommand]
        assert command[-1] == "user@example.com"

    @pytest.mark.parametrize("permissions", [{}, None, {"incoming": False, "routing": False}])
    def test_nothing_granted_is_spelled_out(self, invitation_action, permissions):
        """A missing flag would make the CLI grant its own defaults."""
        assert _command(invitation_action[1], permissions)[4:-1] == ALL_DENIED

    def test_everything_granted(self, invitation_action):
        assert _command(invitation_action[1], EVERY_PERMISSION)[4:-1] == ALL_GRANTED

    @pytest.mark.parametrize("permission, flag", [
        ("incoming", "--allow-incoming-traffic"),
        ("routing", "--allow-traffic-routing"),
        ("local", "--allow-local-network-access"),
        ("fileshare", "--allow-peer-send-files"),
    ])
    def test_single_permission(self, invitation_action, permission, flag):
        flags = _command(invitation_action[1], {permission: True})[4:-1]
        assert f"{flag}=true" in flags
        assert sum(value.endswith("=false") for value in flags) == 3


class TestSendInvitation:
    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "", "")):
            ok, msg = nordvpn.send_invitation("user@example.com")
        assert ok is True
        assert "user@example.com" in msg

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "", "error")):
            assert nordvpn.send_invitation("user@example.com") == (False, "error")


class TestAcceptInvitation:
    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "Accepted.", "")):
            assert nordvpn.accept_invitation("sender@example.com") == (True, "Accepted.")

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "no invitation from 'sender@example.com' was found", "")):
            ok, msg = nordvpn.accept_invitation("sender@example.com")
        assert ok is False
        assert "no invitation" in msg


# ---------------------------------------------------------------------------
# revoke_invitation
# ---------------------------------------------------------------------------

class TestRevokeInvitation:
    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "Revoked.", "")):
            ok, _ = nordvpn.revoke_invitation("user@example.com")
        assert ok is True

    def test_command(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            nordvpn.revoke_invitation("user@example.com")
        assert mock_run.call_args[0][0] == ["nordvpn", "meshnet", "inv", "revoke", "user@example.com"]

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "", "Not found.")):
            ok, _ = nordvpn.revoke_invitation("user@example.com")
        assert ok is False


# ---------------------------------------------------------------------------
# deny_invitation
# ---------------------------------------------------------------------------

class TestDenyInvitation:
    def test_success(self):
        with patch("nordvpn._run", return_value=(0, "Denied.", "")):
            ok, _ = nordvpn.deny_invitation("sender@example.com")
        assert ok is True

    def test_command(self):
        with patch("nordvpn._run", return_value=(0, "", "")) as mock_run:
            nordvpn.deny_invitation("sender@example.com")
        assert mock_run.call_args[0][0] == ["nordvpn", "meshnet", "inv", "deny", "sender@example.com"]

    def test_failure(self):
        with patch("nordvpn._run", return_value=(1, "", "error")):
            ok, _ = nordvpn.deny_invitation("sender@example.com")
        assert ok is False
