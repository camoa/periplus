"""``periplus diff``: what changed between two maps, thing by thing and edge by edge.

It reads and compares with ``sets``: a thing is matched by id, an edge by kind, from and to, and a
matched pair changed when ``differing`` names a field; it moved when that field is ``locations``
alone. ``pair`` first gives the old map's things the ids the new map gives them, so a thing whose
id alone changed is no thing removed and one added: it is ``renumbered`` when the count in its id
changed, and it goes with a rename when a name did.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Generic, TypeVar

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.navigate import find
from periplus.navigate.count import _counted, _most
from periplus.navigate.listing import (
    NONE,
    Listing,
    cut,
    footer,
    payload,
    problem_lines,
    value_text,
)
from periplus.navigate.mapfile import as_json, as_text, reading_fields
from periplus.navigate.pair import Maybe, Pairing, Rename, paired, placeless
from periplus.navigate.sets import EdgeKey, Loaded, differing, load, one_version
from periplus.report import _escape, _json_problem, amount

__all__ = [
    "CHANGES",
    "LIMIT",
    "LISTS",
    "RENDERERS",
    "RULE_CHANGES",
    "Detail",
    "DiffReport",
    "RuleGroup",
    "listed",
    "render_json",
    "render_text",
]

#: The three ways a thing can change, in the order the report gives them.
CHANGES = ("added", "removed", "changed")
#: What is counted but listed only when asked: ``renumbered``, a record that changed in the count
#: in its id or its ends and at most in place, and ``moved``, one that changed in place alone.
SHIFTS = ("renumbered", "moved")
#: The lists of a report.
LISTS = (*CHANGES, *SHIFTS)
#: The changes ``--by-rule`` lists under each rule: ``reassigned`` is a record changed in its
#: provenance alone, made by other rules than before.
RULE_CHANGES = (*CHANGES, "reassigned", *SHIFTS)
#: The most rows each list prints, unless ``limit`` says otherwise.
LIMIT = 50
#: The header fields a map computes from its nodes and edges, which ``diff`` does not compare.
_DERIVED = frozenset({"nodes", "edges", "counts"})

K = TypeVar("K", str, EdgeKey)
Row = TypeVar("Row")

#: The value of a field or name one copy does not hold.
_ABSENT: Any = object()


@dataclass(frozen=True, slots=True)
class Detail:
    """One changed field of a changed record, with its value in each map, ``_ABSENT`` in the map
    that does not hold it. ``name`` is the attribute, or the ``pack/rule`` of the provenance
    rows, that changed; ``None`` for another field, whose whole value changed."""

    field: str
    name: str | None
    old: Any
    new: Any

    @property
    def change(self) -> str:
        """``added`` when only the new map holds it, ``removed`` when only the old one does, else
        ``changed``."""
        if self.old is _ABSENT:
            return "added"
        return "removed" if self.new is _ABSENT else "changed"


@dataclass(frozen=True, slots=True)
class ThingRow:
    """A thing added, removed, changed or moved: its id, its type and state (the old ones when
    removed), the fields that changed, empty when added or removed, the details of those but
    locations, and the id the old map gives it when that is another."""

    id: str
    type: str
    state: str
    fields: tuple[str, ...] = ()
    details: tuple[Detail, ...] = ()
    was: str | None = None


@dataclass(frozen=True, slots=True)
class EdgeRow:
    """An edge added, removed, changed or moved: its kind, ends, the state of each end in the map
    that holds the edge, the old one's when removed, the fields that changed, the details of
    those but locations, and the ends the old map gives it when either is another."""

    kind: str
    source: str
    target: str
    states: tuple[str, str]
    fields: tuple[str, ...] = ()
    details: tuple[Detail, ...] = ()
    was: tuple[str, str] | None = None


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
    to ``limit`` rows, ``moved`` to none unless asked."""

    pack: str
    rule: str
    things: Mapping[str, Listing[Ruled[ThingRow]]]
    edges: Mapping[str, Listing[Ruled[EdgeRow]]]


@dataclass(frozen=True, slots=True)
class Said(Generic[Row]):
    """The changed rows the text gives, their counts, and how many changed in the rule or its
    confidence alone."""

    rows: Listing[Row]
    counts: tuple[tuple[str, int], ...]
    by_rule_alone: int


@dataclass(frozen=True, slots=True)
class DiffReport:
    """One diff: each map as (path, things, edges), the header fields that differ, and for things
    and edges each of ``LISTS``, cut to ``limit`` rows, ``moved`` to none unless ``moves``, with
    the counts of each change by type or kind; ``ids`` are the things of the changes asked,
    uncut, with the moved ones under ``changed`` when ``moves``. ``limit`` 0 names every type and
    kind in the count lines. ``rules`` groups the lists by rule, ``None`` unless asked."""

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
    moves: bool = False
    renames: tuple[Rename, ...] = ()
    maybe: tuple[Maybe, ...] = ()
    #: The changed things and edges as the text gives them, without what only another rule found,
    #: each with its count by type or kind.
    said: tuple[Said[ThingRow], Said[EdgeRow]] | None = None
    #: The kinds of edge the map says pass no change on.
    quiet: frozenset[str] = frozenset()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


def run(
    start: Path,
    old: Path,
    new: Path,
    limit: int = LIMIT,
    changes: Collection[str] = CHANGES,
    by_rule: bool = False,
    moves: bool = False,
) -> DiffReport:
    """Compare the map at ``old`` with the map at ``new``. A limit of 0 keeps every row;
    ``by_rule`` also groups the lists by the rule that made each record; ``moves`` lists the
    records that only moved."""
    try:
        before, after = load(start, old), load(start, new)
        one_version([before, after])
        with reading_fields(start, new):
            header = differing(_header(before), _header(after))
            pairing = paired(before, after)
            old_nodes, old_edges = pairing.nodes, pairing.edges

            def kind_of(change: str, node_id: str) -> tuple[str, str]:
                """The thing's type and state in the map that holds the row."""
                node = (old_nodes if change == "removed" else after.nodes)[node_id]
                return as_text(node["type"]), as_text(node["state"])

            # A removed row shows the ids its own map gives.
            things = {
                change: [
                    ThingRow(
                        (was or i) if change == "removed" else i,
                        *kind_of(change, i),
                        f,
                        _details(old_nodes, after.nodes, i, f),
                        None if change == "removed" else was,
                    )
                    for i, f, was in rows
                ]
                for change, rows in _things(pairing, after.nodes).items()
            }
            edges = {
                change: [
                    EdgeRow(
                        key[0],
                        *((was or key[1:]) if change == "removed" else key[1:]),
                        (kind_of(change, key[1])[1], kind_of(change, key[2])[1]),
                        f,
                        _details(old_edges, after.edges, key, f),
                        None if change == "removed" else was,
                    )
                    for key, f, was in rows
                ]
                for change, rows in _edges(pairing, after.edges).items()
            }
            rules = (
                _by_rule(
                    _ruled(things, before.nodes, old_nodes, after.nodes, lambda r: r.id),
                    _ruled(edges, before.edges, old_edges, after.edges, _edge_key),
                    limit,
                    moves,
                )
                if by_rule
                else None
            )
    except HarnessError as error:
        return DiffReport(problems=(error.problem(),))
    picked = [*changes, *(SHIFTS if moves and "changed" in changes else ())]
    renamed = [
        *(r.old for r in pairing.renames if "removed" in changes),
        *(r.new for r in pairing.renames if "added" in changes),
    ]
    return DiffReport(
        (_size(before), _size(after)),
        header,
        {change: _shown(change, rows, limit, moves) for change, rows in things.items()},
        {change: _shown(change, rows, limit, moves) for change, rows in edges.items()},
        {c: _most(Counter(r.type for r in things[c])) for c in CHANGES},
        {c: _most(Counter(r.kind for r in edges[c])) for c in CHANGES},
        tuple(sorted([*renamed, *(r.id for c in picked for r in things[c])])),
        limit,
        rules=rules,
        moves=moves,
        renames=tuple(pairing.renames),
        maybe=tuple(pairing.maybe),
        said=(
            _said_rows(things["changed"], limit, lambda r: r.type),
            _said_rows(edges["changed"], limit, lambda r: r.kind),
        ),
        quiet=frozenset(after.document.get("cause_none_kinds", ())),
    )


def _said_rows(rows: Sequence[Changed], limit: int, by: Callable[[Changed], str]) -> Said[Changed]:
    """The changed rows without the rules that found them, and without those that changed in their
    rules, or in these and their place, alone."""
    kept = [
        replace(
            row,
            fields=tuple(f for f in row.fields if f != "provenance"),
            details=tuple(d for d in row.details if d.field != "provenance"),
        )
        for row in rows
        if not set(row.fields) <= {"provenance", "locations"}
    ]
    counts = _most(Counter(by(row) for row in kept))
    return Said(cut(kept, limit), counts, len(rows) - len(kept))


def _shown(change: str, rows: Sequence[Row], limit: int, moves: bool) -> Listing[Row]:
    """The list cut to ``limit`` rows; a list of ``SHIFTS``, unless ``moves``, to none, with its
    total."""
    if change in SHIFTS and not moves:
        return Listing((), len(rows), 0, bool(rows))
    return cut(rows, limit)


def _details(
    before: Mapping[K, Mapping[str, Any]],
    after: Mapping[K, Mapping[str, Any]],
    key: K,
    fields: Sequence[str],
) -> tuple[Detail, ...]:
    """Each changed field but locations with its old and new value, in the order of ``fields``:
    an attribute by its name, provenance by the ``pack/rule`` of its rows, another field whole."""
    if not fields:
        return ()
    old, new = before[key], after[key]
    details: list[Detail] = []
    for field in fields:
        if field == "attributes":
            details += _named(field, old.get(field, {}), new.get(field, {}))
        elif field == "provenance":
            details += _named(field, _by_name(old[field]), _by_name(new[field]))
        elif field != "locations":
            details.append(Detail(field, None, old.get(field, _ABSENT), new.get(field, _ABSENT)))
    return tuple(details)


def _named(field: str, old: Mapping[str, Any], new: Mapping[str, Any]) -> list[Detail]:
    return [
        Detail(field, name, old.get(name, _ABSENT), new.get(name, _ABSENT))
        for name in sorted(old.keys() | new.keys())
        if placeless(old.get(name, _ABSENT)) != placeless(new.get(name, _ABSENT))
    ]


def _by_name(provenance: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The provenance rows by ``pack/rule``, each without those two, sorted by their JSON."""
    rows: dict[str, list[dict[str, Any]]] = {}
    for row in provenance:
        rest = {k: v for k, v in row.items() if k not in ("pack", "rule")}
        rows.setdefault(f"{as_text(row['pack'])}/{as_text(row['rule'])}", []).append(rest)
    return {name: sorted(held, key=_compact) for name, held in rows.items()}


def _compact(value: Any) -> str:
    """``value`` as the map file writes it: sorted keys, ASCII, no spaces."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _said(value: Any) -> str:
    """``value`` as a changed line prints it: compact JSON with single backslashes."""
    return value_text(value, (",", ":"))


def _edge_key(row: EdgeRow) -> EdgeKey:
    return row.kind, row.source, row.target


def _rules(provenance: Sequence[Mapping[str, Any]]) -> set[tuple[str, str]]:
    return {(as_text(p["pack"]), as_text(p["rule"])) for p in provenance}


def _ruled(
    lists: Mapping[str, list[Changed]],
    gone: Mapping[K, Mapping[str, Any]],
    old: Mapping[K, Mapping[str, Any]],
    new: Mapping[K, Mapping[str, Any]],
    key: Callable[[Changed], K],
) -> dict[str, list[Ruled[Changed]]]:
    """Each row with its record's provenance in each map, a removed one's read in ``gone``, by
    ``RULE_CHANGES``: a changed row whose only changed field is provenance, and whose rules differ,
    is ``reassigned``."""
    ruled: dict[str, list[Ruled[Changed]]] = {change: [] for change in RULE_CHANGES}
    for change, rows in lists.items():
        for row in rows:
            k = key(row)
            held = gone if change == "removed" else old
            before = tuple(held[k]["provenance"]) if change != "added" else ()
            after = tuple(new[k]["provenance"]) if change != "removed" else ()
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
    moves: bool,
) -> tuple[RuleGroup, ...]:
    """One group per rule named in either map's provenance of a changed record, sorted by pack,
    then rule; a record goes under every rule of both maps' provenance, in the diff's order."""
    thing_rows, edge_rows = _filed(things), _filed(edges)
    return tuple(
        RuleGroup(
            pack,
            rule,
            {
                c: _shown(c, thing_rows.get((pack, rule), {}).get(c, []), limit, moves)
                for c in RULE_CHANGES
            },
            {
                c: _shown(c, edge_rows.get((pack, rule), {}).get(c, []), limit, moves)
                for c in RULE_CHANGES
            },
        )
        for pack, rule in sorted(thing_rows.keys() | edge_rows.keys())
    )


def _size(loaded: Loaded) -> tuple[str, int, int]:
    return loaded.path, len(loaded.nodes), len(loaded.edges)


def _header(loaded: Loaded) -> dict[str, Any]:
    return {k: v for k, v in loaded.document.items() if k not in _DERIVED}


def _compare(
    old: Mapping[K, Mapping[str, Any]],
    new: Mapping[K, Mapping[str, Any]],
    was: Callable[[K], Any],
    renamed: Callable[[K], bool],
) -> dict[str, list[tuple[K, tuple[str, ...], Any]]]:
    """The keys only ``new`` holds, only ``old`` holds, and those both hold whose copies differ,
    with the fields that do and what ``was`` gives: ``renumbered`` when ``was`` gives other ids and
    at most the ``locations`` differ, unless a rename changed them, which ``renamed`` says and the
    rename itself tells, and ``moved`` when the ``locations`` alone differ; each sorted."""
    ids = frozenset({"id", "from", "to"})
    lists: dict[str, list[tuple[K, tuple[str, ...], Any]]] = {change: [] for change in LISTS}
    lists["added"] = [(k, (), None) for k in sorted(new.keys() - old.keys())]
    lists["removed"] = [(k, (), was(k)) for k in sorted(old.keys() - new.keys())]
    for k in sorted(old.keys() & new.keys()):
        fields = tuple(
            f
            for f in differing(old[k], new[k])
            if f not in ids
            and (f != "attributes" or _named(f, old[k].get(f, {}), new[k].get(f, {})))
        )
        before = was(k)
        if fields not in ((), ("locations",)):
            lists["changed"].append((k, fields, before))
        elif before is not None and not renamed(k):
            lists["renumbered"].append((k, fields, before))
        elif fields and before is None:
            lists["moved"].append((k, fields, None))
    return lists


def _things(
    pairing: Pairing, new: Mapping[str, Mapping[str, Any]]
) -> dict[str, list[tuple[str, tuple[str, ...], str | None]]]:
    """Each list of things, as ``_compare`` gives them, with the id each had in the old map."""
    return _compare(pairing.nodes, new, pairing.was.get, pairing.renamed.__contains__)


def _edges(
    pairing: Pairing, new: Mapping[EdgeKey, Mapping[str, Any]]
) -> dict[str, list[tuple[EdgeKey, tuple[str, ...], tuple[str, str] | None]]]:
    """Each list of edges, as ``_compare`` gives them, with the ends each had in the old map."""

    def was(key: EdgeKey) -> tuple[str, str] | None:
        ends = pairing.old_id(key[1]), pairing.old_id(key[2])
        return None if ends == key[1:] else ends

    return _compare(pairing.edges, new, was, lambda key: not pairing.renamed.isdisjoint(key[1:]))


def listed(report: DiffReport) -> list[str]:
    """The ids of the things of the changes asked, as ``--ids`` prints them."""
    return list(report.ids)


def _totals(lists: Mapping[str, Listing[Any]], names: Sequence[str]) -> str:
    """The count of each list, ``renumbered`` only when it holds one."""
    counts = ((name, lists[name].total) for name in names)
    return ", ".join(f"{count} {name}" for name, count in counts if count or name != "renumbered")


def _thing_line(row: ThingRow) -> list[str]:
    """An added or removed thing, which has no fields, prints its state in their place; one the
    old map gives another id prints that too."""
    said = f"({', '.join(row.fields)})" if row.fields else _state(row.state)
    was = f"  (was {_escape(row.was)})" if row.was else ""
    line = f"  {_escape(row.id)}  {_escape(row.type)}  {said}{was}"
    return [line, *_detail_lines(row.details)]


def _state(state: str) -> str:
    return _escape(state).replace("_", " ")


def _end(node_id: str, state: str) -> str:
    """An edge's end, with its state unless the project's own files hold it."""
    return _escape(node_id) + ("" if state == "mapped" else f" ({_state(state)})")


def _edge_line(row: EdgeRow) -> list[str]:
    fields = f"  ({', '.join(row.fields)})" if row.fields else ""
    source, target = _end(row.source, row.states[0]), _end(row.target, row.states[1])
    was = f"  (was {_escape(row.was[0])} -> {_escape(row.was[1])})" if row.was else ""
    line = f"  {_escape(row.kind)}  {source} -> {target}{fields}{was}"
    return [line, *_detail_lines(row.details)]


def _detail_lines(details: Sequence[Detail]) -> list[str]:
    """Each detail as ``name: OLD -> NEW``, ``name: added NEW`` or ``name: removed OLD``: an
    attribute by its name, provenance as ``provenance pack/rule``, another field by its own."""
    lines = []
    for d in details:
        label = {"attributes": d.name, "provenance": f"provenance {d.name}"}.get(d.field, d.field)
        # The values are one line of ASCII JSON; _escape would double their backslashes.
        if d.change == "changed":
            said = f"{_said(d.old)} -> {_said(d.new)}"
        else:
            said = f"{d.change} {_said(d.new if d.change == 'added' else d.old)}"
        lines.append(f"    {_escape(str(label))}: {said}")
    return lines


def _list_lines(title: str, listing: Listing[Row], line: Callable[[Row], list[str]]) -> list[str]:
    """A list under its title, then how many it showed when it was cut; nothing when empty."""
    if not listing.items:
        return []
    said = footer(listing)
    rows = [text for row in listing.items for text in line(row)]
    return [f"{title}:", *rows, *([f"  {said}"] if said else [])]


def _rename_line(row: Rename) -> str:
    """A rename, with what changed its id along with it."""
    carried = [
        amount(count, noun) for count, noun in ((row.things, "thing"), (row.edges, "edge")) if count
    ]
    said = f"  (with {' and '.join(carried)} named by it)" if carried else ""
    line = f"renamed: {_escape(row.old)} -> {_escape(row.new)}  {_escape(row.type)}"
    return f"{line}{_file_note(row.files)}{said}"


def _file_note(files: tuple[str, str] | None) -> str:
    return f"  (file {_escape(files[0])} -> {_escape(files[1])})" if files else ""


def _maybe_line(row: Maybe) -> str:
    """A thing gone and a new one that may be one, which the lists below hold as two."""
    line = f"possibly {row.how}: {_escape(row.old)} -> {_escape(row.new)}  {_escape(row.type)}"
    return f"{line}{_file_note(row.files)}"


def _folded(
    report: DiffReport, things: Listing[ThingRow], edges: Listing[EdgeRow]
) -> tuple[Listing[EdgeRow], list[str]]:
    """The edges without those of a kind that passes no change on that join a thing the same list
    shows, and a line that counts them; with limit 0, every edge and no line."""
    shown = {row.id for row in things.items}
    folded = [
        row
        for row in edges.items
        if report.limit and row.kind in report.quiet and shown & {row.source, row.target}
    ]
    if not folded:
        return edges, []
    left = tuple(row for row in edges.items if row not in folded)
    kinds = find._counted(Counter(row.kind for row in folded), "kind")
    ties = "between the things above and what holds them or they hold"
    return replace(edges, items=left), [f"  and {amount(len(folded), 'edge')} {ties}: {kinds}"]


def _ruled_line(line: Callable[[Changed], list[str]]) -> Callable[[Ruled[Changed]], list[str]]:
    """The plain diff's lines, the first ending with the rules before and after when they differ
    and the record is in both maps."""

    def ruled(row: Ruled[Changed]) -> list[str]:
        before, after = sorted(_rules(row.old)), sorted(_rules(row.new))
        moved = before and after and before != after
        said = f"  rules {_names(before)} -> {_names(after)}" if moved else ""
        first, *rest = line(row.row)
        return [f"{first}{said}", *rest]

    return ruled


def _names(rules: Sequence[tuple[str, str]]) -> str:
    return ", ".join(_escape(f"{pack}/{rule}") for pack, rule in rules)


def _rule_lines(groups: Sequence[RuleGroup]) -> list[str]:
    """Each rule as ``pack/rule`` with its counts, then its lists as the plain diff gives them."""
    lines = [f"by rule: {amount(len(groups), 'rule')}"]
    for group in groups:
        counts = "; ".join(
            f"{noun} {_totals(lists, RULE_CHANGES)}"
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
        lines.append(f"{noun}: {_totals(lists, LISTS)}")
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
    any list was cut, and the ``--moves`` hint when moves were counted and not listed."""
    lines = [_rename_line(r) for r in report.renames]
    maybe = report.maybe[: report.limit or None]
    lines += [_maybe_line(m) for m in maybe]
    if len(maybe) < len(report.maybe):
        lines.append(f"  showing {len(maybe)} of {len(report.maybe)} possible moves and renames")
    if report.rules is None:
        for change in LISTS:
            lines += _list_lines(f"things {change}", things[change], _thing_line)
        for change in LISTS:
            shown, folded = _folded(report, things[change], edges[change])
            listed = _list_lines(f"edges {change}", shown, _edge_line)
            lines += listed or ([f"edges {change}:"] if folded else [])
            lines += folded
        sides: list[Mapping[str, Listing[Any]]] = [things, edges]
    else:
        lines += _rule_lines(report.rules)
        sides = [side for group in report.rules for side in (group.things, group.edges)]
    cut_any = any(
        listing.truncated
        for side in sides
        for change, listing in side.items()
        if report.moves or change not in SHIFTS
    )
    lines += ["--limit 0 prints every row"] if cut_any else []
    hidden = [c for c in SHIFTS if things[c].total or edges[c].total]
    if hidden and not report.moves:
        more = " or took another number" if "renumbered" in hidden else ""
        lines.append(f"--moves lists the things and edges that only moved{more}")
    return lines


def render_text(report: DiffReport) -> str:
    """The two maps, the header fields that differ, the counts of things by type and of edges by
    kind for each change, then each list, or each rule's lists when grouped by rule, a cut one
    ending with how many it showed."""
    lines = ["periplus diff"]
    if not report.problems and report.said and report.things and report.edges:
        (of_things, of_edges), counted = report.said, (report.thing_counts, report.edge_counts)
        report = replace(
            report,
            thing_counts={**(counted[0] or {}), "changed": of_things.counts},
            edge_counts={**(counted[1] or {}), "changed": of_edges.counts},
        )
        things = {**(report.things or {}), "changed": of_things.rows}
        edges = {**(report.edges or {}), "changed": of_edges.rows}
        lines += _count_lines(report, things, edges)
        moved = ((of_things.by_rule_alone, "thing"), (of_edges.by_rule_alone, "edge"))
        alone = [amount(count, noun) for count, noun in moved if count]
        if alone:
            said = f"changed in the rule or its confidence alone: {' and '.join(alone)}"
            lines.append(said if report.rules is not None else f"{said} (--by-rule lists them)")
        lines += _change_lines(report, things, edges)
    lines += [f"warning: {_escape(w)}" for w in report.warnings]
    lines += problem_lines(report.problems)
    return "\n".join(lines) + "\n"


def _json_detail(detail: Detail) -> dict[str, Any]:
    named = {} if detail.name is None else {"name": detail.name}
    old = {} if detail.old is _ABSENT else {"old": detail.old}
    new = {} if detail.new is _ABSENT else {"new": detail.new}
    return {"field": detail.field, **named, "change": detail.change, **old, **new}


def _json_thing(row: ThingRow) -> dict[str, Any]:
    details = [_json_detail(d) for d in row.details]
    return {
        "id": row.id,
        "type": row.type,
        "state": row.state,
        "fields": list(row.fields),
        "details": details,
        **({"was": row.was} if row.was else {}),
    }


def _json_edge(row: EdgeRow) -> dict[str, Any]:
    details = [_json_detail(d) for d in row.details]
    ends = {"kind": row.kind, "from": row.source, "to": row.target}
    ends |= dict(zip(("from_state", "to_state"), row.states, strict=True))
    was = {"was": dict(zip(("from", "to"), row.was, strict=True))} if row.was else {}
    return {**ends, "fields": list(row.fields), "details": details, **was}


def _json_files(files: tuple[str, str] | None) -> dict[str, Any]:
    return {"files": dict(zip(("old", "new"), files, strict=True))} if files else {}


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
    things = report.things or {c: NONE for c in LISTS}
    edges = report.edges or {c: NONE for c in LISTS}
    grouped = {} if report.rules is None else {"by_rule": [_json_group(g) for g in report.rules]}
    return as_json(
        {
            **grouped,
            "command": "diff",
            "maps": [{"path": p, "things": t, "edges": e} for p, t, e in report.maps],
            "header": list(report.header),
            "renamed": [
                {
                    **{"old": r.old, "new": r.new, "type": r.type},
                    **{"things": r.things, "edges": r.edges, **_json_files(r.files)},
                }
                for r in report.renames
            ],
            "possibly_moved": [
                {"how": m.how, "old": m.old, "new": m.new, "type": m.type, **_json_files(m.files)}
                for m in report.maybe
            ],
            "things": {c: payload(things[c], _json_thing) for c in LISTS},
            "edges": {c: payload(edges[c], _json_edge) for c in LISTS},
            "things_by_type": {c: dict((report.thing_counts or {}).get(c, ())) for c in CHANGES},
            "edges_by_kind": {c: dict((report.edge_counts or {}).get(c, ())) for c in CHANGES},
            "warnings": list(report.warnings),
            "problems": [_json_problem(p) for p in report.problems],
        }
    )


RENDERERS = {"text": render_text, "json": render_json}
