import asyncio
from fastapi import APIRouter
from fastapi.responses import Response
from ..models import Analysis
from ..services.measurements import analyze
from ..services.waveform import pack


def routes(manager):
    router = APIRouter()
    gate = asyncio.Lock()

    @router.post("/analysis/{capture_id}")
    async def analysis(capture_id: str, request: Analysis):
        manager.idle()
        if gate.locked():
            raise ValueError("Analysis already in progress")
        capture = manager.latest
        if not capture or capture.id != capture_id:
            raise ValueError("Capture changed. Stop monitoring first.")
        async with gate:
            if request.kind == "Scope":
                if capture.meta["source"] != "DS1054Z":
                    raise ValueError("Capture a hardware waveform first")
                results = await manager.control("measures", list(capture.volts))
                frame = await asyncio.to_thread(pack, capture, measures=results, analysis="Waveform", origin="SCPI · current screen")
            else:
                def process():
                    series,results,pid = analyze(capture,request)
                    return pack(capture,series,measures=results,pid=pid,analysis=request.kind,
                                origin="Python", options=request.model_dump())
                frame = await asyncio.to_thread(process)
        if manager.latest is not capture:
            raise ValueError("Capture changed during analysis. Analyze the current capture again.")
        return Response(frame,media_type="application/octet-stream")

    return router
