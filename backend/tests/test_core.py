import io
import pytest
from PIL import Image
from app.services import pdf, escl, cups


def test_range():
    assert pdf.parse_range("1-3,5", 10) == [1, 2, 3, 5]
    assert pdf.parse_range("", 3) == [1, 2, 3]
    for bad in ("0", "4", "3-1", "a", "1;rm", "1-"):
        with pytest.raises(ValueError):
            pdf.parse_range(bad, 3)


def test_sniff():
    assert pdf.sniff(b"%PDF-1.4") == "pdf"
    assert pdf.sniff(b"\xff\xd8\xff\xe0") == "jpg"
    assert pdf.sniff(b"MZ\x90") is None


def test_image_to_pdf():
    b = io.BytesIO()
    Image.new("RGB", (400, 300), "red").save(b, "PNG")
    assert pdf.image_to_pdf(b.getvalue()).startswith(b"%PDF")


CAPS = """<scan:ScannerCapabilities xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
<pwg:MakeAndModel>Test</pwg:MakeAndModel><scan:Platen><scan:PlatenInputCaps>
<scan:MaxWidth>2550</scan:MaxWidth><scan:MaxHeight>3504</scan:MaxHeight>
<scan:SettingProfiles><scan:SettingProfile>
<scan:ColorModes><scan:ColorMode>RGB24</scan:ColorMode><scan:ColorMode>Grayscale8</scan:ColorMode></scan:ColorModes>
<scan:SupportedResolutions><scan:DiscreteResolutions>
<scan:DiscreteResolution><scan:XResolution>300</scan:XResolution><scan:YResolution>300</scan:YResolution></scan:DiscreteResolution>
<scan:DiscreteResolution><scan:XResolution>75</scan:XResolution><scan:YResolution>75</scan:YResolution></scan:DiscreteResolution>
</scan:DiscreteResolutions></scan:SupportedResolutions></scan:SettingProfile></scan:SettingProfiles>
</scan:PlatenInputCaps></scan:Platen></scan:ScannerCapabilities>"""


def test_caps():
    c = escl.parse_capabilities(CAPS)
    assert c["resolutions"] == [75, 300] and c["color_modes"] == ["RGB24", "Grayscale8"]
    assert c["max_width_mm"] == 215.9


def test_reasons_map():
    assert "kaagaz" in cups.REASONS["media-empty"][1]


def test_scan_build(tmp_path, monkeypatch):
    import zipfile
    from app.services import scanning
    from app.config import get_settings
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_settings()
    sid = scanning.create()
    for dpi in (150, 300):
        b = io.BytesIO()
        Image.new("RGB", (600, 800), "blue").save(b, "JPEG", dpi=(dpi, dpi))
        scanning.add_page(sid, b.getvalue(), dpi, "RGB24")
    scanning.reorder(sid, [1, 0])
    data, ext, n = scanning.build(sid, "pdf", "small")
    assert ext == "pdf" and n == 2 and data.startswith(b"%PDF")
    data, ext, n = scanning.build(sid, "jpg")
    assert ext == "zip" and len(zipfile.ZipFile(io.BytesIO(data)).namelist()) == 2
    scanning.remove(sid, 0)
    data, ext, n = scanning.build(sid, "png")
    assert ext == "png" and data.startswith(b"\x89PNG")
    get_settings.cache_clear()


def test_escl_settings_xml():
    x = escl.build_settings(300, "RGB24", (0, 0, 2550, 3504))
    assert "<scan:XResolution>300</scan:XResolution>" in x and "Platen" in x
    import xml.etree.ElementTree as ET
    ET.fromstring(x)


async def test_scan_retries_once_on_404(monkeypatch):
    calls = []

    async def fake(*a):
        calls.append(1)
        if len(calls) == 1:
            raise escl.NoDocument("404")
        return b"ok"

    async def nosleep(_):
        return None

    monkeypatch.setattr(escl, "_scan_job", fake)
    monkeypatch.setattr(escl.asyncio, "sleep", nosleep)
    assert await escl.scan_page(150, "RGB24", (0, 0, 10, 10)) == b"ok" and len(calls) == 2


def test_password_flow(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import auth
    from app.config import get_settings
    from app.main import app
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_AUTH_MODE", "password")
    monkeypatch.setenv("APP_PASSWORD", "")
    get_settings.cache_clear()
    auth._fails.clear()
    h = {"X-PrintHub": "1"}
    c = TestClient(app)
    assert c.get("/api/library").status_code == 401
    assert c.get("/api/auth/state").json()["needs_setup"]
    assert c.post("/api/auth/setup", data={"password": "test-pass-1"}).status_code == 403  # CSRF
    assert c.post("/api/auth/setup", data={"password": "abc"}, headers=h).status_code == 400
    assert c.post("/api/auth/setup", data={"password": "test-pass-1"}, headers=h).status_code == 200
    assert c.get("/api/library").status_code == 200
    assert c.post("/api/auth/setup", data={"password": "other-pass"}, headers=h).status_code == 403
    c.post("/api/auth/logout", headers=h)
    assert c.get("/api/library").status_code == 401
    for _ in range(5):
        assert c.post("/api/auth/login", data={"password": "nope"}, headers=h).status_code == 401
    assert c.post("/api/auth/login", data={"password": "test-pass-1"}, headers=h).status_code == 429
    get_settings.cache_clear()
    auth._fails.clear()


def _doc(path, sizes):
    import pikepdf
    d = pikepdf.new()
    for w, h in sizes:
        d.add_blank_page(page_size=(w, h))
    d.save(path)


def _rotations(path):
    import pikepdf
    with pikepdf.open(path) as d:
        return [int(p.obj.get("/Rotate", 0)) for p in d.pages]


@pytest.mark.parametrize("size,flip,front,back", [
    ((595, 842), "book", 0, 0),          # portrait, long edge
    ((595, 842), "calendar", 0, 180),    # portrait, short edge
    ((842, 595), "book", 270, 90),       # landscape read like a book = short edge
    ((842, 595), "calendar", 270, 270),  # landscape flipped upwards = long edge
])
def test_duplex_split(tmp_path, size, flip, front, back):
    _doc(tmp_path / "d.pdf", [size] * 5)
    pdf.duplex_split(tmp_path / "d.pdf", [1, 2, 3, 4, 5], flip, tmp_path / "f.pdf", tmp_path / "b.pdf")
    assert _rotations(tmp_path / "f.pdf") == [front] * 3
    assert _rotations(tmp_path / "b.pdf") == [back] * 2


def test_duplex_needs_two_pages(tmp_path):
    _doc(tmp_path / "d.pdf", [(595, 842)])
    with pytest.raises(ValueError):
        pdf.duplex_split(tmp_path / "d.pdf", [1], "book", tmp_path / "f.pdf", tmp_path / "b.pdf")


def test_job_progress():
    info = cups.parse_job("""job-state (enum) = processing
        job-media-sheets-completed (integer) = 2
        job-media-progress (integer) = 99
        time-at-processing (integer) = 1000""")
    p = cups.progress(info, 4, 20, 1030)  # 30 s of 80: ignores the misleading 99 % from CUPS
    assert (p["page"], p["page_percent"], p["percent"], p["eta"], p["late"]) == (2, 50, 37, 50, False)
    over = cups.progress(info, 2, 20, 9999)
    assert (over["page"], over["percent"], over["eta"], over["late"]) == (2, 97, 0, True)
    assert cups.progress({**info, "state": "pending"}, 2, 20, 1030)["percent"] == 0
    assert cups.progress({**info, "state": "completed"}, 4, 20, 0)["percent"] == 100


def test_rotate_keeps_dpi_and_renames(tmp_path, monkeypatch):
    from app.services import scanning
    from app.config import get_settings
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_settings()
    sid = scanning.create()
    b = io.BytesIO()
    Image.new("RGB", (600, 800), "blue").save(b, "JPEG", dpi=(150, 150))
    before = scanning.add_page(sid, b.getvalue(), 150, "RGB24")["pages"][0]
    after = scanning.rotate(sid, 0, 90)["pages"][0]
    im = Image.open(scanning.page_file(sid, 0))
    assert after != before and im.size == (800, 600) and round(im.info["dpi"][0]) == 150
    get_settings.cache_clear()


def test_darken(tmp_path):
    lut = pdf.darken_lut(60)
    assert lut[0] == 0 and lut[255] == 255 and lut[250] == 255  # black and paper unchanged
    assert lut[180] < 140 and lut == sorted(lut)  # light grey gets clearly darker
    assert pdf.darken_lut(0) == list(range(256))
    b = io.BytesIO()
    Image.new("RGB", (400, 600), (180, 180, 180)).save(b, "PNG")
    src, out = tmp_path / "a.pdf", tmp_path / "b.pdf"
    src.write_bytes(pdf.image_to_pdf(b.getvalue()))
    pdf.darken_pdf(src, [1], 60, out)
    assert pdf.page_count(out) == 1
    import pikepdf
    with pikepdf.open(src) as a, pikepdf.open(out) as z:  # same paper size
        assert [round(float(v)) for v in a.pages[0].mediabox] == [round(float(v)) for v in z.pages[0].mediabox]


def test_select_pages_order_and_inherited_size(tmp_path):
    import pikepdf
    src = pikepdf.new()
    for _ in range(3):
        src.add_blank_page(page_size=(300, 400))
    for pg in src.pages:  # size lives on the parent, as many real PDFs do
        del pg.obj["/MediaBox"]
    src.Root.Pages.MediaBox = [0, 0, 300, 400]
    src.pages[0].obj.Marker = 1; src.pages[1].obj.Marker = 2; src.pages[2].obj.Marker = 3
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    src.save(a)
    pdf.select_pages(a, [3, 2, 1], b)
    with pikepdf.open(b) as out:
        assert [int(p.obj.Marker) for p in out.pages] == [3, 2, 1]
        assert all([float(v) for v in p.mediabox] == [0, 0, 300, 400] for p in out.pages)
    pdf.select_pages(a, [3, 1], b)
    assert pdf.page_count(b) == 2
