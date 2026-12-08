# Troubleshooting
| Symptom | Check |
|---|---|
| Scanner shows ✕ | `curl http://localhost:8090/eSCL/ScannerStatus`; 404/reset -> `systemctl restart airsaned`, `journalctl -u airsaned` |
| "Scanner se image nahi aayi" | printer awake? try again; then restart `airsaned` |
| Scan fails while another app scans | only one job at a time; wait |
| Job stays "Waiting" | CUPS web UI, paper tray, printer power |
| Health | `curl http://<host>:8088/healthz` |
| Forgot password | `docker exec printhub python -m app.reset_password` |
