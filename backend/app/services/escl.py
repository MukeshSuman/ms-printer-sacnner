"""eSCL (AirScan) client. Capabilities are read from the scanner, never hardcoded."""
import asyncio
import logging
import re
import time
import xml.etree.ElementTree as ET

import httpx

from ..config import get_settings

NS = {"scan": "http://schemas.hp.com/imaging/escl/2011/05/03",
      "pwg": "http://www.pwg.org/schemas/2010/12/sm"}
_cache: dict = {"t": 0.0, "v": None}
log = logging.getLogger("uvicorn.error")


def parse_capabilities(xml: str) -> dict:
    """Parse ScannerCapabilities XML. Sizes in eSCL are 1/300 inch."""
    root = ET.fromstring(xml)
    plat = root.find(".//scan:Platen/scan:PlatenInputCaps", NS)
    if plat is None:
        raise ValueError("no platen in capabilities")
    g = lambda tag: int(plat.findtext(f"scan:{tag}", "0", NS))  # noqa: E731
    modes = [e.text for e in plat.findall(".//scan:ColorMode", NS)]
    res = sorted({int(e.text) for e in plat.findall(".//scan:DiscreteResolution/scan:XResolution", NS)})
    if not res:
        lo = plat.findtext(".//scan:ResolutionRange/scan:XResolution/scan:Min", None, NS)
        hi = plat.findtext(".//scan:ResolutionRange/scan:XResolution/scan:Max", None, NS)
        res = [r for r in (75, 100, 150, 200, 300, 600, 1200)
               if lo and hi and int(lo) <= r <= int(hi)]
    fmts = sorted({e.text for e in plat.findall(".//scan:DocumentFormat", NS)} |
                  {e.text for e in plat.findall(".//pwg:DocumentFormat", NS)})
    return {"max_width": g("MaxWidth"), "max_height": g("MaxHeight"),
            "max_width_mm": round(g("MaxWidth") * 25.4 / 300, 1),
            "max_height_mm": round(g("MaxHeight") * 25.4 / 300, 1),
            "color_modes": modes, "resolutions": res, "formats": fmts,
            "make": root.findtext("pwg:MakeAndModel", "", NS)}


async def capabilities(force: bool = False) -> dict:
    if not force and _cache["v"] and time.time() - _cache["t"] < 600:
        return _cache["v"]
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get(f"{get_settings().escl_base_url}/ScannerCapabilities")
        r.raise_for_status()
    _cache.update(t=time.time(), v=parse_capabilities(r.text))
    return _cache["v"]


async def status() -> str:
    """Idle / Processing / ... or 'unreachable'."""
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{get_settings().escl_base_url}/ScannerStatus")
        m = re.search(r"<pwg:State>(\w+)</pwg:State>", r.text)
        return m.group(1) if m else "unknown"
    except httpx.HTTPError:
        return "unreachable"


class ScannerBusy(Exception):
    pass


def build_settings(dpi: int, color_mode: str, region: tuple[int, int, int, int]) -> str:
    """ScanSettings XML. region = (x, y, w, h) in 1/300 inch. Always flatbed + JPEG."""
    x, y, w, h = region
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<scan:ScanSettings xmlns:scan="{NS['scan']}" xmlns:pwg="{NS['pwg']}">
<pwg:Version>2.0</pwg:Version>
<pwg:ScanRegions><pwg:ScanRegion>
<pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
<pwg:XOffset>{x}</pwg:XOffset><pwg:YOffset>{y}</pwg:YOffset>
<pwg:Width>{w}</pwg:Width><pwg:Height>{h}</pwg:Height>
</pwg:ScanRegion></pwg:ScanRegions>
<pwg:InputSource>Platen</pwg:InputSource>
<scan:ColorMode>{color_mode}</scan:ColorMode>
<scan:XResolution>{dpi}</scan:XResolution><scan:YResolution>{dpi}</scan:YResolution>
<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>
</scan:ScanSettings>"""


class NoDocument(RuntimeError):
    """The job was accepted but the scanner produced no image (NextDocument -> 404)."""


async def scan_page(dpi: int, color_mode: str, region: tuple[int, int, int, int]) -> bytes:
    """Scan one page. Seen on real hardware: the first job after idle can end in 404,
    while a fresh job right after succeeds — so retry exactly once."""
    try:
        return await _scan_job(dpi, color_mode, region)
    except NoDocument:
        log.warning("scanner returned no document; retrying with a new job")
        await asyncio.sleep(3)
        try:
            return await _scan_job(dpi, color_mode, region)
        except NoDocument:
            raise RuntimeError("Scanner se image nahi aayi. Printer on hai? Dobara try karein, "
                               "phir bhi na ho to scanner service restart karein.")


async def _scan_job(dpi: int, color_mode: str, region: tuple[int, int, int, int]) -> bytes:
    """POST ScanJobs -> Location -> GET NextDocument -> DELETE job. Retries on 503 (busy)."""
    base = get_settings().escl_base_url
    async with httpx.AsyncClient(timeout=180) as c:
        loc = None
        for attempt in range(4):  # backoff 1,2,4 s
            r = await c.post(f"{base}/ScanJobs", content=build_settings(dpi, color_mode, region),
                             headers={"Content-Type": "text/xml"})
            if r.status_code == 503:
                await asyncio.sleep(2 ** attempt)
                continue
            if r.status_code not in (200, 201) or "Location" not in r.headers:
                raise RuntimeError(f"scanner refused ({r.status_code})")
            loc = r.headers["Location"]
            break
        if not loc:
            raise ScannerBusy()
        # Location may be absolute with the server hostname; keep path, reuse our configured origin.
        path = httpx.URL(loc).path.rstrip("/")
        origin = httpx.URL(base)
        url = f"{origin.scheme}://{origin.netloc.decode()}{path}"
        try:
            # 503 here = scanner still working / warming up: wait and retry (up to ~60 s)
            for _ in range(20):
                d = await c.get(f"{url}/NextDocument")
                if d.status_code != 503:
                    break
                await asyncio.sleep(3)
            if d.status_code == 503:
                raise ScannerBusy()
            if d.status_code == 404:
                raise NoDocument("404")
            if d.status_code != 200 or not d.content.startswith(b"\xff\xd8"):
                raise RuntimeError(f"no image from scanner ({d.status_code})")
            return d.content
        finally:
            try:
                await c.delete(url)
            except httpx.HTTPError:
                pass
