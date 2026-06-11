"""Engine CLI.

    py-args-autocomplete complete --shell {bash,zsh} --cword N -- WORD...
    py-args-autocomplete init {bash,zsh}
    py-args-autocomplete spec [--no-cache] -- WORD...
    py-args-autocomplete cache {list|clear|refresh -- WORD...}
    py-args-autocomplete doctor

`complete` is the hot path (called on every Tab): argument parsing is
hand-rolled and module imports are deferred to keep startup minimal.

Output protocol for `complete` (stdout):
    zero or more candidate lines:  VALUE<TAB>DESCRIPTION (description optional)
    one final directive line:      :N   (bit 1=fallback, 2=nospace, 4=nosort)
A non-zero exit code means "behave as :1" — the stub falls back silently.
Candidate values are backslash-escaped for bash; zsh receives raw values and
quotes them itself on insertion.
"""

from __future__ import annotations

import os
import sys

_BASH_SPECIALS = set(" \t\n\\\"'`$();<>|&!*?[]#~={}")


def _bash_escape(value: str) -> str:
    return "".join("\\" + ch if ch in _BASH_SPECIALS else ch for ch in value)


def _split_words(argv):
    """Split argv at the first standalone '--'; returns (flags, words)."""
    for i, arg in enumerate(argv):
        if arg == "--":
            return argv[:i], argv[i + 1 :]
    return argv, []


def _parse_flags(flags):
    out = {}
    i = 0
    while i < len(flags):
        flag = flags[i]
        if flag in ("--shell", "--cword"):
            if i + 1 >= len(flags):
                raise ValueError(f"missing value for {flag}")
            out[flag[2:]] = flags[i + 1]
            i += 2
        elif flag == "--no-cache":
            out["no_cache"] = True
            i += 1
        else:
            raise ValueError(f"unknown flag {flag}")
    return out


def _resolve_spec(words, cword, use_cache=True):
    """Shared by `complete` and `spec`: target -> (target, spec | None, reason)."""
    from py_args_autocomplete import cache
    from py_args_autocomplete.parser import parse_help
    from py_args_autocomplete.runner import fetch_help, resolve_target, script_looks_like_cli

    target = resolve_target(words, cword, os.getcwd())
    if target is None:
        return None, None, "decline"

    if use_cache:
        entry = cache.load(target)
        if entry is not None:
            spec = cache.spec_from_entry(entry)
            if spec is None:
                return target, None, entry.get("status", "negative")
            return target, spec, "cache"

    if not script_looks_like_cli(target):
        return target, None, "no-parser-hint"

    result = fetch_help(target)
    if result.status != "ok":
        cache.store(target, result.status, None)
        return target, None, result.status

    spec = parse_help(result.text)
    if not spec.options:
        cache.store(target, "parse-failed", None)
        return target, None, "parse-failed"

    cache.store(target, "ok", spec)
    return target, spec, "fresh"


def cmd_complete(argv) -> int:
    from py_args_autocomplete.completer import FALLBACK, complete
    from py_args_autocomplete.context import build_request

    flags, words = _split_words(argv)
    opts = _parse_flags(flags)
    shell = opts.get("shell", "bash")
    cword = int(opts.get("cword", len(words) - 1 if words else 0))

    req = build_request(words, cword, shell)
    target, spec, _reason = _resolve_spec(req.words, req.cword)

    if target is None or spec is None:
        sys.stdout.write(f":{FALLBACK}\n")
        return 0

    result = complete(req, spec, target.args_start)

    lines = []
    for value, desc in result.candidates:
        if shell == "bash":
            value = _bash_escape(value)
        lines.append(f"{value}\t{desc}" if desc else value)
    lines.append(f":{result.directive}")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def cmd_spec(argv) -> int:
    import json

    flags, words = _split_words(argv)
    opts = _parse_flags(flags)
    if not words:
        sys.stderr.write("usage: py-args-autocomplete spec [--no-cache] -- CMD [WORDS...]\n")
        return 2
    # Pretend the cursor is on a fresh word after the line so resolution works.
    target, spec, reason = _resolve_spec(
        words + [""], len(words), use_cache=not opts.get("no_cache")
    )
    if target is None:
        sys.stderr.write("cannot resolve a completion target for that command line\n")
        return 1
    if spec is None:
        sys.stderr.write(f"no spec available: {reason}\n")
        return 1
    sys.stderr.write(f"source: {reason}\n")
    print(json.dumps(spec.to_dict(), indent=2, sort_keys=True))
    return 0


def cmd_init(argv) -> int:
    if len(argv) != 1 or argv[0] not in ("bash", "zsh"):
        sys.stderr.write("usage: py-args-autocomplete init {bash|zsh}\n")
        return 2
    shell = argv[0]
    try:
        from importlib.resources import files

        template = (
            files("py_args_autocomplete")
            .joinpath("shells")
            .joinpath(f"{shell}.{ 'sh' if shell == 'bash' else 'zsh' }.in")
            .read_text(encoding="utf-8")
        )
    except OSError as exc:
        sys.stderr.write(f"cannot load {shell} template: {exc}\n")
        return 1
    # Pin sys.executable verbatim: for a venv/pipx install it is the venv's
    # symlinked python, which is the only interpreter that can import this
    # package. realpath() would escape the venv and break `-m` imports.
    sys.stdout.write(template.replace("@PYTHON@", sys.executable))
    return 0


def cmd_cache(argv) -> int:
    from py_args_autocomplete import cache

    if not argv:
        sys.stderr.write("usage: py-args-autocomplete cache {list|clear|refresh -- CMD...}\n")
        return 2
    action = argv[0]

    if action == "clear":
        print(f"removed {cache.clear()} cache entries")
        return 0

    if action == "list":
        import time

        entries = cache.list_entries()
        if not entries:
            print("cache is empty")
            return 0
        for entry in sorted(entries, key=lambda e: e.get("identity", "")):
            age_min = (time.time() - entry.get("created_at", 0)) / 60
            print(f"{entry.get('status', '?'):14} {age_min:7.1f}m  {entry.get('identity', '?')}")
        return 0

    if action == "refresh":
        _, words = _split_words(argv[1:])
        if not words:
            sys.stderr.write("usage: py-args-autocomplete cache refresh -- CMD [WORDS...]\n")
            return 2
        from py_args_autocomplete.cache import invalidate
        from py_args_autocomplete.runner import resolve_target

        target = resolve_target(words + [""], len(words), os.getcwd())
        if target is None:
            sys.stderr.write("cannot resolve a completion target for that command line\n")
            return 1
        invalidate(target)
        _, spec, reason = _resolve_spec(words + [""], len(words))
        print(f"refresh: {reason}" + (f" ({len(spec.options)} options)" if spec else ""))
        return 0 if spec else 1

    sys.stderr.write(f"unknown cache action: {action}\n")
    return 2


def cmd_doctor(_argv) -> int:
    from py_args_autocomplete import __version__, cache

    print(f"py-args-autocomplete {__version__}")
    print(f"engine python:  {os.path.realpath(sys.executable)} ({sys.version.split()[0]})")
    directory = cache.cache_dir()
    print(f"cache dir:      {directory}")
    writable = os.access(os.path.dirname(directory) or "/", os.W_OK) or os.access(
        directory, os.W_OK
    )
    print(f"cache:          {'enabled' if cache.enabled() else 'DISABLED (PYAC_CACHE=0)'}"
          f", {'writable' if writable else 'NOT WRITABLE'}"
          f", {len(cache.list_entries())} entries")
    for var in ("PYAC_TIMEOUT", "PYAC_EXEC", "PYAC_EXCLUDE", "PYAC_DEBUG", "PYAC_CACHE_DIR"):
        if os.environ.get(var):
            print(f"env:            {var}={os.environ[var]}")
    shell = os.environ.get("SHELL", "")
    if shell:
        name = os.path.basename(shell)
        if name in ("bash", "zsh"):
            print(f'setup line:     eval "$(py-args-autocomplete init {name})"')
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        sys.stdout.write((__doc__ or "py-args-autocomplete").strip() + "\n")
        return 0
    if argv[0] == "--version":
        from py_args_autocomplete import __version__

        print(__version__)
        return 0

    command, rest = argv[0], argv[1:]
    try:
        if command == "complete":
            return cmd_complete(rest)
        if command == "init":
            return cmd_init(rest)
        if command == "spec":
            return cmd_spec(rest)
        if command == "cache":
            return cmd_cache(rest)
        if command == "doctor":
            return cmd_doctor(rest)
        sys.stderr.write(f"unknown command: {command}\n")
        return 2
    except BrokenPipeError:
        return 1
    except Exception as exc:  # never let Tab break: stub treats non-zero as fallback
        if command == "complete":
            if os.environ.get("PYAC_DEBUG"):
                raise
            return 1
        raise SystemExit(f"py-args-autocomplete {command}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
