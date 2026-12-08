"""Thin wrapper over lp / lpstat / cancel / ipptool. Always argument lists, never a shell."""
import re
import subprocess
from pathlib import Path

from ..config import get_settings

IPP_TEST = Path(__file__).parents[1] / "ipp" / "get-printer-attributes.test"

# printer-state-reasons keyword -> (level, friendly message). Hindi/English mix on purpose.
REASONS = {
    "media-empty": ("error", "Paper khatam — tray mein kaagaz daalein"),
    "media-needed": ("error", "Paper khatam — tray mein kaagaz daalein"),
    "media-jam": ("error", "Paper phans gaya (paper jam) — printer check karein"),
    "marker-supply-low": ("warn", "Ink kam hai"),
    "marker-supply-empty": ("error", "Ink khatam hai"),
    "toner-low": ("warn", "Ink kam hai"),
    "cover-open": ("error", "Printer ka cover khula hai"),
    "offline": ("error", "Printer offline hai — power / WiFi check karein"),
    "connecting-to-device": ("warn", "Printer se connect ho raha hai…"),
    "shutdown": ("error", "Printer band hai"),
    "paused": ("warn", "Queue paused hai"),
}


def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def queue_for(color: bool) -> str:
    s = get_settings()
    return s.print_queue_color if color else s.print_queue_bw


def submit(file: Path, color: bool, copies: int, pages: str, orientation: str,
           fit: bool, title: str) -> str:
    """Send one job; returns the CUPS job id like 'G3010_BW-38'."""
    s = get_settings()
    cmd = ["lp", "-h", s.cups_host, "-d", queue_for(color), "-n", str(copies), "-t", title[:80],
           "-o", "media=A4"]
    if pages:
        cmd += ["-P", pages]
    if fit:
        cmd += ["-o", "fit-to-page"]
    if orientation == "landscape":
        cmd += ["-o", "landscape"]
    elif orientation == "portrait":
        cmd += ["-o", "orientation-requested=3"]
    code, out = _run(cmd + [str(file)])
    m = re.search(r"request id is (\S+)", out)
    if code or not m:
        raise RuntimeError(out or "lp failed")
    return m.group(1)


def job_state(job_id: str) -> str:
    """pending / processing / completed / canceled / aborted / unknown (via IPP Get-Job-Attributes)."""
    s = get_settings()
    queue, _, num = job_id.rpartition("-")
    _, out = _run(["ipptool", "-tv", "-d", f"job={num}", f"ipp://{s.cups_host}/printers/{queue}",
                   str(Path(__file__).parents[1] / "ipp" / "get-job.test")])
    m = re.search(r"job-state \(enum\) = (\S+)", out)
    return {"completed": "completed", "canceled": "canceled", "aborted": "aborted",
            "pending": "pending", "pending-held": "pending", "processing": "processing",
            "processing-stopped": "processing"}.get(m.group(1) if m else "", "unknown")


def cancel(job_id: str) -> bool:
    code, _ = _run(["cancel", "-h", get_settings().cups_host, job_id])
    return code == 0


def printer_state(color: bool = False) -> dict:
    """IPP Get-Printer-Attributes -> {state, reasons[], messages[], ink{}}."""
    s = get_settings()
    q = queue_for(color)
    code, out = _run(["ipptool", "-tv", f"ipp://{s.cups_host}/printers/{q}", str(IPP_TEST)])
    if code and "printer-state" not in out:
        return {"state": "unreachable", "reasons": [], "messages":
                [{"level": "error", "text": "CUPS tak nahi pahunch pa rahe"}], "ink": {}}
    st = re.search(r"printer-state \(enum\) = (\S+)", out)
    rs = re.search(r"printer-state-reasons \(keyword\) = (.+)", out)
    names = re.search(r"marker-names .*= (.+)", out)
    lv = re.search(r"marker-levels .*= (.+)", out)
    reasons = [r.strip() for r in rs.group(1).split(",")] if rs else []
    messages = []
    for r in reasons:
        base = re.sub(r"-(error|warning|report)$", "", r)
        if base in REASONS:
            messages.append({"level": REASONS[base][0], "text": REASONS[base][1], "code": r})
    ink = {}
    if names and lv:
        for n, v in zip(names.group(1).split(","), lv.group(1).split(",")):
            if int(v) >= 0:  # -1 = printer doesn't report
                ink[n.strip()] = int(v)
    return {"state": st.group(1) if st else "unknown", "reasons": reasons,
            "messages": messages, "ink": ink, "queue": q}


def queues_present() -> dict[str, bool]:
    s = get_settings()
    _, out = _run(["lpstat", "-h", s.cups_host, "-p"])
    return {q: f"printer {q} " in out for q in (s.print_queue_bw, s.print_queue_color)}
