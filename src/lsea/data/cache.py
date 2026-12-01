"""Disk cache for downloaded data in the project folder .cache/, which git ignores.

An entry is one JSON file {"fetched": <ISO time>, "data": <data>}, with no request headers.
A name that ends in ".gz" gives a gzip file.
"""

import gzip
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

    Use the entry if it is younger than ttl and refresh is False. Else call fetch and replace the entry atomically.
    """
    path = CACHE_DIR / name
    now = datetime.now().astimezone()
    if not refresh and path.exists():
        body = path.read_bytes()
        entry = json.loads(gzip.decompress(body) if path.suffix == ".gz" else body)
        fetched = datetime.fromisoformat(entry["fetched"])
        if now - fetched < ttl:
            return entry["data"], fetched
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    body = json.dumps({"fetched": now.isoformat(), "data": data}).encode()
    tmp.write_bytes(gzip.compress(body) if path.suffix == ".gz" else body)
    tmp.replace(path)
    return data, now
