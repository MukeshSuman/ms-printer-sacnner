"""Permanent record of what AI assistants printed and scanned.

Each record keeps its own copy of the document in DATA_DIR/ai, which no cleaner touches: nothing
here expires. "Delete" only hides a record (restorable), like the scan library.
"""
import io
import json
import shutil
import subprocess
from contextvars import ContextVar
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from ..config import get_settings
from ..db.database import conn
from ..services import cups

router = APIRouter(prefix="/api/ai")
MIME = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png"}
# who is calling: set when the access token is checked
ACTOR: ContextVar[tuple[str, str]] = ContextVar("actor", default=("?", ""))


def record(action: str, title: str, detail: dict, source: Path | None = None,
           job: str | None = None, error: str | None = None) -> None:
    name, client = ACTOR.get()
    with conn() as c:
        rid = c.execute("INSERT INTO ai_log(actor,client,action,title,detail,job,error) VALUES(?,?,?,?,?,?,?)",
                        (name, client, action, title, json.dumps(detail), job, error)).lastrowid
    if source and source.is_file():
        rel = f"ai/{rid}{source.suffix.lower()}"
        shutil.copyfile(source, get_settings().data_path / rel)
        with conn() as c:
            c.execute("UPDATE ai_log SET file=? WHERE id=?", (rel, rid))


@router.get("")
def listing(trash: bool = False, limit: int = 200):
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM ai_log WHERE deleted_at IS " + ("NOT NULL" if trash else "NULL") +
            " ORDER BY id DESC LIMIT ?", (min(limit, 500),))]
    for r in rows:
        r["detail"] = json.loads(r["detail"])
        r["has_file"] = bool(r.pop("file"))
        if r["job"] and r["state"] not in ("completed", "canceled", "aborted", "expired"):
            r["state"] = cups.job_state(r["job"])
            if r["state"] in ("completed", "canceled", "aborted", "expired"):
                with conn() as c:
                    c.execute("UPDATE ai_log SET state=? WHERE id=?", (r["state"], r["id"]))
    return rows


def _path(i: int) -> Path:
    with conn() as c:
        r = c.execute("SELECT file FROM ai_log WHERE id=?", (i,)).fetchone()
    p = get_settings().data_path / r["file"] if r and r["file"] else None
    if not p or not p.is_file():
        raise HTTPException(404, "file missing")
    return p


@router.get("/{i}/file")
def file(i: int):
    p = _path(i)
    return FileResponse(p, media_type=MIME.get(p.suffix, "application/octet-stream"),
                        filename=f"ai-{p.name}", content_disposition_type="inline")


@router.get("/{i}/thumb")
def thumb(i: int):
    p = _path(i)
    if p.suffix == ".pdf":
        out = subprocess.run(["pdftoppm", "-jpeg", "-r", "40", "-f", "1", "-l", "1", "-singlefile", str(p)],
                             capture_output=True, timeout=30).stdout
    else:
        from PIL import Image
        im = Image.open(p)
        im.thumbnail((360, 720))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=75)
        out = b.getvalue()
    return Response(out, media_type="image/jpeg")


@router.delete("/{i}")
def hide(i: int):
    with conn() as c:
        c.execute("UPDATE ai_log SET deleted_at=datetime('now','localtime') WHERE id=?", (i,))
    return {"ok": True}


@router.post("/{i}/restore")
def restore(i: int):
    with conn() as c:
        c.execute("UPDATE ai_log SET deleted_at=NULL WHERE id=?", (i,))
    return {"ok": True}
