# PrintHub

Self-hosted web panel to **print** (B&W / colour) and **scan** (PDF / JPEG / PNG) on a network
printer from any phone, tablet or computer. Runs as one Docker container next to CUPS and AirSane.

> ⚠️ **Security:** expose *only* PrintHub - never CUPS (631), AirSane (8090) or the printer to the
> internet. For remote access use a tunnel with an access login ([docs/remote-access.md](docs/remote-access.md)),
> no router port-forwarding. Also check that your router blocks inbound IPv6.

## Features
- Print PDF/JPG/PNG with true preview, copies, page range, live status and friendly printer errors.
- Scan with options read from the scanner, one-tap presets, crop, multi-page PDF, "save & print" copy.
- Library with search, download, print again, soft delete (Trash) and restore.
- Password login (optional), English + Hindi, light/dark, add-to-home-screen.
- Works with any CUPS printer; guided setup for common models ([docs/printers.md](docs/printers.md)).

## Quick start
1. Prepare the host: [docs/host-setup.md](docs/host-setup.md)
2. `cp .env.example .env` and edit queue names / folders.
3. Create the data folders **owned by `PUID:PGID`** (the container does not run as root), then start:
   ```bash
   sudo install -d -o 1000 -g 100 data data/scans
   docker compose up -d --build
   ```
4. Open `http://<host>:8088` and create your password.

Without `network_mode: host`: remove that line, publish `8088:8088`, add
`extra_hosts: ["host.docker.internal:host-gateway"]` and point `CUPS_HOST` / `ESCL_BASE_URL` at it
(CUPS and AirSane must then allow the Docker network).

## Data and retention
| What | Where | Kept |
|---|---|---|
| Saved scans | `scans/YYYY/MM/` | until you delete them |
| Deleted scans | `trash/` | forever (restorable; nothing purges it automatically) |
| Print uploads | `uploads/` | `UPLOAD_RETENTION_HOURS` |
| Unfinished scan sessions | `sessions/` | 24 hours |
| Login sessions, history | `db/` | login: `SESSION_DAYS` |

Forgot the password: `docker exec printhub python -m app.reset_password`

## Development
```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest
cd ../frontend && npm install && npm run dev
```
Set `DATA_DIR=./data` in `.env`. No scanner? See `tools/mock_escl.py`.

Problems: [docs/troubleshooting.md](docs/troubleshooting.md). License: MIT.

## AI assistants
Claude and other assistants can print and scan with an access token: see [docs/ai-access.md](docs/ai-access.md).
