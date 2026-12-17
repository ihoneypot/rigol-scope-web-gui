from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4
import json
import struct
import numpy as np
from ..config import CONFIG


def timestamp():
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Capture:
    time: np.ndarray
    volts: dict[int, np.ndarray]
    meta: dict
    id: str = field(default_factory=lambda: uuid4().hex)
    timestamp: str = field(default_factory=timestamp)

    def __post_init__(self):
        if not self.time.size or not self.volts or any(
                y.shape != self.time.shape for y in self.volts.values()):
            raise ValueError("Invalid channel lengths")
        self.meta.update(id=self.id, timestamp=self.timestamp, channels=list(self.volts),
                         received=len(self.time), first=float(self.time[0]),
                         duration=float(self.time[-1] - self.time[0]))


def envelope(y, limit):
    """Keep ordered extrema per bucket, including a partial final bucket."""
    if len(y) <= limit:
        return slice(None)
    width = int(np.ceil(len(y) / (limit // 2 - 1)))
    rows = len(y) // width
    data = y[:rows * width].reshape(rows, width)
    starts = np.arange(rows) * width
    indices = np.r_[0, starts + data.argmin(1), starts + data.argmax(1), len(y) - 1]
    if len(y) % width:
        tail = y[rows * width:]
        indices = np.r_[indices, rows * width + tail.argmin(), rows * width + tail.argmax()]
    return np.unique(indices)


def pack(capture, series=None, **extra):
    """Little-endian header length, JSON, then interleaved double x/y per trace."""
    parts, sizes = [], {}
    pairs = series if series is not None else {
        ch: (capture.time, y) for ch, y in capture.volts.items()}
    for ch, (x, y) in pairs.items():
        i = envelope(y, CONFIG["display_points"])
        data = np.column_stack((x[i], y[i])).astype("<f8", copy=False)
        sizes[ch] = len(data)
        parts.append(data.tobytes())
    header = json.dumps(dict(capture.meta, sizes=sizes, **extra), allow_nan=False).encode()
    return struct.pack("<I", len(header)) + header + b"".join(parts)
