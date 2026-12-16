# NordVPN Meshnet Manager

> **Fully vibecoded** — built entirely with [Claude Code](https://claude.ai/code).

A lightweight web UI for managing NordVPN Meshnet on a Raspberry Pi or any Linux machine.

## Quick Start

**Native**
```bash
git clone https://github.com/Jobosc/nordmesh-pi.git
cd nordmesh-pi
sudo ./setup.sh
```

**Docker**
```bash
docker compose -f docker/docker-compose.yml up -d
```

Open `http://<device-ip>` (native) or `http://<device-ip>:5000` (Docker). The UI guides you through installing NordVPN, logging in, and enabling Meshnet.

## Requirements

- Linux machine with internet access
- Python 3.10+ and [uv](https://docs.astral.sh/uv/) — or Docker
- NordVPN account (subscription **not** required — Meshnet is free)

## Login

| Method | How |
|---|---|
| **Access token** | Go to [my.nordaccount.com](https://my.nordaccount.com) → **Services** → **NordVPN** → scroll to **Manual Setup** → choose **Access Token** tab → click **Generate new token** |
| **Browser link** | Click "Login via Browser Link" — the UI detects completion and redirects automatically |


## Host or client

After logging in, the UI asks how the device is used. You can change the answer at any time from the menu behind the logo (**Device role**).

| Role | Use it when | What you get |
|---|---|---|
| **Host** | This device runs your Meshnet and others connect to it | Send and revoke invitations, manage peers and their permissions, the **Connection Log**, and received invitations |
| **Client** | This device joins someone else's Meshnet | Accept or deny received invitations, choose what the other side may do, and **route all traffic** of this device through a peer that allows it |

Both roles can rename this device and its peers, change per-peer permissions, and remove peers. The role only decides what the UI shows — it does not change any NordVPN setting — and is stored in the data folder, so it survives restarts and updates.

When you send or accept an invitation, the highlighted permissions are exactly what the other side gets. They start out the way NordVPN grants them by default: incoming traffic, local network access and file sharing on, traffic routing off.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `5000` | Where the web UI listens |
| `NORDVPN_CONNECT_ATTEMPTS` | `5` | How many times the UI retries the NordVPN daemon before showing the "Can't Connect to NordVPN" screen |
| `NORDVPN_CONNECT_RETRY_DELAY_MS` | `3000` | Delay between those retries |
| `CONNECTION_LOG_INTERVAL_S` | `30` | How often the **Connection Log** tab's background check looks for devices coming online (minimum 10) |
| `NORDMESH_DATA_DIR` | `data/` in the app folder | Where the connection log and the chosen role are stored |
| `ALLOWED_FRAME_ANCESTORS` | `*` | Origins allowed to embed the UI in an iframe, e.g. `https://ha.example.com`. Use `none` to forbid embedding |

If the NordVPN daemon isn't reachable (`nordvpnd` stopped, missing socket permissions, or missing container capabilities), the UI retries and then shows an error screen with the daemon's own message and a **Try Again** button. It recovers on its own as soon as the daemon responds.

## Home Assistant (optional)

Nordmesh works without Home Assistant. If you run HA, you can add Nordmesh to
the HA sidebar, reachable from anywhere through HA's login and HTTPS, and get
a push notification when the Pi loses Meshnet or goes offline. Nothing changes
on the Pi.

See **[docs/home-assistant.md](docs/home-assistant.md)** for the step-by-step
setup and troubleshooting.

## Development

```bash
uv sync --group dev
uv run pytest
```

The suite has unit tests for the NordVPN wrapper and every API route, plus integration tests (`tests/test_integration.py`) that drive the API end to end against a stand-in for the NordVPN CLI (`tests/fake_nordvpn/nordvpn`), so no NordVPN installation is needed.

## Security

**The UI has no authentication of its own.** Anyone who can reach it can log out
your NordVPN account, remove peers, send invitations, and trigger an update that
restarts the service — so never expose it directly to the internet.

- **Remote access:** go through Home Assistant's ingress panel (see [docs/home-assistant.md](docs/home-assistant.md)) rather than forwarding the port.
- **LAN only:** restrict it further with Caddy basic auth (`basicauth`) or firewall rules (`ufw`).
