import argparse

from py_args_autocomplete.completer import complete
from py_args_autocomplete.context import build_request
from py_args_autocomplete.parser import parse_help
from py_args_autocomplete.spec import CompletionSpec


def suggestions(spec, *args, shell="bash"):
    words = ["python", "deploy.py", *args, "-"]
    req = build_request(words, len(words) - 1, shell)
    return [name for name, _ in complete(req, spec, args_start=2).candidates]


def test_mutually_exclusive_flags():
    parser = argparse.ArgumentParser(prog="deploy")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--production", action="store_true")
    group.add_argument("--development", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    spec = parse_help(parser.format_help())

    assert suggestions(spec) == ["--production", "--development", "--verbose"]
    assert suggestions(spec, "--production") == ["--verbose"]
    assert suggestions(spec, "--development") == ["--verbose"]


def test_independent_groups_with_aliases_and_values():
    spec = parse_help("""\
usage: deploy (-f FILE | -s | --default)
              [--color [WHEN] | --no-color]

options:
  -f FILE, --file FILE
  -s, --stdin
  --default
  --color [WHEN]
  --no-color
""")
    cached = CompletionSpec.from_json(spec.to_json())
    assert suggestions(cached, "--stdin") == ["--color", "--no-color"]
    assert suggestions(cached, "-f", "in.txt") == ["--color", "--no-color"]
    assert suggestions(cached, "--file=in.txt", "--no-color", shell="zsh") == []
    assert suggestions(cached, "--color", "=", "always") == [
        "-f", "--file", "-s", "--stdin", "--default"
    ]


def test_ignore_unrecognized_alternatives_and_prose():
    spec = parse_help("""\
usage: deploy [--one | INPUT | --two]

Example: [--one | --two]

options:
  --one
  --two
""")
    assert suggestions(spec, "--one") == ["--two"]
