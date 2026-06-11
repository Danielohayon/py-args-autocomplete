"""Group a section's lines into entries (signature + wrapped description lines).

Within a section, the first non-blank line's indent is the base indent. A line
at base indent starts a new entry; deeper-indented lines continue the current
entry (wrapped descriptions, or argparse's description-on-next-line layout when
the signature is long).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class Entry:
    head: str  # first line, stripped (signature + maybe inline description)
    continuation: List[str] = field(default_factory=list)  # stripped follow-up lines


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def split_entries(lines: List[str]) -> List[Entry]:
    entries: List[Entry] = []
    base = None
    for line in lines:
        if not line.strip():
            continue
        if base is None:
            base = _indent(line)
        ind = _indent(line)
        if ind <= base or not entries:
            entries.append(Entry(head=line.strip()))
        else:
            entries[-1].continuation.append(line.strip())
    return entries
