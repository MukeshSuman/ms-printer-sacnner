# Host setup (Debian)

## CUPS queues (Gutenprint, IPP backend)
```bash
apt install cups printer-driver-gutenprint
lpinfo -m | grep -i <model>       # find the driver name
lpadmin -p G3010_BW    -E -v ipp://<printer-ip>/ipp/print -m <driver> -o ColorModel-default=Gray -o PageSize-default=A4 -o printer-is-shared=true
lpadmin -p G3010_COLOR -E -v ipp://<printer-ip>/ipp/print -m <driver> -o ColorModel-default=CMYK -o PageSize-default=A4 -o printer-is-shared=true
```
Use IPP, not `socket://...:9100` (no error feedback). Reserve the printer's IP in the router.

## Scanner via AirSane
```bash
apt install sane-utils sane-airscan git cmake g++ make libsane-dev libjpeg-dev libpng-dev libavahi-client-dev libusb-1.0-0-dev
git clone https://github.com/SimulPiscator/AirSane.git && mkdir AirSane-build && cd AirSane-build
cmake ../AirSane && make -j4 && make install && systemctl enable --now airsaned
```
Recommended (back up each file first):
- `/etc/airsane/ignore.conf`: ignore only eSCL devices (`escl:.*`, `airscan:e.*`).
- `/etc/sane.d/dll.conf`: comment out unused backends (keeps `dll.d/airscan`). Discovery gets much faster.
- `/etc/default/airsane`: `HOTPLUG=false` for network scanners, `ACCESS_LOG=-` to log requests.

## Optional watchdog
If AirSane sometimes stops listing the scanner, install `tools/scanner-watchdog.sh` with its
service and timer from `tools/`.

## Scanner resets connections from other computers
AirSane's `allow local on *` rule only knows the addresses present when it was loaded. If clients get
"connection reset" while `curl http://127.0.0.1:8090/eSCL/ScannerStatus` works on the host, add your LAN
to `/etc/airsane/access.conf` (for example `allow 192.168.1.0/24`) and restart `airsaned`. Set
`ESCL_STATUS_URL=http://<host-ip>:8090/eSCL/ScannerStatus` in `/etc/default/printhub-watchdog` so the
watchdog notices this case too.
