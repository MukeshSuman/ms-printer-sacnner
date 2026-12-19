import re
from datetime import datetime

from fastapi import APIRouter, Form, HTTPException
from fastapi.responses import Response

from ..config import get_settings
from ..db.database import conn
from ..services import escl, scanning

router = APIRouter(prefix="/api/scan")


def _slug(t: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", t).strip("-")[:40] or "scan"


@router.get("/capabilities")
async def capabilities(refresh: bool = False):
    try:
        return await escl.capabilities(force=refresh)
    except Exception:
        raise HTTPException(502, "Scanner se baat nahi ho pa rahi")


@router.get("/status")
async def status():
    return {"scanner": await escl.status(), "busy": scanning.LOCK.locked(),
            "current": scanning.CURRENT["what"]}


def _region(caps: dict, area: str, x: float, y: float, w: float, h: float):
    W, H = caps["max_width"], caps["max_height"]
    if area == "a4":  # A4 = 2480 x 3508 @300 dpi, clamped to the real bed
        return 0, 0, min(2480, W), min(3508, H)
    if area == "crop":
        if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h <= 1):
            raise HTTPException(400, "bad crop")
        rx, ry = int(x * W), int(y * H)
        return rx, ry, max(16, min(int(w * W), W - rx)), max(16, min(int(h * H), H - ry))
    return 0, 0, W, H  # full bed (default)


async def _scan(what: str, dpi: int, mode: str, area: str, x=0.0, y=0.0, w=1.0, h=1.0) -> bytes:
    caps = await capabilities()
    if dpi not in caps["resolutions"]:
        raise HTTPException(400, f"dpi {caps['resolutions']} me se chunein")
    if mode not in caps["color_modes"]:
        raise HTTPException(400, f"mode {caps['color_modes']} me se chunein")
    region = _region(caps, area, x, y, w, h)
    if scanning.LOCK.locked():
        raise HTTPException(409, f"Scanner busy hai: {scanning.CURRENT['what']}")
    async with scanning.LOCK:
        scanning.CURRENT["what"] = what
        try:
            return await escl.scan_page(dpi, mode, region)
        except escl.ScannerBusy:
            raise HTTPException(503, "Scanner busy hai, thodi der baad try karein")
        except RuntimeError as e:
            raise HTTPException(502, str(e))
        finally:
            scanning.CURRENT["what"] = None


@router.post("/preview")
async def preview(mode: str = Form("")):
    """Quick low-res scan of the full bed (in the user's chosen colour mode) to see/crop first."""
    caps = await capabilities()
    if mode not in caps["color_modes"]:
        mode = "Grayscale8" if "Grayscale8" in caps["color_modes"] else caps["color_modes"][0]
    jpeg = await _scan("preview", min(caps["resolutions"]), mode, "full")
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/session")
def new_session():
    return {"id": scanning.create()}


def _sess(sid: str):
    try:
        return scanning.info(sid)
    except KeyError:
        raise HTTPException(404, "session nahi mila")


@router.get("/session/{sid}")
def session(sid: str):
    return _sess(sid)


@router.post("/session/{sid}/page")
async def scan_into_session(sid: str, dpi: int = Form(300), mode: str = Form("RGB24"),
                            area: str = Form("full"), x: float = Form(0), y: float = Form(0),
                            w: float = Form(1), h: float = Form(1)):
    _sess(sid)
    n = len(_sess(sid)["pages"]) + 1
    jpeg = await _scan(f"page {n}", dpi, mode, area, x, y, w, h)
    return scanning.add_page(sid, jpeg, dpi, mode)


@router.get("/session/{sid}/page/{i}")
def page_img(sid: str, i: int, thumb: bool = False):
    _sess(sid)
    try:
        data = scanning.thumb(sid, i) if thumb else scanning.page_file(sid, i).read_bytes()
    except IndexError:
        raise HTTPException(404)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/session/{sid}/page/{i}/rotate")
def rotate(sid: str, i: int, deg: int = Form(90)):
    _sess(sid)
    if deg not in (90, 180, 270):
        raise HTTPException(400)
    try:
        return scanning.rotate(sid, i, deg)
    except IndexError:
        raise HTTPException(404, "page nahi mila")


@router.delete("/session/{sid}/page/{i}")
def remove(sid: str, i: int):
    _sess(sid)
    try:
        return scanning.remove(sid, i)
    except IndexError:
        raise HTTPException(404, "page nahi mila")


@router.post("/session/{sid}/reorder")
def reorder(sid: str, order: str = Form(...)):
    _sess(sid)
    try:
        return scanning.reorder(sid, [int(v) for v in order.split(",")])
    except ValueError:
        raise HTTPException(400, "bad order")


@router.delete("/session/{sid}")
def discard(sid: str):
    _sess(sid)
    scanning.discard(sid)
    return {"ok": True}


@router.post("/session/{sid}/finish")
def finish(sid: str, fmt: str = Form("pdf"), title: str = Form(""), level: str = Form("balanced"),
           quality: int = Form(90)):
    m = _sess(sid)
    if fmt not in ("pdf", "jpg", "png") or level not in scanning.LEVELS:
        raise HTTPException(400, "bad options")
    try:
        data, ext, pages = scanning.build(sid, fmt, level, min(max(quality, 40), 100))
    except ValueError:
        raise HTTPException(400, "Koi page scan nahi hua")
    now = datetime.now()
    title = title.strip() or f"Scan {now:%d %b %Y %H:%M}"
    rel = f"scans/{now:%Y}/{now:%m}/{now:%Y%m%d-%H%M%S}_{_slug(title)}.{ext}"
    f = get_settings().data_path / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    with conn() as c:
        cur = c.execute("INSERT INTO scans(title,path,fmt,pages,dpi,mode,size) VALUES(?,?,?,?,?,?,?)",
                        (title, rel, ext, pages, m["dpi"], m["mode"], len(data)))
        sid_db = cur.lastrowid
    scanning.discard(sid)
    return {"id": sid_db, "title": title, "size": len(data), "pages": pages, "fmt": ext}
