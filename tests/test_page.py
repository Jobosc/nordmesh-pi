"""Tests for the rendered page: the role chooser and the role-specific parts of the dashboard."""

import re
from unittest.mock import patch

import pytest

import app as flask_app


@pytest.fixture
def html():
    flask_app.app.config["TESTING"] = True
    with flask_app.app.test_client() as client, \
         patch("nordvpn.get_status", return_value={"installed": False}):
        return client.get("/").get_data(as_text=True)


def _opening_tag(html, marker):
    """Return the opening tag that contains the marker text."""
    return re.search(r"<[^<>]*" + re.escape(marker) + r"[^<>]*>", html).group(0)


class TestRoleChooser:
    def test_role_view_is_registered(self, html):
        views = re.search(r"const VIEWS = \[(.*?)\];", html).group(1)
        assert "'viewRole'" in views
        assert 'id="viewRole"' in html

    @pytest.mark.parametrize("role", ["host", "client"])
    def test_offers_each_role(self, html, role):
        assert f'data-role="{role}" onclick="chooseRole(\'{role}\')"' in html

    def test_role_can_be_changed_from_the_menu(self, html):
        assert 'onclick="openRoleChooser()"' in html


class TestRoleSpecificDashboard:
    @pytest.mark.parametrize("tab", ["invite", "connections"])
    def test_host_only_tabs(self, html, tab):
        assert 'data-roles="host"' in _opening_tag(html, f'data-tab="{tab}"')

    @pytest.mark.parametrize("tab", ["peers", "invitations"])
    def test_tabs_for_both_roles(self, html, tab):
        assert "data-roles" not in _opening_tag(html, f'data-tab="{tab}"')

    def test_received_invitations_are_shown_to_both_roles(self, html):
        card = html[:html.index('id="receivedInvitations"')].rsplit('<div class="card"', 1)[1]
        assert "data-roles" not in card.split(">", 1)[0]

    def test_traffic_routing_is_client_only(self, html):
        card = html[:html.index('id="routingStatus"')].rsplit('<div class="card"', 1)[1]
        assert 'data-roles="client"' in card.split(">", 1)[0]

    def test_every_scoped_element_names_a_known_role(self, html):
        scopes = re.findall(r'data-roles="([^"]*)"', html)
        assert scopes
        assert all(role in ("host", "client") for scope in scopes for role in scope.split())


class TestInvitationDefaults:
    def test_preselected_permissions_match_the_script(self, html):
        """The send form and the accept toggles must start from the same defaults."""
        defaults = re.search(r"const DEFAULT_INVITATION_PERMS = \[(.*?)\];", html).group(1)
        form = html[html.index('id="invPerms"'):html.index('id="tabInvitations"')]
        active = re.findall(r'class="perm-toggle active" data-perm="(\w+)"', form)
        assert active == re.findall(r"'(\w+)'", defaults)
