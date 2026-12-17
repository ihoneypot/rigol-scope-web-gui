import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import threading
from time import monotonic
from ..config import CONFIG
from ..instruments.base import Instrument
from ..instruments.rigol_ds1054z import Rigol
from ..instruments.simulator import Simulator
from .recording import Recorder
from .waveform import pack
from .measurements import metrics


class Manager:
    """Event loop owns workflow state. A FIFO executor serializes all device access."""
    def __init__(self):
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="scope")
        self.device: Instrument | None = None
        self.target = self.identity = self.latest = self.frame = None
        self.settings = {}
        self.logs = deque(maxlen=150)
        self.lock = asyncio.Lock()
        self.progress = 0
        self.cancel = threading.Event()
        self.error = ""
        self.task = None
        self.stop = asyncio.Event()
        self.session = {}

    def log(self, message):
        self.logs.append(f"{datetime.now():%H:%M:%S}  {message}")

    async def run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.worker, fn, *args)

    def state(self):
        return dict(connection=self.target.model_dump(mode="json") if self.target else None,
                    identity=self.identity, progress=self.progress, busy=self.lock.locked(),
                    frame=self.latest.id if self.latest else None, error=self.error,
                    settings=self.settings.copy(), monitoring=self.task is not None, session=self.session.copy(),
                    logs=list(self.logs)[-35:])

    def idle(self):
        if self.lock.locked() or self.task:
            raise ValueError("An operation is in progress. Stop monitoring or wait for completion.")

    async def _close(self):
        self.identity = None
        self.settings = {}
        if self.device:
            device, self.device = self.device, None
            await self.run(device.close)

    async def disconnect(self):
        self.idle()
        async with self.lock:
            self.target = None
            await self._close()
            self.log("Disconnected")

    async def _open(self):
        target = self.target
        self.device = (Simulator if target.simulation else Rigol)(target, self.log)
        try:
            identity = await self.run(self.device.open)
            self.settings = await self.run(self.device.settings)
            self.identity = identity
        except Exception:
            await self._close()
            raise
        self.error = ""
        self.log("Connected to " + ("simulator" if target.simulation else str(target.ip)))

    async def connect(self, target):
        self.idle()
        async with self.lock:
            await self._close()
            self.target = target
            if self.latest and self.latest.meta["source"] != "CSV":
                self.latest = self.frame = None
                self.progress = 0
            try:
                await self._open()
            except Exception:
                self.target = None
                raise
        return self.state()

    async def call(self, operation, *args):
        if not self.identity:
            raise ValueError("Connect an instrument first")
        if not hasattr(self.device, operation):
            raise ValueError("This operation requires a physical DS1054Z")
        try:
            return await self.run(getattr(self.device, operation), *args)
        except OSError as exc:
            await self._close()
            raise ConnectionError(f"Communication lost ({exc}). Retrying connection.") from exc

    async def control(self, op, *args):
        self.idle()
        async with self.lock:
            result = await self.call(op, *args)
            if op in ("change", "settings"):
                self.settings = result
                self.log("Configuration synchronized")
            return result

    async def health(self):
        while True:
            await asyncio.sleep(CONFIG["health_seconds"])
            if not self.target or self.lock.locked():
                continue
            async with self.lock:
                try:
                    if not self.device:
                        await self._open()
                    else:
                        self.settings["trigger"] = await self.call("health")
                except Exception as exc:
                    self.error = str(exc)
                    self.log(self.error)

    def report(self, fraction):
        if self.cancel.is_set():
            raise ValueError("Transfer cancelled")
        self.progress = fraction

    async def publish(self, capture):
        def build():
            results = {ch: metrics(capture.time, y) for ch,y in capture.volts.items()}
            return pack(capture, measures=results, analysis="Waveform", origin="Python")
        self.frame = await asyncio.to_thread(build)
        self.latest = capture
        self.log(f"{capture.meta['source']} · {len(capture.time):,} points/channel")
        self.progress = 1
        self.error = ""

    async def capture(self, spec, live=False, internal=False):
        if not internal:
            self.idle()
        async with self.lock:
            self.cancel.clear()
            self.progress = 0
            capture = await self.call("capture", spec, self.report, live)
            if "trigger_before_read" in capture.meta:
                self.settings["trigger"] = capture.meta["trigger_before_read"]
            capture.meta.update(instrument=self.identity.copy(), settings=self.settings.copy(),
                                interval=spec.interval)
            self.report(1)
            await self.publish(capture)
            return capture

    def start(self, options):
        self.idle()
        if not self.identity:
            raise ValueError("Connect an instrument first")
        r = options.recording
        if r and not (r.count or r.seconds):
            raise ValueError("Choose a recording limit")
        self.stop.clear()
        self.session = dict(saved=0, elapsed=0, frames=0, requested=options.spec.interval,
                            recording=r.model_dump() if r else None)
        self.task = asyncio.create_task(self._loop(options))

    async def _loop(self, options):
        start = monotonic()
        r, s = options.recording, self.session
        recorder = Recorder() if r else None
        try:
            while not self.stop.is_set():
                tick = monotonic()
                if r and r.seconds and tick - start >= r.seconds:
                    break
                capture = await self.capture(options.spec, live=not r, internal=True)
                s["frames"] += 1
                if recorder:
                    await asyncio.to_thread(recorder.save, capture)
                    s.update(saved=s["saved"]+1, folder=recorder.name)
                s["elapsed"] = monotonic() - start
                if not recorder and capture.meta.get("trigger_before_read") == "STOP":
                    self.log("Scope stopped. Showing frozen memory. Select Live to resume acquisition.")
                    break
                if r and r.count and s["saved"] >= r.count:
                    break
                wait = options.spec.interval - (monotonic() - tick)
                if not recorder and options.spec.mode == "RAW" and not self.target.simulation:
                    # The device was stopped for the transfer. Give it time to
                    # acquire again even if the transfer exceeded the interval.
                    wait = options.spec.interval
                if r and r.seconds:
                    wait = min(wait, r.seconds - s["elapsed"])
                try:
                    await asyncio.wait_for(self.stop.wait(), max(.001, wait))
                except asyncio.TimeoutError:
                    pass
        except Exception as exc:
            self.error = str(exc)
            self.log(self.error)
        finally:
            s["elapsed"] = monotonic() - start
            self.task = None
            self.log("Recording ended" if recorder else "Monitoring ended")
