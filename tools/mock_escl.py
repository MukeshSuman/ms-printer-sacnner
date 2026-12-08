"""Fake eSCL scanner for development without hardware.

    cd backend && .venv/bin/python -m uvicorn --app-dir ../tools mock_escl:app --port 8099
    ESCL_BASE_URL=http://localhost:8099/eSCL
"""
import io

from fastapi import FastAPI, Response
from PIL import Image, ImageDraw

app = FastAPI()
NS = 'xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm"'
CAPS = f"""<scan:ScannerCapabilities {NS}><pwg:MakeAndModel>Mock scanner</pwg:MakeAndModel>
<scan:Platen><scan:PlatenInputCaps><scan:MaxWidth>2550</scan:MaxWidth><scan:MaxHeight>3504</scan:MaxHeight>
<scan:SettingProfiles><scan:SettingProfile><scan:ColorModes><scan:ColorMode>Grayscale8</scan:ColorMode>
<scan:ColorMode>RGB24</scan:ColorMode></scan:ColorModes><scan:SupportedResolutions><scan:DiscreteResolutions>
<scan:DiscreteResolution><scan:XResolution>150</scan:XResolution></scan:DiscreteResolution>
<scan:DiscreteResolution><scan:XResolution>300</scan:XResolution></scan:DiscreteResolution>
</scan:DiscreteResolutions></scan:SupportedResolutions></scan:SettingProfile></scan:SettingProfiles>
</scan:PlatenInputCaps></scan:Platen></scan:ScannerCapabilities>"""


@app.get("/eSCL/ScannerCapabilities")
def caps():
    return Response(CAPS, media_type="text/xml")


@app.get("/eSCL/ScannerStatus")
def status():
    return Response(f"<scan:ScannerStatus {NS}><pwg:State>Idle</pwg:State></scan:ScannerStatus>", media_type="text/xml")


@app.post("/eSCL/ScanJobs")
def new_job():
    return Response(status_code=201, headers={"Location": "/eSCL/ScanJobs/mock"})


@app.get("/eSCL/ScanJobs/mock/NextDocument")
def document():
    im = Image.new("RGB", (1275, 1752), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([100, 100, 1175, 400], fill="#4f46e5")
    d.text((120, 450), "MOCK SCAN", fill="black")
    b = io.BytesIO()
    im.save(b, "JPEG", dpi=(150, 150))
    return Response(b.getvalue(), media_type="image/jpeg")


@app.delete("/eSCL/ScanJobs/mock")
def delete():
    return Response()
