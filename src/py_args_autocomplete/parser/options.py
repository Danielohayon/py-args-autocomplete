"""Parse one option entry's signature into an OptionSpec.

Formats handled (argparse old/new, click):
    -h, --help
    --input {in1,in2}
    -c FILE, --config FILE          (argparse <= 3.12: metavar per alias)
    -c, --config FILE               (argparse >= 3.13: metavar once)
    --files FILES [FILES ...]       (nargs='+')
    --optional-files [FILES ...]    (nargs='*')
    --optional-arg [OPTIONAL_ARG]   (nargs='?')
    --color [red|green|blue]        (click Choice)
    --shout / --no-shout            (click bool toggle)
    --opt=VALUE
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from py_args_autocomplete.spec import OptionSpec

_NAME_RE = re.compile(r"^(--?[^\s=,{\[\]}]+)")

_FILE_METAVARS = {"FILE", "FILENAME", "FILEPATH", "PATH"}
_DIR_METAVARS = {"DIR", "DIRECTORY", "FOLDER"}


def _split_alternatives(signature: str) -> List[str]:
    """Split on ',' or ' / ' at bracket/brace depth 0."""
    alts: List[str] = []
    buf: List[str] = []
    depth = 0
    i = 0
    n = len(signature)
    while i < n:
        ch = signature[i]
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth = max(0, depth - 1)
        if depth == 0:
            if ch == ",":
                alts.append("".join(buf))
                buf = []
                i += 1
                continue
            if ch == "/" and signature[i - 1 : i] == " " and signature[i + 1 : i + 2] == " ":
                alts.append("".join(buf))
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    alts.append("".join(buf))
    return [a.strip() for a in alts if a.strip()]


def _parse_choices(content: str, sep: str) -> Tuple[str, ...]:
    return tuple(c.strip() for c in content.split(sep) if c.strip())


def _parse_valuespec(valuespec: str) -> dict:
    """Return dict(value=..., metavar=..., choices=..., value_repeatable=...)."""
    out = {"value": "none", "metavar": None, "choices": None, "value_repeatable": False}
    vs = valuespec.strip()
    if not vs:
        return out

    out["value_repeatable"] = "..." in vs
    out["value"] = "required"

    if vs.startswith("{"):
        end = vs.find("}")
        content = vs[1:end] if end != -1 else vs[1:]
        out["choices"] = _parse_choices(content, ",")
        return out

    if vs.startswith("["):
        end = vs.rfind("]")
        content = (vs[1:end] if end != -1 else vs[1:]).strip()
        if "|" in content:
            # click Choice metavar: [red|green|blue] — a required value with choices
            out["choices"] = _parse_choices(content, "|")
            return out
        out["value"] = "optional"
        inner = content.replace("...", "").strip()
        if inner.startswith("{"):
            inner_end = inner.find("}")
            inner_content = inner[1:inner_end] if inner_end != -1 else inner[1:]
            out["choices"] = _parse_choices(inner_content, ",")
        else:
            metavar = inner.split()[0].strip("[]") if inner.split() else None
            out["metavar"] = metavar or None
        return out

    # Bare metavar word(s): "OUTPUT", "FILE", "FILES [FILES ...]", "X Y"
    first = vs.split()[0]
    out["metavar"] = first.strip("[]")
    return out


def _hint_for(metavar: Optional[str]) -> str:
    if not metavar:
        return "plain"
    up = metavar.upper().strip("<>")
    if up in _FILE_METAVARS:
        return "file"
    if up in _DIR_METAVARS:
        return "dir"
    return "plain"


def parse_option_entry(head: str, continuation: List[str]) -> Optional[OptionSpec]:
    if not head.startswith("-"):
        return None

    # Signature is the part before a 2+-space gap; the rest is the description.
    parts = re.split(r"\s{2,}", head, maxsplit=1)
    signature = parts[0].strip()
    inline_desc = parts[1].strip() if len(parts) > 1 else ""

    names: List[str] = []
    spec_bits = {"value": "none", "metavar": None, "choices": None, "value_repeatable": False}

    for alt in _split_alternatives(signature):
        m = _NAME_RE.match(alt)
        if not m:
            return None  # malformed signature; let the caller skip this entry
        name = m.group(1)
        rest = alt[m.end():]
        if rest.startswith("="):
            rest = rest[1:]
        names.append(name)
        parsed = _parse_valuespec(rest)
        if parsed["value"] != "none":
            spec_bits = parsed

    if not names:
        return None

    desc_parts = ([inline_desc] if inline_desc else []) + continuation
    help_text = re.sub(r"\s+", " ", " ".join(desc_parts)).strip()

    return OptionSpec(
        names=tuple(names),
        value=spec_bits["value"],
        metavar=spec_bits["metavar"],
        choices=spec_bits["choices"],
        value_repeatable=spec_bits["value_repeatable"],
        hint=_hint_for(spec_bits["metavar"]),
        help=help_text,
    )
