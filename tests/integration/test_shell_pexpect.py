"""Smoke tests driving real interactive shells with literal Tab keystrokes.

These exercise the actual `complete`/`compdef` wiring that unit tests cannot:
the stub script, the engine subprocess, directive handling, and COMPREPLY
population. Kept smoke-level (the pty layer is the flakiest part of the stack).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pexpect = pytest.importorskip("pexpect")

REPO = Path(__file__).resolve().parents[2]
CASE_DIR = REPO / "tests" / "cases" / "basic_case"
TIMEOUT = 15


def render_init(shell: str) -> str:
    out = subprocess.run(
        [sys.executable, "-m", "py_args_autocomplete", "init", shell],
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout


@pytest.fixture
def inputrc(tmp_path):
    rc = tmp_path / "inputrc"
    rc.write_text(
        "set enable-bracketed-paste off\n"
        "set show-all-if-ambiguous on\n"
        "set bell-style none\n"
        "set completion-query-items -1\n"
    )
    return rc


@pytest.fixture
def shell_env(tmp_path, inputrc):
    env = dict(os.environ)
    env.update(
        {
            "INPUTRC": str(inputrc),
            "TERM": "dumb",
            "PYAC_CACHE_DIR": str(tmp_path / "cache"),
            "LC_ALL": "C.UTF-8" if sys.platform != "darwin" else "en_US.UTF-8",
        }
    )
    env.pop("PROMPT_COMMAND", None)
    return env


def spawn_bash(tmp_path, shell_env):
    init_script = tmp_path / "init.bash"
    init_script.write_text(render_init("bash"))
    child = pexpect.spawn(
        "bash",
        ["--norc", "--noprofile"],
        env=shell_env,
        encoding="utf-8",
        timeout=TIMEOUT,
        dimensions=(24, 240),
    )
    child.sendline("PS1='PXP$ '")
    child.expect_exact("PXP$")
    child.sendline(f"source {init_script}")
    child.expect_exact("PXP$")
    child.sendline(f"cd {CASE_DIR}")
    child.expect_exact("PXP$")
    return child


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_bash_lists_options_on_tab(tmp_path, shell_env):
    child = spawn_bash(tmp_path, shell_env)
    child.send("python3 basic_case.py --\t")
    child.expect_exact("--input", timeout=TIMEOUT)
    child.expect_exact("--verbose", timeout=TIMEOUT)
    child.close(force=True)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_bash_completes_unique_prefix_inline(tmp_path, shell_env):
    child = spawn_bash(tmp_path, shell_env)
    child.send("python3 basic_case.py --inp\t")
    child.expect_exact("--input", timeout=TIMEOUT)  # line redrawn with completion
    child.close(force=True)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_bash_falls_back_to_files_for_plain_values(tmp_path, shell_env):
    file_case = REPO / "tests" / "cases" / "file_autocomplete"
    child = spawn_bash(tmp_path, shell_env)
    child.sendline(f"cd {file_case}")
    child.expect_exact("PXP$")
    # --input-file takes a free value: engine answers :1, shell lists files.
    child.send("python3 file_autocomplete.py --input-file file\t")
    child.expect_exact("file1.txt", timeout=TIMEOUT)
    child.close(force=True)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_bash_completes_choices(tmp_path, shell_env):
    child = spawn_bash(tmp_path, shell_env)
    child.send("python3 basic_case.py --input \t")
    child.expect_exact("in1", timeout=TIMEOUT)
    child.expect_exact("in2", timeout=TIMEOUT)
    child.close(force=True)


def spawn_zsh(tmp_path, shell_env):
    init_script = tmp_path / "init.zsh"
    init_script.write_text(render_init("zsh"))
    child = pexpect.spawn(
        "zsh",
        ["-f"],
        env=shell_env,
        encoding="utf-8",
        timeout=TIMEOUT,
        dimensions=(24, 240),
    )
    child.sendline("PS1='PXP%% '; unsetopt zle_bracketed_paste; setopt no_always_last_prompt")
    child.expect_exact("PXP%")
    child.sendline("autoload -Uz compinit && compinit -u")
    child.expect_exact("PXP%")
    child.sendline(f"source {init_script}")
    child.expect_exact("PXP%")
    child.sendline(f"cd {CASE_DIR}")
    child.expect_exact("PXP%")
    return child


@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not available")
def test_zsh_lists_options_with_descriptions(tmp_path, shell_env):
    child = spawn_zsh(tmp_path, shell_env)
    child.send("python3 basic_case.py --\t")
    child.expect_exact("--input", timeout=TIMEOUT)
    # _describe shows the help text from the spec next to the candidate
    child.expect_exact("Input file name", timeout=TIMEOUT)
    child.close(force=True)


@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not available")
def test_zsh_completes_choices(tmp_path, shell_env):
    child = spawn_zsh(tmp_path, shell_env)
    # First Tab inserts the common prefix ("in") silently; the second Tab
    # lists the remaining ambiguous candidates. Listing order is not stable
    # across zsh versions, so match whichever comes first, then the other.
    child.send("python3 basic_case.py --input \t\t")
    first = child.expect_exact(["in1", "in2"], timeout=TIMEOUT)
    child.expect_exact("in2" if first == 0 else "in1", timeout=TIMEOUT)
    child.close(force=True)
