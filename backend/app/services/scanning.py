"""Scan sessions (multi-page, flatbed) + assembling the final file. One scanner = one job (lock)."""
import asyncio
import io
import json
import shutil
import uuid
import zipfile
from pathlib import Path

import img2pdf
from PIL import Image

from ..config import get_settings

LOCK = asyncio.Lock()
CURRENT: dict = {"what": None}  # shown in the UI while the scanner is busy


def sdir(sid: str) -> Path:
    if not sid.isalnum():
        raise KeyError(sid)
    d = get_settings().data_path / "sessions" / sid
    if not d.is_dir():
        raise KeyError(sid)
    return d


def create() -> str:
    sid = uuid.uuid4().hex[:16]
    d = get_settings().data_path / "sessions" / sid
    d.mkdir(parents=True)
    _save(d, {"pages": [], "dpi": 300, "mode": "RGB24"})
    return sid


def _load(d: Path) -> dict:
    return json.loads((d / "s.json").read_text())


def _save(d: Path, m: dict) -> None:
    (d / "s.json").write_text(json.dumps(m))


def info(sid: str) -> dict:
    return _load(sdir(sid))


def add_page(sid: str, jpeg: bytes, dpi: int, mode: str) -> dict:
    d = sdir(sid)
    m = _load(d)
    name = f"{uuid.uuid4().hex[:8]}.jpg"
    (d / name).write_bytes(jpeg)
    m["pages"].append(name)
    m.update(dpi=dpi, mode=mode)
    _save(d, m)
    return m


def remove(sid: str, idx: int) -> dict:
    d = sdir(sid)
    m = _load(d)
    name = m["pages"].pop(idx)  # file stays on disk until the session is cleaned up
    (d / name).rename(d / (name + ".removed"))
    _save(d, m)
    return m


def reorder(sid: str, order: list[int]) -> dict:
    d = sdir(sid)
    m = _load(d)
    if sorted(order) != list(range(len(m["pages"]))):
        raise ValueError("bad order")
    m["pages"] = [m["pages"][i] for i in order]
    _save(d, m)
    return m


def rotate(sid: str, idx: int, deg: int) -> dict:
    d = sdir(sid)
    m = _load(d)
    old = d / m["pages"][idx]
    with Image.open(old) as im:
        dpi = im.info.get("dpi", (m["dpi"], m["dpi"]))  # keep the physical page size
        turned = im.rotate(-deg, expand=True)
    # a new name, so the browser reloads the thumbnail
    m["pages"][idx] = f"{uuid.uuid4().hex[:8]}.jpg"
    turned.save(old, "JPEG", quality=92, dpi=dpi)
    old.rename(d / m["pages"][idx])
    _save(d, m)
    return m


def page_file(sid: str, idx: int) -> Path:
    d = sdir(sid)
    return d / _load(d)["pages"][idx]


def thumb(sid: str, idx: int, width: int = 360) -> bytes:
    im = Image.open(page_file(sid, idx))
    im.thumbnail((width, width * 2))
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=75)
    return b.getvalue()


# size-optimisation presets for PDF: (jpeg quality, max dpi)
LEVELS = {"original": (None, None), "balanced": (75, 200), "small": (55, 150)}


def _optimise(jpeg_path: Path, src_dpi: int, level: str) -> bytes:
    q, max_dpi = LEVELS[level]
    if q is None:
        return jpeg_path.read_bytes()
    im = Image.open(jpeg_path)
    if src_dpi > max_dpi:
        k = max_dpi / src_dpi
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q, optimize=True, dpi=(min(src_dpi, max_dpi),) * 2)
    return b.getvalue()


def build(sid: str, fmt: str, level: str = "balanced", quality: int = 90) -> tuple[bytes, str, int]:
    """Return (bytes, ext, pages). pdf -> merged PDF; jpg/png -> single file, ZIP if >1 page."""
    d = sdir(sid)
    m = _load(d)
    files = [d / n for n in m["pages"]]
    if not files:
        raise ValueError("no pages")
    dpi = m["dpi"]
    if fmt == "pdf":
        # each page keeps its own density (pages may differ in dpi) -> correct physical size
        imgs = [_optimise(f, Image.open(f).info.get("dpi", (dpi, dpi))[0], level) for f in files]
        return img2pdf.convert(imgs), "pdf", len(files)

    def enc(f: Path) -> bytes:
        im = Image.open(f)
        b = io.BytesIO()
        if fmt == "png":
            im.save(b, "PNG", dpi=(dpi, dpi))
        else:
            im.convert("RGB").save(b, "JPEG", quality=quality, dpi=(dpi, dpi))
        return b.getvalue()

    ext = "png" if fmt == "png" else "jpg"
    if len(files) == 1:
        return enc(files[0]), ext, 1
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
        for i, f in enumerate(files, 1):
            zf.writestr(f"page-{i:02d}.{ext}", enc(f))
    return z.getvalue(), "zip", len(files)


def discard(sid: str) -> None:
    shutil.rmtree(sdir(sid), ignore_errors=True)
