"""Protocol tests: run the real CLI via subprocess and assert exact framing."""

import json
import subprocess
import sys
import textwrap

import pytest

ENGINE = [sys.executable, "-m", "py_args_autocomplete"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PYAC_CACHE_DIR", str(tmp_path / "cache"))
    import os

    return dict(os.environ)


@pytest.fixture
def script_dir(tmp_path):
    (tmp_path / "tool.py").write_text(
        textwrap.dedent(
            """\
            import argparse
            p = argparse.ArgumentParser()
            p.add_argument('--alpha', choices=['a1', 'a2'], help='choose alpha')
            p.add_argument('--beta', help='free value')
            p.add_argument('--glob', choices=['*.txt', 'a b'], help='special chars')
            p.parse_args()
            """
        )
    )
    return tmp_path


def run_complete(words, cword, cwd, env, shell="bash"):
    proc = subprocess.run(
        ENGINE + ["complete", "--shell", shell, "--cword", str(cword), "--"] + words,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        timeout=30,
    )
    return proc


def parse_output(stdout):
    lines = stdout.splitlines()
    assert lines, "engine printed nothing"
    directive = lines[-1]
    assert directive.startswith(":"), f"last line must be a directive, got {directive!r}"
    return lines[:-1], int(directive[1:])


def test_option_completion(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--"], 2, script_dir, env)
    assert proc.returncode == 0
    candidates, directive = parse_output(proc.stdout)
    values = [c.split("\t")[0] for c in candidates]
    assert values == ["--alpha", "--beta", "--glob"]
    assert directive == 0


def test_descriptions_in_second_field(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--al"], 2, script_dir, env)
    candidates, _ = parse_output(proc.stdout)
    assert candidates == ["--alpha\tchoose alpha"]


def test_choices_completion(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--alpha", ""], 3, script_dir, env)
    candidates, directive = parse_output(proc.stdout)
    values = [c.split("\t")[0] for c in candidates]
    assert values == ["a1", "a2"]
    assert directive == 0


def test_special_chars_escaped_for_bash(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--glob", ""], 3, script_dir, env)
    candidates, _ = parse_output(proc.stdout)
    values = [c.split("\t")[0] for c in candidates]
    assert values == ["\\*.txt", "a\\ b"]


def test_special_chars_raw_for_zsh(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--glob", ""], 3, script_dir, env, shell="zsh")
    candidates, _ = parse_output(proc.stdout)
    values = [c.split("\t")[0] for c in candidates]
    assert values == ["*.txt", "a b"]


def test_fallback_for_plain_value(script_dir, env):
    proc = run_complete(["python3", "tool.py", "--beta", ""], 3, script_dir, env)
    candidates, directive = parse_output(proc.stdout)
    assert candidates == []
    assert directive == 1


def test_fallback_while_typing_script_name(script_dir, env):
    proc = run_complete(["python3", "to"], 1, script_dir, env)
    candidates, directive = parse_output(proc.stdout)
    assert candidates == []
    assert directive == 1


def test_second_call_hits_cache(script_dir, env):
    run_complete(["python3", "tool.py", "--"], 2, script_dir, env)
    cache_dir = env["PYAC_CACHE_DIR"] + "/specs"
    import os

    entries = [f for f in os.listdir(cache_dir) if f.endswith(".json")]
    assert len(entries) == 1
    entry = json.load(open(os.path.join(cache_dir, entries[0])))
    assert entry["status"] == "ok"

    proc = run_complete(["python3", "tool.py", "--be"], 2, script_dir, env)
    candidates, _ = parse_output(proc.stdout)
    assert candidates == ["--beta\tfree value"]


def test_timeout_negative_cached(tmp_path, env):
    (tmp_path / "slow.py").write_text("import time, argparse\ntime.sleep(60)\n")
    env = dict(env)
    env["PYAC_TIMEOUT"] = "0.5"
    proc = run_complete(["python3", "slow.py", "--"], 2, tmp_path, env)
    _, directive = parse_output(proc.stdout)
    assert directive == 1

    import os

    cache_dir = env["PYAC_CACHE_DIR"] + "/specs"
    entries = [f for f in os.listdir(cache_dir) if f.endswith(".json")]
    entry = json.load(open(os.path.join(cache_dir, entries[0])))
    assert entry["status"] == "timeout"

    # Second Tab: served instantly from the negative cache (no 0.5s wait).
    import time

    start = time.monotonic()
    proc = run_complete(["python3", "slow.py", "--"], 2, tmp_path, env)
    elapsed = time.monotonic() - start
    _, directive = parse_output(proc.stdout)
    assert directive == 1
    assert elapsed < 0.45, f"negative cache not used (took {elapsed:.2f}s)"


def test_non_cli_script_not_executed(tmp_path, env):
    marker = tmp_path / "executed.marker"
    (tmp_path / "plain.py").write_text(
        f"open({str(marker)!r}, 'w').write('ran')\n"
    )
    proc = run_complete(["python3", "plain.py", "--"], 2, tmp_path, env)
    _, directive = parse_output(proc.stdout)
    assert directive == 1
    assert not marker.exists(), "pre-check failed: non-CLI script was executed on Tab"


def test_spec_command(script_dir, env):
    proc = subprocess.run(
        ENGINE + ["spec", "--", "python3", "tool.py"],
        capture_output=True,
        text=True,
        cwd=script_dir,
        env=env,
        timeout=30,
    )
    assert proc.returncode == 0
    spec = json.loads(proc.stdout)
    names = [tuple(o["names"]) for o in spec["options"]]
    assert ("--alpha",) in names


def test_engine_failure_is_exit_code_not_crash_output(script_dir, env):
    proc = subprocess.run(
        ENGINE + ["complete", "--shell", "bash", "--bogus-flag"],
        capture_output=True,
        text=True,
        cwd=script_dir,
        env=env,
        timeout=30,
    )
    assert proc.returncode == 1
    assert proc.stdout == ""
