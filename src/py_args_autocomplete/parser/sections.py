"""Split normalized help text into a usage line and titled sections.

argparse layout:
    usage: prog [-h] [--opt VAL]
           continuation indented under the prog name

    Free description prose.

    positional arguments:
      ...
    options:                      (3.10+; "optional arguments:" before that)
      ...
    <any add_argument_group title>:
      ...

click/typer use the same shape with capitalized titles (Usage:, Options:,
Commands:), so one splitter serves both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

_USAGE_RE = re.compile(r"^usage:\s*", re.IGNORECASE)
# A section header is a non-indented line ending with ':' (e.g. "options:",
# "advanced options:"). Require it to be reasonably short to avoid matching
# prose sentences that happen to end with a colon.
_HEADER_RE = re.compile(r"^(\S[^:\n]{0,60}):\s*$")


@dataclass
class Section:
    title: str
    lines: List[str] = field(default_factory=list)


@dataclass
class SplitHelp:
    usage: Optional[str] = None  # unwrapped single logical line, without "usage:" prefix
    sections: List[Section] = field(default_factory=list)


def split_help(text: str) -> SplitHelp:
    result = SplitHelp()
    lines = text.split("\n")
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]

        m = _USAGE_RE.match(line)
        if m and result.usage is None:
            parts = [line[m.end():].strip()]
            i += 1
            # Continuation lines are indented and non-empty.
            while i < n and lines[i][:1] in (" ",) and lines[i].strip():
                parts.append(lines[i].strip())
                i += 1
            result.usage = " ".join(p for p in parts if p)
            continue

        m = _HEADER_RE.match(line)
        if m:
            section = Section(title=m.group(1).strip())
            i += 1
            while i < n:
                body = lines[i]
                if body.strip() and not body.startswith(" "):
                    break  # next header or prose at column 0
                section.lines.append(body)
                i += 1
            # Trim trailing blank lines inside the section.
            while section.lines and not section.lines[-1].strip():
                section.lines.pop()
            result.sections.append(section)
            continue

        i += 1

    return result
