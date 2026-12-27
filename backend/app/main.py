import asyncio
import logging
import shutil
import subprocess
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from . import auth
from .api import agent, ailog, health, history, library, mcp, printers, printing, scanning, tokens
from .config import ROOT, get_settings
from .limits import BodyLimit


def clean_once():
    """Delete temp print uploads older than UPLOAD_RETENTION_HOURS (not scans, not history)."""
    s = get_settings()
    cutoff = time.time() - s.upload_retention_hours * 3600
    for d in (s.data_path / "uploads").iterdir():
        if d.is_dir() and d.stat().st_mtime < cutoff:
            shutil.rmtree(d, ignore_errors=True)
    for d in (s.data_path / "sessions").glob("*"):  # abandoned scan sessions
        if d.is_dir() and d.stat().st_mtime < time.time() - 24 * 3600:
            shutil.rmtree(d, ignore_errors=True)


async def cleaner():
    while True:
        try:
            clean_once()
        except OSError:  # one bad file must not stop cleaning for good
            logging.getLogger("uvicorn.error").exception("cleanup failed")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_):
    get_settings()
    t = asyncio.create_task(cleaner())
    yield
    t.cancel()


app = FastAPI(title="PrintHub", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(auth.guard)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(BodyLimit)


@app.exception_handler(subprocess.TimeoutExpired)
@app.exception_handler(ValueError)
def unreadable(_request, exc):
    logging.getLogger("uvicorn.error").warning("could not process: %r", exc)
    return JSONResponse({"detail": "File process nahi ho payi (bahut badi ya kharab)"}, 422)


app.include_router(auth.router)
app.include_router(health.router)
app.include_router(printing.router)
app.include_router(printers.router)
app.include_router(scanning.router)
app.include_router(library.router)
app.include_router(tokens.router)
app.include_router(ailog.router)
app.include_router(history.router)
app.include_router(agent.router)
app.include_router(mcp.router)

DIST = ROOT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (DIST / path).resolve()
        f = f if f.is_file() and DIST in f.parents else DIST / "index.html"
        # stable file names must be revalidated, or a CDN (Cloudflare) keeps serving the old app
        return FileResponse(f, headers={"Cache-Control": "no-cache"})
