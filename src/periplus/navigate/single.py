"""``periplus single``: the map as one map file, a cover read with its sheets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from periplus.engine.emit import render
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.map import write_document
from periplus.navigate.mapfile import load_document, out_problem

__all__ = ["SingleReport", "run"]


@dataclass(frozen=True, slots=True)
class SingleReport:
    """The map text to print, or the file written, or the problems."""

    text: str = ""
    out: str | None = None
    problems: tuple[Problem, ...] = ()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def run(start: Path, map_path: Path | None, out: Path | None) -> SingleReport:
    """The map as the one file ``periplus map --output`` writes; written to ``out`` when given."""
    try:
        path, document = load_document(start, map_path)
    except HarnessError as error:
        return SingleReport(problems=(error.problem(),))
    if out is None:
        return SingleReport(text=render(document))
    target = start / out
    refused = out_problem(target, path)
    problems = (refused,) if refused is not None else write_document(document, target)
    return SingleReport(problems=problems) if problems else SingleReport(out=str(target))
