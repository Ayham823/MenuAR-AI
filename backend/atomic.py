"""Replace a JSON record on disk as one step, also while another thread is reading it.

Windows refuses to replace a file that is open. A page that reads a run record at that moment must
not stop the run, so the replacement is retried for a short time.
"""

import json
import os
from pathlib import Path
from time import monotonic, sleep

PATIENCE = 10.0


def _retry[T](action, patience: float) -> T:
    deadline = monotonic() + patience
    delay = 0.001
    while True:
        try:
            return action()
        except PermissionError:
            if monotonic() >= deadline:
                raise
        sleep(delay)
        delay = min(delay * 2, 0.05)


def write_json(path: Path, value: object, *, patience: float = PATIENCE) -> None:
    """Save the complete value or leave the earlier file unchanged."""
    data = json.dumps(value, indent=2, allow_nan=False).encode("utf-8")
    scratch = path.with_name(f".{path.stem}.tmp")
    with scratch.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    _retry(lambda: os.replace(scratch, path), patience)


def read_json(path: Path, *, patience: float = 0.5) -> object:
    """Read a record that another thread may be replacing at this moment."""
    return json.loads(_retry(path.read_bytes, patience))
