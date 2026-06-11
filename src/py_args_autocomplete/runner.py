"""Target resolution and safe `--help` execution.

The engine itself runs on its own pinned interpreter; the *target* always runs
on the current environment's command (resolved via PATH at Tab time), so an
activated venv is honored without any activate/deactivate hooks.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Tuple

DEFAULT_TIMEOUT = 3.0

_PYTHON_CMD_RE = re.compile(r"^python[0-9.]*$|^pypy[0-9.]*$")
# Interpreter flags that consume the following word.
_VALUE_FLAGS = {"-W", "-X", "--check-hash-based-pycs", "-Q"}
# Flags that mean "no script file follows" — decline completion.
_DECLINE_FLAGS = {"-c", "-"}

_PARSER_HINTS = re.compile(
    rb"argparse|ArgumentParser|add_argument|optparse|docopt|click|typer|fire"
)


@dataclass(frozen=True)
class Target:
    argv: Tuple[str, ...]  # command to run (--help gets appended)
    kind: str  # "script" | "module" | "entrypoint"
    stat_path: Optional[str]  # file whose mtime/size invalidates the cache
    interpreter: Optional[str]  # resolved interpreter path (None for entrypoint)
    args_start: int  # index in words of the first argument word
    identity: str  # stable cache identity


@dataclass
class HelpResult:
    status: str  # "ok" | "timeout" | "exec-failed" | "no-parser"
    text: str = ""


def _is_python_command(word: str) -> bool:
    return bool(_PYTHON_CMD_RE.match(os.path.basename(word)))


def resolve_target(words: List[str], cword: int, cwd: str) -> Optional[Target]:
    """Map a command line onto the thing whose --help we should read.

    Returns None to decline (the shell falls back to its default completion).
    """
    if not words:
        return None
    command = words[0]

    if not _is_python_command(command):
        path = shutil.which(command)
        if path is None:
            return None
        path = os.path.realpath(path)
        return Target(
            argv=(path,),
            kind="entrypoint",
            stat_path=path,
            interpreter=None,
            args_start=1,
            identity=f"entrypoint|{path}",
        )

    interpreter = shutil.which(command) or command

    i = 1
    while i < len(words):
        word = words[i]
        if word in _DECLINE_FLAGS:
            return None
        if word == "-m":
            if i + 1 >= len(words) or not words[i + 1]:
                return None
            module = words[i + 1]
            if cword <= i + 1:
                return None  # still typing the module name
            return Target(
                argv=(interpreter, "-m", module),
                kind="module",
                stat_path=None,
                interpreter=interpreter,
                args_start=i + 2,
                identity=f"module|{module}|{os.path.realpath(interpreter)}",
            )
        if word.startswith("-"):
            i += 2 if word in _VALUE_FLAGS else 1
            continue
        # First non-flag word: the script.
        if not word.endswith(".py"):
            return None
        if cword <= i:
            return None  # still completing the script path itself
        script = word if os.path.isabs(word) else os.path.join(cwd, word)
        if not os.path.isfile(script) or not os.access(script, os.R_OK):
            return None
        script = os.path.realpath(script)
        return Target(
            argv=(interpreter, script),
            kind="script",
            stat_path=script,
            interpreter=interpreter,
            args_start=i + 1,
            identity=f"script|{script}|{os.path.realpath(interpreter)}",
        )

    return None


def script_looks_like_cli(target: Target) -> bool:
    """Cheap static pre-check before executing a .py file on Tab.

    Only applied to plain scripts: installed entry points and -m modules are
    overwhelmingly real CLIs, and there is no single file to inspect for them.
    Controlled by PYAC_EXEC=always|never|auto (default auto).
    """
    mode = os.environ.get("PYAC_EXEC", "auto")
    if mode == "always":
        return True
    if mode == "never":
        return False
    if target.kind != "script" or target.stat_path is None:
        return True
    try:
        with open(target.stat_path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return False
    return bool(_PARSER_HINTS.search(head))


def fetch_help(target: Target, timeout: Optional[float] = None) -> HelpResult:
    if timeout is None:
        try:
            timeout = float(os.environ.get("PYAC_TIMEOUT", DEFAULT_TIMEOUT))
        except ValueError:
            timeout = DEFAULT_TIMEOUT

    env = dict(os.environ)
    env.update(
        {
            "COLUMNS": "2000",  # argparse honors this; less wrapping = simpler parsing
            "NO_COLOR": "1",
            "TERM": "dumb",
            "PYTHONWARNINGS": "ignore",
        }
    )

    try:
        proc = subprocess.Popen(
            list(target.argv) + ["--help"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
    except OSError:
        return HelpResult(status="exec-failed")

    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.wait()
        return HelpResult(status="timeout")

    out_text = stdout.decode("utf-8", errors="replace")
    err_text = stderr.decode("utf-8", errors="replace")

    text = _pick_help_stream(out_text, err_text)
    if text is None:
        return HelpResult(status="no-parser")
    return HelpResult(status="ok", text=text)


def _pick_help_stream(stdout: str, stderr: str) -> Optional[str]:
    """Prefer stdout; accept stderr for tools that print help there."""
    for text in (stdout, stderr):
        head = "\n".join(text.split("\n")[:30]).lower()
        if "usage" in head or "options" in head:
            return text
    if stdout.strip():
        return stdout
    return None
