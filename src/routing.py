"""Meshnet features a client device uses: exit nodes and its own nickname.

Routing sends all of this device's internet traffic through a Meshnet peer
that has allowed traffic routing — NordVPN treats that peer as a VPN server.
"""

import nordvpn

_UNKNOWN = {"available": False, "connected": False, "state": "Unknown", "hostname": "", "ip": ""}


def connect_to_peer(peer: str) -> tuple[bool, str]:
    """Route this device's traffic through a peer."""
    code, out, err = nordvpn._run(["nordvpn", "meshnet", "peer", "connect", peer], timeout=60)
    return code == 0, _message(out, err)


def disconnect() -> tuple[bool, str]:
    """Stop routing traffic through a peer (or a VPN server)."""
    code, out, err = nordvpn._run(["nordvpn", "disconnect"], timeout=60)
    return code == 0, _message(out, err)


def routing_status() -> dict:
    """Report where this device's traffic currently goes."""
    code, out, _ = nordvpn._run(["nordvpn", "status"], timeout=10)
    if code != 0:
        return dict(_UNKNOWN)
    fields = _status_fields(out)
    state = fields.get("status", "Disconnected")
    return {
        "available": True,
        "connected": state.lower() == "connected",
        "state": state,
        "hostname": fields.get("hostname", ""),
        "ip": fields.get("ip", ""),
    }


def _status_fields(raw: str) -> dict[str, str]:
    """Turn the "Key: value" lines of `nordvpn status` into a dict."""
    fields = {}
    for line in nordvpn._strip_ansi(raw).splitlines():
        # The CLI may redraw a spinner with carriage returns before the text.
        key, separator, value = line.rsplit("\r", 1)[-1].partition(":")
        if separator:
            fields[key.strip().lower()] = value.strip()
    return fields


def set_device_nickname(nickname: str) -> tuple[bool, str]:
    """Set this device's own Meshnet nickname, or remove it when empty."""
    if nickname:
        command = ["nordvpn", "meshnet", "set", "nickname", nickname]
    else:
        command = ["nordvpn", "meshnet", "remove", "nickname"]
    code, out, err = nordvpn._run(command)
    return code == 0, _message(out, err)


def _message(out: str, err: str) -> str:
    return nordvpn._strip_ansi(out or err).strip()
