"""``periplus undescribed``: the main things the descriptions file does not describe.

A main thing is what the ``periplus-describe`` skill describes: a mapped node with a location,
not in supporting code, whose type is not a part type (``Places.part_types``).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.navigate.ids import resolve_all
from periplus.navigate.listing import first_location, place, problem_lines
from periplus.navigate.mapfile import as_json, as_text, load_map, reading_fields
from periplus.navigate.names import Names
from periplus.navigate.nesting import Places
from periplus.navigate.show import read_descriptions
from periplus.navigate.source import place_key
from periplus.report import _escape, _json_problem, amount

__all__ = ["RENDERERS", "UndescribedReport", "listed", "render_json", "render_text", "run"]


@dataclass(frozen=True, slots=True)
class UndescribedReport:
    """The main things counted, how many have an entry, the undescribed counted by ``by``, most
    first (a key of ``None`` is no container), their ids by place, and what was left out: the
    part types with their counts, most first, and the things in supporting code and those not
    mapped or with no location. ``names`` prints a container's short name. ``shares`` holds each
    part type met with its share in percent, as ``Places.part_share`` gives it; ``parts_too``
    says the things of part types were counted as main things, not left out."""

    by: str = "file"
    main: int = 0
    described: int = 0
    counts: tuple[tuple[str | None, int], ...] = ()
    ids: tuple[str, ...] = ()
    parts: tuple[tuple[str, int], ...] = ()
    supporting: int = 0
    unplaced: int = 0
    names: Mapping[str, str] | None = None
    warnings: tuple[str, ...] = ()
    shares: tuple[tuple[str, int], ...] = ()
    parts_too: bool = False
    problems: tuple[Problem, ...] = ()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def _most(counted: Counter[Any]) -> tuple[tuple[Any, int], ...]:
    return tuple(sorted(counted.items(), key=lambda p: (-p[1], p[0] is None, p[0] or "")))


def run(
    start: Path,
    ids: Sequence[str],
    by: str,
    map_path: Path | None,
    parts_too: bool = False,
) -> UndescribedReport:
    """Count the main things among ``ids``, or in the whole map when there are none, and those
    with no entry under ``nodes`` in the descriptions file, by ``file``, ``type`` or
    ``container``. ``parts_too`` counts the things of part types as main things."""
    try:
        index = load_map(start, map_path)
        _, document, problems = read_descriptions(start, map_path)
        if problems:
            return UndescribedReport(by, problems=problems)
        with reading_fields(start, map_path):
            things, notes = resolve_all(index, ids) if ids else (sorted(index.nodes), [])
            names = Names(index)
            places = Places(index, names)
            described = set(document.get("nodes") or {})
            why: Counter[str] = Counter()
            parts: Counter[str] = Counter()
            main: list[str] = []
            for node_id in things:
                reason = places.why_not_main(node_id)
                if reason == "part":
                    parts[as_text(index.nodes[node_id]["type"])] += 1
                if reason is None or (reason == "part" and parts_too):
                    main.append(node_id)
                else:
                    why[reason] += 1
            bare = [i for i in main if i not in described]
            keys = [_key(index, places, i, by) for i in bare]
            shown = {k: names.short(k) for k in keys if k is not None and by == "container"}
            located = {i: first_location(index.nodes[i]) for i in bare}
            ordered = sorted(
                bare, key=lambda i: (place_key(place(loc) if (loc := located[i]) else None), i)
            )
            shares = tuple((t, places.part_share(t)) for t, _ in _most(parts))
    except HarnessError as error:
        return UndescribedReport(by, problems=(error.problem(),))
    return UndescribedReport(
        by,
        len(main),
        len(main) - len(bare),
        _most(Counter(keys)),
        tuple(ordered),
        () if parts_too else _most(parts),
        why["supporting"],
        why["unplaced"],
        shown,
        tuple(notes),
        shares,
        parts_too,
    )


def _key(index: Any, places: Places, node_id: str, by: str) -> str | None:
    """What ``node_id`` counts under: the file of its first location, its type, or the first
    grouping container of it or of what holds it."""
    if by == "type":
        return as_text(index.nodes[node_id]["type"])
    if by == "file":
        return as_text(index.nodes[node_id]["locations"][0]["file"]).removeprefix("./")
    for held in (node_id, *places.outward(node_id)):
        if (container := places.container(held)) is not None:
            return container
    return None


def _left_out(report: UndescribedReport) -> list[str]:
    """The ``left out:`` line, or no line when nothing was left out."""
    left = []
    if report.parts:
        counted = ", ".join(f"{_escape(t)} {n}" for t, n in report.parts)
        left.append(f"{amount(sum(n for _, n in report.parts), 'part')} ({counted})")
    if report.supporting:
        left.append(f"{report.supporting} in supporting code")
    if report.unplaced:
        left.append(f"{report.unplaced} not mapped or with no location")
    return [f"left out: {', '.join(left)}"] if left else []


def _summary(report: UndescribedReport) -> list[str]:
    """The count line, the left-out line, the part types line and the ``by KEY:`` rows of a
    report with no problems."""
    bare = report.main - report.described
    lines = [
        f"described {report.described} of {amount(report.main, 'main thing')}; {bare} undescribed"
    ]
    lines += _left_out(report)
    if report.shares:
        said = ", ".join(f"{_escape(t)} {share}%" for t, share in report.shares)
        how = (
            "counted as main things (--parts-too)"
            if report.parts_too
            else "count them too with --parts-too"
        )
        lines.append(f"part types: {said}; {how}")
    if report.counts:
        lines.append(f"by {report.by}:")
        names = report.names or {}
        lines += [
            f"  {n}  {_escape(names.get(key, key)) if key is not None else '(no container)'}"
            for key, n in report.counts
        ]
    return lines


def render_text(report: UndescribedReport) -> str:
    """The count line, the left-out line when anything was left out, the part types met with
    their shares, then ``by KEY:`` and one row a key, ``count  key``."""
    lines = ["periplus undescribed"]
    if not report.problems:
        lines += _summary(report)
    lines += [f"warning: {_escape(w)}" for w in report.warnings]
    lines += problem_lines(report.problems)
    return "\n".join(lines) + "\n"


def render_json(report: UndescribedReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    return as_json(
        {
            "command": "undescribed",
            "by": report.by,
            "main": report.main,
            "described": report.described,
            "counts": [{"key": key, "count": n} for key, n in report.counts],
            "undescribed": list(report.ids),
            "part_types": [{"type": t, "share": share} for t, share in report.shares],
            "parts_too": report.parts_too,
            "left_out": {
                "parts": dict(report.parts),
                "supporting": report.supporting,
                "unplaced": report.unplaced,
            },
            "warnings": list(report.warnings),
            "problems": [_json_problem(p) for p in report.problems],
        }
    )


def listed(report: UndescribedReport) -> tuple[str, ...]:
    """The ids ``--ids`` prints: the undescribed main things, by file, line, then id."""
    return report.ids


RENDERERS = {"text": render_text, "json": render_json}
