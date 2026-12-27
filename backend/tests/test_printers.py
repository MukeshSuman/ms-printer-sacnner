"""Choosing printers, the model catalog, and what is sent to CUPS for different machines."""
import io

import pikepdf
import pytest
from fastapi.testclient import TestClient

from app.api import printers
from app.config import get_settings
from app.services import cups

# trimmed from a real CUPS 2.4 server
SAMPLE = """
        requested-attributes (1setOf keyword) = printer-name,printer-make-and-model
    all queues                                                           [PASS]
        status-code = successful-ok (successful-ok)
        printer-state (enum) = idle
        printer-name (nameWithoutLanguage) = HP_M1005
        color-supported (boolean) = false
        printer-make-and-model (textWithoutLanguage) = HP LaserJet M1005 MFP Foomatic/foo2xqx (recommended)
        media-supported (1setOf keyword) = na_letter_8.5x11in,iso_a4_210x297mm,na_legal_8.5x14in
        sides-supported (1setOf keyword) = one-sided,two-sided-long-edge,two-sided-short-edge
        -- separator --
        printer-state (enum) = idle
        printer-name (nameWithoutLanguage) = Epson_L15150
        color-supported (boolean) = true
        printer-make-and-model (textWithoutLanguage) = Printer - IPP Everywhere
        media-supported (1setOf keyword) = iso_a4_210x297mm,iso_a3_297x420mm
        sides-supported (1setOf keyword) = one-sided,two-sided-long-edge
"""
WEB = {"X-PrintHub": "1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_AUTH_MODE", "none")
    get_settings.cache_clear()
    from app.main import app
    ran = []

    def run(cmd, timeout=20):
        ran.append(cmd)
        if cmd[0] == "lp":
            return 0, f"request id is {cmd[4]}-7 (1 file(s))"
        return 0, SAMPLE if cmd[-1].endswith("get-printers.test") else ""

    monkeypatch.setattr(cups, "_run", run)
    c = TestClient(app)
    c.lp = lambda: [x for x in ran if x[0] == "lp"][-1]
    yield c
    get_settings.cache_clear()


def _upload(c, sizes=((595, 842),) * 3):
    pdf = pikepdf.new()
    for s in sizes:
        pdf.add_blank_page(page_size=s)
    b = io.BytesIO()
    pdf.save(b)
    return c.post("/api/print/upload", headers=WEB, files={"file": ("d.pdf", b.getvalue(), "application/pdf")}).json()["id"]


def _save(c, **o):
    return c.post("/api/printers/config", headers=WEB, data={"bw": "HP_M1005", "color": "Epson_L15150", **o})


def test_queue_list_and_hints(client):
    q = {x["name"]: x for x in client.get("/api/printers/queues").json()["queues"]}
    hp, ep = q["HP_M1005"], q["Epson_L15150"]
    assert hp["media"] == ["A4", "Legal"] and ep["media"] == ["A4", "A3"]
    assert not hp["face_up"] and ep["face_up"]
    # the HP driver claims duplex, the machine has none
    assert hp["duplex"] and not hp["duplex_hint"] and ep["duplex_hint"]


def test_defaults_come_from_env_until_saved(client):
    cfg = client.get("/api/printers/queues").json()["config"]
    assert cfg["bw"] == {"queue": "G3010_BW", "face_up": True, "auto_duplex": False}
    assert _save(client, bw="nope").status_code == 400
    assert _save(client, color="HP_M1005").status_code == 400  # not a colour printer
    assert _save(client).status_code == 200
    assert cups.queue_for(False) == "HP_M1005" and cups.queue_for(True) == "Epson_L15150"


def test_face_down_printer_is_not_reversed(client):
    _save(client, bw_face_up="false")
    uid = _upload(client)
    client.post(f"/api/print/{uid}/submit", headers=WEB)
    assert client.lp()[-1].endswith("doc.pdf")  # untouched original, page 1 first
    client.post(f"/api/print/{uid}/submit", headers=WEB, data={"color": "true"})
    assert "job-" in client.lp()[-1] and "Epson_L15150" in client.lp()


@pytest.mark.parametrize("size,sides,edge", [((595, 842), "book", "long"), ((595, 842), "calendar", "short"),
                                             ((842, 595), "book", "short"), ((842, 595), "calendar", "long")])
def test_auto_duplex(client, size, sides, edge):
    _save(client, color_duplex="true")
    uid = _upload(client, (size,) * 3)
    r = client.post(f"/api/print/{uid}/submit", headers=WEB, data={"color": "true", "sides": sides, "media": "A3"})
    assert r.json()["sheets"] == 2
    assert f"sides=two-sided-{edge}-edge" in client.lp() and "media=A3" in client.lp()
    assert client.lp()[-1].endswith("doc.pdf")  # reversing would swap fronts and backs


def test_modes_a_printer_cannot_do(client):
    _save(client, color="")
    uid = _upload(client)
    post = lambda **d: client.post(f"/api/print/{uid}/submit", headers=WEB, data=d).status_code  # noqa: E731
    assert post(color="true") == 400 and post(sides="book") == 400 and post(media="A3x -o raw") == 400
    assert client.post(f"/api/print/{uid}/duplex", headers=WEB, data={"color": "true"}).status_code == 400
    assert client.get("/api/printers/current").json()["color"] is None
    assert set(client.get("/healthz").json()["queues"]) == {"HP_M1005"}


def test_one_queue_for_both_modes(client):
    _save(client, bw="Epson_L15150")
    uid = _upload(client)
    client.post(f"/api/print/{uid}/submit", headers=WEB)
    assert "print-color-mode=monochrome" in client.lp()
    client.post(f"/api/print/{uid}/submit", headers=WEB, data={"color": "true"})
    assert "print-color-mode=monochrome" not in client.lp()


def test_catalog_and_commands(client):
    for m in printers.catalog():
        assert m["how"] in ("ipp", "debian", "maker", "hard") and m["note"].keys() == {"en", "hi"}
        for conn in m["conn"]:
            cmd = client.get(f"/api/printers/setup/{m['id']}", params={"conn": conn, "host": "192.0.2.5"}).json()["commands"]
            assert bool(cmd) == (m["how"] != "hard")
            assert not any("socket://" in x for x in cmd)
    assert printers.identify("Canon PIXMA G3010 - CUPS+Gutenprint v5.3.4")["name"] == "PIXMA G3010"
    assert printers.identify("Canon PIXMA MG3010") is None
    bad = client.get("/api/printers/setup/canon-pixma-g3010", params={"host": "1.2.3.4; rm -rf /"})
    assert bad.status_code == 400
