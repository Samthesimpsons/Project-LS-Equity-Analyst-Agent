"""Disk cache for downloaded data, under .cache/ in the project. Git ignores this folder.

Each entry is one JSON file: {"fetched": <ISO time>, "data": <the downloaded data>}.
An entry keeps only the response data. It never keeps request headers.
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache"


class DataError(Exception):
    """A data source cannot give the requested data."""


def cached(name: str, ttl: timedelta, refresh: bool, fetch: Callable[[], Any]) -> tuple[Any, datetime]:
    """Return the data of entry `name` and its fetch time.

    Use the cached entry if it is younger than ttl. Otherwise, or if refresh is True, call fetch
    and write a new entry. The write goes to a temporary file first, so a crash leaves no half entry.
    """
    path = CACHE_DIR / name
    now = datetime.now().astimezone()
    if not refresh and path.exists():
        entry = json.loads(path.read_text())
        fetched = datetime.fromisoformat(entry["fetched"])
        if now - fetched < ttl:
            return entry["data"], fetched
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched": now.isoformat(), "data": data}))
    tmp.replace(path)
    return data, now
