"""Completion context: raw shell words -> a normalized CompletionRequest.

Bash splits words on COMP_WORDBREAKS (which includes '='), so `--opt=val`
arrives as three words: '--opt', '=', 'val'. We re-fuse those for option-like
words and remap the cursor index. zsh does not split, so its words pass
through untouched.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class CompletionRequest:
    words: List[str]
    cword: int
    shell: str = "bash"

    @property
    def cur(self) -> str:
        if 0 <= self.cword < len(self.words):
            return self.words[self.cword]
        return ""

    @property
    def prev(self) -> str:
        if 1 <= self.cword < len(self.words) + 1:
            i = self.cword - 1
            if 0 <= i < len(self.words):
                return self.words[i]
        return ""


def _refuse_equals(words: List[str], cword: int):
    """Fuse bash's ['--opt', '=', 'val'] back into ['--opt=val']."""
    fused: List[str] = []
    index_map: List[int] = []  # original index -> fused index
    for i, w in enumerate(words):
        if w == "=" and fused and fused[-1].startswith("-") and not fused[-1].endswith("="):
            fused[-1] += "="
            index_map.append(len(fused) - 1)
        elif (
            fused
            and fused[-1].startswith("-")
            and fused[-1].endswith("=")
            and i > 0
            and words[i - 1] == "="
        ):
            fused[-1] += w
            index_map.append(len(fused) - 1)
        else:
            fused.append(w)
            index_map.append(len(fused) - 1)
    new_cword = index_map[cword] if 0 <= cword < len(index_map) else len(fused)
    return fused, new_cword


def build_request(words: List[str], cword: int, shell: str) -> CompletionRequest:
    words = list(words)
    # Cursor past the last word (trailing space): materialize the empty word.
    if cword >= len(words):
        words.append("")
        cword = len(words) - 1
    if shell == "bash":
        words, cword = _refuse_equals(words, cword)
    return CompletionRequest(words=words, cword=cword, shell=shell)
