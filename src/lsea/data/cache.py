"""Disk cache for downloaded data in the project folder .cache/, which git ignores."""

import gzip
import json
import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache"


class DataError(Exception):
    """A data source cannot give the requested data."""


def cached(name: str, ttl: timedelta, refresh: bool, fetch: Callable[[], Any]) -> tuple[Any, datetime]:
    """Return the data of entry `name` and its fetch time.

    Use the entry if it is younger than ttl and refresh is False. Else call fetch and replace the entry atomically.
    An entry is one JSON file {"fetched": <ISO time>, "data": <data>}, with no request headers. ".gz": a gzip file.
    A damaged entry counts as missing.
    """
    path = CACHE_DIR / name
    now = datetime.now().astimezone()
    if not refresh and (entry := _read(path)) is not None:
        data, fetched = entry
        if now - fetched < ttl:
            return data, fetched
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"fetched": now.isoformat(), "data": data}).encode()
    # Each writer gets its own temp file, so two processes can refresh one entry at the same time.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp", delete=False) as tmp:
        tmp.write(gzip.compress(body) if path.suffix == ".gz" else body)
    Path(tmp.name).replace(path)
    return data, now


def _read(path: Path) -> tuple[Any, datetime] | None:
    """The data and the fetch time of an entry, or None when the entry is missing or damaged."""
    try:
        body = path.read_bytes()
        entry = json.loads(gzip.decompress(body) if path.suffix == ".gz" else body)
        return entry["data"], datetime.fromisoformat(entry["fetched"])
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return None
