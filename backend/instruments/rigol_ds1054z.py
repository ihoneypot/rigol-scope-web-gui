from dataclasses import dataclass
from time import perf_counter, sleep
import numpy as np
from .scpi_transport import Transport
from ..config import CONFIG
from ..services.waveform import Capture, timestamp


@dataclass(frozen=True)
class Preamble:
    fmt: float
    mode: float
    points: float
    averages: float
    dt: float
    origin: float
    reference: float
    gain: float
    offset: float
    zero: float

    @classmethod
    def parse(cls, line):
        values = [float(v) for v in line.split(",")]
        if len(values) != 10 or not np.isfinite(values).all():
            raise ValueError("Invalid waveform preamble")
        p = cls(*values)
        if p.fmt != 0 or p.dt <= 0 or p.gain <= 0 or not 1 <= p.points <= 24000000:
            raise ValueError("Invalid BYTE preamble or scaling")
        return p

    def times(self, start, count):
        return self.origin + (np.arange(count, dtype=float) + start - 1 - self.reference) * self.dt

    def volts(self, raw):
        return (np.frombuffer(raw, np.uint8).astype(float) - self.offset - self.zero) * self.gain


def identify(line):
    parts = [s.strip() for s in line.split(",")]
    if len(parts) != 4 or parts[0].upper() not in ("RIGOL", "RIGOL TECHNOLOGIES") or parts[1].upper() != "DS1054Z":
        raise ValueError("Expected a Rigol DS1054Z. Check the IP and model.")
    return dict(model=parts[1], serial=parts[2], firmware=parts[3])


class Rigol:
    def __init__(self, connection, log):
        self.io = Transport((str(connection.ip), connection.port), CONFIG["timeout"], log)

    def open(self):
        self.io.open()
        return identify(self.io.query("*IDN?"))

    def close(self):
        self.io.close()

    def capture(self, spec, progress, live=False):
        q, write = self.io.query, self.io.write
        for ch in spec.channels:
            if q(f":CHAN{ch}:DISP?") != "1":
                raise ValueError(f"Enable CH{ch} on the instrument before capturing it.")
        trigger = self.health()
        running = trigger != "STOP"
        freeze = running and (not live or spec.mode == "RAW")
        if freeze:
            write(":STOP")
        try:
            if freeze:
                for _ in range(25):
                    if q(":TRIG:STAT?") == "STOP":
                        break
                    sleep(.02)
                else:
                    raise ValueError("Scope did not stop in time")
            capture = self._read(spec, progress, freeze or not running)
            capture.meta["trigger_before_read"] = trigger
            return capture
        finally:
            if freeze:
                write(":RUN")

    def _read(self, spec, progress, frozen):
        q, write = self.io.query, self.io.write
        stamp = timestamp()
        rate = float(q(":ACQ:SRAT?"))
        if not np.isfinite(rate) or rate <= 0:
            raise ValueError("Invalid acquisition sample rate")
        depth = q(":ACQ:MDEP?")
        if depth != "AUTO":
            depth = int(float(depth))
        preambles = {}
        waves, base, total, transfer = {}, None, 0, 0.
        for ch in spec.channels:
            write(f":WAV:SOUR CHAN{ch}")
            write(f":WAV:MODE {spec.mode}")
            write(":WAV:FORM BYTE")
            p = Preamble.parse(q(":WAV:PRE?"))
            if p.mode != {"NORM": 0, "MAX": 1, "RAW": 2}[spec.mode]:
                raise ValueError("Scope did not accept waveform mode")
            preambles[ch] = vars(p)
            available = int(p.points)
            if spec.mode == "NORM" or not frozen:
                available = min(available, 1200)
            spec = spec.for_interval(p.dt)
            spec.check_range(available)
            if base and (p.dt, p.origin, p.reference) != (base.dt, base.origin, base.reference):
                raise ValueError("Channel time axes differ. Capture again with a stable timebase.")
            base = p
            y = np.empty(spec.count)
            for i in range(0, spec.count, 250000):
                progress(total / (len(spec.channels) * spec.count))
                n = min(250000, spec.count - i)
                start = spec.start + i
                begin = perf_counter()
                write(f":WAV:STAR {start}")
                write(f":WAV:STOP {start+n-1}")
                data = self.io.block(":WAV:DATA?")
                transfer += perf_counter() - begin
                if len(data) != n:
                    raise ValueError(f"CH{ch} returned {len(data)} of {n} requested points")
                y[i:i+n] = p.volts(data)
                total += n
            waves[ch] = y
        return Capture(base.times(spec.start, spec.count), waves, dict(
            source="DS1054Z", preambles=preambles, rate=rate, depth=depth, available=available, dt=base.dt,
            requested=spec.count, start=spec.start, mode=spec.mode, frozen=frozen,
            transfer=transfer, speed=total / transfer), timestamp=stamp)

    def health(self):
        return self.io.query(":TRIG:STAT?")

    def settings(self):
        def read(schema, prefix=""):
            result = {}
            for key, (path, choices) in schema.items():
                if key in ("source","slope","level") and result["triggerType"] != "EDGE":
                    continue
                if key == "level" and not result["source"].startswith("CHAN"):
                    continue
                answer = self.io.query(f":{prefix}{path}?")
                result[key] = answer if choices else float(answer)
            return result
        settings = read(GLOBAL)
        settings["channels"] = {ch: read(CHANNEL, f"CHAN{ch}:") for ch in range(1,5)}
        settings["trigger"] = self.health()
        return settings

    def change(self, setting):
        key, value, ch = setting.key, setting.value, setting.channel
        if key == "action" and value in ("RUN", "STOP", "SING", "AUT"):
            self.io.write(":" + value)
        else:
            schema = CHANNEL if ch else GLOBAL
            if key not in schema:
                raise ValueError("Unknown scope control")
            path, choices = schema[key]
            if choices:
                if value not in choices:
                    raise ValueError(f"Unsupported {key} value")
            else:
                number = float(value)
                if not np.isfinite(number) or (key in ("scale", "timebase") and number <= 0):
                    raise ValueError("Invalid scale or offset")
                value = f"{number:.12g}"
            prefix = f"CHAN{ch}:" if ch else ""
            self.io.write(f":{prefix}{path} {value}")
        err = self.io.query(":SYST:ERR?")
        if int(err.split(",")[0]):
            raise ValueError("Scope reported " + err)
        return self.settings()

    def measures(self, channels):
        result = {}
        for ch in channels:
            result[ch] = {}
            for key, name in MEASURES.items():
                value = float(self.io.query(f":MEAS:ITEM? {name},CHAN{ch}"))
                result[ch][key] = value if abs(value) < 1e30 else None
        return result

    def screenshot(self):
        image = self.io.block(":DISP:DATA? ON,OFF,PNG")
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Scope did not return a PNG")
        return image


GLOBAL = {
    "type": ("ACQ:TYPE", ("NORM", "AVER", "HRES", "PEAK")),
    "depth": ("ACQ:MDEP", ("AUTO", "3000", "6000", "12000", "30000", "60000",
                           "120000", "300000", "600000", "1200000", "3000000",
                           "6000000", "12000000", "24000000")),
    "timebase": ("TIM:MAIN:SCAL", None),
    "horizontal": ("TIM:MAIN:OFFS", None),
    "triggerType": ("TRIG:MODE", ("EDGE",)),
    "sweep": ("TRIG:SWE", ("AUTO", "NORM", "SING")),
    "source": ("TRIG:EDG:SOUR", ("CHAN1", "CHAN2", "CHAN3", "CHAN4")),
    "slope": ("TRIG:EDG:SLOP", ("POS", "NEG", "RFAL")),
    "level": ("TRIG:EDG:LEV", None),
}
CHANNEL = {
    "enabled": ("DISP", ("0", "1")),
    "scale": ("SCAL", None),
    "offset": ("OFFS", None),
    "probe": ("PROB", ("0.01", "0.02", "0.05", "0.1", "0.2", "0.5", "1", "2",
                       "5", "10", "20", "50", "100", "200", "500", "1000")),
    "coupling": ("COUP", ("AC", "DC", "GND")),
    "bandwidth": ("BWL", ("OFF", "20M")),
    "invert": ("INV", ("0", "1")),
}


MEASURES = {"Min":"VMIN", "Max":"VMAX", "Vpp":"VPP", "Amplitude":"VAMP",
            "Mean":"VAVG", "RMS":"VRMS", "Frequency":"FREQ", "Period":"PER",
            "Duty":"PDUT", "Rise":"RTIM", "Fall":"FTIM"}
