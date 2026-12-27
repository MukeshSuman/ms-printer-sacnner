"""Thin wrapper over lp / lpstat / cancel / ipptool. Always argument lists, never a shell."""
import json
import re
import subprocess
from pathlib import Path

from ..config import get_settings
from ..db.database import conn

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
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 1, "timed out"
    except OSError as e:  # a missing tool (e.g. no ipptool) must not crash a request
        return 127, f"{cmd[0]}: {e.strerror or e}"
    return r.returncode, (r.stdout + r.stderr).strip()


MEDIA = {"A4": "iso_a4_", "A3": "iso_a3_", "Legal": "na_legal_"}  # lp name -> IPP name prefix


def config() -> dict:
    """Queues in use: the choice made in Settings, else the PRINT_QUEUE_* variables.

    {"bw"|"color": {"queue", "face_up", "auto_duplex"}}; an empty colour queue = no colour printer.
    face_up: sheets land printed side up (most ink printers); laser printers drop them face down.
    """
    s = get_settings()
    out = {k: {"queue": q, "face_up": True, "auto_duplex": False}
           for k, q in (("bw", s.print_queue_bw), ("color", s.print_queue_color))}
    with conn() as c:
        row = c.execute("SELECT value FROM settings WHERE key='printers'").fetchone()
    if row:
        saved = json.loads(row[0])
        out = {k: {**out[k], **saved.get(k, {})} for k in out}
    return out


def save_config(cfg: dict) -> None:
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('printers',?)", (json.dumps(cfg),))


def queue_for(color: bool) -> str:
    return config()["color" if color else "bw"]["queue"]


def parse_printers(out: str) -> list[dict]:
    """ipptool -tv output of CUPS-Get-Printers -> one dict per queue."""
    found = []
    body = out.partition("status-code")[2]  # skip the echoed request
    for block in body.split("-- separator --"):
        def get(name: str) -> str:
            m = re.search(rf"^\s*{name} \([^)]*\) = (.*)$", block, re.M)
            return m.group(1).strip() if m else ""
        if not get("printer-name"):
            continue
        media = get("media-supported").split(",")
        found.append({"name": get("printer-name"), "model": get("printer-make-and-model"),
                      "state": get("printer-state"), "color": get("color-supported") == "true",
                      "duplex": "two-sided-long-edge" in get("sides-supported"),
                      "media": [k for k, p in MEDIA.items() if any(m.startswith(p) for m in media)]})
    return found


def printers() -> list[dict]:
    """Every queue CUPS knows, whether PrintHub uses it or not."""
    _, out = _run(["ipptool", "-tv", f"ipp://{get_settings().cups_host}/",
                   str(IPP_TEST.with_name("get-printers.test"))])
    return parse_printers(out)


def submit(file: Path, color: bool, copies: int, pages: str, orientation: str,
           fit: bool, title: str, sides: str = "", media: str = "A4") -> str:
    """Send one job; returns the CUPS job id like 'G3010_BW-38'."""
    s = get_settings()
    cfg = config()
    queue = cfg["color" if color else "bw"]["queue"]
    cmd = ["lp", "-h", s.cups_host, "-d", queue, "-n", str(copies), "-t", title[:80],
           "-o", f"media={media}"]
    if sides:
        cmd += ["-o", f"sides={sides}"]
    if not color and queue == cfg["color"]["queue"]:  # one queue for both: ask for black & white per job
        cmd += ["-o", "print-color-mode=monochrome"]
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


STATES = {"completed": "completed", "canceled": "canceled", "aborted": "aborted",
          "pending": "pending", "pending-held": "pending", "processing": "processing",
          "processing-stopped": "processing"}


def parse_job(out: str) -> dict:
    """ipptool -tv output of Get-Job-Attributes -> state + the progress counters."""
    def num(name: str) -> int:
        m = re.search(rf"{name} \(integer\) = (\d+)", out)
        return int(m.group(1)) if m else 0

    m = re.search(r"job-state \(enum\) = (\S+)", out)
    state = STATES.get(m.group(1) if m else "", "unknown")
    if "client-error-not-found" in out:  # CUPS purged it from its history: stop asking
        state = "expired"
    return {"state": state,
            "sheets": num("job-media-sheets-completed"),  # page the filter is working on
            "page_percent": min(num("job-media-progress"), 100),
            "started": num("time-at-processing"), "finished": num("time-at-completed")}


def job_info(job_id: str) -> dict:
    s = get_settings()
    queue, _, num = job_id.rpartition("-")
    _, out = _run(["ipptool", "-tv", "-d", f"job={num}", f"ipp://{s.cups_host}/printers/{queue}",
                   str(Path(__file__).parents[1] / "ipp" / "get-job.test")])
    return parse_job(out)


def job_state(job_id: str) -> str:
    """pending / processing / completed / canceled / aborted / unknown."""
    return job_info(job_id)["state"]


def progress(info: dict, total: int, per_page: float, now: float) -> dict:
    """ESTIMATED progress from elapsed time and this printer's usual speed.

    Do not use CUPS' job-media-progress / sheets-completed here: they describe data being sent to
    the printer, which finishes seconds into the job while the paper takes much longer (measured).
    """
    total = max(total, 1)
    if info["state"] == "completed":
        return {"total": total, "page": total, "page_percent": 100, "percent": 100, "eta": 0, "late": False}
    expected = per_page * total
    elapsed = max(0.0, now - info["started"]) if info["state"] == "processing" and info["started"] else 0.0
    done = min(elapsed / per_page, total - 0.05)  # never claims "finished" by itself
    return {"total": total, "page": int(done) + 1, "page_percent": int(done % 1 * 100),
            "percent": int(done / total * 100), "eta": int(max(expected - elapsed, 0)),
            "late": elapsed > expected * 1.3 + 10}


def cancel(job_id: str) -> bool:
    code, _ = _run(["cancel", "-h", get_settings().cups_host, job_id])
    return code == 0


def printer_state(color: bool = False, queue: str = "") -> dict:
    """IPP Get-Printer-Attributes -> {state, reasons[], messages[], ink{}}."""
    s = get_settings()
    q = queue or queue_for(color)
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
    _, out = _run(["lpstat", "-h", get_settings().cups_host, "-p"])
    return {v["queue"]: f"printer {v['queue']} " in out for v in config().values() if v["queue"]}
