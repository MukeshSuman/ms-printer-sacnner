"""Which printers PrintHub uses, and how to connect a new one.

The app never touches CUPS' own setup: it lists the queues that exist, remembers which one to use
for black & white and for colour, and writes out the commands a person runs on the server.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException

from ..services import cups

router = APIRouter(prefix="/api/printers")
HOST = re.compile(r"(?!-)[A-Za-z0-9.-]{1,253}")


@lru_cache
def catalog() -> list[dict]:
    return json.loads((Path(__file__).parents[1] / "printers.json").read_text(encoding="utf-8"))


def identify(text: str) -> dict | None:
    """Catalog entry for a queue's model or name, e.g. 'HP LaserJet M1005 MFP Foomatic/...'."""
    low = re.sub(r"[_-]+", " ", text.lower())
    for m in catalog():
        for key in m["match"]:
            if re.search(rf"(?<![a-z0-9]){re.escape(key.lower().replace('-', ' '))}", low):
                return m
    return None


def commands(m: dict, conn: str, host: str) -> list[str]:
    """Shell lines for the CUPS server (Debian/Ubuntu). Empty when there is no honest recipe."""
    if m["how"] == "hard":
        return []
    name = re.sub(r"[^A-Za-z0-9]+", "_", f"{m['brand']} {m['match'][0].replace(m['brand'], '')}").strip("_")
    maker = m["brand"].split()[0]
    out = []
    if m["pkg"]:
        out.append(f"sudo apt install -y {m['pkg']}")
    if m["how"] == "ipp":
        if conn == "usb":
            out.append("sudo apt install -y ipp-usb   # then unplug and replug the USB cable")
            out.append("URI=ipp://localhost:60000/ipp/print   # 60001 for a second USB printer")
        else:
            out.append(f"URI=ipp://{host}/ipp/print")
        out.append(f"sudo lpadmin -p {name} -E -v \"$URI\" -m everywhere -o printer-is-shared=true")
    else:
        out.append(f"URI=$(sudo lpinfo -v | grep -i 'usb://{maker}' | head -1 | cut -d' ' -f2); echo \"$URI\""
                   if conn == "usb" else f"URI=ipp://{host}/ipp/print")
        out.append(f"DRV=$(sudo lpinfo -m | grep -i '{m['grep']}' | head -1 | cut -d' ' -f1); echo \"$DRV\"")
        out.append(f"sudo lpadmin -p {name} -E -v \"$URI\" -m \"$DRV\" -o printer-is-shared=true")
    out.append(f"lpstat -p {name}")
    return out


@router.get("/catalog")
def list_catalog():
    return catalog()


@router.get("/setup/{mid}")
def setup(mid: str, conn: str = "", host: str = ""):
    m = next((x for x in catalog() if x["id"] == mid), None)
    if not m:
        raise HTTPException(404, "unknown model")
    conn = conn or m["conn"][0]
    if conn not in m["conn"]:
        raise HTTPException(400, "bad connection")
    if host and not HOST.fullmatch(host):
        raise HTTPException(400, "Printer ka IP address sahi nahi hai")
    return {"commands": commands(m, conn, host or "<printer-ip>")}


@router.get("/queues")
def queues():
    found = cups.printers()
    for q in found:
        m = identify(q["model"]) or identify(q["name"])
        # CUPS drivers may claim duplex the machine lacks; the catalog and the person decide
        q["known"] = m and m["name"]
        q["face_up"] = m["kind"] == "ink" if m else not re.search("laser|brlaser", q["model"], re.I)
        q["duplex_hint"] = bool(m and m["duplex"] and q["duplex"])
    return {"queues": found, "config": cups.config()}


@router.get("/current")
def current():
    """What the Print screen may offer right now."""
    found = {q["name"]: q for q in cups.printers()}
    out = {}
    for mode, p in cups.config().items():
        q = found.get(p["queue"], {})
        out[mode] = {**p, "media": q.get("media") or ["A4"]} if p["queue"] else None
    return out


@router.post("/config")
def save(bw: str = Form(...), color: str = Form(""), bw_face_up: bool = Form(True), color_face_up: bool = Form(True),
         bw_duplex: bool = Form(False), color_duplex: bool = Form(False)):
    found = {q["name"]: q for q in cups.printers()}
    cfg = {}
    for mode, name, face_up, duplex in (("bw", bw, bw_face_up, bw_duplex), ("color", color, color_face_up, color_duplex)):
        if name not in found and not (mode == "color" and not name):
            raise HTTPException(400, f"Printer '{name[:60]}' CUPS mein nahi mila")
        if mode == "color" and name and not found[name]["color"]:
            raise HTTPException(400, "Ye printer rangeen nahi chhapta")
        cfg[mode] = {"queue": name, "face_up": face_up,
                     "auto_duplex": bool(name and duplex and found[name]["duplex"])}
    cups.save_config(cfg)
    return cfg
