"""Optional password mode (APP_AUTH_MODE=password).

* Password is stored only as a bcrypt hash. Either APP_PASSWORD (plain or bcrypt hash) in the env,
  or - if that is empty - the first visitor creates it on the setup screen.
* Server-side sessions in SQLite (only a SHA-256 of the cookie token is stored), rolling expiry.
* CSRF: every state-changing request must carry the X-PrintHub header (a cross-site page cannot
  add it without a CORS preflight, and we send no CORS headers).
"""
import hashlib
import secrets
import time

import bcrypt
from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from .config import get_settings
from .db.database import conn

router = APIRouter(prefix="/api/auth")
COOKIE = "printhub_session"
MIN_LEN = 6
MAX_FAILS, WINDOW = 5, 300
_fails: dict[str, list[float]] = {}


def enabled() -> bool:
    return get_settings().app_auth_mode == "password"


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def stored_hash() -> str | None:
    env = get_settings().app_password
    if env:
        return env if env.startswith("$2") else _env_hash(env)
    with conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key='password'").fetchone()
    return r["value"] if r else None


_env_cache: dict[str, str] = {}


def _env_hash(pw: str) -> str:
    if pw not in _env_cache:
        _env_cache[pw] = _hash(pw)
    return _env_cache[pw]


def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def valid_session(token: str | None) -> bool:
    if not token:
        return False
    ttl = get_settings().session_days * 86400
    now = int(time.time())
    with conn() as c:
        r = c.execute("SELECT expires FROM sessions WHERE id=?", (_token_id(token),)).fetchone()
        if not r or r["expires"] < now:
            return False
        if r["expires"] - now < ttl - 86400:  # roll forward at most once a day
            c.execute("UPDATE sessions SET expires=? WHERE id=?", (now + ttl, _token_id(token)))
    return True


def _start(request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    ttl = get_settings().session_days * 86400
    now = int(time.time())
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (now,))
        c.execute("INSERT INTO sessions(id,expires) VALUES(?,?)", (_token_id(token), now + ttl))
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, token, max_age=ttl, httponly=True, samesite="lax", secure=https)


async def guard(request: Request, call_next):
    """Middleware: CSRF header for writes, session for /api/* when password mode is on."""
    path = request.url.path
    if path.startswith("/api/"):
        if request.method not in ("GET", "HEAD", "OPTIONS") and "x-printhub" not in request.headers:
            return JSONResponse({"detail": "missing X-PrintHub header"}, 403)
        if enabled() and not path.startswith("/api/auth/") and \
                not valid_session(request.cookies.get(COOKIE)):
            return JSONResponse({"detail": "login required"}, 401)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@router.get("/state")
def state(request: Request):
    if not enabled():
        return {"enabled": False, "authed": True, "needs_setup": False}
    return {"enabled": True, "authed": valid_session(request.cookies.get(COOKIE)),
            "needs_setup": stored_hash() is None}


def _save_password(pw: str) -> None:
    if len(pw) < MIN_LEN:
        raise HTTPException(400, f"Password kam se kam {MIN_LEN} akshar ka ho")
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('password',?)", (_hash(pw),))


@router.post("/setup")
def setup(request: Request, response: Response, password: str = Form(...)):
    if not enabled() or stored_hash() is not None:
        raise HTTPException(403, "setup not allowed")
    _save_password(password)
    _start(request, response)
    return {"ok": True}


def _check(request: Request, password: str) -> None:
    ip = request.client.host if request.client else "?"
    now = time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < WINDOW]
    if len(recent) >= MAX_FAILS:
        raise HTTPException(429, "Bahut zyada galat koshish - 5 minute baad try karein")
    h = stored_hash()
    if not h or not bcrypt.checkpw(password.encode()[:72], h.encode()):
        _fails[ip] = recent + [now]
        raise HTTPException(401, "Galat password")
    _fails.pop(ip, None)


@router.post("/login")
def login(request: Request, response: Response, password: str = Form(...)):
    _check(request, password)
    _start(request, response)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, everywhere: bool = Form(False)):
    token = request.cookies.get(COOKIE)
    if valid_session(token):
        with conn() as c:
            if everywhere:
                c.execute("DELETE FROM sessions")
            else:
                c.execute("DELETE FROM sessions WHERE id=?", (_token_id(token),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.post("/password")
def change(request: Request, response: Response, current: str = Form(...), new: str = Form(...)):
    if not enabled() or get_settings().app_password:
        raise HTTPException(400, "Password env (APP_PASSWORD) se set hai ya login band hai")
    if not valid_session(request.cookies.get(COOKIE)):
        raise HTTPException(401, "login required")
    _check(request, current)
    _save_password(new)
    with conn() as c:
        c.execute("DELETE FROM sessions")  # log out other devices
    _start(request, response)
    return {"ok": True}
