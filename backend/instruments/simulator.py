import numpy as np
from ..models import Signal
from ..services.waveform import Capture, timestamp


def synthesize(s, t, rng):
    phase = s.phase / 360
    cycles = s.frequency * t + phase
    f = cycles % 1
    angle = cycles * (2 * np.pi)
    match s.kind:
        case "Sine":
            v = np.sin(angle)
        case "Square" | "PWM":
            v = np.where(f < (0.5 if s.kind == "Square" else s.duty / 100), 1., -1.)
        case "Triangle":
            v = 1 - 4 * np.abs(f - .5)
        case "Sawtooth":
            v = 2 * f - 1
        case "DC":
            v = np.zeros_like(t)
        case "Noise":
            v = rng.standard_normal(len(t))
        case "Step":
            v = (cycles >= 0).astype(float)
        case "Damped":
            v = np.where(cycles >= 0, np.sin(angle) * np.exp(-cycles.clip(0)), 0)
        case "PID response":
            u = np.maximum(angle, 0)
            v = 1 - np.exp(-.32 * u) * (np.cos(u) + .32 * np.sin(u))
    return v * s.amplitude + s.offset + rng.normal(0, s.noise, len(t))


class Simulator:
    def __init__(self, connection, log):
        self.rate = 200000.
        self.depth = 3000000
        self.signals = {
            1: Signal(offset=3, amplitude=.83),
            2: Signal(kind="Square", frequency=500, offset=1, amplitude=.61, phase=25),
            3: Signal(kind="Triangle", frequency=1000, offset=-1, amplitude=.76, phase=90),
            4: Signal(frequency=2000, offset=-3, amplitude=.56, phase=45, noise=.026)
        }
        self.rng = np.random.default_rng()

    def open(self):
        return dict(model="DS1054Z", firmware="SIM 1.0", serial="SIM")

    def close(self):
        pass

    def capture(self, spec, progress, live=False):
        stamp = timestamp()
        available = 1200 if spec.mode == "NORM" or (live and spec.mode == "MAX") else self.depth
        spec = spec.for_interval(1 / self.rate)
        spec.check_range(available)
        t = (np.arange(spec.count, dtype=float) + spec.start - 1 - 600) / self.rate
        waves = {}
        for j, ch in enumerate(spec.channels):
            y = np.empty(spec.count)
            for i in range(0, len(t), 250000):
                progress((j + i / len(t)) / len(spec.channels))
                sl = slice(i, i + 250000)
                y[sl] = synthesize(self.signals[ch], t[sl], self.rng)
            waves[ch] = y
        return Capture(t, waves, dict(source="Simulation", rate=self.rate, depth=self.depth,
                       available=available, dt=1 / self.rate, requested=spec.count, start=spec.start,
                       mode=spec.mode, frozen=True, transfer=None, speed=None), timestamp=stamp)

    def health(self):
        return "SIM"

    def settings(self):
        return dict(rate=self.rate, trigger=self.health(),
                    signals={k: v.model_dump() for k,v in self.signals.items()})

    def change(self, setting):
        self.rate = setting.rate
        self.signals[setting.channel] = setting.signal
        return self.settings()
