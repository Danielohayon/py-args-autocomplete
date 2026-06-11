import os
import stat
import sys
import textwrap

import pytest

from py_args_autocomplete.runner import (
    fetch_help,
    resolve_target,
    script_looks_like_cli,
)


@pytest.fixture
def script_dir(tmp_path):
    script = tmp_path / "tool.py"
    script.write_text(
        textwrap.dedent(
            """\
            import argparse
            p = argparse.ArgumentParser()
            p.add_argument('--alpha', choices=['a1', 'a2'])
            p.add_argument('--beta')
            p.parse_args()
            """
        )
    )
    return tmp_path


def test_resolve_python_script(script_dir):
    words = ["python3", "tool.py", "--"]
    target = resolve_target(words, 2, str(script_dir))
    assert target is not None
    assert target.kind == "script"
    assert target.args_start == 2
    assert target.argv[1] == os.path.realpath(str(script_dir / "tool.py"))


def test_resolve_declines_while_typing_script_name(script_dir):
    words = ["python3", "tool.py"]
    assert resolve_target(words, 1, str(script_dir)) is None


def test_resolve_declines_missing_script(tmp_path):
    words = ["python3", "nope.py", "--"]
    assert resolve_target(words, 2, str(tmp_path)) is None


def test_resolve_declines_dash_c(tmp_path):
    words = ["python3", "-c", "print(1)", "--"]
    assert resolve_target(words, 3, str(tmp_path)) is None


def test_resolve_module(tmp_path):
    words = ["python3", "-m", "json.tool", "--"]
    target = resolve_target(words, 3, str(tmp_path))
    assert target is not None
    assert target.kind == "module"
    assert target.argv[1:] == ("-m", "json.tool")
    assert target.args_start == 3


def test_resolve_module_declines_while_typing_module(tmp_path):
    words = ["python3", "-m", "json.to"]
    assert resolve_target(words, 2, str(tmp_path)) is None


def test_resolve_interpreter_value_flag_skipped(script_dir):
    words = ["python3", "-W", "ignore", "tool.py", "--"]
    target = resolve_target(words, 4, str(script_dir))
    assert target is not None
    assert target.kind == "script"
    assert target.args_start == 4


def test_resolve_entrypoint(tmp_path, monkeypatch):
    exe = tmp_path / "mytool"
    exe.write_text("#!/usr/bin/env python3\nprint('hi')\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    target = resolve_target(["mytool", "--"], 1, str(tmp_path))
    assert target is not None
    assert target.kind == "entrypoint"
    assert target.args_start == 1


def test_resolve_unknown_command_declines(tmp_path):
    assert resolve_target(["definitely-not-a-cmd-xyz", "--"], 1, str(tmp_path)) is None


def test_fetch_help_ok(script_dir):
    target = resolve_target(["python3", "tool.py", "--"], 2, str(script_dir))
    result = fetch_help(target)
    assert result.status == "ok"
    assert "--alpha" in result.text


def test_fetch_help_timeout(tmp_path):
    slow = tmp_path / "slow.py"
    slow.write_text("import time, argparse\ntime.sleep(60)\n")
    target = resolve_target(["python3", "slow.py", "--"], 2, str(tmp_path))
    result = fetch_help(target, timeout=0.5)
    assert result.status == "timeout"


def test_fetch_help_stderr_fallback(tmp_path):
    script = tmp_path / "errhelp.py"
    script.write_text(
        "import sys, argparse\nsys.stderr.write('usage: errhelp [--x]\\n\\noptions:\\n  --x  desc\\n')\n"
    )
    target = resolve_target(["python3", "errhelp.py", "--"], 2, str(tmp_path))
    result = fetch_help(target)
    assert result.status == "ok"
    assert "--x" in result.text


def test_precheck_accepts_argparse_script(script_dir):
    target = resolve_target(["python3", "tool.py", "--"], 2, str(script_dir))
    assert script_looks_like_cli(target)


def test_precheck_rejects_plain_script(tmp_path):
    script = tmp_path / "plain.py"
    script.write_text("print('side effects!')\n")
    target = resolve_target(["python3", "plain.py", "--"], 2, str(tmp_path))
    assert not script_looks_like_cli(target)


def test_precheck_override_always(tmp_path, monkeypatch):
    script = tmp_path / "plain.py"
    script.write_text("print('side effects!')\n")
    monkeypatch.setenv("PYAC_EXEC", "always")
    target = resolve_target(["python3", "plain.py", "--"], 2, str(tmp_path))
    assert script_looks_like_cli(target)


def test_precheck_never(script_dir, monkeypatch):
    monkeypatch.setenv("PYAC_EXEC", "never")
    target = resolve_target(["python3", "tool.py", "--"], 2, str(script_dir))
    assert not script_looks_like_cli(target)


def test_python_resolved_from_path(script_dir):
    target = resolve_target(["python3", "tool.py", "--"], 2, str(script_dir))
    assert target.interpreter is not None
    assert os.path.basename(target.interpreter).startswith("python")
    assert sys.executable  # sanity
