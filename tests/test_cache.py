import json
import os
import time

import pytest

from py_args_autocomplete import cache
from py_args_autocomplete.runner import Target
from py_args_autocomplete.spec import CompletionSpec, OptionSpec


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PYAC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("PYAC_CACHE", raising=False)
    yield tmp_path


def make_target(tmp_path, name="tool.py") -> Target:
    script = tmp_path / name
    if not script.exists():
        script.write_text("import argparse\n")
    return Target(
        argv=("python3", str(script)),
        kind="script",
        stat_path=str(script),
        interpreter=None,
        args_start=2,
        identity=f"script|{script}",
    )


def make_spec() -> CompletionSpec:
    return CompletionSpec(options=[OptionSpec(names=("--alpha",))])


def test_store_and_load_roundtrip(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    entry = cache.load(target)
    assert entry is not None
    assert entry["status"] == "ok"
    spec = cache.spec_from_entry(entry)
    assert spec.find_option("--alpha") is not None


def test_load_invalidated_by_script_change(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    script = tmp_path / "tool.py"
    script.write_text("import argparse  # changed\n")
    os.utime(script, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
    assert cache.load(target) is None


def test_negative_entry_roundtrip(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "timeout", None)
    entry = cache.load(target)
    assert entry is not None
    assert entry["status"] == "timeout"
    assert cache.spec_from_entry(entry) is None


def test_negative_entry_expires(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "timeout", None)
    path = cache._entry_path(target)
    entry = json.load(open(path))
    entry["created_at"] = time.time() - cache.TTL_TIMEOUT - 5
    json.dump(entry, open(path, "w"))
    assert cache.load(target) is None


def test_cache_disabled_via_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PYAC_CACHE", "0")
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    assert cache.load(target) is None


def test_clear(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    assert cache.clear() == 1
    assert cache.load(target) is None


def test_invalidate_single_entry(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    cache.invalidate(target)
    assert cache.load(target) is None


def test_atomic_write_leaves_no_tmp_files(tmp_path):
    target = make_target(tmp_path)
    cache.store(target, "ok", make_spec())
    files = os.listdir(cache.cache_dir())
    assert all(not f.endswith(".tmp") for f in files)
