import asyncio
import shutil

from fastapi import APIRouter

from ..config import get_settings
from ..db.database import conn
from ..services import cups, escl

router = APIRouter()


@router.get("/healthz")
async def healthz():
    s = get_settings()
    q = await asyncio.to_thread(cups.queues_present)  # never block the event loop
    sc = await escl.status()
    free = shutil.disk_usage(s.data_path).free // (1024 * 1024)
    cups_ok = any(q.values())
    return {"ok": cups_ok and all(q.values()) and sc != "unreachable",
            "cups_reachable": cups_ok, "queues": q, "escl": sc, "disk_free_mb": free}


@router.get("/api/info")
def info():
    """Storage + retention facts for the Settings screen."""
    s = get_settings()
    du = shutil.disk_usage(s.data_path)
    with conn() as c:
        n, size = c.execute("SELECT COUNT(*), COALESCE(SUM(size),0) FROM scans WHERE deleted_at IS NULL").fetchone()
        trash = c.execute("SELECT COUNT(*) FROM scans WHERE deleted_at IS NOT NULL").fetchone()[0]
    return {"scans": n, "scans_bytes": size, "trash": trash, "disk_free": du.free, "disk_total": du.total,
            "upload_retention_hours": s.upload_retention_hours, "session_days": s.session_days,
            "max_upload_mb": s.max_upload_mb, "password_from_env": bool(s.app_password)}
