"""Minimal MCP server (Streamable HTTP, JSON responses, stateless) so AI clients get native tools."""
import base64
import binascii
import io
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from PIL import Image

from ..config import get_settings
from ..services import pdf
from . import agent, library, printing, tokens

router = APIRouter()
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def _tool(name, scope, description, props=None, required=()):
    return {"name": name, "scope": scope, "description": description,
            "inputSchema": {"type": "object", "properties": props or {}, "required": list(required)}}


BOOL, INT, STR = {"type": "boolean"}, {"type": "integer"}, {"type": "string"}
TOOLS = [
    _tool("status", None, "Printer and scanner state, and the sheet limit per job."),
    _tool("create_upload_link", "print",
          "Use this for any real file (PDF, photo, anything over a few KB). Returns an upload_id and a one-time "
          "url: send the file there with curl, or give the url to the person to pick the file in a browser. "
          "No token needed on that url."),
    _tool("upload_document", "print",
          "Upload a tiny PDF/JPG/PNG (a few KB) as base64 and get upload_id. For anything else use "
          "create_upload_link.",
          {"content_base64": STR, "filename": STR}, ["content_base64"]),
    _tool("print_document", "print",
          "Print an uploaded document. Uses real paper and ink: call with dry_run=true first and confirm "
          "the sheet count with the person.",
          {"upload_id": STR, "color": BOOL, "copies": INT, "pages": STR, "dry_run": BOOL}, ["upload_id"]),
    _tool("print_job_status", "print", "Progress of a print job.", {"job": STR}, ["job"]),
    _tool("scan", "scan",
          "Scan the page that is on the scanner glass, save it to the library and return a preview image.",
          {"color": BOOL, "dpi": INT, "format": {"type": "string", "enum": ["pdf", "jpg", "png"]}, "title": STR}),
]


def _text(obj) -> dict:
    return {"type": "text", "text": json.dumps(obj, ensure_ascii=False)}


def _preview(scan_id: int) -> dict | None:
    r = library._row(scan_id)
    path = library._file(r)
    raw = pdf.render_page(path, 1, 60, False) if r["fmt"] == "pdf" else path.read_bytes()
    im = Image.open(io.BytesIO(raw))
    im.thumbnail((1000, 1400))
    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=70)
    return {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode()}


async def _call(name: str, a: dict, request: Request | None = None) -> list[dict]:
    if name == "status":
        return [_text(await agent.status_full())]
    if name == "create_upload_link":
        return [_text(agent.new_upload_link(request))]
    if name == "upload_document":
        limit = get_settings().max_upload_mb * 1024 * 1024
        # clients often send a data: URL or line-wrapped output from the `base64` command
        b64 = str(a["content_base64"])
        if b64.startswith("data:"):
            b64 = b64.partition(",")[2]
        try:
            data = base64.b64decode("".join(b64.split()), validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, "content_base64 is not valid base64 (truncated or mistyped?). "
                                     "Use create_upload_link to send the file itself.")
        kind = pdf.sniff(data)
        if not kind or len(data) > limit:
            raise HTTPException(400, "only PDF, JPG or PNG within the size limit")
        return [_text(await run_in_threadpool(printing.store_upload, data, kind,
                                              str(a.get("filename") or "ai-document")[:80]))]
    if name == "print_document":
        return [_text(await run_in_threadpool(
            agent.do_print, str(a["upload_id"]), a.get("color") is True, int(a.get("copies", 1)),
            str(a.get("pages", "")), a.get("dry_run") is True))]
    if name == "print_job_status":
        return [_text(await run_in_threadpool(printing.job_status, str(a["job"])))]
    saved = await agent.do_scan(a.get("color") is True, int(a.get("dpi", 300)), str(a.get("format", "pdf")),
                                str(a.get("title", "")))
    return [_text(saved), await run_in_threadpool(_preview, saved["id"])]


@router.get("/mcp")
@router.delete("/mcp")
def no_stream():
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp")
async def mcp(request: Request):
    scopes = tokens.require(request)
    try:
        msg = await request.json()
        method, mid = msg["method"], msg.get("id")
    except (ValueError, KeyError, TypeError, AttributeError):
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}, 400)
    if mid is None:  # notification
        return Response(status_code=202)
    params = msg.get("params") or {}
    allowed = [t for t in TOOLS if t["scope"] is None or t["scope"] in scopes]
    reply = {"jsonrpc": "2.0", "id": mid}
    if method == "initialize":
        asked = params.get("protocolVersion")
        reply["result"] = {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                           "capabilities": {"tools": {}}, "serverInfo": {"name": "printhub", "version": "1"}}
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": [{k: v for k, v in t.items() if k != "scope"} for t in allowed]}
    elif method == "tools/call" and params.get("name") in [t["name"] for t in allowed]:
        try:
            reply["result"] = {"content": await _call(params["name"], params.get("arguments") or {}, request)}
        except HTTPException as e:
            reply["result"] = {"content": [{"type": "text", "text": str(e.detail)}], "isError": True}
        except (KeyError, ValueError, TypeError) as e:
            reply["result"] = {"content": [{"type": "text", "text": f"bad arguments: {e}"}], "isError": True}
    else:
        reply["error"] = {"code": -32601, "message": "unknown method or tool"}
    return reply
