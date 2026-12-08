#!/bin/sh
# Restart airsaned when it stops serving the scanner while the printer itself is reachable.
# Config: /etc/default/printhub-watchdog  (PRINTER_IP=...)
URL="${ESCL_STATUS_URL:-http://127.0.0.1:8090/eSCL/ScannerStatus}"
ok() { curl -fsS -m 10 -o /dev/null "$URL" 2>/dev/null; }
ok && exit 0
sleep 30
ok && exit 0
[ -n "$PRINTER_IP" ] && ! ping -c 2 -W 3 "$PRINTER_IP" >/dev/null 2>&1 && exit 0   # printer off: nothing to fix
echo "scanner not served - restarting airsaned"
systemctl restart airsaned
