"""Remember whether this device acts as a Meshnet host or a Meshnet client.

A host runs the Meshnet: it invites other people's devices and watches who
connects. A client joins someone else's Meshnet: it accepts invitations and
can route its traffic through a peer. The role only decides which parts of
the UI are shown, and is stored next to the connection log so it survives
restarts and updates.
"""

import json
import logging
import os

import connection_log

log = logging.getLogger(__name__)

HOST = "host"
CLIENT = "client"
ROLES = (HOST, CLIENT)


def role_path() -> str:
    return os.path.join(connection_log.data_dir(), "role.json")


def get_role() -> str | None:
    """Return the chosen role, or None while the user has not picked one."""
    stored = _read_stored()
    role = stored.get("role") if isinstance(stored, dict) else None
    return role if role in ROLES else None


def _read_stored():
    try:
        with open(role_path()) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("Ignoring unreadable role file: %s", exc)
        return None


def set_role(role: str) -> None:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}. Choose one of: {', '.join(ROLES)}.")
    path = role_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump({"role": role}, f)
    os.replace(tmp, path)  # atomic, so readers never see a half-written file
