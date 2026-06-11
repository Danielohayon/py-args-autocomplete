"""CompletionSpec: the intermediate representation between help parsing and completion.

A spec is produced by the parser (from `--help` text), stored as JSON in the
on-disk cache, and consumed by the completer. It is the single contract between
those layers, so changes here must bump SPEC_VERSION (which invalidates caches).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Optional

SPEC_VERSION = 1

# value kinds: "none" (flag), "required" (--opt VAL), "optional" (--opt [VAL])
VALUE_KINDS = ("none", "required", "optional")
# hints steer fallback completion for a value: plain text, file path, directory
HINTS = ("plain", "file", "dir")


@dataclass(frozen=True)
class OptionSpec:
    names: tuple  # e.g. ("-c", "--config"); order as printed in help
    value: str = "none"
    metavar: Optional[str] = None
    choices: Optional[tuple] = None
    value_repeatable: bool = False  # nargs='+'/'*': values keep coming until next option
    hint: str = "plain"
    help: str = ""


@dataclass(frozen=True)
class PositionalSpec:
    name: str
    required: bool = True
    repeatable: bool = False
    choices: Optional[tuple] = None
    hint: str = "file"
    help: str = ""


@dataclass
class CompletionSpec:
    spec_version: int = SPEC_VERSION
    prog: str = ""
    dialect: str = "argparse"  # "argparse" | "click" | "unknown"
    options: list = field(default_factory=list)  # list[OptionSpec]
    positionals: list = field(default_factory=list)  # list[PositionalSpec]  (Phase 2)
    subcommands: dict = field(default_factory=dict)  # name -> summary       (Phase 2)
    exclusive_groups: list = field(default_factory=list)  # list[tuple[str]] (Phase 2)
    confidence: str = "parsed"  # "parsed" | "scraped" (regex fallback only)

    def find_option(self, name: str) -> Optional[OptionSpec]:
        for opt in self.options:
            if name in opt.names:
                return opt
        return None

    def all_option_names(self) -> list:
        names = []
        for opt in self.options:
            names.extend(opt.names)
        return names

    def to_dict(self) -> dict:
        d = asdict(self)
        d["options"] = [asdict(o) for o in self.options]
        d["positionals"] = [asdict(p) for p in self.positionals]
        d["exclusive_groups"] = [list(g) for g in self.exclusive_groups]
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_dict(cls, d: dict) -> "CompletionSpec":
        opts = [
            OptionSpec(
                names=tuple(o["names"]),
                value=o.get("value", "none"),
                metavar=o.get("metavar"),
                choices=tuple(o["choices"]) if o.get("choices") is not None else None,
                value_repeatable=o.get("value_repeatable", False),
                hint=o.get("hint", "plain"),
                help=o.get("help", ""),
            )
            for o in d.get("options", [])
        ]
        poss = [
            PositionalSpec(
                name=p["name"],
                required=p.get("required", True),
                repeatable=p.get("repeatable", False),
                choices=tuple(p["choices"]) if p.get("choices") is not None else None,
                hint=p.get("hint", "file"),
                help=p.get("help", ""),
            )
            for p in d.get("positionals", [])
        ]
        return cls(
            spec_version=d.get("spec_version", SPEC_VERSION),
            prog=d.get("prog", ""),
            dialect=d.get("dialect", "argparse"),
            options=opts,
            positionals=poss,
            subcommands=dict(d.get("subcommands", {})),
            exclusive_groups=[tuple(g) for g in d.get("exclusive_groups", [])],
            confidence=d.get("confidence", "parsed"),
        )

    @classmethod
    def from_json(cls, s: str) -> "CompletionSpec":
        return cls.from_dict(json.loads(s))
