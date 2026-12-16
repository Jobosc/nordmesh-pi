"""Wrapper around the NordVPN CLI for Meshnet management."""

import subprocess
import shutil
import re
import os
import select
import time
import threading
import logging

log = logging.getLogger(__name__)


def _run(cmd: list[str], timeout: int = 30) -> tuple[int, str, str]:
    """Run a shell command and return (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        return 1, "", "Command timed out"
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"


def is_installed() -> bool:
    return shutil.which("nordvpn") is not None


def install_nordvpn() -> tuple[bool, str]:
    """Install NordVPN using the official installer script."""
    code, out, err = _run(
        ["bash", "-c", 'sh <(curl -sSf https://downloads.nordcdn.com/apps/linux/install.sh) --nordaccount'],
        timeout=120,
    )
    if code == 0:
        return True, "NordVPN installed successfully."
    return False, f"Installation failed: {err or out}"


_ANSI_RE = re.compile(r'\x1b\[[0-9;]*[mGKHF]')

def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub('', text)


def probe_daemon() -> tuple[bool, str, str]:
    """Check whether the nordvpn daemon answers.

    `nordvpn status` is the cheapest command that talks to the daemon, so its
    output doubles as the connection state. Returns
    (reachable, connection, error_message).
    """
    code, out, err = _run(["nordvpn", "status"], timeout=10)
    if code != 0:
        msg = _strip_ansi(err or out).strip()
        log.warning("probe_daemon: nordvpn status failed (rc=%d): %s", code, msg)
        return False, "", msg or "The NordVPN daemon did not respond."

    connection = "Disconnected"
    for line in out.splitlines():
        if line.lower().startswith("status:"):
            connection = line.split(":", 1)[1].strip()
    return True, connection, ""


def get_status() -> dict:
    """Get NordVPN connection and account status."""
    info = {
        "installed": is_installed(),
        "daemon_ok": False,
        "daemon_error": "",
        "logged_in": False,
        "meshnet_enabled": False,
        "connection": "Disconnected",
    }
    if not info["installed"]:
        info["daemon_error"] = "NordVPN is not installed."
        return info

    # Everything below needs the daemon — bail out early so the UI can tell
    # "daemon unreachable" apart from "not logged in".
    reachable, connection, daemon_error = probe_daemon()
    info["daemon_ok"] = reachable
    if not reachable:
        info["daemon_error"] = daemon_error
        return info
    info["connection"] = connection

    code, out, _ = _run(["nordvpn", "account"])
    if code == 0 and "not logged in" not in out.lower():
        info["logged_in"] = True
        for line in out.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                info[key.strip().lower().replace(" ", "_")] = val.strip()

    code, out, _ = _run(["nordvpn", "meshnet", "peer", "list"])
    if code == 0 and "meshnet is not enabled" not in out.lower():
        info["meshnet_enabled"] = True

    return info



def meshnet_health(status: dict | None = None) -> tuple[str, str]:
    """Reduce get_status() to one health state plus a readable reason.

    Checked in dependency order, so the reason names the first thing that is
    broken rather than everything downstream of it.
    """
    status = status if status is not None else get_status()
    if not status.get("installed"):
        return "not_installed", "NordVPN is not installed."
    if not status.get("daemon_ok"):
        return "daemon_unreachable", status.get("daemon_error") or "The NordVPN daemon is not responding."
    if not status.get("logged_in"):
        return "logged_out", "NordVPN is logged out."
    if not status.get("meshnet_enabled"):
        return "meshnet_off", "Meshnet is turned off."
    return "ok", "Meshnet is running."

def _needs_user_input(text: str) -> bool:
    """Return True if text looks like nordvpn is waiting for a y/n answer."""
    plain = _strip_ansi(text).lower()
    return any(k in plain for k in ['(y/n)', '(yes/no)', 'press "y"', "press 'y'", 'y/n)'])


def _extract_login_url(stdout: str) -> tuple[bool, str]:
    """Extract the auth URL from nordvpn login output."""
    login_match = re.search(r'(?:browser|open|link)[^\n]*?(https://[^\s]+)', stdout, re.IGNORECASE)
    if login_match:
        return True, login_match.group(1)
    for m in re.finditer(r'https://[^\s]+', stdout):
        if not any(x in m.group(0) for x in ('privacy', 'terms', 'legal')):
            return True, m.group(0)
    if "already logged in" in stdout.lower():
        return True, "Already logged in."
    return False, stdout.strip() or "Login failed: no URL received."


def login(user_input: str | None = None) -> tuple[bool, str]:
    """Initiate login. Returns a URL the user must open in a browser.

    First call (user_input=None): starts nordvpn login and reads output for
    up to 3 s.  If nordvpn is still running without a URL it is waiting for
    terminal input — the output so far is returned as
    (False, "NEEDS_INPUT:<output>") so the caller can surface it to the user.
    If a login URL appears before any blocking, it is returned directly.

    Follow-up call (user_input="y"/"n"/any string): the answer is sent to a
    fresh nordvpn login process via stdin and the URL is extracted from the
    combined output.
    """
    if user_input is not None:
        log.info("login: sending user input to nordvpn login prompt")
        try:
            proc = subprocess.Popen(
                ["nordvpn", "login"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except FileNotFoundError:
            log.error("login: nordvpn binary not found")
            return False, "Command not found: nordvpn"
        try:
            stdout, _ = proc.communicate(input=user_input + "\n", timeout=15)
        except subprocess.TimeoutExpired:
            log.warning("login: timed out after sending user input — killing process and draining output")
            proc.kill()
            stdout, _ = proc.communicate()
        ok, msg = _extract_login_url(stdout)
        if ok:
            log.info("login: URL extracted after user input: %s", msg)
        else:
            log.warning("login: no URL found after user input; output: %s", stdout.strip())
        return ok, msg

    # --- Detection run ---
    log.info("login: starting nordvpn login (detection run)")
    try:
        proc = subprocess.Popen(
            ["nordvpn", "login"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        )
    except FileNotFoundError:
        log.error("login: nordvpn binary not found")
        return False, "Command not found: nordvpn"

    output = ""
    deadline = time.time() + 8.0
    while time.time() < deadline:
        remaining = deadline - time.time()
        try:
            ready, _, _ = select.select([proc.stdout], [], [], min(remaining, 0.2))
        except (ValueError, OSError):
            break
        if ready:
            chunk = os.read(proc.stdout.fileno(), 4096)
            if chunk:
                output += chunk.decode("utf-8", errors="replace")
            else:
                break  # EOF — process exited on its own
        # Break early on a y/n prompt (full text read) or a real login URL.
        # Do NOT break on privacy/legal URLs — they appear inside the consent
        # prompt and would cause us to exit the loop before reading "(y/n)".
        if _needs_user_input(output):
            break
        url_m = re.search(r'https://[^\s]+', output)
        if url_m and not any(x in url_m.group(0) for x in ('privacy', 'terms', 'legal')):
            break

    log.info("login: detection done (rc=%s) needs_input=%s output=%r",
             proc.poll(), _needs_user_input(output), _strip_ansi(output)[:300])

    proc.poll()

    # Always check for a user-input prompt first — it takes priority over any
    # URLs found in the output (the consent text embeds a privacy-policy URL).
    if _needs_user_input(output):
        proc.kill()
        proc.communicate()
        log.info("login: consent prompt detected → NEEDS_INPUT")
        return False, "NEEDS_INPUT:" + _strip_ansi(output).strip()

    # Process exited cleanly (e.g. "already logged in" or error).
    if proc.returncode is not None:
        proc.communicate()
        log.info("login: process exited (rc=%d); extracting URL", proc.returncode)
        return _extract_login_url(output)

    # Real login URL present — process is blocking waiting for browser auth.
    if re.search(r'https://[^\s]+', output):
        ok, msg = _extract_login_url(output)
        log.info("login: login URL found, killing blocking process: %s", msg)
        proc.kill()
        proc.communicate()
        return ok, msg

    # Process still running, no URL, no prompt (shouldn't normally happen).
    log.warning("login: unknown state — killing process, output: %r", _strip_ansi(output)[:200])
    proc.kill()
    proc.communicate()
    return False, "NEEDS_INPUT:" + _strip_ansi(output).strip()


def login_with_token(token: str) -> tuple[bool, str]:
    """Login using an access token."""
    code, out, err = _run(["nordvpn", "login", "--token", token])
    combined = out + "\n" + err
    if code == 0 or "welcome" in combined.lower() or "already logged in" in combined.lower():
        return True, "Login successful."
    return False, combined


def logout() -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "logout"])
    return code == 0, out or err


def enable_lan_discovery() -> bool:
    """Let devices on the home network reach this machine.

    Meshnet's firewall drops incoming LAN connections unless LAN discovery is
    on, which makes the UI unreachable from Home Assistant and other devices.
    """
    code, out, err = _run(["nordvpn", "set", "lan-discovery", "on"])
    if code == 0 or "already" in (out + err).lower():
        return True
    log.warning("enable_lan_discovery: failed (rc=%d): %s", code, _strip_ansi(err or out).strip())
    return False


def enable_meshnet() -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "set", "meshnet", "on"])
    if code == 0 or "already enabled" in (out + err).lower():
        # Best effort — Meshnet itself is up even if this fails.
        enable_lan_discovery()
        return True, "Meshnet enabled."
    return False, out or err


def disable_meshnet() -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "set", "meshnet", "off"])
    return code == 0, out or err


def list_peers() -> list[dict]:
    """List all meshnet peers with their permissions."""
    return fetch_peers() or []


def fetch_peers() -> list[dict] | None:
    """Like list_peers, but tells "couldn't ask" apart from "no peers".

    Returns None when the daemon didn't answer, and [] when Meshnet is off —
    the connection log must not mistake a failed call for every peer going
    offline.
    """
    code, out, err = _run(["nordvpn", "meshnet", "peer", "list"])
    if "meshnet is not enabled" in (out + err).lower():
        return []
    if code != 0:
        return None
    return _parse_peer_list(out)


def _parse_peer_list(raw: str) -> list[dict]:
    """Parse the nordvpn meshnet peer list output into structured data.

    The nordvpn CLI outputs peers in sections: "This device:", "Local Peers:",
    "External Peers:". Each peer has "Hostname:" and "Nickname:" fields (in
    either order), plus permission lines like "Allow Incoming Traffic: enabled".
    """
    # Map CLI output keys to internal permission names used by the frontend
    # "Allow X" = permissions you grant to the peer
    PERM_MAP = {
        "allow_incoming_traffic": "incoming",
        "allow_routing": "routing",
        "allow_local_network_access": "local_network",
        "allow_sending_files": "fileshare",
        "accept_fileshare_automatically": "auto_accept",
    }
    # "Allows X" = permissions the peer grants to you (read-only info)
    ALLOWS_MAP = {
        "allows_incoming_traffic": "allows_incoming",
        "allows_routing": "allows_routing",
        "allows_local_network_access": "allows_local_network",
        "allows_sending_files": "allows_fileshare",
    }

    peers = []
    current = None
    pending = {}  # buffer for fields that appear before Hostname
    section = "self"  # nordvpn lists "This device" first

    def _flush():
        nonlocal current, pending
        if current:
            peers.append(current)
        current = None
        pending = {}

    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("-") or line.startswith("="):
            continue
        # Blank lines separate peers — flush the current peer
        if not line:
            if current:
                _flush()
            continue

        # Detect section headers: "This device:", "Local Peers:", "External Peers:"
        low = line.lower()
        if ":" in line and line.split(":", 1)[1].strip() == "":
            if "external" in low:
                _flush()
                section = "external"
                continue
            if "this device" in low:
                _flush()
                section = "self"
                continue
            if "local" in low:
                _flush()
                section = "local"
                continue

        # Lines without colon are bare hostnames (fallback format)
        # Skip bracketed status messages like "[no peers]"
        if ":" not in line:
            if line.startswith("[") and line.endswith("]"):
                continue
            _flush()
            current = {"hostname": line, "status": "unknown", "is_local": section in ("self", "local"), "is_self": section == "self", "permissions": {}}
            continue

        # Key-value lines
        key, val = line.split(":", 1)
        key_norm = key.strip().lower().replace(" ", "_")
        val = val.strip()

        # "Hostname:" starts a new peer
        if key_norm == "hostname":
            saved_pending = dict(pending)
            _flush()
            current = {"hostname": val, "status": "unknown", "is_local": section in ("self", "local"), "is_self": section == "self", "permissions": {}}
            current.update(saved_pending)
            continue

        # If we have no current peer yet, buffer the field until Hostname appears
        if current is None:
            if key_norm == "nickname" and val != "-":
                pending["nickname"] = val
            continue

        # Standard fields
        if key_norm == "status":
            current["status"] = val
        elif key_norm == "ip":
            current["ip"] = val
        elif key_norm == "os":
            current["os"] = val
        elif key_norm == "nickname":
            if val != "-":
                current["nickname"] = val
        elif key_norm in PERM_MAP:
            current["permissions"][PERM_MAP[key_norm]] = val.lower() in ("allowed", "enabled", "true")
        elif key_norm in ALLOWS_MAP:
            current["permissions"][ALLOWS_MAP[key_norm]] = val.lower() in ("allowed", "enabled", "true")
        else:
            current[key_norm] = val

    _flush()
    return peers


def list_invitations() -> dict:
    """List sent and received meshnet invitations."""
    code, out, _ = _run(["nordvpn", "meshnet", "inv", "list"])
    if code != 0:
        return {"sent": [], "received": []}
    return _parse_invitations(out)


_EMAIL_RE = re.compile(r"[^\s:()]+@[^\s:()]+")


def _parse_invitations(raw: str) -> dict:
    """Collect the email addresses under each `nordvpn meshnet inv list` header.

    The CLI prints "Sent Invites:" and "Received Invites:", each followed by
    "Email: someone@example.com (os)" lines, or "[no invites]" when empty.
    """
    invitations = {"sent": [], "received": []}
    section = None
    for line in _strip_ansi(raw).splitlines():
        header = _invitation_section(line)
        email = _EMAIL_RE.search(line)
        if header:
            section = header
        elif section and email:
            invitations[section].append(email.group(0))
    return invitations


def _invitation_section(line: str) -> str | None:
    """Return "sent" or "received" if the line is one of the list headers."""
    low = line.strip().lower()
    if not low.endswith(":") or "invit" not in low:
        return None
    return next((name for name in ("sent", "received") if name in low), None)


# --- Permissions ---
PERMISSIONS = [
    ("incoming", "Allow incoming traffic"),
    ("routing", "Allow traffic routing"),
    ("local", "Allow local network access"),
    ("fileshare", "Allow file sharing"),
    ("auto-accept", "Auto-accept file transfers"),
]


def set_permission(peer: str, perm: str, allow: bool) -> tuple[bool, str]:
    """Set a specific permission for a peer. perm is one of: incoming, routing, local, fileshare, auto-accept."""
    action = "allow" if allow else "deny"
    code, out, err = _run(["nordvpn", "meshnet", "peer", perm, action, peer])
    return code == 0, out or err


def set_all_permissions(peer: str, perms: dict[str, bool]) -> list[tuple[str, bool, str]]:
    """Set multiple permissions at once. Returns list of (perm, success, message)."""
    results = []
    for perm, allow in perms.items():
        ok, msg = set_permission(peer, perm, allow)
        results.append((perm, ok, msg))
    return results


# --- Invitations ---

_INVITATION_FLAGS = {
    "incoming": "--allow-incoming-traffic",
    "routing": "--allow-traffic-routing",
    "local": "--allow-local-network-access",
    "fileshare": "--allow-peer-send-files",
}


def _invitation_flags(permissions: dict[str, bool] | None) -> list[str]:
    """Spell out every permission as an explicit --flag=true/false.

    For a flag that is left out, the CLI falls back to its own default, which
    grants incoming traffic, local network access and file sharing.
    """
    granted = permissions or {}
    return [f"{flag}={'true' if granted.get(name) else 'false'}" for name, flag in _INVITATION_FLAGS.items()]


def send_invitation(email: str, permissions: dict[str, bool] | None = None) -> tuple[bool, str]:
    """Send a meshnet invitation to an email address with the given permissions."""
    code, out, err = _run(["nordvpn", "meshnet", "inv", "send", *_invitation_flags(permissions), email])
    if code == 0:
        return True, f"Invitation sent to {email}."
    return False, out or err


def revoke_invitation(email: str) -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "meshnet", "inv", "revoke", email])
    return code == 0, out or err


def accept_invitation(email: str, permissions: dict[str, bool] | None = None) -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "meshnet", "inv", "accept", *_invitation_flags(permissions), email])
    return code == 0, out or err


def deny_invitation(email: str) -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "meshnet", "inv", "deny", email])
    return code == 0, out or err


# --- Update management ---

def _parse_version(v: str) -> tuple[int, ...]:
    """Parse 'v1.2.3' or '1.2.3' into (1, 2, 3) for comparison."""
    parts = re.split(r'[.\-]', v.strip().lstrip('v'))
    try:
        result = tuple(int(x) for x in parts if x.isdigit())
        return result if result else (0,)
    except Exception:
        return (0,)


def get_current_version() -> str:
    """Return the current version from the nearest git tag."""
    code, out, _ = _run(["git", "describe", "--tags", "--abbrev=0"])
    return out.strip() if code == 0 else "unknown"


def get_latest_version() -> str:
    """Return the highest version tag found on the git remote."""
    code, out, _ = _run(["git", "ls-remote", "--tags", "origin"], timeout=10)
    if code != 0 or not out:
        return ""
    tags = []
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) == 2:
            ref = parts[1].strip()
            if ref.endswith('^{}'):   # skip annotated tag derefs
                continue
            tag = ref.replace('refs/tags/', '')
            if tag:
                tags.append(tag)
    if not tags:
        return ""
    tags.sort(key=_parse_version, reverse=True)
    return tags[0]


def check_update() -> dict:
    """Return current version, latest version, and whether an update is available."""
    current = get_current_version()
    latest = get_latest_version()
    update_available = (
        current not in ("", "unknown")
        and bool(latest)
        and _parse_version(latest) > _parse_version(current)
    )
    return {"current": current, "latest": latest, "update_available": update_available}


def perform_update() -> tuple[bool, str]:
    """Pull latest code, sync deps, then restart the service."""
    code, out, err = _run(["git", "pull"], timeout=60)
    if code != 0:
        return False, f"git pull failed: {err or out}"

    uv = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
    code, out, err = _run([uv, "sync"], timeout=120)
    if code != 0:
        return False, f"uv sync failed: {err or out}"

    def _restart():
        time.sleep(2)
        _run(["sudo", "systemctl", "restart", "nordvpn-meshnet"], timeout=15)

    threading.Thread(target=_restart, daemon=True).start()
    return True, "Update applied. Service restarting..."


def set_nickname(peer: str, nickname: str) -> tuple[bool, str]:
    """Set or remove a nickname for a peer."""
    if nickname:
        code, out, err = _run(["nordvpn", "meshnet", "peer", "nickname", "set", peer, nickname])
    else:
        code, out, err = _run(["nordvpn", "meshnet", "peer", "nickname", "remove", peer])
    return code == 0, out or err


def remove_peer(peer: str) -> tuple[bool, str]:
    code, out, err = _run(["nordvpn", "meshnet", "peer", "remove", peer])
    return code == 0, out or err
