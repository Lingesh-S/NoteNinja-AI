"""A content-hash cache for model results, stored as JSON files."""

import contextlib
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_ENTRY_NAME = re.compile(r"^[0-9a-f]{64}\.json$")


class Cache:
    """Stores validated model outputs under a hash of everything that produced them.

    Entries live at <root>/<stage>/<key[:2]>/<key>.json. Any change to the inputs, prompt,
    model or settings changes the key, so a stale result is never reused.
    """

    def __init__(self, root: Path, *, enabled: bool = True) -> None:
        self.root = root
        self.enabled = enabled
        self.write_error: str | None = None  # the first failed write, if any

    @staticmethod
    def key(payload: Mapping[str, object]) -> str:
        """SHA-256 of the payload as canonical JSON (sorted keys, no spaces, UTF-8)."""
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, stage: str, key: str) -> dict[str, Any] | None:
        """The stored value, or None if it's missing, unreadable or the cache is off."""
        if not self.enabled:
            return None
        try:
            data = json.loads(self._path(stage, key).read_text(encoding="utf-8"))
        except OSError, ValueError:
            return None
        return data if isinstance(data, dict) else None

    def put(self, stage: str, key: str, value: Mapping[str, Any]) -> None:
        """Store a value atomically: write a temporary file, then rename it into place.

        A write that fails (a read-only or full disk, a path under a file, a locked file) is
        recorded in `write_error` and otherwise ignored: the result just isn't cached.
        """
        if not self.enabled:
            return
        path = self._path(stage, key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
        except OSError as error:
            self._record(error)
            return
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False)
            os.replace(temporary, path)
        except BaseException as error:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            if not isinstance(error, OSError):
                raise
            self._record(error)

    def _record(self, error: OSError) -> None:
        if self.write_error is None:
            self.write_error = f"can't write to {self.root}: {error.strerror or error}"

    def clear(self) -> int:
        """Delete every cache entry and return how many were removed.

        Only files that match the cache layout are touched, so pointing the cache at a folder
        that holds other files never deletes them.
        """
        if not self.root.is_dir():
            return 0
        removed = 0
        for path in self.root.glob("*/*/*.json"):
            if _ENTRY_NAME.match(path.name) and path.parent.name == path.name[:2]:
                path.unlink()
                removed += 1
        return removed

    def _path(self, stage: str, key: str) -> Path:
        return self.root / stage / key[:2] / f"{key}.json"
