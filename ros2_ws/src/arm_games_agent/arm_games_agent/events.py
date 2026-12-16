"""The run's log: one JSON line per event, and every image Claude was shown."""
import json
import threading
import time
from pathlib import Path


class EventLog:
    def __init__(self, directory: Path, listener=None):
        """listener(event) is called after each event is written, in the thread that emitted it."""
        self.directory = Path(directory)
        (self.directory / "frames").mkdir(parents=True, exist_ok=True)
        self._file = self.directory / "events.jsonl"
        self._frames = 0
        self._listener = listener
        self._lock = threading.Lock()

    def emit(self, kind: str, **data) -> dict:
        event = {"t": time.time(), "kind": kind, **data}
        with self._lock, open(self._file, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
        if self._listener is not None:
            self._listener(event)
        return event

    def save_image(self, png: bytes, label: str) -> str:
        with self._lock:
            self._frames += 1
            name = f"frames/{self._frames:04d}_{label}.png"
        (self.directory / name).write_bytes(png)
        return name
