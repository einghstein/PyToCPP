"""Remembers what was written, so that the next build only touches what changed."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from typing import Self

VERSION = 3


@dataclass
class Entry:
    digest: str
    size: int


class BuildCache:
    """Used with `with`: the file is saved at the end unless the build failed."""

    def __init__(self, path: Path, enabled: bool = True) -> None:
        self.path = path
        self.enabled = enabled
        self.entries: dict[str, Entry] = {}
        self.fresh: dict[str, Entry] = {}
        self._lock = Lock()

    def __enter__(self) -> Self:
        if self.enabled:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if raw.get("version") == VERSION:
                    self.entries = {name: Entry(**entry) for name, entry in raw["files"].items()}
            except (FileNotFoundError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
                self.entries = {}
        return self

    def __exit__(self, kind, error, traceback) -> None:
        if kind is not None or not self.enabled:
            return
        data = {"version": VERSION, "files": {name: asdict(e) for name, e in sorted(self.fresh.items())}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile("w", dir=self.path.parent, delete=False, encoding="utf-8")
        with handle as f:
            json.dump(data, f, indent=1)
        os.replace(handle.name, self.path)

    def changed(self, name: str, data: bytes, target: Path) -> bool:
        """Notes the file; False if it is on the disk already."""
        entry = Entry(hashlib.sha256(data).hexdigest()[:20], len(data))
        with self._lock:
            self.fresh[name] = entry
        return self.entries.get(name) != entry or not target.exists()

    def stale(self) -> list[str]:
        """What the last build wrote and this one did not."""
        return sorted(self.entries.keys() - self.fresh.keys())
