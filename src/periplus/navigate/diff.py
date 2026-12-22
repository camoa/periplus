"""``periplus diff``: what changed between two maps, thing by thing and edge by edge.

It reads and compares with ``sets``: a thing is matched by id, an edge by kind, from and to, and a
matched pair changed when ``differing`` names a field.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, TypeVar

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.navigate import find
from periplus.navigate.count import _counted, _most
from periplus.navigate.listing import NONE, Listing, cut, footer, payload, problem_lines
from periplus.navigate.mapfile import as_json, as_text, reading_fields
from periplus.navigate.sets import EdgeKey, Loaded, differing, load, one_version
from periplus.report import _escape, _json_problem, amount

__all__ = [
    "CHANGES",
    "LIMIT",
    "RENDERERS",
    "RULE_CHANGES",
    "DiffReport",
    "RuleGroup",
    "listed",
    "render_json",
    "render_text",
]

#: The three ways a thing can change, in the order the report gives them.
CHANGES = ("added", "removed", "changed")
#: The changes ``--by-rule`` lists under each rule: ``reassigned`` is a record changed in its
#: provenance alone, made by other rules than before.
RULE_CHANGES = (*CHANGES, "reassigned")
#: The most rows each list prints, unless ``limit`` says otherwise.
LIMIT = 50
#: The header fields a map computes from its nodes and edges, which ``diff`` does not compare.
_DERIVED = frozenset({"nodes", "edges", "counts"})

K = TypeVar("K", str, EdgeKey)
Row = TypeVar("Row")


@dataclass(frozen=True, slots=True)
class ThingRow:
    """A thing added, removed or changed: its id, its type (the old one when removed) and the
    fields that changed, empty when added or removed."""

    id: str
    type: str
    fields: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EdgeRow:
    """An edge added, removed or changed: its kind, ends and the fields that changed."""

    kind: str
    source: str
    target: str
    fields: tuple[str, ...] = ()


Changed = TypeVar("Changed", ThingRow, EdgeRow)


@dataclass(frozen=True, slots=True)
class Ruled(Generic[Row]):
    """A row of the diff with the record's provenance rows in the old map and in the new one,
    each empty when that map does not hold the record."""

    row: Row
    old: tuple[Mapping[str, Any], ...]
    new: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True, slots=True)
class RuleGroup:
    """The records one rule made that changed, in either map, by ``RULE_CHANGES``, each list cut
    to ``limit`` rows."""

    pack: str
    rule: str
    things: Mapping[str, Listing[Ruled[ThingRow]]]
    edges: Mapping[str, Listing[Ruled[EdgeRow]]]


@dataclass(frozen=True, slots=True)
class DiffReport:
    """One diff: each map as (path, things, edges), the header fields that differ, and for things
    and edges each list added, removed and changed, cut to ``limit`` rows, with its counts by
    type or kind; ``ids`` are the things of the changes asked, uncut. ``limit`` 0 names every
    type and kind in the count lines. ``rules`` groups the lists by rule, ``None`` unless asked."""

    maps: tuple[tuple[str, int, int], ...] = ()
    header: tuple[str, ...] = ()
    things: Mapping[str, Listing[ThingRow]] | None = None
    edges: Mapping[str, Listing[EdgeRow]] | None = None
    thing_counts: Mapping[str, tuple[tuple[str, int], ...]] | None = None
    edge_counts: Mapping[str, tuple[tuple[str, int], ...]] | None = None
    ids: tuple[str, ...] = ()
    limit: int = LIMIT
    warnings: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()
    rules: tuple[RuleGroup, ...] | None = None

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def run(
    start: Path,
    env: Mapping[str, str],
    old: Path,
    new: Path,
    limit: int = LIMIT,
    changes: Collection[str] = CHANGES,
    by_rule: bool = False,
) -> DiffReport:
    """Compare the map at ``old`` with the map at ``new``. A limit of 0 keeps every row;
    ``by_rule`` also groups the lists by the rule that made each record."""
    try:
        before, after = load(start, env, old), load(start, env, new)
        one_version([before, after])
        with reading_fields(start, new):
            header = differing(_header(before), _header(after))
            node_changes = _compare(before.nodes, after.nodes)
            edge_changes = _compare(before.edges, after.edges)
            things = {
                change: [ThingRow(i, _type(before, after, change, i), f) for i, f in rows]
                for change, rows in node_changes.items()
            }
            edges = {
                change: [EdgeRow(*key, f) for key, f in rows]
                for change, rows in edge_changes.items()
            }
            rules = (
                _by_rule(
                    _ruled(things, before.nodes, after.nodes, lambda r: r.id),
                    _ruled(edges, before.edges, after.edges, _edge_key),
                    limit,
                )
                if by_rule
                else None
            )
    except HarnessError as error:
        return DiffReport(problems=(error.problem(),))
    return DiffReport(
        (_size(before), _size(after)),
        header,
        {change: cut(rows, limit) for change, rows in things.items()},
        {change: cut(rows, limit) for change, rows in edges.items()},
        {c: _most(Counter(r.type for r in rows)) for c, rows in things.items()},
        {c: _most(Counter(r.kind for r in rows)) for c, rows in edges.items()},
        tuple(sorted(r.id for c in changes for r in things[c])),
        limit,
        rules=rules,
    )


def _edge_key(row: EdgeRow) -> EdgeKey:
    return row.kind, row.source, row.target


def _rules(provenance: Sequence[Mapping[str, Any]]) -> set[tuple[str, str]]:
    return {(as_text(p["pack"]), as_text(p["rule"])) for p in provenance}


def _ruled(
    lists: Mapping[str, list[Changed]],
    old: Mapping[K, Mapping[str, Any]],
    new: Mapping[K, Mapping[str, Any]],
    key: Callable[[Changed], K],
) -> dict[str, list[Ruled[Changed]]]:
    """Each row with its record's provenance in each map, by ``RULE_CHANGES``: a changed row whose
    only changed field is provenance, and whose rules differ, is ``reassigned``."""
    ruled: dict[str, list[Ruled[Changed]]] = {change: [] for change in RULE_CHANGES}
    for change, rows in lists.items():
        for row in rows:
            k = key(row)
            before = tuple(old[k]["provenance"]) if k in old else ()
            after = tuple(new[k]["provenance"]) if k in new else ()
            moved = row.fields == ("provenance",) and _rules(before) != _rules(after)
            ruled["reassigned" if change == "changed" and moved else change].append(
                Ruled(row, before, after)
            )
    return ruled


def _filed(
    lists: Mapping[str, list[Ruled[Changed]]],
) -> dict[tuple[str, str], dict[str, list[Ruled[Changed]]]]:
    """The rows under each rule of both maps' provenance, by change, in the order given."""
    by_name: dict[tuple[str, str], dict[str, list[Ruled[Changed]]]] = {}
    for change in RULE_CHANGES:
        for row in lists[change]:
            for name in _rules(row.old) | _rules(row.new):
                by_name.setdefault(name, {c: [] for c in RULE_CHANGES})[change].append(row)
    return by_name


def _by_rule(
    things: Mapping[str, list[Ruled[ThingRow]]],
    edges: Mapping[str, list[Ruled[EdgeRow]]],
    limit: int,
) -> tuple[RuleGroup, ...]:
    """One group per rule named in either map's provenance of a changed record, sorted by pack,
    then rule; a record goes under every rule of both maps' provenance, in the diff's order."""
    thing_rows, edge_rows = _filed(things), _filed(edges)
    return tuple(
        RuleGroup(
            pack,
            rule,
            {c: cut(thing_rows.get((pack, rule), {}).get(c, []), limit) for c in RULE_CHANGES},
            {c: cut(edge_rows.get((pack, rule), {}).get(c, []), limit) for c in RULE_CHANGES},
        )
        for pack, rule in sorted(thing_rows.keys() | edge_rows.keys())
    )


def _type(before: Loaded, after: Loaded, change: str, node_id: str) -> str:
    """The thing's type in the map that holds it: the old one when it was removed."""
    return as_text((before if change == "removed" else after).nodes[node_id]["type"])


def _size(loaded: Loaded) -> tuple[str, int, int]:
    return loaded.path, len(loaded.nodes), len(loaded.edges)


def _header(loaded: Loaded) -> dict[str, Any]:
    return {k: v for k, v in loaded.document.items() if k not in _DERIVED}


def _compare(
    old: Mapping[K, Mapping[str, Any]], new: Mapping[K, Mapping[str, Any]]
) -> dict[str, list[tuple[K, tuple[str, ...]]]]:
    """The keys only ``new`` holds, only ``old`` holds, and those both hold whose copies differ,
    with the fields that do; each sorted."""
    both = sorted(old.keys() & new.keys())
    return {
        "added": [(k, ()) for k in sorted(new.keys() - old.keys())],
        "removed": [(k, ()) for k in sorted(old.keys() - new.keys())],
        "changed": [(k, f) for k in both if (f := differing(old[k], new[k]))],
    }


def listed(report: DiffReport) -> list[str]:
    """The ids of the things of the changes asked, as ``--ids`` prints them."""
    return list(report.ids)


def _total(listing: Listing[Any]) -> int:
    return listing.total


def _thing_line(row: ThingRow) -> str:
    fields = f"  ({', '.join(row.fields)})" if row.fields else ""
    return f"  {_escape(row.id)}  {_escape(row.type)}{fields}"


def _edge_line(row: EdgeRow) -> str:
    fields = f"  ({', '.join(row.fields)})" if row.fields else ""
    return f"  {_escape(row.kind)}  {_escape(row.source)} -> {_escape(row.target)}{fields}"


def _list_lines(title: str, listing: Listing[Row], line: Callable[[Row], str]) -> list[str]:
    """A list under its title, then how many it showed when it was cut; nothing when empty."""
    if not listing.items:
        return []
    said = footer(listing)
    return [f"{title}:", *(line(row) for row in listing.items), *([f"  {said}"] if said else [])]


def _ruled_line(line: Callable[[Changed], str]) -> Callable[[Ruled[Changed]], str]:
    """The plain diff's line, then the rules before and after when they differ and the
    record is in both maps."""

    def ruled(row: Ruled[Changed]) -> str:
        before, after = sorted(_rules(row.old)), sorted(_rules(row.new))
        moved = before and after and before != after
        said = f"  rules {_names(before)} -> {_names(after)}" if moved else ""
        return f"{line(row.row)}{said}"

    return ruled


def _names(rules: Sequence[tuple[str, str]]) -> str:
    return ", ".join(_escape(f"{pack}/{rule}") for pack, rule in rules)


def _rule_lines(groups: Sequence[RuleGroup]) -> list[str]:
    """Each rule as ``pack/rule`` with its counts, then its lists as the plain diff gives them."""
    lines = [f"by rule: {amount(len(groups), 'rule')}"]
    for group in groups:
        counts = "; ".join(
            f"{noun} " + ", ".join(f"{_total(lists[c])} {c}" for c in RULE_CHANGES)
            for noun, lists in (("things", group.things), ("edges", group.edges))
        )
        lines.append(f"{_names([(group.pack, group.rule)])}: {counts}")
        thing, edge = _ruled_line(_thing_line), _ruled_line(_edge_line)
        listed = [
            *(_list_lines(f"things {c}", group.things[c], thing) for c in RULE_CHANGES),
            *(_list_lines(f"edges {c}", group.edges[c], edge) for c in RULE_CHANGES),
        ]
        lines += [f"  {line}" for block in listed for line in block]
    return lines


def _count_lines(
    report: DiffReport,
    things: Mapping[str, Listing[ThingRow]],
    edges: Mapping[str, Listing[EdgeRow]],
) -> list[str]:
    """The two maps, the header fields that differ, and the counts of things by type and of
    edges by kind for each change."""
    lines: list[str] = []
    for name, (path, thing_total, edge_total) in zip(("old", "new"), report.maps, strict=True):
        counts = f"{amount(thing_total, 'thing')}, {amount(edge_total, 'edge')}"
        lines.append(f"{name}: {_escape(path)} ({counts})")
    lines.append(f"header: {', '.join(report.header) or 'same'}")
    sections: Sequence[tuple[str, Mapping[str, Listing[Any]], Any, str]] = (
        ("things", things, report.thing_counts or {}, "type"),
        ("edges", edges, report.edge_counts or {}, "kind"),
    )
    for noun, lists, counted, by in sections:
        lines.append(f"{noun}: " + ", ".join(f"{_total(lists[c])} {c}" for c in CHANGES))
        lines += [
            f"  {c} by {by}: "
            + (
                find._counted(Counter(dict(counted[c])), by)
                if report.limit
                else _counted(counted[c])
            )
            for c in CHANGES
            if counted[c]
        ]
    return lines


def _change_lines(
    report: DiffReport,
    things: Mapping[str, Listing[ThingRow]],
    edges: Mapping[str, Listing[EdgeRow]],
) -> list[str]:
    """Each list, or each rule's lists when grouped by rule, then the ``--limit 0`` hint when
    any list was cut."""
    lines: list[str] = []
    if report.rules is None:
        for change in CHANGES:
            lines += _list_lines(f"things {change}", things[change], _thing_line)
        for change in CHANGES:
            lines += _list_lines(f"edges {change}", edges[change], _edge_line)
        cut_any = any(x.truncated for x in [*things.values(), *edges.values()])
    else:
        lines += _rule_lines(report.rules)
        cut_any = any(
            x.truncated
            for group in report.rules
            for x in [*group.things.values(), *group.edges.values()]
        )
    lines += ["--limit 0 prints every row"] if cut_any else []
    return lines


def render_text(report: DiffReport) -> str:
    """The two maps, the header fields that differ, the counts of things by type and of edges by
    kind for each change, then each list, or each rule's lists when grouped by rule, a cut one
    ending with how many it showed."""
    lines = ["periplus diff"]
    if not report.problems and report.things is not None and report.edges is not None:
        lines += _count_lines(report, report.things, report.edges)
        lines += _change_lines(report, report.things, report.edges)
    lines += [f"warning: {_escape(w)}" for w in report.warnings]
    lines += problem_lines(report.problems)
    return "\n".join(lines) + "\n"


def _json_thing(row: ThingRow) -> dict[str, Any]:
    return {"id": row.id, "type": row.type, "fields": list(row.fields)}


def _json_edge(row: EdgeRow) -> dict[str, Any]:
    return {"kind": row.kind, "from": row.source, "to": row.target, "fields": list(row.fields)}


def _json_ruled(project: Callable[[Changed], dict[str, Any]]) -> Any:
    def ruled(row: Ruled[Changed]) -> dict[str, Any]:
        return {**project(row.row), "provenance": {"old": list(row.old), "new": list(row.new)}}

    return ruled


def _json_group(group: RuleGroup) -> dict[str, Any]:
    return {
        "pack": group.pack,
        "rule": group.rule,
        "things": {c: payload(group.things[c], _json_ruled(_json_thing)) for c in RULE_CHANGES},
        "edges": {c: payload(group.edges[c], _json_ruled(_json_edge)) for c in RULE_CHANGES},
    }


def render_json(report: DiffReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    things = report.things or {c: NONE for c in CHANGES}
    edges = report.edges or {c: NONE for c in CHANGES}
    grouped = {} if report.rules is None else {"by_rule": [_json_group(g) for g in report.rules]}
    return as_json(
        {
            **grouped,
            "command": "diff",
            "maps": [{"path": p, "things": t, "edges": e} for p, t, e in report.maps],
            "header": list(report.header),
            "things": {c: payload(things[c], _json_thing) for c in CHANGES},
            "edges": {c: payload(edges[c], _json_edge) for c in CHANGES},
            "things_by_type": {c: dict((report.thing_counts or {}).get(c, ())) for c in CHANGES},
            "edges_by_kind": {c: dict((report.edge_counts or {}).get(c, ())) for c in CHANGES},
            "warnings": list(report.warnings),
            "problems": [_json_problem(p) for p in report.problems],
        }
    )


RENDERERS = {"text": render_text, "json": render_json}
