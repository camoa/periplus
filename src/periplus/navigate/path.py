"""``periplus path``: every shortest directed chain of edges between two items."""

from __future__ import annotations

import shlex
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.navigate.ids import resolve
from periplus.navigate.listing import (
    NONE,
    Listing,
    attribute_text,
    edge_attributes,
    footer,
    kind_warnings,
    mark_text,
    payload,
    problem_lines,
)
from periplus.navigate.mapfile import (
    MapIndex,
    as_json,
    as_text,
    load_map,
    map_flag,
    reading_fields,
)
from periplus.navigate.show import node_descriptions
from periplus.navigate.source import SourceLines, description_line, located, source_line, where
from periplus.report import _escape, _json_problem, amount

__all__ = ["RENDERERS", "PathReport", "Step", "render_json", "render_text", "run"]


@dataclass(frozen=True, slots=True)
class Step:
    """One edge of a chain: the item it leaves, its kind, and the item it reaches.

    ``location`` is where the first such edge is written, or the item reached when it has none,
    and ``source`` the line of code there. ``description`` is the descriptions entry of ``end``.
    ``start_marks`` and ``end_marks`` hold the mark texts of the two items, and ``attributes``
    the edge's.
    """

    start: str
    kind: str
    end: str
    location: str | None = None
    source: str | None = None
    description: str | None = None
    start_marks: tuple[str, ...] = ()
    end_marks: tuple[str, ...] = ()
    attributes: Mapping[str, Any] = field(default_factory=dict, hash=False, compare=False)


@dataclass(frozen=True, slots=True)
class PathReport:
    """The shortest chains from ``source`` to ``target`` as a ``Listing`` of step tuples."""

    source: str = ""
    target: str = ""
    chains: Listing[tuple[Step, ...]] = NONE
    warnings: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()
    hint: str = ""

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def _steps(index: MapIndex, node: str, kinds: Collection[str]) -> list[Step]:
    """The steps leaving ``node``, distinct and sorted by kind, then end."""
    return sorted(
        {
            Step(node, as_text(e["kind"]), as_text(e["to"]))
            for e in index.outgoing(node)
            if not kinds or e["kind"] in kinds
        },
        key=lambda s: (s.kind, s.end),
    )


def _layers(
    index: MapIndex, source: str, target: str, kinds: Collection[str]
) -> tuple[dict[str, int], list[list[str]]]:
    """The distance of each item reached from ``source``, and the layers, until ``target``."""
    distance = {source: 0}
    layer = [source]
    layers = [layer]
    while layer and target not in distance:
        reached: list[str] = []
        for item in layer:
            for step in _steps(index, item, kinds):
                if step.end not in distance:
                    distance[step.end] = distance[item] + 1
                    reached.append(step.end)
        layer = reached
        layers.append(layer)
    return distance, layers


def _ways(
    index: MapIndex,
    target: str,
    kinds: Collection[str],
    distance: Mapping[str, int],
    layers: list[list[str]],
) -> dict[str, int]:
    """The count of shortest chains from each item on to ``target``."""
    # ways[x]: the shortest chains from x on to the target, counted from the far layer back.
    ways = {target: 1}
    for layer in reversed(layers[: distance[target]]):
        for item in layer:
            ways[item] = sum(
                ways.get(step.end, 0)
                for step in _steps(index, item, kinds)
                if distance.get(step.end) == distance[item] + 1
            )
    return ways


def _chains(
    index: MapIndex,
    source: str,
    target: str,
    kinds: Collection[str],
    limit: int,
    distance: Mapping[str, int],
    ways: Mapping[str, int],
) -> list[list[Step]]:
    """The first ``limit`` shortest chains (0 = all) from ``source`` to ``target``."""
    chains: list[list[Step]] = []

    def extend(node: str, head: list[Step]) -> None:
        if limit and len(chains) >= limit:
            return
        if node == target:
            chains.append(list(head))
            return
        for step in _steps(index, node, kinds):
            if distance.get(step.end) == distance[node] + 1 and ways.get(step.end):
                head.append(step)
                extend(step.end, head)
                head.pop()

    extend(source, [])
    return chains


def shortest_chains(
    index: MapIndex, source: str, target: str, kinds: Collection[str], limit: int
) -> tuple[list[list[Step]], int]:
    """The first ``limit`` shortest chains (0 = all) in step order, and the exact count of them."""
    if source == target:
        return [[]], 1
    distance, layers = _layers(index, source, target, kinds)
    if target not in distance:
        return [], 0
    ways = _ways(index, target, kinds, distance, layers)
    return _chains(index, source, target, kinds, limit, distance, ways), ways[source]


def run(
    start: Path,
    env: Mapping[str, str],
    from_id: str,
    to_id: str,
    kinds: Collection[str],
    limit: int,
    map_path: Path | None,
) -> PathReport:
    """Find the shortest chains from ``from_id`` to ``to_id``; an unknown id is a problem."""
    try:
        index = load_map(start, env, map_path)
        described, problems = node_descriptions(start, map_path)
        with reading_fields(start, map_path):
            from_id, from_resolved = resolve(index, from_id)
            to_id, to_resolved = resolve(index, to_id)
            held = {edge["kind"] for edge in index.edges}
            chains, total = shortest_chains(index, from_id, to_id, set(kinds), limit)
            lines = SourceLines(start, map_path)
            placed = tuple(
                tuple(_placed(index, step, lines, described) for step in chain) for chain in chains
            )
    except HarnessError as error:
        return PathReport(problems=(error.problem(),))
    warnings = from_resolved + to_resolved + kind_warnings(kinds, held)
    listing = Listing(placed, total, len(chains), len(chains) < total)
    hint = "" if total else _no_path_hint(from_id, to_id, kinds, map_flag(index.given))
    return PathReport(from_id, to_id, listing, warnings, problems, hint)


def _no_path_hint(from_id: str, to_id: str, kinds: Collection[str], flag: str) -> str:
    """What to run next when no chain joins the two ids."""
    source, target = shlex.quote(_escape(from_id)), shlex.quote(_escape(to_id))
    flag = _escape(flag)
    kind = "; or drop --kind, which kept only the kinds named" if kinds else ""
    return (
        f"hint: edges are followed only in their own direction; run periplus path {target} "
        f"{source}{flag} for the reverse, and periplus show {source} {target}{flag} for every "
        f"edge each end has{kind}"
    )


def _placed(
    index: MapIndex, step: Step, lines: SourceLines, described: Mapping[str, str]
) -> Step:
    """``step`` with the location of the first edge it stands for, the source line there, the
    description of the item it reaches, the marks of both items and the edge's attributes."""
    edges = index.outgoing(step.start)
    edge = next(e for e in edges if e["kind"] == step.kind and e["to"] == step.end)
    location = where(edge, index.nodes[step.end])
    return replace(
        step,
        location=location,
        source=lines.at(location),
        description=described.get(step.end),
        start_marks=index.marks(step.start),
        end_marks=index.marks(step.end),
        attributes=edge_attributes(edge),
    )


def _chain_lines(chain: tuple[Step, ...]) -> list[str]:
    if not chain:
        return ["    (same item)"]
    lines = []
    for s in chain:
        lines.append(
            f"    {_escape(s.start)}{mark_text(s.start_marks)}"
            f" --{_escape(s.kind)}{attribute_text(s.attributes)}-->"
            f" {_escape(s.end)}{mark_text(s.end_marks)}  {_escape(located(s.location))}"
        )
        lines += source_line(s.source)
        lines += description_line(s.description)
    return lines


def render_text(report: PathReport) -> str:
    """The report as lines a person reads. Every outside string goes through ``_escape``."""
    lines = ["periplus path"]
    if report.source:
        lines[0] += f" {_escape(report.source)} {_escape(report.target)}"
        if report.chains.total == 0:
            lines += ["no path", report.hint]
        else:
            lines.append(amount(report.chains.total, "shortest chain"))
        for number, chain in enumerate(report.chains.items, 1):
            lines += [f"  chain {number}:", *_chain_lines(chain)]
        note = footer(report.chains)
        if note:
            lines.append(note)
    lines += [f"warning: {_escape(w)}" for w in report.warnings]
    lines += problem_lines(report.problems)
    return "\n".join(lines) + "\n"


def _json_chain(chain: tuple[Step, ...]) -> list[dict[str, Any]]:
    return [
        {
            "from": s.start,
            "kind": s.kind,
            "attributes": dict(s.attributes),
            "to": s.end,
            "from_marks": list(s.start_marks),
            "to_marks": list(s.end_marks),
            "location": s.location,
            "source": s.source,
            "description": s.description,
        }
        for s in chain
    ]


def render_json(report: PathReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    document: dict[str, Any] = {
        "from": report.source,
        "to": report.target,
        "chains": payload(report.chains, _json_chain),
        "warnings": list(report.warnings),
        "problems": [_json_problem(p) for p in report.problems],
    }
    return as_json(document)


RENDERERS = {"text": render_text, "json": render_json}
