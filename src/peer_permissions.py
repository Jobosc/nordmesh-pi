"""Permissions this device grants to a Meshnet peer."""

import nordvpn

PERMISSIONS = [
    ("incoming", "Allow incoming traffic"),
    ("routing", "Allow traffic routing"),
    ("local", "Allow local network access"),
    ("fileshare", "Allow file sharing"),
    ("auto-accept", "Auto-accept file transfers"),
]

# Unlike the other permissions, the CLI switches auto-accept with enable/disable.
_GRANT_ACTIONS = {"auto-accept": "enable"}
_REVOKE_ACTIONS = {"auto-accept": "disable"}


def set_all_permissions(peer: str, perms: dict[str, bool]) -> list[tuple[str, bool, str]]:
    """Set multiple permissions at once. Returns list of (perm, success, message)."""
    results = []
    for perm, allow in perms.items():
        change = grant_permission if allow else revoke_permission
        ok, msg = change(peer, perm)
        results.append((perm, ok, msg))
    return results


def grant_permission(peer: str, perm: str) -> tuple[bool, str]:
    """Grant the peer one of: incoming, routing, local, fileshare, auto-accept."""
    return _change_permission(peer, perm, _GRANT_ACTIONS.get(perm, "allow"))


def revoke_permission(peer: str, perm: str) -> tuple[bool, str]:
    """Take one of the permissions away from the peer again."""
    return _change_permission(peer, perm, _REVOKE_ACTIONS.get(perm, "deny"))


def _change_permission(peer: str, perm: str, action: str) -> tuple[bool, str]:
    code, out, err = nordvpn._run(["nordvpn", "meshnet", "peer", perm, action, peer])
    return code == 0, out or err
