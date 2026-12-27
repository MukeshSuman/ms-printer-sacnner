# Changelog

## Choose and connect printers
- Settings > Printers in use: pick any CUPS queue for black & white and for colour (two machines, one, or no colour).
- Settings > Connect a new printer: guide with ready commands for common Epson, Canon, HP, Brother, Kyocera, Ricoh and other models.
- Printer's own two-sided printing, and A3 / Legal paper, where the queue supports it.
- Page order follows the printer: laser printers that drop paper face down are no longer reversed.
- Job progress no longer depends on the queue being named "...COLOR", and learns its speed per printer.

## Mobile polish
- Touch screens get 44 px buttons; page chips, language switch and slider are easier to hit.
- Scan preview popup fits a 360 px screen; checkbox rows no longer run text under the checkbox.
- Page language attribute follows the app language; manifest gained `id`, `lang` and `orientation`.

## Scan and print sound
- The same sound toggle now also sits on the Print screen: a chime and "print finished" when a print completes, a low beep if it fails, silence if you cancel. The choice is shared by both screens and stored only in this device's localStorage (default off).
- Optional sound on the Scan screen (off by default, remembered per device): a chime and a spoken "page N scanned, put the next page" when a scan finishes, and a low beep when it fails.

## Hardening
- Request size is limited before the body is read, and `/agent`/`/mcp` check the token first.
- A slow or unreachable CUPS, a damaged PDF or a stale scan page no longer causes a server error; old jobs CUPS has forgotten are not re-queried.
- Uploads are processed off the event loop; the cleanup task survives file errors.

## Upload history
- Library → Uploads: every uploaded file (web or AI) with its status (uploaded only, printing, printed, failed, back side pending). Kept in `DATA_DIR/history` until deleted; "Delete forever" is available from the trash.

## AI upload
- `upload_document` accepts line-wrapped base64 and `data:` URLs.
- New `create_upload_link` tool: a 10-minute, single-use URL that takes the file itself (curl or browser), so large files no longer go through the assistant as base64.

## Scan page preview
- Tap a scanned page to see it large in a popup (◀ ▶ to browse, open in new tab) before saving.

## AI activity record
- New AI tab: every print and scan made through an access token, with who, when, settings and a preview. Kept until removed by hand (removal is restorable).

## Reverse-order printing
- Switch (on by default) prints the last page first so page 1 ends up on top of the output stack. Single-sided jobs only.

## Scan page rotation
- Fixed: rotating a scanned page now updates its thumbnail; separate left and right buttons.

## Darkness for black & white
- A slider on the Print screen darkens faint text and greys in B&W prints (PDF and photos); the preview shows the effect.

## Share to PrintHub
- The installed app accepts PDF/JPG/PNG from the Android share sheet and desktop "Open with"; it opens the preview, nothing prints by itself.

## AI access
- Access tokens (Settings → AI access) with separate print and scan permissions.
- MCP server at `/mcp` and a curl-friendly API at `/agent`; see `docs/ai-access.md`.
- `AGENT_MAX_SHEETS` limits one AI print job (default 20).

## 2026-12-06 — first working version (milestones 1, 2, 3, 4)
- Skeleton: FastAPI backend (config via .env), `/healthz`, React+Vite+TS+Tailwind frontend served by FastAPI.
- Print: upload PDF/JPG/PNG (magic-byte check), true preview (grayscale for B&W), B&W/Colour queues,
  copies, page range, orientation, fit-to-page, live job status, friendly printer messages, cancel, history, re-print.
- Scan: capabilities read from the scanner, quick preview, crop, multi-page sessions (rotate/reorder/remove),
  PDF (original/balanced/small) / JPEG / PNG(+ZIP), 503 retry/backoff, one-scanner lock.
- Library: search, open, download, rename, soft delete to `data/trash` + restore.
- UI: mobile-first, English + Hindi, dark/light by system.
- Tests: `cd backend && .venv/bin/python -m pytest`.
- Not done yet: PWA, password mode, Dockerfile/compose, docs/, CI, README, LICENSE.

## 2026-12-08
- Quick preview now uses the selected colour mode (was always grayscale).
- Scan: retry once with a new job when the scanner returns no document (404).
- Password mode (bcrypt, server-side sessions, rate limit, CSRF header), first-visit setup screen.
- Settings screen, scan presets, "save & print", print from Library, scan pages survive a reload,
  tablet/desktop layout, PWA manifest, print history caches final job states.
- Docker image + compose (non-root, read-only), mock eSCL server, scanner watchdog, docs, README, LICENSE, CI.
- Deployed on the home server. Host tuning: unused SANE backends off (discovery ~10 s -> ~2.7 s),
  AirSane hotplug off, access log on.
- Manual both-sides printing: sheet preview with page turn, book/calendar binding, portrait and
  landscape handled by the app, reload instructions, pending back side survives a reload.
- Print progress: estimated total and current-page bars with percent, time left, and a calm note when the printer pauses.
