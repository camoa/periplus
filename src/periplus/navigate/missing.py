"""``periplus legend --missing``: what each rutter of the map says it does not read, from the
comment that opens its ``pack.yaml``."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import dropwhile, takewhile
from pathlib import Path
from typing import Any

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.navigate.listing import problem_lines
from periplus.navigate.mapfile import as_json, load_document, reading_fields
from periplus.report import _escape, _json_problem
from periplus.resolution import resolve

__all__ = ["RENDERERS", "MissingReport", "RutterRow", "render_json", "render_text", "run"]

#: How a part of the header that says what the rutter does not read starts; it ends at an empty
#: comment line.
_STARTS = ("Not mapped yet", "Missing results")


@dataclass(frozen=True, slots=True)
class RutterRow:
    """A rutter and the lines of its header that say what it does not read; ``whole`` when no
    part of the header is named for that, and the lines are all of it."""

    rutter: str
    lines: tuple[str, ...]
    whole: bool


@dataclass(frozen=True, slots=True)
class MissingReport:
    """The rutters the map was built with, in the map's order."""

    rutters: tuple[RutterRow, ...] = ()
    warnings: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def _row(rutter: str, manifest: str) -> RutterRow:
    rest = dropwhile(lambda line: not line.startswith("#"), manifest.splitlines())
    header = [line[1:].removeprefix(" ") for line in takewhile(lambda x: x.startswith("#"), rest)]
    lines: list[str] = []
    inside = False
    for line in header:
        inside = line.startswith(_STARTS) or (inside and bool(line.strip()))
        lines += [line] if inside else []
    return RutterRow(rutter, tuple(lines or header), not lines)


def run(
    start: Path, map_path: Path | None, env: Mapping[str, str], name: str | None = None
) -> MissingReport:
    """What the rutters the map was built with say they do not read; with ``name``, that one."""
    try:
        document = load_document(start, map_path)[1]
        with reading_fields(start, map_path):
            held = [(row["pack"], f"{row['pack']}@{row['version']}") for row in document["packs"]]
    except HarnessError as error:
        return MissingReport(problems=(error.problem(),))
    installed = {c.entry: c for c in reversed(resolve(start, env, ()).candidates) if c.name}
    rows: list[RutterRow] = []
    warnings: list[str] = []
    for pack, rutter in held:
        if name not in (None, pack, rutter):
            continue
        found = installed.get(rutter)
        try:
            if found is None:
                raise FileNotFoundError(rutter)
            manifest = found.root.traversable.joinpath(rutter, "pack.yaml")
            rows.append(_row(rutter, manifest.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            warnings.append(f"{rutter} is on no rutter path, so its list cannot be read")
    if not rows and not warnings:
        warnings = [f"the map was not built with a rutter named '{name}'"]
    return MissingReport(tuple(rows), tuple(warnings))


def render_text(report: MissingReport) -> str:
    """The lists as a person reads them. Every outside string goes through ``_escape``."""
    lines = ["periplus legend --missing"]
    for row in report.rutters:
        whole = ["  its header names no part for this; the whole header:"] if row.whole else []
        lines += ["", f"{_escape(row.rutter)}:", *whole]
        lines += [f"  {_escape(line)}" for line in row.lines]
    lines += [f"warning: {_escape(w)}" for w in report.warnings]
    lines += problem_lines(report.problems)
    return "\n".join(lines) + "\n"


def render_json(report: MissingReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    rutters: list[dict[str, Any]] = [
        {"rutter": row.rutter, "lines": list(row.lines), "whole": row.whole}
        for row in report.rutters
    ]
    return as_json(
        {
            "rutters": rutters,
            "warnings": list(report.warnings),
            "problems": [_json_problem(p) for p in report.problems],
        }
    )


RENDERERS = {"text": render_text, "json": render_json}
