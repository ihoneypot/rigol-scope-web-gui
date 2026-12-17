import re
import numpy as np
from .waveform import Capture


def select(capture, channels=None, first=1, last=None, left=None, right=None):
    channels = channels or list(capture.volts)
    if not set(channels) <= capture.volts.keys() or len(set(channels)) != len(channels):
        raise ValueError("Select channels in this capture")
    t = capture.time
    a = first - 1 if left is None else int(np.searchsorted(t, left))
    b = (len(t) if last is None else last) if right is None else int(np.searchsorted(t, right, "right"))
    if not 0 <= a < b <= len(t):
        raise ValueError("No valid samples in range")
    return list(channels), a, b


def rows(capture, selection, relative=False):
    channels, a, b = selection
    yield "Sample,Time_s," + ",".join(f"CH{ch}_V" for ch in channels) + "\n"
    offset = capture.time[a] if relative else 0
    for i in range(a, b, 8192):
        j = min(i+8192, b)
        cols = [range(i-a, j-a), capture.time[i:j] - offset]
        cols.extend(capture.volts[ch][i:j] for ch in channels)
        yield "".join(",".join(map(str, row)) + "\n" for row in zip(*cols))


def read_csv(file):
    header = file.readline(512).decode("utf-8-sig").strip().split(",")
    if (header[:2] != ["Sample", "Time_s"] or len(header) < 3 or
            not all(re.fullmatch("CH[1-4]_V", key) for key in header[2:]) or len(set(header)) != len(header)):
        raise ValueError("Expected Sample,Time_s and unique CH1_V … CH4_V columns")
    data = np.loadtxt(file, delimiter=",", ndmin=2, comments=None)
    if len(data) < 1 or data.shape[1] != len(header) or not np.isfinite(data).all():
        raise ValueError("Invalid CSV data")
    t = data[:, 1]
    diff = np.diff(t)
    if np.any(diff <= 0):
        raise ValueError("Time must increase")
    dt = float(np.mean(diff)) if len(diff) and np.allclose(diff, diff[0], atol=1e-15, rtol=.001) else None
    return Capture(t, {int(key[2]): data[:, i] for i, key in enumerate(header[2:], 2)},
                   dict(source="CSV", rate=1/dt if dt else None, dt=dt, depth=len(t),
                        available=len(t), requested=len(t), start=1, mode="CSV", speed=None,
                        transfer=None, frozen=True))
