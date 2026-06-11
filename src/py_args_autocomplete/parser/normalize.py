"""Text normalization: make raw --help output safe for line/indent parsing."""

from __future__ import annotations

import re

# CSI sequences (colors, cursor), OSC sequences (titles), and stray escapes.
_ANSI_RE = re.compile(
    r"""
    \x1b\[[0-9;?]*[ -/]*[@-~]      # CSI ... final byte
  | \x1b\][^\x07\x1b]*(\x07|\x1b\\)  # OSC ... BEL or ST
  | \x1b[@-_]                      # other single escapes
    """,
    re.VERBOSE,
)


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _ANSI_RE.sub("", text)
    # Expand tabs so indentation comparisons are purely space-based.
    return "\n".join(line.expandtabs(8) for line in text.split("\n"))
