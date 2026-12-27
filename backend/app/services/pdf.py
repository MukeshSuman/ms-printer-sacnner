"""Upload validation, image->PDF, page counting, previews, page-range parsing."""
import io
import re
import subprocess
import tempfile
from pathlib import Path

import img2pdf
import pikepdf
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


def darken_lut(level: int) -> list[int]:
    """Tone curve for B&W printing, level 0..100: darker greys/thin text, white paper stays white."""
    level = min(max(level, 0), 100)
    white = 255 - level * 0.15  # lifts nearly-white scan backgrounds back to paper white
    gamma = 1 + level / 100 * 1.8
    return [255 if v >= white else round((v / white) ** gamma * 255) for v in range(256)]


def darken_jpeg(jpeg: bytes, level: int) -> bytes:
    out = io.BytesIO()
    Image.open(io.BytesIO(jpeg)).convert("L").point(darken_lut(level)).save(out, "JPEG", quality=85)
    return out.getvalue()


def darken_pdf(src: Path, pages: list[int], level: int, dest: Path) -> None:
    """Write the selected pages to `dest` as darkened greyscale images (600 dpi, lossless)."""
    with pikepdf.open(src) as doc:
        longest = [max(abs(float(b[2] - b[0])), abs(float(b[3] - b[1])))
                   for b in (doc.pages[n - 1].mediabox for n in pages)]
    lut, parts = darken_lut(level), []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (n, points) in enumerate(zip(pages, longest)):
            dpi = min(600, int(7016 * 72 / max(points, 1)))  # never more pixels than A4 at 600 dpi
            stem = Path(tmp) / str(i)
            r = subprocess.run(["pdftoppm", "-png", "-gray", "-r", str(dpi), "-f", str(n), "-l", str(n),
                                "-singlefile", str(src), str(stem)], capture_output=True, timeout=120)
            if r.returncode:
                raise ValueError("render failed")
            out = io.BytesIO()
            Image.open(f"{stem}.png").convert("L").point(lut).save(out, "PNG", dpi=(dpi, dpi))
            parts.append(out.getvalue())
        dest.write_bytes(img2pdf.convert(parts))


def select_pages(src: Path, pages: list[int], dest: Path) -> None:
    """Write exactly these pages, in this order (used for reverse-order printing)."""
    with pikepdf.open(src) as doc:
        chosen = [doc.pages[n - 1] for n in pages]  # reorder inside one document: inherited page settings stay
        del doc.pages[:]
        doc.pages.extend(chosen)
        doc.save(dest)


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


def rotate_back_needed(landscape: bool, flip: str) -> bool:
    """Back pages need 180 degrees when the binding is on the paper's SHORT edge.

    flip is how the reader turns the page: 'book' (sideways) or 'calendar' (upwards).
    Portrait + calendar and landscape + book are both short-edge bindings.
    """
    return landscape == (flip == "book")


def is_landscape(page: pikepdf.Page) -> bool:
    x0, y0, x1, y1 = (float(v) for v in page.mediabox)
    w, h = x1 - x0, y1 - y0
    if int(page.obj.get("/Rotate", 0)) % 180:
        w, h = h, w
    return w > h


def short_edge(src: Path, page: int, flip: str) -> bool:
    with pikepdf.open(src) as doc:
        return rotate_back_needed(is_landscape(doc.pages[page - 1]), flip)


def duplex_split(src: Path, pages: list[int], flip: str, front: Path, back: Path) -> None:
    """Split the selected pages into a front-side PDF and a back-side PDF for manual duplex.

    Every page is normalised to portrait here (landscape: its top goes to the paper's left edge),
    so CUPS never auto-rotates differently between the two passes. The paper is then reloaded
    the same way every time; the binding choice is handled by rotating the back pages.
    """
    if flip not in ("book", "calendar"):
        raise ValueError("bad flip")
    if len(pages) < 2:
        raise ValueError("duplex needs at least 2 pages")
    with pikepdf.open(src) as doc:
        for dest, selected, is_back in ((front, pages[0::2], False), (back, pages[1::2], True)):
            out = pikepdf.new()
            for n in selected:
                out.pages.append(doc.pages[n - 1])
                page = out.pages[-1]
                landscape = is_landscape(page)
                turn = 270 if landscape else 0
                if is_back and rotate_back_needed(landscape, flip):
                    turn += 180
                # always write it: /Rotate may be inherited and pikepdf resolves that for us
                page.rotate(turn % 360, relative=True)
            out.save(dest)
