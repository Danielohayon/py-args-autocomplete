"""Golden tests: tests/corpus/<name>/help.txt -> expected spec.json.

Run `pytest --update-goldens` after intentional parser changes, then review the
spec.json diffs like any other code change.
"""

import json
from pathlib import Path

import pytest

from py_args_autocomplete.parser import parse_help

CORPUS = Path(__file__).parent / "corpus"
CASES = sorted(p.name for p in CORPUS.iterdir() if (p / "help.txt").exists())


@pytest.mark.parametrize("name", CASES)
def test_corpus_golden(name, update_goldens):
    case_dir = CORPUS / name
    help_text = (case_dir / "help.txt").read_text()
    spec = parse_help(help_text)
    actual = json.loads(spec.to_json())

    golden_path = case_dir / "spec.json"
    if update_goldens:
        golden_path.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n")
        return

    assert golden_path.exists(), (
        f"missing golden for corpus case {name!r}; run pytest --update-goldens and review"
    )
    expected = json.loads(golden_path.read_text())
    assert actual == expected


def test_spec_json_roundtrip():
    from py_args_autocomplete.spec import CompletionSpec

    help_text = (CORPUS / "argparse_modern" / "help.txt").read_text()
    spec = parse_help(help_text)
    restored = CompletionSpec.from_json(spec.to_json())
    assert restored.to_json() == spec.to_json()
    assert restored.find_option("--color").choices == ("red", "blue", "green")
    assert restored.find_option("-v").names == ("-v", "--verbosity")
