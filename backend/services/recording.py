import json
from datetime import datetime
from uuid import uuid4
from ..config import ROOT
from .export import select, rows

DIRECTORY = ROOT / "recordings"


class Recorder:
    """Commit each capture independently. Host timestamps cannot establish ADC continuity."""
    def __init__(self):
        self.name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6]
        self.path = DIRECTORY / self.name
        self.previous = None

    def save(self, capture):
        self.path.mkdir(exist_ok=True, parents=True)
        dest = self.path / (capture.id + ".csv")
        temp = dest.with_suffix(".part")
        with temp.open("w", newline="") as f:
            f.writelines(rows(capture, select(capture)))
        temp.replace(dest)
        stamp = datetime.fromisoformat(capture.timestamp)
        spacing = (stamp - self.previous).total_seconds() if self.previous else None
        entry = dict(capture.meta, file=dest.name, host_spacing_s=spacing,
                     discontinuity=self.previous is not None, adc_gap_s=None)
        with (self.path / "manifest.jsonl").open("a") as f:
            f.write(json.dumps(entry) + "\n")
        self.previous = stamp


def library():
    if not DIRECTORY.exists():
        return {}
    return {path.name: sorted(f.name for f in path.iterdir()
                              if f.is_file() and not f.is_symlink() and f.suffix in (".csv", ".jsonl"))
            for path in sorted(DIRECTORY.iterdir(), reverse=True) if path.is_dir() and not path.is_symlink()}
