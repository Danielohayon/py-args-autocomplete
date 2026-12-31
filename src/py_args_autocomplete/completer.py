"""Completion logic: CompletionRequest + CompletionSpec -> candidates.

Semantics carried over from v1 (and its tests):
- after an option that has declared choices, suggest the remaining choices;
- when the current word starts with '-', suggest option names not yet used,
  suppressing every alias of a used option, and never suggesting -h/--help;
- the used-word scan covers everything from the first argument word through
  the cursor word inclusive (so a fully-typed option is not re-suggested);
- anything else falls back to the shell's default (file) completion.

New in v2: `--opt=value` forms are recognized both as "used" markers and for
value completion (bash replaces only the text after the '=' wordbreak, so the
bash candidates are bare values; zsh replaces the whole word).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple

from py_args_autocomplete.context import CompletionRequest
from py_args_autocomplete.spec import CompletionSpec

# Directive bits (cobra-style)
FALLBACK = 1  # ignore candidates; shell performs its default file completion
NOSPACE = 2  # don't append a space after the inserted candidate
NOSORT = 4  # preserve candidate order


@dataclass
class CompletionResult:
    candidates: List[Tuple[str, str]] = field(default_factory=list)  # (value, description)
    directive: int = 0


def _used_option_names(req: CompletionRequest, spec: CompletionSpec, args_start: int) -> set:
    used = set()
    for word in req.words[args_start:]:
        if not word.startswith("-"):
            continue
        name = word.partition("=")[0]
        opt = spec.find_option(name)
        if opt:
            used.update(opt.names)
        else:
            used.add(name)
    # Usage shows just one spelling per option. The scan above includes
    # every alias, so either spelling activates the group.
    for group in spec.exclusive_groups:
        if not used.isdisjoint(group):
            used.update(group)
    return used


def complete(req: CompletionRequest, spec: CompletionSpec, args_start: int) -> CompletionResult:
    cur = req.cur
    prev = req.prev

    # Value completion inside an --opt=partial word.
    if cur.startswith("-") and "=" in cur:
        name, _, partial = cur.partition("=")
        opt = spec.find_option(name)
        if opt and opt.choices:
            matches = [c for c in opt.choices if c.startswith(partial)]
            if req.shell == "zsh":
                return CompletionResult([(f"{name}={c}", opt.help) for c in matches])
            return CompletionResult([(c, opt.help) for c in matches])
        return CompletionResult(directive=FALLBACK)

    # Choices after an option that declares them.
    if prev.startswith("-") and "=" not in prev:
        opt = spec.find_option(prev)
        if opt and opt.choices:
            matches = [c for c in opt.choices if c.startswith(cur)]
            return CompletionResult([(c, opt.help) for c in matches])

    # Option-name completion.
    if cur.startswith("-"):
        used = _used_option_names(req, spec, args_start)
        candidates = []
        for opt in spec.options:
            if not used.isdisjoint(opt.names):
                continue
            for name in opt.names:
                if name in ("-h", "--help") or not name.startswith(cur):
                    continue
                candidates.append((name, opt.help))
        return CompletionResult(candidates)

    return CompletionResult(directive=FALLBACK)
