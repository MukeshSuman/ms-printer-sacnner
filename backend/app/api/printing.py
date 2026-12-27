import json
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from ..config import get_settings
from ..db.database import conn
from ..services import cups, pdf
from . import history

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
    return await run_in_threadpool(store_upload, *await read_upload(file))


async def read_upload(file: UploadFile) -> tuple[bytes, str, str]:
    """Size- and type-checked (data, kind, name) of a multipart file."""
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File {s.max_upload_mb} MB se badi hai")
    kind = pdf.sniff(data)
    if not kind:
        raise HTTPException(400, "Sirf PDF, JPG ya PNG chalega")
    return data, kind, Path(file.filename or "document").name[:80]


def store_upload(data: bytes, kind: str, name: str, uid: str = "", keep: bool = True) -> dict:
    """Save a printable document (images become A4 PDF). Used by upload and 'print this scan'."""
    s = get_settings()
    uid = uid or uuid.uuid4().hex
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
    if keep:
        history.add(uid, name, kind, pages)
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
        if r["state"] in ("completed", "canceled", "aborted", "expired"):
            with conn() as c:
                c.execute("UPDATE print_jobs SET final_state=? WHERE id=?", (r["state"], r["id"]))
        r["reprintable"] = (get_settings().data_path / "uploads" / r["upload_id"] / "doc.pdf").exists()
    return rows


def _record(job: str, uid: str, title: str, color: bool, pages: str) -> None:
    with conn() as c:
        c.execute("INSERT INTO print_jobs(cups_job,upload_id,title,color,copies,pages,options,total)"
                  " VALUES(?,?,?,?,1,?,?,?)", (job, uid, title, int(color), pages, '{"duplex": true}',
                                               len(pages.split(","))))


def _printer(color: bool) -> dict:
    p = cups.config()["color" if color else "bw"]
    if not p["queue"]:
        raise HTTPException(400, "Is mode ke liye koi printer nahi chuna gaya (Settings > Printer)")
    return p


def _send(file: Path, color: bool, title: str) -> str:
    try:
        return cups.submit(file, color, 1, "", "auto", True, title)
    except RuntimeError as e:
        history.failed(file.parent.name, str(e))
        raise HTTPException(502, f"Print nahi ho paya: {e}")


@router.get("/duplex")
def duplex_pending():
    """Manual duplex jobs whose back side has not been printed yet."""
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM duplex WHERE back_job IS NULL AND dismissed=0 ORDER BY id DESC LIMIT 5")]
    out = []
    for r in rows:
        if (get_settings().data_path / "uploads" / r["upload_id"] / f"back-{r['id']}.pdf").exists():
            r["front_state"] = cups.job_state(r["front_job"])
            out.append(r)
    return out


@router.post("/duplex/{did}/back")
def duplex_back(did: int):
    with conn() as c:
        r = c.execute("SELECT * FROM duplex WHERE id=? AND back_job IS NULL AND dismissed=0", (did,)).fetchone()
    if not r:
        raise HTTPException(404, "Ye duplex job ab pending nahi hai")
    if cups.job_state(r["front_job"]) in ("pending", "processing"):
        raise HTTPException(409, "Pehli side abhi print ho rahi hai, rukiye")
    back = _dir(r["upload_id"]) / f"back-{did}.pdf"
    if not back.exists():
        raise HTTPException(404, "File expire ho gayi, dobara upload karein")
    job = _send(back, bool(r["color"]), f"{r['title']} (back)")
    with conn() as c:
        c.execute("UPDATE duplex SET back_job=? WHERE id=?", (job, did))
    _record(job, r["upload_id"], f"{r['title']} (back)", bool(r["color"]), r["back_pages"])
    return {"job": job}


@router.delete("/duplex/{did}")
def duplex_dismiss(did: int):
    with conn() as c:
        c.execute("UPDATE duplex SET dismissed=1 WHERE id=?", (did,))
    return {"ok": True}


@router.post("/{uid}/duplex")
def duplex_start(uid: str, color: bool = Form(False), pages: str = Form(""), flip: str = Form("book"),
                 dark: int = Form(0)):
    """Print the front sides now; the back sides wait until the user has reloaded the paper."""
    d = _dir(uid)
    _printer(color)
    meta = json.loads((d / "meta.json").read_text())
    tag = uuid.uuid4().hex[:8]
    front, back = d / f"front-{tag}.pdf", d / f"back-{tag}.pdf"
    try:
        sel = pdf.parse_range(pages, meta["pages"])
        pdf.duplex_split(d / "doc.pdf", sel, flip, front, back)
        if dark > 0 and not color:
            for side in (front, back):
                flat = side.with_name("dark-" + side.name)
                pdf.darken_pdf(side, list(range(1, pdf.page_count(side) + 1)), dark, flat)
                flat.replace(side)
    except ValueError as e:
        raise HTTPException(400, str(e))
    job = _send(front, color, f"{meta['name']} (front)")
    with conn() as c:
        did = c.execute("INSERT INTO duplex(upload_id,title,color,sheets,back_pages,front_job) VALUES(?,?,?,?,?,?)",
                        (uid, meta["name"], int(color), (len(sel) + 1) // 2,
                         ",".join(map(str, sel[1::2])), job)).lastrowid
    back.rename(d / f"back-{did}.pdf")
    _record(job, uid, f"{meta['name']} (front)", color, ",".join(map(str, sel[0::2])))
    return {"id": did, "job": job, "sheets": (len(sel) + 1) // 2}


@router.get("/{uid}")
def upload_meta(uid: str):
    d = _dir(uid)
    return {"id": uid, **json.loads((d / "meta.json").read_text())}


@router.get("/{uid}/page/{n}")
def preview(uid: str, n: int, gray: bool = False, dpi: int = 80, dark: int = 0):
    d = _dir(uid)
    pages = json.loads((d / "meta.json").read_text())["pages"]
    if not 1 <= n <= pages:
        raise HTTPException(404, "no such page")
    dpi = min(max(dpi, 40), 150)
    dark = min(max(dark, 0), 100) if gray else 0  # darkness is a black & white option only
    cache = d / f"p{n}_{dpi}_{'g' if gray else 'c'}{dark}.jpg"
    if not cache.exists():
        jpeg = pdf.render_page(d / "doc.pdf", n, dpi, gray)
        cache.write_bytes(pdf.darken_jpeg(jpeg, dark) if dark else jpeg)
    return Response(cache.read_bytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=300"})


@router.post("/{uid}/submit")
def submit(uid: str, color: bool = Form(False), copies: int = Form(1), pages: str = Form(""),
           orientation: str = Form("auto"), fit: bool = Form(True), dark: int = Form(0),
           reverse: bool | None = Form(None), sides: str = Form(""), media: str = Form("A4")):
    """reverse: None = whatever leaves page 1 on top. sides: '' | 'book' | 'calendar' (printer's own duplex)."""
    d = _dir(uid)
    printer = _printer(color)
    meta = json.loads((d / "meta.json").read_text())
    if not 1 <= copies <= 50:
        raise HTTPException(400, "copies 1 se 50 ke beech")
    if orientation not in ("auto", "portrait", "landscape"):
        raise HTTPException(400, "bad orientation")
    if media not in cups.MEDIA:
        raise HTTPException(400, "bad paper size")
    if sides not in ("", "book", "calendar") or (sides and not printer["auto_duplex"]):
        raise HTTPException(400, "Ye printer apne aap dono taraf nahi chhapta")
    try:
        sel = pdf.parse_range(pages, meta["pages"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    pages_arg = pages.replace(" ", "") if pages.strip() else ""
    # A face-up printer needs the last page first to leave page 1 on top; a face-down one does not.
    # Never reverse the printer's own duplex: it would swap fronts and backs.
    if reverse is None:
        reverse = printer["face_up"]
    order = sel[::-1] if reverse and len(sel) > 1 and not sides else sel
    file, lp_pages = d / "doc.pdf", pages_arg
    if (dark > 0 and not color) or order != sel:
        file, lp_pages = d / f"job-{uuid.uuid4().hex[:8]}.pdf", ""  # holds only the chosen pages, in print order
        try:
            if dark > 0 and not color:
                pdf.darken_pdf(d / "doc.pdf", order, dark, file)
            else:
                pdf.select_pages(d / "doc.pdf", order, file)
        except ValueError as e:
            raise HTTPException(400, str(e))
    edge = ""
    if sides:
        short = pdf.short_edge(d / "doc.pdf", sel[0], sides) if orientation == "auto" else \
            pdf.rotate_back_needed(orientation == "landscape", sides)
        edge = "two-sided-short-edge" if short else "two-sided-long-edge"
    sheets = ((len(sel) + 1) // 2 if sides else len(sel)) * copies
    try:
        job = cups.submit(file, color, copies, lp_pages, orientation, fit, meta["name"], edge, media)
    except RuntimeError as e:
        history.failed(file.parent.name, str(e))
        raise HTTPException(502, f"Print nahi ho paya: {e}")
    with conn() as c:
        c.execute("INSERT INTO print_jobs(cups_job,upload_id,title,color,copies,pages,options,total)"
                  " VALUES(?,?,?,?,?,?,?,?)",
                  (job, uid, meta["name"], int(color), copies, pages_arg,
                   json.dumps({"orientation": orientation, "fit": fit, "sides": sides, "media": media}), sheets))
    return {"job": job, "sheets": sheets}


def _own(job: str):
    with conn() as c:
        if not c.execute("SELECT 1 FROM print_jobs WHERE cups_job=?", (job,)).fetchone():
            raise HTTPException(404, "not an app job")


def _per_page(color: bool, queue: str) -> float:
    """Seconds per sheet learned from this printer's finished jobs (default until we have some)."""
    with conn() as c:
        rows = c.execute("SELECT seconds*1.0/total FROM print_jobs WHERE color=? AND seconds>0 AND total>0"
                         " AND substr(cups_job,1,?)=? ORDER BY id DESC LIMIT 8",
                         (int(color), len(queue) + 1, queue + "-")).fetchall()
    return sum(r[0] for r in rows) / len(rows) if rows else (35.0 if color else 20.0)


@router.get("/job/{job}")
def job_status(job: str):
    _own(job)
    queue = job.rpartition("-")[0]
    info = cups.job_info(job)
    with conn() as c:
        row = c.execute("SELECT id,color,total,seconds FROM print_jobs WHERE cups_job=? ORDER BY id DESC", (job,)).fetchone()
        if info["state"] == "completed" and not row["seconds"] and info["finished"] > info["started"] > 0:
            c.execute("UPDATE print_jobs SET seconds=? WHERE id=?", (info["finished"] - info["started"], row["id"]))
    return {"job": job, "state": info["state"], "printer": cups.printer_state(queue=queue),
            "progress": cups.progress(info, row["total"] or 1, _per_page(bool(row["color"]), queue), time.time())}


@router.delete("/job/{job}")
def cancel(job: str):
    _own(job)  # only cancel jobs this app created
    return {"canceled": cups.cancel(job)}
