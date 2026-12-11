# Server change log

Everything done on the home server for PrintHub. Real addresses and disk IDs are replaced with
placeholders (`<server-ip>`, `<printer-ip>`, `<data-disk>`) because this repository is public.

**No apt packages or system libraries have been installed on the server.**

## 2026-12-08

### Configuration changed (backups taken first)
| File | Change | Backup | Undo |
|---|---|---|---|
| `/etc/sane.d/dll.conf` | all backends commented as `#printhub-off <name>` (`dll.d/airscan` still loads) | `dll.conf.backup-2026-12-08` | copy the backup back, `systemctl restart airsaned` |
| `/etc/default/airsane` | `HOTPLUG=false`, `ACCESS_LOG=-` | `airsane.backup-2026-12-08` | same |

`airsaned` was restarted after these changes. Scanner discovery went from about 10 s to 2.7 s.

### Added
- `/usr/local/bin/printhub-scanner-watchdog`
- `/etc/systemd/system/printhub-watchdog.service` and `.timer` (enabled, every 5 minutes)
- `/etc/default/printhub-watchdog` (holds the printer address)
- `<data-disk>/printhub-data/` (database, uploads, trash, sessions, environment file backup)
- `<data-disk>/<share>/PrintHub-Scans/` (saved scans)

Undo the watchdog: `systemctl disable --now printhub-watchdog.timer`, then remove the four files above.

### Docker
- Built `printhub:latest` on the server (base images `node:22-slim`, `python:3.12-slim-trixie`).
  Libraries inside the image only: `cups-client`, `cups-ipp-utils`, `poppler-utils`, `tzdata`, and
  `backend/requirements.txt`.
- First deployment from `/opt/printhub` with `docker compose`. Later **stopped and removed**
  (container and `/opt/printhub`) at the owner's request.
- Owner re-deployed it as a Portainer stack from the git repository.
- Temporary build-check image `printhub:repo-check` and `/tmp/ph-*` test files: created and removed.

### Print queues (owner ran the commands)
- Existing `G3010_BW` and `G3010_COLOR` (Gutenprint): **unchanged**.
- `G3010_BW_TEST` (experiment): created with `-m everywhere` (failed, no driver), removed; created again
  with the `driverless` model; then overwritten with `drv:///cupsfilters.drv/pwgrast.ppd`.

### Outside the server (owner)
- Cloudflare Tunnel hostname added for PrintHub, pointing to `http://localhost:8088`.

## 2026-12-09

### Scanner refused LAN clients ("connection reset")
AirSane's `allow local on *` rule records the network addresses only when it is loaded. It reloads on
network changes, and the LAN link had dropped for a few seconds, which is the likely moment the LAN
subnet went missing (inferred from the logs and source code).

| File | Change | Backup | Undo |
|---|---|---|---|
| `/etc/airsane/access.conf` | added `allow 127.0.0.0/8`, `allow ::1`, `allow 192.168.1.0/24` | `access.conf.backup-2026-12-08` | copy the backup back, `systemctl restart airsaned` |
| `/etc/default/printhub-watchdog` | added `ESCL_STATUS_URL=http://<server-ip>:8090/eSCL/ScannerStatus` so the watchdog tests the LAN address | `printhub-watchdog.backup-2026-12-08` | copy the backup back |

### Print tests
- Test pages were printed on `G3010_BW`, `G3010_BW_TEST` (driverless) and `G3010_BW_PWG` to compare speed.
  Two of the test jobs of ours were cancelled. The app still uses the original queues.
- `G3010_BW_PWG` was created for the test (`drv:///cupsfilters.drv/pwgrast.ppd`) and is far too slow.
  It and `G3010_BW_TEST` can be removed by the owner: `lpadmin -x G3010_BW_PWG`, `lpadmin -x G3010_BW_TEST`.
