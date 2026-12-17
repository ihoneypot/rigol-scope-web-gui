from tempfile import SpooledTemporaryFile
import asyncio
import json
import re
from fastapi import APIRouter, Query, Request
from fastapi.responses import Response, StreamingResponse
from ..services.export import read_csv, select, rows
from ..config import CONFIG


def filename(capture, name, ext):
    safe = re.sub(r"[^a-zA-Z0-9._-]", "_", name).strip(".")[:90]
    stamp = capture.timestamp[:19].replace(":", "-")
    return {"Content-Disposition": f'attachment; filename="{safe or "capture-"+stamp}.{ext}"'}


def routes(manager):
    router = APIRouter()

    @router.post("/import")
    async def upload(request: Request):
        manager.idle()
        with SpooledTemporaryFile(8_000_000) as f:
            async for chunk in request.stream():
                if f.tell() + len(chunk) > CONFIG["max_import_mb"] * 1024**2:
                    raise ValueError("CSV exceeds configured upload limit")
                await asyncio.to_thread(f.write, chunk)
            f.seek(0)
            capture = await asyncio.to_thread(read_csv, f)
        manager.idle()
        async with manager.lock:
            await manager.publish(capture)
        return capture.meta

    @router.get("/export/{capture_id}")
    async def export(capture_id: str, kind: str = "csv", name: str = "",
                     channels: list[int] | None = Query(None), first: int = 1,
                     last: int | None = None, left: float | None = None,
                     right: float | None = None, relative: bool = False):
        capture = manager.latest
        if not capture or capture.id != capture_id:
            raise ValueError("Capture changed. Stop monitoring before exporting.")
        if kind == "json":
            return Response(json.dumps(capture.meta, indent=2), media_type="application/json",
                            headers=filename(capture, name, "json"))
        selection = select(capture, channels, first, last, left, right)
        return StreamingResponse(rows(capture, selection, relative), media_type="text/csv",
                                 headers=filename(capture, name, "csv"))

    return router
