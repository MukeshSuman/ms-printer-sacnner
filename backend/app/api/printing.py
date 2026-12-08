import json
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from ..config import get_settings
from ..db.database import conn
from ..services import cups, pdf

router = APIRouter(prefix="/api/print")


def _dir(upload_id: str) -> Path:
    if not upload_id.isalnum():
        raise HTTPException(400, "bad id")
    d = get_settings().data_path / "uploads" / upload_id
    if not d.is_dir():
        raise HTTPException(404, "upload expired or not found")
    return d


@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File {s.max_upload_mb} MB se badi hai")
    kind = pdf.sniff(data)
    if not kind:
        raise HTTPException(400, "Sirf PDF, JPG ya PNG chalega")
    return store_upload(data, kind, Path(file.filename or "document").name[:80])


def store_upload(data: bytes, kind: str, name: str) -> dict:
    """Save a printable document (images become A4 PDF). Used by upload and 'print this scan'."""
    s = get_settings()
    uid = uuid.uuid4().hex
    d = s.data_path / "uploads" / uid
    d.mkdir()
    try:
        out = data if kind == "pdf" else pdf.image_to_pdf(data)
        (d / "doc.pdf").write_bytes(out)
        pages = pdf.page_count(d / "doc.pdf")
    except Exception:
        for f in d.glob("*"):
            f.unlink()
        d.rmdir()
        raise HTTPException(400, "File padh nahi paye (corrupt ya password-protected)")
    (d / "meta.json").write_text(json.dumps({"name": name, "kind": kind, "pages": pages}))
    return {"id": uid, "name": name, "kind": kind, "pages": pages}


@router.get("/printer")
def printer(color: bool = False):
    return cups.printer_state(color)


@router.get("/jobs")
def jobs(limit: int = 20):
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM print_jobs ORDER BY id DESC LIMIT ?", (min(limit, 100),))]
    for r in rows:
        r["state"] = r.pop("final_state", None) or cups.job_state(r["cups_job"])
        if r["state"] in ("completed", "canceled", "aborted"):
            with conn() as c:
                c.execute("UPDATE print_jobs SET final_state=? WHERE id=?", (r["state"], r["id"]))
        r["reprintable"] = (get_settings().data_path / "uploads" / r["upload_id"] / "doc.pdf").exists()
    return rows


@router.get("/{uid}")
def upload_meta(uid: str):
    d = _dir(uid)
    return {"id": uid, **json.loads((d / "meta.json").read_text())}


@router.get("/{uid}/page/{n}")
def preview(uid: str, n: int, gray: bool = False, dpi: int = 80):
    d = _dir(uid)
    pages = json.loads((d / "meta.json").read_text())["pages"]
    if not 1 <= n <= pages:
        raise HTTPException(404, "no such page")
    cache = d / f"p{n}_{dpi}_{'g' if gray else 'c'}.jpg"
    if not cache.exists():
        cache.write_bytes(pdf.render_page(d / "doc.pdf", n, min(max(dpi, 40), 150), gray))
    return Response(cache.read_bytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=300"})


@router.post("/{uid}/submit")
def submit(uid: str, color: bool = Form(False), copies: int = Form(1), pages: str = Form(""),
           orientation: str = Form("auto"), fit: bool = Form(True)):
    d = _dir(uid)
    meta = json.loads((d / "meta.json").read_text())
    if not 1 <= copies <= 50:
        raise HTTPException(400, "copies 1 se 50 ke beech")
    if orientation not in ("auto", "portrait", "landscape"):
        raise HTTPException(400, "bad orientation")
    try:
        sel = pdf.parse_range(pages, meta["pages"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    pages_arg = pages.replace(" ", "") if pages.strip() else ""
    try:
        job = cups.submit(d / "doc.pdf", color, copies, pages_arg, orientation, fit,
                          meta["name"])
    except RuntimeError as e:
        raise HTTPException(502, f"Print nahi ho paya: {e}")
    with conn() as c:
        c.execute("INSERT INTO print_jobs(cups_job,upload_id,title,color,copies,pages,options)"
                  " VALUES(?,?,?,?,?,?,?)",
                  (job, uid, meta["name"], int(color), copies, pages_arg,
                   json.dumps({"orientation": orientation, "fit": fit})))
    return {"job": job, "sheets": len(sel) * copies}


def _own(job: str):
    with conn() as c:
        if not c.execute("SELECT 1 FROM print_jobs WHERE cups_job=?", (job,)).fetchone():
            raise HTTPException(404, "not an app job")


@router.get("/job/{job}")
def job_status(job: str):
    _own(job)
    return {"job": job, "state": cups.job_state(job), "printer": cups.printer_state("COLOR" in job)}


@router.delete("/job/{job}")
def cancel(job: str):
    _own(job)  # only cancel jobs this app created
    return {"canceled": cups.cancel(job)}
