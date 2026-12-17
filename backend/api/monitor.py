import asyncio
from datetime import datetime
from urllib.parse import urlsplit
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from ..config import ROOT
from ..models import Monitor, Setting, Generator
from ..services.recording import DIRECTORY, library


def routes(manager):
    router = APIRouter()

    @router.post("/monitor")
    async def monitor(options: Monitor):
        manager.start(options)
        return manager.state()

    @router.post("/stop")
    async def stop():
        manager.stop.set()
        manager.cancel.set()
        return manager.state()

    @router.post("/settings")
    async def settings():
        return await manager.control("settings")

    @router.post("/change")
    async def change(setting: Setting | Generator):
        if not manager.target or manager.target.simulation != isinstance(setting, Generator):
            raise ValueError("Configuration does not match the connected instrument")
        return await manager.control("change", setting)

    @router.get("/screenshot")
    async def screenshot():
        data = await manager.control("screenshot")
        path = ROOT / "screenshots" / datetime.now().strftime("scope-%Y%m%d-%H%M%S-%f.png")
        path.parent.mkdir(exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        return FileResponse(path, filename=path.name)

    @router.get("/recordings")
    def recordings():
        return library()

    @router.get("/recordings/{folder}/{file}")
    def recording(folder: str, file: str):
        if file not in library().get(folder, []):
            raise ValueError("Recording not found")
        return FileResponse(DIRECTORY / folder / file, filename=file)

    @router.websocket("/ws")
    async def updates(ws: WebSocket):
        if urlsplit(ws.headers.get("origin", "")).netloc != ws.headers["host"]:
            return await ws.close()
        await ws.accept()
        last = previous = None
        try:
            while True:
                state = manager.state()
                if state["frame"] != last:
                    last = state["frame"]
                    if last is not None:
                        await ws.send_bytes(manager.frame)
                if state != previous:
                    await ws.send_json(state)
                    previous = state
                try:
                    message = await asyncio.wait_for(ws.receive(), timeout=.1)
                    if message["type"] == "websocket.disconnect":
                        return
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, OSError):
            pass

    return router
