import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import plotly
from pathlib import Path
from .api.files import routes
from .api import monitor, analysis
from .config import ROOT, CONFIG
from .models import Connection, RequestSpec
from .services.acquisition import Manager

manager = Manager()


@asynccontextmanager
async def lifespan(app):
    if CONFIG["start_in_simulation"]:
        await manager.connect(Connection(ip=CONFIG["ip"], port=CONFIG["port"], simulation=True))
        await manager.capture(RequestSpec())
    heartbeat = asyncio.create_task(manager.health())
    yield
    heartbeat.cancel()
    await asyncio.gather(heartbeat, return_exceptions=True)
    manager.stop.set()
    manager.cancel.set()
    if manager.task:
        await manager.task
    await manager.disconnect()
    manager.worker.shutdown()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def local(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers["host"]:
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
    return response


@app.exception_handler(OSError)
@app.exception_handler(ValueError)
async def error(request, exc):
    manager.error = str(exc) or "Instrument communication failed"
    manager.log(manager.error)
    return JSONResponse({"detail": manager.error}, status_code=400)


@app.get("/api/state")
async def state():
    return dict(manager.state(), ip=CONFIG["ip"], port=CONFIG["port"])


@app.post("/api/connect")
async def connect(target: Connection):
    return await manager.connect(target)


@app.post("/api/disconnect")
async def disconnect():
    await manager.disconnect()
    return manager.state()


@app.post("/api/capture")
async def capture(spec: RequestSpec):
    return (await manager.capture(spec)).meta


@app.get("/api/frame")
async def frame():
    return Response(manager.frame or b"", media_type="application/octet-stream")


@app.get("/plotly.js")
def library():
    return FileResponse(Path(plotly.__file__).parent / "package_data/plotly.min.js",
                        media_type="text/javascript")


app.include_router(analysis.routes(manager), prefix="/api")
app.include_router(monitor.routes(manager), prefix="/api")
app.include_router(routes(manager), prefix="/api")
app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
