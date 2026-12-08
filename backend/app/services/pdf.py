"""Upload validation, image->PDF, page counting, previews, page-range parsing."""
import io
import re
import subprocess
from pathlib import Path

import img2pdf
from PIL import Image, ImageOps

MAGIC = {b"%PDF-": "pdf", b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}
A4_PT = (img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297))


def sniff(data: bytes) -> str | None:
    """Detect type by magic bytes (never trust the extension)."""
    for sig, kind in MAGIC.items():
        if data.startswith(sig):
            return kind
    return None


def image_to_pdf(data: bytes, landscape: bool = False) -> bytes:
    """Fit image inside an A4 page, keep aspect ratio. EXIF rotation applied first."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    size = A4_PT[::-1] if landscape or img.width > img.height else A4_PT
    layout = img2pdf.get_layout_fun(size, fit=img2pdf.FitMode.into)
    return img2pdf.convert(buf.getvalue(), layout_fun=layout)


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=20)
    m = re.search(r"^Pages:\s+(\d+)", out.stdout, re.M)
    if out.returncode or not m:
        raise ValueError("unreadable PDF")
    return int(m.group(1))


def render_page(pdf: Path, page: int, dpi: int = 80, gray: bool = False) -> bytes:
    """Render one page to JPEG with pdftoppm; gray=True matches B&W output."""
    cmd = ["pdftoppm", "-jpeg", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile"]
    if gray:
        cmd.append("-gray")
    r = subprocess.run(cmd + [str(pdf)], capture_output=True, timeout=60)
    if r.returncode or not r.stdout:
        raise ValueError("render failed")
    return r.stdout


def parse_range(text: str, total: int) -> list[int]:
    """'1-3,5' -> [1,2,3,5]. Empty = all pages. Raises ValueError when invalid."""
    text = text.replace(" ", "")
    if not text:
        return list(range(1, total + 1))
    pages: list[int] = []
    for part in text.split(","):
        if not re.fullmatch(r"\d+(-\d+)?", part):
            raise ValueError(f"bad range '{part}'")
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        if lo < 1 or hi < lo or hi > total:
            raise ValueError(f"range '{part}' outside 1-{total}")
        pages += range(lo, hi + 1)
    return sorted(set(pages))
