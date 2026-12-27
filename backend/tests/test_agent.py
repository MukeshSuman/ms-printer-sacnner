"""Token + MCP surface. Printer and scanner are faked: no paper, no hardware."""
import base64
import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_AUTH_MODE", "password")
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("AGENT_MAX_SHEETS", "3")
    monkeypatch.setenv("CUPS_HOST", "127.0.0.1:1")  # nothing there: fail at once, never reach a real printer
    get_settings.cache_clear()
    from app.main import app
    from app.services import cups, escl
    sent = []
    monkeypatch.setattr(cups, "submit", lambda *a: sent.append(a) or "G3010_BW-1")

    async def caps(force=False):
        return {"resolutions": [75, 300], "color_modes": ["RGB24", "Grayscale8"],
                "max_width": 2550, "max_height": 3504}

    async def page(*a):
        b = io.BytesIO()
        Image.new("L", (300, 400), 200).save(b, "JPEG", dpi=(300, 300))
        return b.getvalue()

    monkeypatch.setattr(escl, "capabilities", caps)
    monkeypatch.setattr(escl, "scan_page", page)
    c = TestClient(app)
    c.sent = sent
    yield c
    get_settings.cache_clear()


def _token(c, scopes="print,scan"):
    h = {"X-PrintHub": "1"}
    assert c.post("/api/auth/login", data={"password": "secret123"}, headers=h).status_code == 200
    t = c.post("/api/tokens", data={"name": "t", "scopes": scopes}, headers=h).json()["token"]
    c.cookies.clear()
    return {"Authorization": f"Bearer {t}"}


def _png():
    b = io.BytesIO()
    Image.new("RGB", (200, 300), "white").save(b, "PNG")
    return b.getvalue()


def _rpc(c, h, method, params=None):
    return c.post("/mcp", headers=h, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def test_token_required(client):
    assert client.get("/agent/status").status_code == 401
    assert _rpc(client, {"Authorization": "Bearer ph_wrong"}, "tools/list").status_code == 401
    assert client.get("/api/tokens").status_code == 401
    # a token is not a web login
    assert client.get("/api/tokens", headers=_token(client)).status_code == 401


def test_dry_run_limit_and_print(client):
    h = _token(client)
    f = {"file": ("a.png", _png(), "image/png")}
    r = client.post("/agent/print", headers=h, files=f, data={"dry_run": "true"}).json()
    assert r["sheets"] == 1 and not client.sent
    assert client.post("/agent/print", headers=h, data={"upload_id": r["upload_id"], "copies": 4}).status_code == 400
    assert not client.sent
    assert client.post("/agent/print", headers=h, data={"upload_id": r["upload_id"]}).json()["job"] == "G3010_BW-1"
    assert len(client.sent) == 1


def test_scopes_and_revoke(client):
    h = _token(client, "scan")
    assert client.post("/agent/print", headers=h, data={"upload_id": "x"}).status_code == 403
    assert [t["name"] for t in _rpc(client, h, "tools/list").json()["result"]["tools"]] == ["status", "scan"]
    assert "error" in _rpc(client, h, "tools/call", {"name": "print_document"}).json()
    web = {"X-PrintHub": "1"}
    client.post("/api/auth/login", data={"password": "secret123"}, headers=web)
    client.delete(f"/api/tokens/{client.get('/api/tokens').json()[0]['id']}", headers=web)
    client.cookies.clear()
    assert _rpc(client, h, "tools/list").status_code == 401


def test_mcp_flow(client):
    h = _token(client)
    assert _rpc(client, h, "initialize", {"protocolVersion": "2025-03-26"}).json()["result"]["protocolVersion"] == "2025-03-26"
    assert client.post("/mcp", headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    up = _rpc(client, h, "tools/call", {"name": "upload_document",
                                        "arguments": {"content_base64": base64.b64encode(_png()).decode()}}).json()
    assert "upload" not in up.get("error", {}) and not up["result"].get("isError")
    got = _rpc(client, h, "tools/call", {"name": "scan", "arguments": {"format": "pdf"}}).json()["result"]
    assert [c["type"] for c in got["content"]] == ["text", "image"]
    assert client.get("/agent/scans/1/file", headers=h).content.startswith(b"%PDF")


def _three_page_pdf():
    import pikepdf
    d = pikepdf.new()
    for i in (1, 2, 3):
        d.add_blank_page(page_size=(300, 400))
        d.pages[-1].obj.Marker = i
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_submit_reverse_order(client):
    import pikepdf
    h = _token(client)
    up = client.post("/agent/print", headers=h, files={"file": ("a.pdf", _three_page_pdf(), "application/pdf")},
                     data={"dry_run": "true"}).json()["upload_id"]
    web = {"X-PrintHub": "1"}
    client.post("/api/auth/login", data={"password": "secret123"}, headers=web)

    def sent_order(**form):
        client.sent.clear()
        assert client.post(f"/api/print/{up}/submit", headers=web, data=form).status_code == 200
        file, pages_arg = client.sent[0][0], client.sent[0][3]
        with pikepdf.open(file) as p:
            return [int(x.obj.Marker) for x in p.pages], pages_arg

    assert sent_order() == ([3, 2, 1], "")                          # reverse is the default
    assert sent_order(pages="2-3") == ([3, 2], "")                  # only the chosen pages
    order, pages_arg = sent_order(reverse="false")
    assert order == [1, 2, 3] and pages_arg == ""                   # untouched original
    assert sent_order(pages="1") == ([1, 2, 3], "1")                # one page: nothing to reverse, old path


def test_ai_log(client):
    h = _token(client)
    client.post("/agent/print", headers=h, files={"file": ("a.png", _png(), "image/png")}, data={"dry_run": "true"})
    client.post("/agent/print", headers=h, files={"file": ("a.png", _png(), "image/png")})
    client.post("/agent/print", headers=h, files={"file": ("big.png", _png(), "image/png")}, data={"copies": "9"})
    client.post("/agent/scan", headers=h)
    assert client.get("/api/ai", headers=h).status_code == 401  # a token cannot read or erase the record
    web = {"X-PrintHub": "1"}
    client.post("/api/auth/login", data={"password": "secret123"}, headers=web)
    log = client.get("/api/ai").json()
    assert [(e["action"], bool(e["error"])) for e in log] == [("scan", False), ("print", True), ("print", False)]
    assert all(e["actor"] == "t" and e["has_file"] for e in log)
    # the copy does not depend on the temporary upload
    import shutil
    shutil.rmtree(get_settings().data_path / "uploads")
    assert client.get(f"/api/ai/{log[2]['id']}/file").content.startswith(b"%PDF")
    client.delete(f"/api/ai/{log[0]['id']}", headers=web)
    assert len(client.get("/api/ai").json()) == 2 and len(client.get("/api/ai?trash=true").json()) == 1
    client.post(f"/api/ai/{log[0]['id']}/restore", headers=web)
    assert len(client.get("/api/ai").json()) == 3


def test_mcp_upload_accepts_wrapped_and_data_url(monkeypatch):
    import asyncio
    import base64
    import io

    from PIL import Image

    from app.api import mcp, printing

    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, "PNG")
    raw = buf.getvalue()
    got = []
    monkeypatch.setattr(printing, "store_upload", lambda data, kind, name: got.append(data) or {})
    b64 = base64.b64encode(raw).decode()
    wrapped = "\n".join(b64[i:i + 20] for i in range(0, len(b64), 20))
    for sent in (wrapped, "data:image/png;base64," + b64):
        asyncio.run(mcp._call("upload_document", {"content_base64": sent}))
    assert got == [raw, raw]


def test_upload_link(client):
    h = _token(client)
    r = _rpc(client, h, "tools/call", {"name": "create_upload_link"}).json()["result"]
    link = json.loads(r["content"][0]["text"])
    path = link["url"].removeprefix("http://testserver")
    assert "<form" in client.get(path).text
    bad = client.post(path, files={"file": ("a.txt", b"hello")})
    assert bad.status_code == 400  # and the link is still usable
    ok = client.post(path, files={"file": ("a.png", _png(), "image/png")})
    assert ok.status_code == 200 and ok.json()["id"] == link["upload_id"]
    assert client.post(path, files={"file": ("a.png", _png())}).status_code == 404
    assert not client.sent
    dry = client.post("/agent/print", headers=h, data={"upload_id": link["upload_id"], "dry_run": "true"})
    assert dry.json()["sheets"] == 1
    assert client.post("/agent/upload-link", headers=_token(client, "scan")).status_code == 403


def test_upload_history(client, monkeypatch):
    from app.services import cups
    monkeypatch.setattr(cups, "job_state", lambda job: "completed")
    h = _token(client)
    b64 = base64.b64encode(_png()).decode()
    r = _rpc(client, h, "tools/call", {"name": "upload_document", "arguments": {"content_base64": b64}})
    uid = json.loads(r.json()["result"]["content"][0]["text"])["id"]
    assert client.get("/api/uploads").status_code == 401  # web login needed, a token is not enough
    w = {"X-PrintHub": "1"}
    client.post("/api/auth/login", data={"password": "secret123"}, headers=w)
    [row] = client.get("/api/uploads").json()
    assert (row["id"], row["actor"], row["status"]) == (uid, "t", "uploaded")
    client.post("/agent/print", headers=h, data={"upload_id": uid})
    assert client.get("/api/uploads").json()[0]["status"] == "printed"
    assert client.get(f"/api/uploads/{uid}/file").content.startswith(b"%PDF")
    assert client.delete(f"/api/uploads/{uid}?forever=true", headers=w).status_code == 400
    client.delete(f"/api/uploads/{uid}", headers=w)
    assert client.get("/api/uploads").json() == []
    assert client.post(f"/api/uploads/{uid}/restore", headers=w).status_code == 200
    client.delete(f"/api/uploads/{uid}", headers=w)
    assert client.delete(f"/api/uploads/{uid}?forever=true", headers=w).status_code == 200
    assert client.get(f"/api/uploads/{uid}/file").status_code == 404
    assert client.get("/api/uploads?trash=true").json() == []


def test_hardening(client, monkeypatch):
    from app import limits
    from app.services import cups
    assert cups.parse_job("status-code = client-error-not-found (Job #9 does not exist.)")["state"] == "expired"
    # no token: refused before the upload is parsed
    r = client.post("/agent/print", files={"file": ("a.png", _png())})
    assert r.status_code == 401
    h = _token(client)
    monkeypatch.setattr(limits, "max_body", lambda: 100)
    assert client.post("/agent/print", headers=h, files={"file": ("a.png", _png())}).status_code == 413
    body = [b'--B\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n\r\n', b"x" * 500, b"\r\n--B--\r\n"]
    r = client.post("/agent/print", headers={**h, "Content-Type": "multipart/form-data; boundary=B"}, content=iter(body))
    assert r.status_code in (400, 413) and "upload_id" not in r.text  # chunked: cut off while reading
    assert not client.sent
    monkeypatch.undo()
    w = {"X-PrintHub": "1"}
    client.post("/api/auth/login", data={"password": "secret123"}, headers=w)
    sid = client.post("/api/scan/session", headers=w).json()["id"]
    assert client.delete(f"/api/scan/session/{sid}/page/5", headers=w).status_code == 404
