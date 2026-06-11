"""Run the v1 test suites (tests/cases/*/tests.txt) through the v2 engine.

The legacy format is `cmdline|expected completions`, one per line; a trailing
space in cmdline means the cursor is on a fresh empty word; '#' lines are
comments. Rows whose expectations are file listings exercise the FALLBACK
directive: the test performs the directory listing the shell would have done.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from py_args_autocomplete.completer import FALLBACK, complete
from py_args_autocomplete.context import build_request
from py_args_autocomplete.parser import parse_help

CASES_DIR = Path(__file__).parent / "cases"


def load_rows():
    rows = []
    for case_dir in sorted(CASES_DIR.iterdir()):
        tests_txt = case_dir / "tests.txt"
        if not tests_txt.exists():
            continue
        for lineno, line in enumerate(tests_txt.read_text().splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cmdline, _, expected = line.partition("|")
            expected_list = expected.split()
            rows.append(
                pytest.param(
                    case_dir,
                    cmdline,
                    expected_list,
                    id=f"{case_dir.name}:{lineno}:{cmdline.strip()}",
                )
            )
    return rows


_HELP_CACHE = {}


def get_spec(case_dir: Path):
    if case_dir not in _HELP_CACHE:
        script = case_dir / f"{case_dir.name}.py"
        out = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True,
            text=True,
            cwd=case_dir,
            timeout=30,
        )
        _HELP_CACHE[case_dir] = parse_help(out.stdout)
    return _HELP_CACHE[case_dir]


@pytest.mark.parametrize("case_dir,cmdline,expected", load_rows())
def test_legacy_case(case_dir, cmdline, expected):
    words = cmdline.split()
    if cmdline.endswith(" "):
        words.append("")
    cword = len(words) - 1
    req = build_request(words, cword, shell="bash")

    script_index = next(
        (i for i, w in enumerate(req.words) if w.endswith(".py")), None
    )

    if script_index is None or req.cword <= script_index:
        # Still typing the script name (or no script): the engine declines and
        # the shell falls back to file completion.
        actual = _file_fallback(case_dir, req.cur)
        assert sorted(actual) == sorted(expected)
        return

    spec = get_spec(case_dir)
    result = complete(req, spec, args_start=script_index + 1)

    if result.directive & FALLBACK:
        actual = _file_fallback(case_dir, req.cur)
    else:
        actual = [value for value, _ in result.candidates]

    assert sorted(actual) == sorted(expected)


def _file_fallback(case_dir: Path, cur: str):
    # What `compgen -f -- "$cur"` would produce in the case directory.
    return [name for name in os.listdir(case_dir) if name.startswith(cur)]
