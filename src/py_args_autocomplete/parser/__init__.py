"""Help text -> CompletionSpec.

Pipeline: normalize -> split into usage + sections -> group section lines into
entries -> parse option entries. Sections are classified by entry shape (first
entry starts with '-'), not by title, so argparse argument_group custom titles
and old/new header names all work. If structured parsing finds nothing, fall
back to a whole-text regex scrape (confidence="scraped") so Tab stays useful.
"""

from __future__ import annotations

import re

from py_args_autocomplete.parser.entries import split_entries
from py_args_autocomplete.parser.normalize import normalize
from py_args_autocomplete.parser.options import parse_option_entry
from py_args_autocomplete.parser.sections import split_help
from py_args_autocomplete.spec import CompletionSpec, OptionSpec

_SCRAPE_RE = re.compile(r"(?<![\w/-])(--[A-Za-z][\w-]*|-[A-Za-z0-9])(?![\w-])")


def detect_dialect(text: str) -> str:
    if re.search(r"^Usage: \S+ \[OPTIONS\]", text, re.MULTILINE):
        return "click"
    if re.search(r"^(usage:|positional arguments:|optional arguments:|options:)", text, re.MULTILINE):
        return "argparse"
    return "unknown"


def parse_help(text: str) -> CompletionSpec:
    text = normalize(text)
    split = split_help(text)

    spec = CompletionSpec(dialect=detect_dialect(text))
    if split.usage:
        first = split.usage.split()
        if first:
            spec.prog = first[0]

    seen_names = set()
    for section in split.sections:
        entries = split_entries(section.lines)
        if not entries or not entries[0].head.startswith("-"):
            continue  # positional/command/prose section (Phase 2 territory)
        for entry in entries:
            opt = parse_option_entry(entry.head, entry.continuation)
            if opt is None:
                continue
            if any(n in seen_names for n in opt.names):
                continue
            seen_names.update(opt.names)
            spec.options.append(opt)

    if not spec.options:
        scraped = sorted(set(_SCRAPE_RE.findall(text)))
        if scraped:
            spec.options = [OptionSpec(names=(name,)) for name in scraped]
            spec.confidence = "scraped"

    return spec
