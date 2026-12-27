# Printers

PrintHub prints to queues of the server's CUPS, so any printer CUPS can drive will work.

1. **Settings > Connect a new printer**: pick the company and model, copy the commands, run them on the server.
2. **Settings > Printers in use**: press Refresh, choose the black & white and the colour printer, Save.

The two can be different machines (a laser for black & white, an ink tank for colour) or the same queue.
The choice is stored in the database and replaces `PRINT_QUEUE_BW` / `PRINT_QUEUE_COLOR`.

- **Printed side up**: decides whether pages are sent last-first so that page 1 ends on top.
- **Prints both sides by itself**: tick only if the machine has it. Some CUPS drivers claim it wrongly
  (seen with the HP LaserJet M1005 driver), so PrintHub never switches it on just because the driver says so.
- **Paper**: A4, plus A3 and Legal when the queue lists them.

## Model list
`backend/app/printers.json` holds the models. `how` is `ipp` (driverless), `debian` (driver packaged in Debian),
`maker` (no exact Debian driver) or `hard`. Sources, checked December 2026: the OpenPrinting driverless list, the
driver packages of Debian 13, and the sane-airscan and SANE device lists. The commands were run on a Debian 13 CUPS
with simulated printers; only the Canon G3010 was tested on paper. Corrections from real machines are welcome.

## Limits
- Scanning uses one scanner (`ESCL_BASE_URL`), from the glass only; document feeders are not used yet.
- If a WiFi printer with a Debian driver does not answer on `ipp://<ip>/ipp/print`, look for its address with
  `sudo lpinfo -v`.
