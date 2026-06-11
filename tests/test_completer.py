from py_args_autocomplete.completer import FALLBACK, complete
from py_args_autocomplete.context import build_request
from py_args_autocomplete.spec import CompletionSpec, OptionSpec

SPEC = CompletionSpec(
    options=[
        OptionSpec(names=("-h", "--help"), help="show help"),
        OptionSpec(names=("--mode",), value="required", choices=("fast", "slow"), help="mode"),
        OptionSpec(names=("-c", "--config"), value="required", metavar="FILE", hint="file"),
        OptionSpec(names=("--verbose",), help="verbosity"),
    ]
)


def run(words, cword, shell="bash", args_start=2):
    return complete(build_request(words, cword, shell), SPEC, args_start)


def values(result):
    return [v for v, _ in result.candidates]


def test_option_names_exclude_help():
    result = run(["python", "x.py", "--"], 2)
    assert values(result) == ["--mode", "--config", "--verbose"]


def test_short_and_long_names_offered_for_single_dash():
    result = run(["python", "x.py", "-"], 2)
    assert values(result) == ["--mode", "-c", "--config", "--verbose"]


def test_alias_suppression():
    result = run(["python", "x.py", "-c", "f.txt", "--"], 4)
    assert values(result) == ["--mode", "--verbose"]


def test_choices_after_option():
    result = run(["python", "x.py", "--mode", ""], 3)
    assert values(result) == ["fast", "slow"]


def test_choices_filtered_by_prefix():
    result = run(["python", "x.py", "--mode", "f"], 3)
    assert values(result) == ["fast"]


def test_value_after_plain_option_falls_back():
    result = run(["python", "x.py", "--config", ""], 3)
    assert result.directive & FALLBACK


def test_equals_value_completion_bash():
    # bash words arrive split at '='; candidates are bare values
    result = run(["python", "x.py", "--mode", "=", "f"], 4)
    assert values(result) == ["fast"]


def test_equals_value_completion_zsh_full_word():
    result = run(["python", "x.py", "--mode=f"], 2, shell="zsh")
    assert values(result) == ["--mode=fast"]


def test_equals_used_option_not_resuggested():
    result = run(["python", "x.py", "--mode", "=", "fast", "--"], 5)
    assert values(result) == ["--config", "--verbose"]


def test_equals_on_option_without_choices_falls_back():
    result = run(["python", "x.py", "--config", "=", "x"], 4)
    assert result.directive & FALLBACK


def test_descriptions_attached():
    result = run(["python", "x.py", "--verb"], 2)
    assert result.candidates == [("--verbose", "verbosity")]


def test_fully_typed_option_counts_as_used():
    # parity with v1: the cursor word itself is part of the used scan
    result = run(["python", "x.py", "--verbose"], 2)
    assert values(result) == []
    assert not result.directive & FALLBACK


def test_non_dash_cursor_falls_back():
    result = run(["python", "x.py", "somefile"], 2)
    assert result.directive & FALLBACK
