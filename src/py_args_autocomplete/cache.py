"""On-disk spec cache.

One JSON file per (target, spec_version). Entries embed the stat of the files
they depend on and are revalidated on read; negative results (timeouts, failed
execs) are cached with short TTLs so a broken or slow script doesn't re-hang
every Tab press. Writes are atomic (temp file + rename); last writer wins.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import tempfile
import time
from typing import Optional

from py_args_autocomplete.runner import Target
from py_args_autocomplete.spec import SPEC_VERSION, CompletionSpec

TTL_OK = 48 * 3600
TTL_TIMEOUT = 10 * 60
TTL_NEGATIVE = 3600
MAX_ENTRIES = 512
TRIM_TO = 448


def cache_dir() -> str:
    base = os.environ.get("PYAC_CACHE_DIR")
    if not base:
        xdg = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
        base = os.path.join(xdg, "py-args-autocomplete")
    return os.path.join(base, "specs")


def enabled() -> bool:
    return os.environ.get("PYAC_CACHE", "1") != "0"


def _entry_path(target: Target) -> str:
    key = f"{SPEC_VERSION}|{target.identity}"
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    return os.path.join(cache_dir(), f"{digest}.json")


def _stat_record(path: Optional[str]) -> Optional[dict]:
    if path is None:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    return {"path": path, "mtime_ns": st.st_mtime_ns, "size": st.st_size}


def _stat_matches(record) -> bool:
    if record is None:
        return True
    current = _stat_record(record.get("path"))
    return (
        current is not None
        and current["mtime_ns"] == record.get("mtime_ns")
        and current["size"] == record.get("size")
    )


def load(target: Target) -> Optional[dict]:
    """Return a valid cache entry dict for the target, or None."""
    if not enabled():
        return None
    try:
        with open(_entry_path(target), "r", encoding="utf-8") as f:
            entry = json.load(f)
    except (OSError, ValueError):
        return None

    ttl = {"ok": TTL_OK, "timeout": TTL_TIMEOUT}.get(entry.get("status"), TTL_NEGATIVE)
    if time.time() - entry.get("created_at", 0) > ttl:
        return None
    if not _stat_matches(entry.get("stat")):
        return None
    if not _stat_matches(entry.get("interp_stat")):
        return None
    return entry


def store(target: Target, status: str, spec: Optional[CompletionSpec]) -> None:
    if not enabled():
        return
    directory = cache_dir()
    try:
        os.makedirs(directory, exist_ok=True)
        entry = {
            "identity": target.identity,
            "created_at": time.time(),
            "status": status,
            "stat": _stat_record(target.stat_path),
            "interp_stat": _stat_record(target.interpreter),
            "spec": spec.to_dict() if spec is not None else None,
        }
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entry, f)
        os.replace(tmp, _entry_path(target))
    except OSError:
        return  # caching is best-effort; never break completion

    if random.random() < 1 / 16:
        _evict(directory)


def spec_from_entry(entry: dict) -> Optional[CompletionSpec]:
    if entry.get("status") == "ok" and entry.get("spec"):
        return CompletionSpec.from_dict(entry["spec"])
    return None


def invalidate(target: Target) -> None:
    try:
        os.unlink(_entry_path(target))
    except OSError:
        pass


def clear() -> int:
    directory = cache_dir()
    removed = 0
    try:
        for name in os.listdir(directory):
            if name.endswith(".json") or name.endswith(".tmp"):
                try:
                    os.unlink(os.path.join(directory, name))
                    removed += 1
                except OSError:
                    pass
    except OSError:
        pass
    return removed


def list_entries() -> list:
    directory = cache_dir()
    entries = []
    try:
        names = os.listdir(directory)
    except OSError:
        return entries
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(directory, name), "r", encoding="utf-8") as f:
                entry = json.load(f)
            entries.append(entry)
        except (OSError, ValueError):
            continue
    return entries


def _evict(directory: str) -> None:
    try:
        names = [n for n in os.listdir(directory) if n.endswith(".json")]
        if len(names) <= MAX_ENTRIES:
            return
        paths = [os.path.join(directory, n) for n in names]
        paths.sort(key=lambda p: os.path.getmtime(p))
        for path in paths[: len(paths) - TRIM_TO]:
            try:
                os.unlink(path)
            except OSError:
                pass
    except OSError:
        pass
