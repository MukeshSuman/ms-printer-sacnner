"""Every uploaded document, kept until someone deletes it, with what became of it.

The working copy in uploads/ still expires; the copy in history/ does not.
"""
import json
import os
import shutil
import subprocess

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from ..config import get_settings
from ..db.database import conn
from ..services import cups
from .ailog import ACTOR

router = APIRouter(prefix="/api/uploads")
FINAL = ("completed", "canceled", "aborted", "expired")


def add(uid: str, name: str, kind: str, pages: int) -> None:
    s = get_settings()
    shutil.copyfile(s.data_path / "uploads" / uid / "doc.pdf", s.data_path / "history" / f"{uid}.pdf")
    actor = ACTOR.get()[0]
    with conn() as c:
        c.execute("INSERT INTO uploads(id,name,kind,pages,actor) VALUES(?,?,?,?,?)",
                  (uid, name, kind, pages, "" if actor == "?" else actor))  # "" = the web app


def failed(uid: str, error: str) -> None:
    with conn() as c:
        c.execute("UPDATE uploads SET error=? WHERE id=?", (error[:200], uid))


def _status(c, uid: str, error: str | None) -> str:
    """uploaded (never sent) | failed | printing | printed | cancelled | back_pending | sent (outcome forgotten)"""
    jobs = c.execute("SELECT id,cups_job,final_state FROM print_jobs WHERE upload_id=? ORDER BY id DESC",
                     (uid,)).fetchall()
    if not jobs:
        return "failed" if error else "uploaded"
    for (did,) in c.execute("SELECT id FROM duplex WHERE upload_id=? AND back_job IS NULL AND dismissed=0", (uid,)):
        if (get_settings().data_path / "uploads" / uid / f"back-{did}.pdf").exists():  # still printable
            return "back_pending"
    state = jobs[0]["final_state"] or cups.job_state(jobs[0]["cups_job"])
    if state in FINAL and not jobs[0]["final_state"]:
        c.execute("UPDATE print_jobs SET final_state=? WHERE id=?", (state, jobs[0]["id"]))
        c.commit()  # do not hold the write lock while asking CUPS about the next row
    return {"completed": "printed", "canceled": "cancelled", "aborted": "failed", "expired": "sent",
            "unknown": "sent"}.get(state, "printing")


@router.get("")
def listing(trash: bool = False):
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM uploads WHERE deleted_at IS " + ("NOT NULL" if trash else "NULL") +
            " ORDER BY at DESC, rowid DESC LIMIT 200")]
        for r in rows:
            r["status"] = _status(c, r["id"], r["error"])
    return rows


def _row(uid: str) -> dict:
    with conn() as c:
        r = c.execute("SELECT * FROM uploads WHERE id=?", (uid,)).fetchone()
    if not r:
        raise HTTPException(404, "no such upload")
    return dict(r)


def _path(uid: str):
    _row(uid)  # only ids we recorded ever reach the file system
    p = get_settings().data_path / "history" / f"{uid}.pdf"
    if not p.is_file():
        raise HTTPException(404, "file missing")
    return p


@router.get("/{uid}/file")
def file(uid: str):
    return FileResponse(_path(uid), media_type="application/pdf", filename=f"upload-{uid[:8]}.pdf",
                        content_disposition_type="inline", headers={"Cache-Control": "private, no-store"})


@router.get("/{uid}/thumb")
def thumb(uid: str):
    out = subprocess.run(["pdftoppm", "-jpeg", "-r", "40", "-f", "1", "-l", "1", "-singlefile", str(_path(uid))],
                         capture_output=True, timeout=30).stdout
    return Response(out, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@router.post("/{uid}/print")
def to_print(uid: str):
    """Bring the file back to the print screen under the same id. Nothing is printed here."""
    r, src = _row(uid), _path(uid)
    d = get_settings().data_path / "uploads" / uid
    d.mkdir(exist_ok=True)
    shutil.copyfile(src, d / "doc.pdf")
    os.utime(d)  # a re-opened upload gets a fresh retention period
    meta = {"name": r["name"], "kind": r["kind"], "pages": r["pages"]}
    (d / "meta.json").write_text(json.dumps(meta))
    return {"id": uid, **meta}


@router.delete("/{uid}")
def delete(uid: str, forever: bool = False):
    """Hide (restorable). forever=true, only from the trash, removes the file - for private documents."""
    r = _row(uid)
    with conn() as c:
        if not forever:
            c.execute("UPDATE uploads SET deleted_at=datetime('now','localtime') WHERE id=?", (uid,))
            return {"ok": True}
        if not r["deleted_at"]:
            raise HTTPException(400, "move it to the trash first")
        c.execute("DELETE FROM uploads WHERE id=?", (uid,))
    s = get_settings().data_path
    (s / "history" / f"{uid}.pdf").unlink(missing_ok=True)
    shutil.rmtree(s / "uploads" / uid, ignore_errors=True)
    return {"ok": True}


@router.post("/{uid}/restore")
def restore(uid: str):
    _row(uid)
    with conn() as c:
        c.execute("UPDATE uploads SET deleted_at=NULL WHERE id=?", (uid,))
    return {"ok": True}
