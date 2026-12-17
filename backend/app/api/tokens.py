"""Access tokens for AI assistants / scripts. Managed from the web UI (normal session + CSRF rules)."""
import hashlib
import secrets

from fastapi import APIRouter, Form, HTTPException, Request

from ..db.database import conn
from .ailog import ACTOR

router = APIRouter(prefix="/api/tokens")
SCOPES = ("print", "scan")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require(request: Request, scope: str | None = None) -> set[str]:
    """Check `Authorization: Bearer <token>`. Returns the token's scopes."""
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    row = None
    if kind.lower() == "bearer" and token:
        with conn() as c:
            row = c.execute("SELECT id,name,scopes FROM api_tokens WHERE hash=?", (_hash(token.strip()),)).fetchone()
            if row:
                c.execute("UPDATE api_tokens SET last_used=datetime('now','localtime') WHERE id=?", (row["id"],))
    if not row:
        raise HTTPException(401, "valid access token required", headers={"WWW-Authenticate": "Bearer"})
    ACTOR.set((row["name"], request.headers.get("user-agent", "")[:80]))
    scopes = set(row["scopes"].split(","))
    if scope and scope not in scopes:
        raise HTTPException(403, f"this token is not allowed to {scope}")
    return scopes


@router.get("")
def listing():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT id,name,scopes,created_at,last_used FROM api_tokens ORDER BY id DESC")]


@router.post("")
def create(name: str = Form(...), scopes: str = Form("print,scan")):
    wanted = [s for s in SCOPES if s in scopes.split(",")]
    if not wanted or not name.strip():
        raise HTTPException(400, "name and at least one permission are required")
    token = "ph_" + secrets.token_urlsafe(32)
    with conn() as c:
        c.execute("INSERT INTO api_tokens(name,hash,scopes) VALUES(?,?,?)",
                  (name.strip()[:40], _hash(token), ",".join(wanted)))
    return {"token": token}  # shown once


@router.delete("/{tid}")
def revoke(tid: int):
    with conn() as c:
        c.execute("DELETE FROM api_tokens WHERE id=?", (tid,))
    return {"ok": True}
