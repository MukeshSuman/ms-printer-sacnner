"""Plain HTTP API for AI assistants and scripts, authorised by an access token (no cookies).

Everything reuses the same code paths as the web UI; the extra rules are the token scopes and a
per-job sheet limit.
"""
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from ..config import get_settings
from ..services import pdf
from . import ailog, library, printing, scanning, tokens

router = APIRouter(prefix="/agent")

HELP = """PrintHub: print and scan on the home printer. Send `Authorization: Bearer <token>` on every call.

GET  /agent/status                 printer and scanner state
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
            "scanner_busy": scanning.scanning.LOCK.locked(), "max_sheets": get_settings().agent_max_sheets}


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
        result = printing.submit(upload_id, color, copies, pages, "auto", True, 0, True)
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
