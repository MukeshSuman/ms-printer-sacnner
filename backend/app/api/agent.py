"""Plain HTTP API for AI assistants and scripts, authorised by an access token (no cookies).

Everything reuses the same code paths as the web UI; the extra rules are the token scopes and a
per-job sheet limit.
"""
import secrets
import time
import uuid

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse

from ..config import get_settings
from ..services import pdf
from . import ailog, library, printing, scanning, tokens

router = APIRouter(prefix="/agent")

LINK_TTL = 600
_links: dict[str, tuple[str, float, tuple[str, str]]] = {}  # ticket -> (upload_id, expires, who); lost on restart


def new_upload_link(request: Request) -> dict:
    """A one-time URL that accepts one file without the token, so file bytes never pass through the AI."""
    now = time.time()
    for k in [k for k, (_, exp, _who) in _links.items() if exp < now]:
        del _links[k]
    ticket, uid = secrets.token_urlsafe(24), uuid.uuid4().hex
    _links[ticket] = (uid, now + LINK_TTL, ailog.ACTOR.get())
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    url = f"{proto}://{request.headers['host']}/agent/drop/{ticket}"
    return {"upload_id": uid, "url": url, "curl": f"curl -F file=@document.pdf {url}",
            "expires_in_seconds": LINK_TTL,
            "next": "Run curl with the real file, or give the person the url to open and pick the file. "
                    "Then call print_document with this upload_id (dry_run=true first)."}


def _page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                        "<title>PrintHub upload</title><body style='font:18px sans-serif;padding:24px'>"
                        f"{body}", status, headers={"Cache-Control": "no-store"})


def _link(ticket: str) -> tuple[str, float, tuple[str, str]]:
    link = _links.get(ticket)
    if not link or link[1] < time.time():
        raise HTTPException(404, "upload link expired or already used - ask for a new one")
    return link


@router.get("/drop/{ticket}")
def drop_form(ticket: str):
    _link(ticket)
    return _page("<h3>PrintHub</h3><form method=post enctype=multipart/form-data>"
                 "<input type=file name=file accept='application/pdf,image/jpeg,image/png' required><p>"
                 "<button style='font-size:18px;padding:10px 20px'>Upload</button></form>"
                 "<p>Upload only; nothing is printed yet.")


@router.post("/drop/{ticket}")
async def drop(request: Request, ticket: str, file: UploadFile = File(...)):
    link = _link(ticket)
    del _links[ticket]  # taken before any await, so two posts cannot both use it
    ailog.ACTOR.set(link[2])  # the history shows whose link it was
    try:
        data, kind, name = await printing.read_upload(file)
        saved = await run_in_threadpool(printing.store_upload, data, kind, name, link[0])
    except BaseException:
        _links[ticket] = link  # a wrong file must not burn the link
        raise
    if "text/html" in request.headers.get("accept", ""):
        return _page(f"<h3>Uploaded ({saved['pages']} page)</h3><p>Go back to your assistant and say it is done.")
    return saved

HELP = """PrintHub: print and scan on the home printer. Send `Authorization: Bearer <token>` on every call.

GET  /agent/status                 printer and scanner state
POST /agent/upload-link            one-time URL that takes one file without the token
POST /agent/print                  multipart: file=@doc.pdf (PDF/JPG/PNG) or upload_id=...;
                                   color=false copies=1 pages="1-3" dry_run=false
GET  /agent/jobs/{job}             print progress
POST /agent/scan                   color=false dpi=300 format=pdf|jpg|png title=...
GET  /agent/scans/{id}/file        download a saved scan

Printing uses real paper and ink: confirm with the person first (dry_run=true shows the sheet count).
Scanning needs the page to be on the scanner glass already.
"""


@router.get("", response_class=PlainTextResponse)
def help_(request: Request):
    tokens.require(request)
    return HELP


def status_info() -> dict:
    p = printing.cups.printer_state(False)
    return {"printer": p["state"], "messages": [m["text"] for m in p["messages"]],
            "color_available": bool(printing.cups.queue_for(True)), "scanner_busy": scanning.scanning.LOCK.locked(), "max_sheets": get_settings().agent_max_sheets}


async def status_full() -> dict:
    return {**await run_in_threadpool(status_info), "scanner": await scanning.escl.status()}


@router.get("/status")
async def status(request: Request):
    tokens.require(request)
    return await status_full()


def do_print(upload_id: str, color: bool, copies: int, pages: str, dry_run: bool) -> dict:
    meta = printing.upload_meta(upload_id)
    detail = {"color": color, "copies": copies, "pages": pages or "all"}
    doc = get_settings().data_path / "uploads" / upload_id / "doc.pdf"
    try:
        try:
            sheets = len(pdf.parse_range(pages, meta["pages"])) * copies
        except ValueError as e:
            raise HTTPException(400, str(e))
        limit = get_settings().agent_max_sheets
        if sheets > limit:
            raise HTTPException(400, f"{sheets} sheets is over the limit of {limit} per job")
        if dry_run:  # nothing happens, so nothing to record
            return {"dry_run": True, "upload_id": upload_id, "sheets": sheets, "color": color}
        result = printing.submit(upload_id, color, copies, pages, "auto", True, 0, None, "", "A4")
    except HTTPException as e:
        if not dry_run:
            ailog.record("print", meta["name"], detail, doc, error=str(e.detail))
        raise
    ailog.record("print", meta["name"], {**detail, "sheets": sheets}, doc, job=result["job"])
    return result


@router.post("/print")
async def print_(request: Request, file: UploadFile | None = File(None), upload_id: str = Form(""),
                 color: bool = Form(False), copies: int = Form(1), pages: str = Form(""),
                 dry_run: bool = Form(False)):
    tokens.require(request, "print")
    if file:
        upload_id = (await printing.upload(file))["id"]
    if not upload_id:
        raise HTTPException(400, "send file or upload_id")
    return await run_in_threadpool(do_print, upload_id, color, copies, pages, dry_run)


@router.post("/upload-link")
def upload_link(request: Request):
    tokens.require(request, "print")
    return new_upload_link(request)


@router.get("/jobs/{job}")
def job(request: Request, job: str):
    tokens.require(request, "print")
    return printing.job_status(job)


async def do_scan(color: bool, dpi: int, fmt: str, title: str) -> dict:
    if fmt not in ("pdf", "jpg", "png"):
        raise HTTPException(400, "format must be pdf, jpg or png")
    detail = {"color": color, "dpi": dpi, "format": fmt}
    try:
        jpeg = await scanning._scan("AI scan", dpi, "RGB24" if color else "Grayscale8", "full")
    except HTTPException as e:
        ailog.record("scan", title or "Scan", detail, error=str(e.detail))
        raise
    sid = scanning.scanning.create()
    scanning.scanning.add_page(sid, jpeg, dpi, "RGB24" if color else "Grayscale8")
    saved = await run_in_threadpool(scanning.finish, sid, fmt, title, "balanced", 90)
    ailog.record("scan", saved["title"], detail, library._file(library._row(saved["id"])))
    return {**saved, "download": f"/agent/scans/{saved['id']}/file"}


@router.post("/scan")
async def scan(request: Request, color: bool = Form(False), dpi: int = Form(300),
               format: str = Form("pdf"), title: str = Form("")):
    tokens.require(request, "scan")
    return await do_scan(color, dpi, format, title)


@router.get("/scans/{i}/file")
def scan_file(request: Request, i: int):
    tokens.require(request, "scan")
    return library.download(i, False)
