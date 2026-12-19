"""Scan library. Delete = soft delete into DATA_DIR/trash (restorable); nothing is ever hard-deleted here."""
import io
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException
from fastapi.responses import FileResponse, Response

from ..config import get_settings
from ..db.database import conn
from .printing import store_upload

router = APIRouter(prefix="/api/library")
MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png", "zip": "application/zip"}


def _row(i: int):
    with conn() as c:
        r = c.execute("SELECT * FROM scans WHERE id=?", (i,)).fetchone()
    if not r:
        raise HTTPException(404)
    return dict(r)


def _file(r: dict) -> Path:
    base = get_settings().data_path
    p = (base / r["path"]).resolve()
    if base not in p.parents or not p.exists():
        raise HTTPException(404, "file missing")
    return p


@router.get("")
def listing(q: str = "", trash: bool = False):
    sql = "SELECT * FROM scans WHERE deleted_at IS " + ("NOT NULL" if trash else "NULL")
    args: list = []
    if q:
        sql += " AND (title LIKE ? OR created_at LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    with conn() as c:
        return [dict(r) for r in c.execute(sql + " ORDER BY id DESC LIMIT 200", args)]


@router.get("/{i}/file")
def download(i: int, inline: bool = False):
    r = _row(i)
    p = _file(r)
    name = f"{r['title']}.{r['fmt']}".replace("/", "-")
    return FileResponse(p, media_type=MIME.get(r["fmt"], "application/octet-stream"),
                        filename=name, content_disposition_type="inline" if inline else "attachment")


@router.get("/{i}/thumb")
def thumb(i: int):
    r = _row(i)
    p = _file(r)
    if r["fmt"] in ("jpg", "png"):
        from PIL import Image
        im = Image.open(p)
        im.thumbnail((360, 720))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=75)
        return Response(b.getvalue(), media_type="image/jpeg")
    if r["fmt"] == "pdf":
        out = subprocess.run(["pdftoppm", "-jpeg", "-r", "40", "-f", "1", "-l", "1", "-singlefile", str(p)],
                             capture_output=True, timeout=30)
        return Response(out.stdout, media_type="image/jpeg")
    raise HTTPException(404, "no preview")


@router.post("/{i}/print")
def to_print(i: int):
    """Copy a saved scan into the print area (preview first, nothing is printed here)."""
    r = _row(i)
    if r["deleted_at"] or r["fmt"] == "zip":
        raise HTTPException(400, "Is file ko seedha print nahi kar sakte")
    return store_upload(_file(r).read_bytes(), r["fmt"], f"{r['title']}.{r['fmt']}", keep=False)  # already in the library


@router.post("/{i}/rename")
def rename(i: int, title: str = Form(...)):
    _row(i)
    title = title.strip()[:120]
    if not title:
        raise HTTPException(400)
    with conn() as c:
        c.execute("UPDATE scans SET title=? WHERE id=?", (title, i))
    return {"ok": True}


@router.delete("/{i}")
def soft_delete(i: int):
    r = _row(i)
    base = get_settings().data_path
    src = _file(r)
    dst = base / "trash" / f"{i}_{src.name}"
    shutil.move(src, dst)
    with conn() as c:
        c.execute("UPDATE scans SET deleted_at=datetime('now','localtime'), path=? WHERE id=?",
                  (f"trash/{dst.name}", i))
    return {"ok": True}


@router.post("/{i}/restore")
def restore(i: int):
    r = _row(i)
    if not r["deleted_at"]:
        raise HTTPException(400, "not deleted")
    base = get_settings().data_path
    src = _file(r)
    name = src.name.split("_", 1)[1]
    ym = name[:6]
    dst = base / "scans" / ym[:4] / ym[4:6] / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(src, dst)
    with conn() as c:
        c.execute("UPDATE scans SET deleted_at=NULL, path=? WHERE id=?", (str(dst.relative_to(base)), i))
    return {"ok": True}
