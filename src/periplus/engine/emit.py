"""Step four: merge nodes and edges, then build the map document and its canonical text."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from periplus.engine.packload import (
    Attribute,
    Boundary,
    BoundaryEntry,
    EdgeKind,
    TypeInfo,
    namespace_of,
)
from periplus.engine.rules import FoundEdge, FoundNode, Skipped
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.manifest import LoadedPack

__all__ = [
    "TYPE_CONFLICT",
    "EdgeIllegal",
    "LeftOut",
    "TypeCollision",
    "build_document",
    "counts",
    "hierarchy",
    "render",
    "type_chain",
]


#: The attribute the engine, and no rule, writes on a node that rules type as conflicting types.
TYPE_CONFLICT = "type_conflict"


class _Listed(HarnessError):
    """A failure found once per id or illegal end: ``problems`` holds one per id or illegal end, in
    message order, the first ``SHOWN`` of them."""

    def __init__(self, problems: Sequence[Problem]) -> None:
        super().__init__(problems[0].message, problems[0].detail)
        self.problems = tuple(problems)


class TypeCollision(_Listed):
    """Rules found types for one id that share no ancestor type."""

    code = ExitCode.TYPE_COLLISION


class EdgeIllegal(_Listed):
    """Edge ends whose types their kinds do not allow there, one problem per illegal end."""

    code = ExitCode.EDGE_ILLEGAL


#: How many collisions, or illegal edge ends, one map run reports; the last one reported counts
#: the rest.
SHOWN = 10


def _shown(problems: list[Problem]) -> list[Problem]:
    """The first ``SHOWN`` problems in message order, the last of them counting the rest."""
    shown = sorted(problems, key=lambda problem: problem.message)[:SHOWN]
    rest = len(problems) - SHOWN
    if rest > 0:
        last = shown[-1]
        shown[-1] = Problem(
            last.code,
            f"{last.message}; {rest} more {'is' if rest == 1 else 'are'} not listed",
            {**last.detail, "more": rest},
        )
    return shown


@dataclass(frozen=True, slots=True)
class LeftOut:
    """How many nodes and edges of an internal type the written map leaves out, and how many
    edges it leaves out because a node of conflicting types cannot carry them."""

    nodes: int = 0
    edges: int = 0
    unclear_edges: int = 0


def _merged_nodes(
    nodes: Sequence[FoundNode], types: Mapping[str, TypeInfo]
) -> tuple[dict[str, list[FoundNode]], dict[str, dict[str, Any]]]:
    """The found nodes grouped by id, and each group merged; raises ``TypeCollision`` naming every
    group whose types share no ancestor."""
    groups: dict[str, list[FoundNode]] = {}
    for found in nodes:
        groups.setdefault(found.id, []).append(found)
    merged: dict[str, dict[str, Any]] = {}
    collided: list[Problem] = []
    for node_id, records in groups.items():
        try:
            merged[node_id] = _merge_node(records, types)
        except TypeCollision as error:
            collided += error.problems
    if collided:
        raise TypeCollision(_shown(collided))
    return groups, merged


def _edge_ends(
    source: str, target: str, allowed: EdgeKind, group: Sequence[FoundEdge]
) -> tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...]:
    """Each end of one merged edge: its side, its id, the types its edges claim there and the types
    its kind allows there."""
    # An edge whose end names its type claims that type alone; one that names none claims the
    # kind's types there.
    starts = tuple(
        t for e in group for t in ((e.source_type,) if e.source_type else allowed.from_types)
    )
    named = tuple(
        t for e in group for t in ((e.target_type,) if e.target_type else allowed.to_types)
    )
    return (("from", source, starts, allowed.from_types), ("to", target, named, allowed.to_types))


def _boundary_illegal(
    key: tuple[str, str, str],
    at: str,
    end: str,
    kind_types: tuple[str, ...],
    entry: BoundaryEntry,
    allowed: EdgeKind,
    group: Sequence[FoundEdge],
) -> Problem:
    """The problem of an edge end whose kind allows no type on a chain with the type a boundary
    group lists the end as."""
    kind, source, target = key
    return _made_by(
        ExitCode.EDGE_ILLEGAL,
        f"the edge {kind} from {source} to {target} needs its {at} end to be "
        f"one of {', '.join(kind_types)}, and the boundary group "
        f"{entry.group} of {entry.pack} lists {end} as {entry.type}",
        {
            "kind": kind,
            "from": source,
            "to": target,
            "end": at,
            "group": entry.group,
        },
        group,
        f"the types the kind {kind} declares{_in(allowed)} at its {at} end "
        "do not allow "
        f"{entry.type}: either the rule reaches too wide, the group lists the "
        "name as the wrong type, or the kind is declared too narrow",
    )


def _end_node(
    end: str,
    merged: dict[str, dict[str, Any]],
    boundary: Boundary | None,
) -> None:
    """Add a node for an edge end no rule found: a boundary node when ``boundary`` lists it, else a
    referenced one."""
    if end not in merged and boundary and end in boundary:
        merged[end] = _listed(end, boundary[end])
    if end not in merged:
        merged[end] = {"id": end, "type": "", "state": "referenced", "locations": []}


def _claim_boundary(
    key: tuple[str, str, str],
    side: tuple[str, str, tuple[str, ...], tuple[str, ...]],
    entries: Sequence[BoundaryEntry],
    allowed: EdgeKind,
    group: Sequence[FoundEdge],
    types: Mapping[str, TypeInfo],
    claimed: dict[str, set[str]],
    illegal: list[Problem],
) -> None:
    """Claim for the end each boundary entry's type and the claimed types on a chain with it, and
    add a problem for each entry whose type no type the kind allows there shares a chain with."""
    at, end, ends, kind_types = side
    for entry in entries:
        chain = type_chain(types, entry.type)
        fits = {t for t in {*kind_types, *ends} if t in chain or entry.type in type_chain(types, t)}
        if not fits & set(kind_types):
            illegal.append(_boundary_illegal(key, at, end, kind_types, entry, allowed, group))
        claimed.setdefault(end, {entry.type}).update(fits & set(ends))


def _claim_ends(
    merged_edges: dict[tuple[str, str, str], list[FoundEdge]],
    merged: dict[str, dict[str, Any]],
    groups: Mapping[str, list[FoundNode]],
    boundary: Boundary | None,
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
) -> tuple[dict[str, set[tuple[str, str, str]]], dict[str, set[str]], list[Problem]]:
    """Add a node for each edge end no rule found, and return the rules that refer to each
    referenced end, the types claimed for each end, and the illegal boundary ends."""
    referring: dict[str, set[tuple[str, str, str]]] = {}
    claimed: dict[str, set[str]] = {}
    illegal: list[Problem] = []
    first: dict[str, tuple[str, str, str]] = {}
    for kind, source, target in sorted(merged_edges):
        allowed = edge_kinds[kind]
        group = merged_edges[(kind, source, target)]
        for at, end, ends, kind_types in _edge_ends(source, target, allowed, group):
            _end_node(end, merged, boundary)
            _claim_boundary(
                (kind, source, target),
                (at, end, ends, kind_types),
                boundary.get(end, ()) if boundary and end not in groups else (),
                allowed,
                group,
                types,
                claimed,
                illegal,
            )
            if merged[end]["state"] == "referenced":
                # A type of another id namespace than the end's own cannot be its type.
                space = end.partition("::")[0]
                claimed.setdefault(end, set()).update(
                    name for name in ends if namespace_of(types, name) == space
                )
                first.setdefault(end, (kind, source, target))
                referring.setdefault(end, set()).update(
                    (e.pack, e.rule, e.confidence) for e in merged_edges[(kind, source, target)]
                )
    for end in sorted(end for end, names in claimed.items() if not names):
        kind, source, target = first[end]
        illegal.append(
            _made_by(
                ExitCode.EDGE_ILLEGAL,
                f"the edge {kind} from {source} to {target} ends at {end}, whose id namespace "
                f"{end.partition('::')[0]} no type its edges claim there has",
                {"kind": kind, "from": source, "to": target, "end": end},
                merged_edges[first[end]],
                "an end's id begins with the id namespace of its type: write the end's template "
                "under a namespace of a type the kind allows there",
            )
        )
        del claimed[end]
    return referring, claimed, illegal


def _miss_marks(
    edges: Sequence[FoundEdge],
) -> dict[str, list[tuple[str, str, str, str, FoundEdge]]]:
    """The mark rows of each end an edge declared ``on_miss`` for, in edge order."""
    marks: dict[str, list[tuple[str, str, str, str, FoundEdge]]] = {}
    for edge in edges:
        if edge.on_miss:
            end = edge.source if edge.on_miss == "source" else edge.target
            mark = "boundary" if edge.into else edge.miss
            marks.setdefault(end, []).append((mark, edge.pack, edge.rule, edge.searched_for, edge))
    return marks


def _set_states(
    merged: dict[str, dict[str, Any]],
    marks: Mapping[str, Sequence[tuple[str, str, str, str, FoundEdge]]],
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
) -> None:
    """Mark each referenced node, and make each mapped node a rule found at runtime an unknown
    boundary."""
    for end, node in merged.items():
        if node["state"] == "referenced":
            _mark(node, marks.get(end, []), types, edge_kinds)
        elif node["state"] == "mapped" and _runtime(node):
            node["state"] = "unknown_boundary"


def _legend(
    written: Sequence[Mapping[str, Any]],
    ordered: Sequence[Mapping[str, Any]],
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
) -> dict[str, dict[str, str]]:
    """The description of each written edge kind and node type that has one, by section."""
    texts = {
        "edge_kinds": {str(e["kind"]): edge_kinds[e["kind"]].description for e in written},
        "node_types": {str(n["type"]): types[n["type"]].description for n in ordered},
    }
    return {
        section: dict(sorted(given.items()))
        for section, named in texts.items()
        if (given := {name: text for name, text in named.items() if text})
    }


def _add_header_kinds(
    document: dict[str, Any],
    written: Sequence[Mapping[str, Any]],
    ordered: Sequence[Mapping[str, Any]],
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
    supporting: Sequence[str],
    marked: Mapping[str, str],
) -> None:
    """Add the header entries that are present only when not empty: the grouping, realizing and
    cause kinds, the legend, the supporting paths and the marks."""
    grouping = sorted({str(edge["kind"]) for edge in written if edge_kinds[edge["kind"]].groups})
    realizing, realizing_to = (
        sorted({str(e["kind"]) for e in written if edge_kinds[e["kind"]].realizes == end})
        for end in ("from", "to")
    )
    if grouping:
        document["grouping_kinds"] = grouping
    legend = _legend(written, ordered, types, edge_kinds)
    if legend:
        document["legend"] = legend
    if realizing:
        document["realizing_kinds"] = realizing
    if realizing_to:
        document["realizing_to_kinds"] = realizing_to
    # A kind of cause both is one of cause to, whose from ends a change to the to end reaches too.
    for cause, declared in (
        ("from", ("from",)),
        ("to", ("to", "both")),
        ("both", ("both",)),
        ("none", ("none",)),
        ("touch", ("touch",)),
    ):
        causing = sorted(
            {str(e["kind"]) for e in written if edge_kinds[e["kind"]].cause in declared}
        )
        if causing:
            document[f"cause_{cause}_kinds"] = causing
    if supporting:
        document["supporting_paths"] = sorted(set(supporting))
    if marked:
        document["marks"] = marked


def build_document(
    nodes: Sequence[FoundNode],
    edges: Sequence[FoundEdge],
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
    packs: Sequence[LoadedPack],
    tool_version: str,
    settings: str,
    boundary: Boundary | None = None,
    skipped: list[Skipped] | None = None,
    supporting: Sequence[str] = (),
    attributes: Mapping[str, Attribute] | None = None,
) -> tuple[dict[str, Any], LeftOut]:
    """The map document, and what it leaves out.

    Nodes merge on id and the most specific type found wins. Types on different branches of one
    ancestor give the nearest type every one descends from, and ``_merge_node`` names each
    candidate in the attribute ``type_conflict``; an edge an end of such a node cannot carry as
    that type is left out, and ``LeftOut`` counts it. Types that share no ancestor raise
    ``TypeCollision``. An attribute whose contributions
    differ is written as ``{"differs": [...]}``. Edges merge on kind, from and to, and an end no
    rule found becomes a referenced node, of the deepest type its edges claim that is not
    internal, an edge's named ``target_type`` among them; an end written ``{declared: <type>}``
    claims that type alone. A type with ``own_name`` gives way there to the type it names, as
    ``_name_own`` says. An end no rule found that an edge declared ``on_miss`` for is
    unresolved instead, with the first such edge's rule, by pack and rule, in its detail, and the
    types that edge's end tried, in order. An end that lists none tried its one declared type,
    else its kind's types at that end. An end with candidate ids lands on the first a rule
    found, else on the first. An end no rule found whose id ``boundary`` lists, a member of a
    listed name and a name a found node gives among them, is instead a
    boundary node, one provenance row per listing group, of the deepest type the groups' types and
    its edges' claimed types that share a chain with them agree on, as for a referenced end; an
    edge whose kind has no type on a chain with a group's type at that end raises ``EdgeIllegal``.
    Then each mapped node whose ancestry reaches such a node with a classification is classified,
    as ``_classify`` says, and its rows join ``skipped``.

    An end no rule found takes the strongest mark its edges and its type give, whatever the rule
    and file order: an edge whose end has ``boundary``, or a type at or below a boundary type,
    makes it boundary, which beats ``on_miss: unresolved``, which beats ``on_miss:
    unknown_boundary``; an end with no mark stays referenced. The detail of an unresolved or
    unknown boundary end names the first edge of that mark, by pack, rule and name searched for.
    An end that reads boundary by an edge's ``boundary`` also gets that edge's into edge, to the
    into node, which reads boundary by its type. A node a rule found is mapped, except one whose
    ``resolution`` attribute is runtime, which is an unknown boundary. Locations and provenance
    de-duplicate and sort. Then a node whose type is internal, or lies below an internal type, is
    left out with every edge that has an end on it, and with an end no rule found that no edge
    left names; ``LeftOut`` counts each. Last, each declared
    ``attributes`` entry that spreads reaches members through grouping edges and the kinds it lists
    in ``spreads_along``, as ``_spread`` says, and the header ``marks`` names the mark of each
    declared attribute a written node holds.
    """
    groups, merged = _merged_nodes(nodes, types)
    boundary = boundary.given(merged) if boundary else None
    edges = [_landed(edge, merged) for edge in edges]
    unclear = {
        (e.kind, e.source, e.target) for e in edges if not _carried(e, merged, edge_kinds, types)
    }
    edges = [e for e in edges if (e.kind, e.source, e.target) not in unclear]

    merged_edges: dict[tuple[str, str, str], list[FoundEdge]] = {}
    for edge in edges:
        merged_edges.setdefault((edge.kind, edge.source, edge.target), []).append(edge)
    referring, claimed, illegal = _claim_ends(
        merged_edges, merged, groups, boundary, types, edge_kinds
    )
    for end, names in claimed.items():
        merged[end]["type"] = _referenced_type(names, types)
    _name_own(claimed, merged, groups, types, edges)
    for end, rules in referring.items():
        merged[end]["provenance"] = [
            {"pack": pack, "rule": rule, "confidence": confidence, "sets": ["id"]}
            for pack, rule, confidence in sorted(rules)
        ]
    if boundary:
        rows = _classify(merged, merged_edges, boundary, types)
        if skipped is not None:
            skipped.extend(rows)
    marks = _miss_marks(edges)
    found_ids = set(groups)
    _enter(marks, merged, merged_edges, found_ids)
    _set_states(merged, marks, types, edge_kinds)
    ordered = [merged[node_id] for node_id in sorted(merged)]
    illegal += [
        problem
        for key, group in sorted(merged_edges.items())
        for problem in _illegal_ends(key, group, merged, edge_kinds, types, found_ids)
    ]
    if illegal:
        raise EdgeIllegal(_shown(illegal))
    written = [_edge(key, group) for key, group in sorted(merged_edges.items())]
    hidden = {node["id"] for node in ordered if _internal(types, node["type"])}
    kept = [edge for edge in written if edge["from"] not in hidden and edge["to"] not in hidden]
    # An end no rule found is in the map because an edge names it, so it goes with its last edge.
    held = found_ids | {end for edge in kept for end in (edge["from"], edge["to"])}
    hidden |= {node["id"] for node in ordered if node["id"] not in held}
    left_out = LeftOut(
        nodes=len(hidden), edges=len(written) - len(kept), unclear_edges=len(unclear)
    )
    ordered = [node for node in ordered if node["id"] not in hidden]
    written = kept
    declared = attributes or {}
    for name in sorted(n for n, attribute in declared.items() if attribute.spreads):
        _spread(name, declared[name], ordered, written, edge_kinds)
    in_use = {name for node in ordered for name in node.get("attributes", {})}
    marked = {name: a.mark for name, a in sorted(declared.items()) if a.mark and name in in_use}
    document = {
        "periplus_map_version": 0,
        "generated_by": f"periplus {tool_version}",
        "packs": sorted(
            ({"pack": p.name.pack, "version": p.name.version} for p in packs),
            key=lambda entry: entry["pack"],
        ),
        "settings": settings,
        "roots": ["."],
        "type_hierarchy": hierarchy(
            {str(node["type"]) for node in ordered}, lambda name: types[name].parent
        ),
        "counts": counts(ordered, written),
        "nodes": ordered,
        "edges": written,
    }
    _add_header_kinds(document, written, ordered, types, edge_kinds, supporting, marked)
    return document, left_out


#: The confidences a provenance row may hold, strongest first.
_STRENGTH = ("declared", "inferred", "mentioned")


def _spread_members(
    attribute: Attribute,
    edges: Sequence[Mapping[str, Any]],
    edge_kinds: Mapping[str, EdgeKind],
) -> dict[str, list[tuple[str, str]]]:
    """Each container's members, with the strongest confidence of the edge that reaches each."""
    toward = dict(attribute.along)
    members: dict[str, list[tuple[str, str]]] = {}
    for edge in edges:
        end = "from" if edge_kinds[edge["kind"]].groups else toward.get(edge["kind"])
        if end:
            sure = _strongest(row["confidence"] for row in edge["provenance"])
            other = "to" if end == "from" else "from"
            members.setdefault(edge[other], []).append((edge[end], sure))
    return members


def _spread_holders(
    name: str, nodes: Sequence[dict[str, Any]]
) -> dict[str, tuple[frozenset[tuple[str, int, str]], str]]:
    """The nodes that hold ``name`` themselves, each with its entries and its rows' strongest."""
    level: dict[str, tuple[frozenset[tuple[str, int, str]], str]] = {}
    for node in nodes:
        if name in node.get("attributes", {}):
            rows = (r["confidence"] for r in node["provenance"] if name in r.get("sets", ()))
            level[node["id"]] = (_holder_entries(node, name), _strongest(rows))
    return level


def _spread_step(
    level: Mapping[str, tuple[frozenset[tuple[str, int, str]], str]],
    members: Mapping[str, list[tuple[str, str]]],
    held: set[str],
) -> dict[str, tuple[frozenset[tuple[str, int, str]], str]]:
    """The next level: each member not yet held, with its containers' entries and the weakest."""
    arrivals: dict[str, list[tuple[frozenset[tuple[str, int, str]], str]]] = {}
    for container in sorted(level):
        entries, sure = level[container]
        for member, edge_sure in members.get(container, ()):
            if member not in held:
                arrivals.setdefault(member, []).append((entries, _weakest((sure, edge_sure))))
    return {
        member: (frozenset().union(*(e for e, _ in came)), _weakest(c for _, c in came))
        for member, came in arrivals.items()
    }


def _spread(
    name: str,
    attribute: Attribute,
    nodes: Sequence[dict[str, Any]],
    edges: Sequence[Mapping[str, Any]],
    edge_kinds: Mapping[str, EdgeKind],
) -> None:
    """Write the attribute ``name`` on each member of a container that holds it, through grouping
    edges from their to end to their from end and through each kind the declaration's ``along``
    lists toward the end it names, transitively, with a provenance row of the declaring pack and
    the rule ``spread.<name>``.

    A node that holds a value of its own keeps it. Otherwise the nearest holders decide: one value
    when they agree, else ``differs`` with each holder's value at its first location, or each entry
    of a holder's own ``differs``. The row's confidence is the weakest along the way: the setting
    rows and each grouping edge, a node's rows and an edge's rows each counted at their strongest,
    and the weakest of several nearest holders.
    """
    members = _spread_members(attribute, edges, edge_kinds)
    by_id = {node["id"]: node for node in nodes}
    level = _spread_holders(name, nodes)
    held = set(level)
    while level:
        level = _spread_step(level, members, held)
        held.update(level)
        for member, (entries, sure) in sorted(level.items()):
            node = by_id[member]
            node.setdefault("attributes", {})[name] = _spread_value(entries)
            node["provenance"].append(
                {
                    "pack": attribute.pack,
                    "rule": f"spread.{name}",
                    "confidence": sure,
                    "sets": [name],
                }
            )


def _strongest(confidences: Iterable[str]) -> str:
    return min(confidences, key=_STRENGTH.index)


def _weakest(confidences: Iterable[str]) -> str:
    return max(confidences, key=_STRENGTH.index)


def _holder_entries(node: Mapping[str, Any], name: str) -> frozenset[tuple[str, int, str]]:
    """The holder's value of ``name`` as differs entries: file, line and the value as JSON."""
    value = node["attributes"][name]
    if isinstance(value, dict) and set(value) == {"differs"}:
        rows = [(e["file"], e["line"], e["value"]) for e in value["differs"]]
    else:
        rows = [(node["locations"][0]["file"], node["locations"][0]["line"], value)]
    return frozenset((f, n, json.dumps(v, sort_keys=True)) for f, n, v in rows)


def _spread_value(entries: frozenset[tuple[str, int, str]]) -> Any:
    """One value when the entries agree; otherwise each entry, sorted, as ``differs``."""
    if len({value for _, _, value in entries}) == 1:
        return json.loads(next(iter(entries))[2])
    return {
        "differs": [{"file": f, "line": n, "value": json.loads(v)} for f, n, v in sorted(entries)]
    }


def counts(
    nodes: Sequence[Mapping[str, Any]], edges: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The document's ``counts`` for these nodes and edges."""
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "edges_by_kind": dict(sorted(Counter(str(edge["kind"]) for edge in edges).items())),
        "nodes_by_state": dict(sorted(Counter(str(n["state"]) for n in nodes).items())),
        "nodes_by_type": dict(sorted(Counter(str(node["type"]) for node in nodes).items())),
    }


def _landed(edge: FoundEdge, merged: Mapping[str, Any]) -> FoundEdge:
    """The edge with its composed end on the first candidate id a rule found, else the one at
    ``miss_at``."""
    if not edge.candidates:
        return edge
    chosen = next((c for c in edge.candidates if c in merged), edge.candidates[edge.miss_at])
    # A composed end that is the from end names its type in source_type.
    return replace(edge, source=chosen) if edge.source_type else replace(edge, target=chosen)


#: The marks an end no rule found may take, strongest first.
_RANK = ("boundary", "unresolved", "unknown_boundary")


def _mark(
    node: dict[str, Any],
    rows: Sequence[tuple[str, str, str, str, FoundEdge]],
    types: Mapping[str, TypeInfo],
    edge_kinds: Mapping[str, EdgeKind],
) -> None:
    """Give the referenced node the strongest mark its type or its edges' rows give, and an
    unresolved or unknown boundary node the detail of its first row of that mark."""
    marked = [row for row in rows if row[0]]
    if _boundary_type(types, node["type"]):
        node["state"] = "boundary"
    if not marked or node["state"] == "boundary":
        return
    state = min((row[0] for row in marked), key=_RANK.index)
    node["state"] = state
    if state == "boundary":
        return
    _, pack, rule, _, edge = min((row for row in marked if row[0] == state), key=lambda r: r[:4])
    allowed = edge_kinds[edge.kind]
    if edge.on_miss == "source":
        declared, kind_types = edge.source_type, allowed.from_types
    else:
        declared, kind_types = edge.target_type, allowed.to_types
    node["unresolved_detail"] = {
        "rule": f"{pack}/{rule}",
        "searched_for": edge.searched_for,
        "found": "no mapped node of this name",
        "types_tried": list(edge.types_tried or ((declared,) if declared else kind_types)),
    }


def _enter(
    marks: Mapping[str, Sequence[tuple[str, str, str, str, FoundEdge]]],
    merged: dict[str, dict[str, Any]],
    merged_edges: dict[tuple[str, str, str], list[FoundEdge]],
    found: set[str],
) -> None:
    """Draw each into edge of an end no rule found that an edge's ``boundary`` marks, and the
    into node each reaches, with the rule in its provenance."""
    for end in sorted(marks):
        for _, _, _, _, edge in marks[end] if end not in found else ():
            if edge.into is None:
                continue
            into, kind, carrier = edge.into
            merged_edges.setdefault((carrier, end, into), []).append(
                FoundEdge(
                    carrier, end, into, edge.file, edge.line, edge.pack, edge.rule, edge.confidence
                )
            )
            node = merged.setdefault(
                into,
                {
                    "id": into,
                    "type": kind,
                    "state": "referenced",
                    "locations": [],
                    "provenance": [],
                },
            )
            if node["state"] == "referenced":
                rows = {(p["pack"], p["rule"], p["confidence"]) for p in node["provenance"]}
                rows.add((edge.pack, edge.rule, edge.confidence))
                node["provenance"] = [
                    {"pack": p, "rule": r, "confidence": c, "sets": ["id"]}
                    for p, r, c in sorted(rows)
                ]


def _runtime(node: Mapping[str, Any]) -> bool:
    """Whether a rule marked the found node's target as built at run time."""
    return bool(node.get("attributes", {}).get("resolution") == "runtime")


def _listed(node_id: str, entries: Sequence[BoundaryEntry]) -> dict[str, Any]:
    """The node the boundary groups listing a name draw for it once an edge reached it."""
    return {
        "id": node_id,
        "type": entries[0].type,
        "state": "boundary",
        "locations": [],
        "provenance": [
            {
                "pack": pack,
                "rule": f"boundary.{group}",
                "confidence": "declared",
                "sets": ["id", "type"],
            }
            for pack, group in sorted({(e.pack, e.group) for e in entries})
        ],
    }


def _walk_ancestry(
    start: str,
    entry: BoundaryEntry,
    sources: Mapping[tuple[str, str], set[str]],
    merged: Mapping[str, Mapping[str, Any]],
    reached: dict[str, set[tuple[str, BoundaryEntry]]],
) -> None:
    """Add the listing to each mapped node its ancestry edges reach backwards from the start,
    through mapped nodes only."""
    seen, pending = {start}, [start]
    while pending:
        current = pending.pop(0)
        below = {s for kind in entry.ancestry for s in sources.get((kind, current), ())}
        for node_id in sorted(below):
            if node_id not in seen and merged[node_id]["state"] == "mapped":
                seen.add(node_id)
                reached.setdefault(node_id, set()).add((start, entry))
                pending.append(node_id)


def _reached(
    merged: Mapping[str, Mapping[str, Any]],
    merged_edges: Mapping[tuple[str, str, str], Sequence[FoundEdge]],
    boundary: Boundary,
) -> dict[str, set[tuple[str, BoundaryEntry]]]:
    """Each mapped node a classifying listing of a boundary node reaches, with those listings."""
    sources: dict[tuple[str, str], set[str]] = {}
    for kind, source, target in merged_edges:
        sources.setdefault((kind, target), set()).add(source)
    reached: dict[str, set[tuple[str, BoundaryEntry]]] = {}
    for start in sorted(boundary):
        if start not in merged or merged[start]["state"] != "boundary":
            continue
        for entry in boundary[start]:
            if not entry.classifies:
                continue
            _walk_ancestry(start, entry, sources, merged, reached)
    return reached


def _classify_node(
    node_id: str,
    node: dict[str, Any],
    reaching: set[tuple[str, BoundaryEntry]],
    types: Mapping[str, TypeInfo],
) -> Skipped | None:
    """Classify one reached node, or return its skipped row when its classifications do not lie
    on one chain."""
    starts = sorted(reaching, key=lambda s: (s[0], s[1].pack, s[1].group))
    deepest = max(starts, key=lambda s: len(type_chain(types, str(s[1].classifies))))
    target = str(deepest[1].classifies)
    chain = type_chain(types, target)
    off = [s for s in starts if s[1].classifies not in chain]
    conflict = node.get("attributes", {}).get(TYPE_CONFLICT)
    if conflict is not None:
        held = type_chain(types, node["type"])
        node["attributes"][TYPE_CONFLICT] = sorted(
            {
                *conflict,
                *(
                    f"{e.classifies} by {e.pack}/boundary.{e.group}"
                    for _, e in starts
                    if e.classifies not in held
                ),
            }
        )
    elif off or node["type"] not in chain and target not in type_chain(types, node["type"]):
        start, entry = off[0] if off else deepest
        reason = (
            f"{node_id}: classification {entry.classifies} from {start} "
            f"does not descend from {target if off else node['type']}"
        )
        place = node["locations"][0]
        return (place["file"], place["line"], f"boundary.{entry.group}", reason)
    elif node["type"] in chain:
        node["type"] = target
    node["provenance"] += [
        {"pack": pack, "rule": f"boundary.{group}", "confidence": "inferred", "sets": ["type"]}
        for pack, group in sorted({(e.pack, e.group) for _, e in starts})
    ]
    return None


def _classify(
    merged: dict[str, dict[str, Any]],
    merged_edges: Mapping[tuple[str, str, str], Sequence[FoundEdge]],
    boundary: Boundary,
    types: Mapping[str, TypeInfo],
) -> list[Skipped]:
    """Classify each mapped node whose ancestry reaches a listed boundary node that classifies.

    From each such boundary node the walk follows each listing's ancestry edges backwards, through
    mapped nodes only. A node reached takes the deepest classification that reaches it when its
    type is on that one's chain, and keeps a type equal to or below it; either way it gains an
    inferred provenance row per listing group. A node whose type, or whose classifications, do not
    lie on one chain keeps its type and gives one skipped row.
    """
    reached = _reached(merged, merged_edges, boundary)
    rows: list[Skipped] = []
    for node_id in sorted(reached):
        row = _classify_node(node_id, merged[node_id], reached[node_id], types)
        if row is not None:
            rows.append(row)
    return rows


def type_chain(types: Mapping[str, TypeInfo], name: str) -> list[str]:
    """The type and its ancestors, nearest first."""
    chain: list[str] = []
    while name in types and name not in chain:
        chain.append(name)
        parent = types[name].parent
        if parent is None:
            break
        name = parent
    return chain or [name]


def _internal(types: Mapping[str, TypeInfo], name: str) -> bool:
    """Whether the type is internal, or lies below an internal type."""
    return any(types[t].internal for t in type_chain(types, name) if t in types)


def _boundary_type(types: Mapping[str, TypeInfo], name: str) -> bool:
    """Whether the type is declared boundary, or lies below a boundary type."""
    return any(types[t].boundary for t in type_chain(types, name) if t in types)


def _referenced_type(names: set[str], types: Mapping[str, TypeInfo]) -> str:
    """The deepest of the types the edges claim when one chain holds them all, else the nearest
    parent they share, else the first.

    Either way a type not internal and not below an internal type wins, when one is claimed, so
    an end a written type also claims stays in the map.
    """
    hidden = {name for name in names if _internal(types, name)}
    deepest = max(sorted(names), key=lambda name: len(type_chain(types, name)))
    if all(name in type_chain(types, deepest) for name in names):
        return max(sorted(names - hidden) or [deepest], key=lambda n: len(type_chain(types, n)))
    shown = sorted(names - hidden) or sorted(names)
    chains = [type_chain(types, name) for name in shown]
    shared = (t for t in chains[0] if t in types and all(t in chain for chain in chains))
    return next(shared, shown[0])


def _name_own(
    ends: Iterable[str],
    merged: Mapping[str, dict[str, Any]],
    groups: Mapping[str, Sequence[FoundNode]],
    types: Mapping[str, TypeInfo],
    edges: Sequence[FoundEdge],
) -> None:
    """Give each referenced end of a type with ``own_name`` that starts as one of the project's own
    names does the type the declaration names: cut at the first separator, its name starts as that
    of a node a rule found, of the type ``own_name`` reads. Not when a node the ``along`` edges
    lead to from that one holds the rest of the name: the end is a name taken over from it."""

    owners = {name: info.own_name for name, info in types.items() if info.own_name}
    chains = {i: type_chain(types, merged[i]["type"]) for i in groups} if owners else {}
    firsts = {
        name: {_first_part(i, separator) for i, chain in chains.items() if of in chain}
        for name, (of, separator, _) in owners.items()
    }
    above: dict[str, dict[str, set[str]]] = {name: {} for name in owners}
    for name, leads in above.items():
        for edge in edges:
            if edge.kind in types[name].own_name_along:
                source, target = (i.partition("::")[2] for i in (edge.source, edge.target))
                leads.setdefault(source, set()).add(target)
    for end in ends:
        node = merged[end]
        if node["state"] == "referenced" and node["type"] in owners:
            _, separator, given = owners[node["type"]]
            if _first_part(end, separator) in firsts[node["type"]] and not _taken_over(
                end, separator, above[node["type"]], groups
            ):
                node["type"] = given


def _taken_over(
    end: str, separator: str, above: Mapping[str, set[str]], found: Container[str]
) -> bool:
    """Whether a name that ``above`` leads to, in any number of steps from the first part of the
    end's own, holds the rest of it: a rule found ``<that name><separator><rest>``."""
    space, _, name = end.partition("::")
    first, _, rest = name.partition(separator)
    seen = {first}
    waiting = [first]
    while waiting:
        for other in above.get(waiting.pop(), ()):
            if f"{space}::{other}{separator}{rest}" in found:
                return True
            if other not in seen:
                seen.add(other)
                waiting.append(other)
    return False


def _first_part(node_id: str, separator: str) -> str:
    """The id's name up to the first separator."""
    return node_id.partition("::")[2].partition(separator)[0]


def _carried(
    edge: FoundEdge,
    merged: Mapping[str, Mapping[str, Any]],
    edge_kinds: Mapping[str, EdgeKind],
    types: Mapping[str, TypeInfo],
) -> bool:
    """Whether each end of the edge that is a node of conflicting types may take the edge."""
    allowed = edge_kinds[edge.kind]
    return all(
        set(kinds) & set(type_chain(types, merged[end]["type"]))
        for end, kinds in ((edge.source, allowed.from_types), (edge.target, allowed.to_types))
        if TYPE_CONFLICT in merged.get(end, {}).get("attributes", {})
    )


def _merge_node(group: Sequence[FoundNode], types: Mapping[str, TypeInfo]) -> dict[str, Any]:
    """The node the records of one id make. A record that only writes attributes adds them and
    its row, which sets only them; it adds no type and no location."""
    attributed, group = group, [node for node in group if not node.attribute_only]
    found = sorted({node.type for node in group})
    deepest = max(found, key=lambda name: len(type_chain(types, name)))
    conflict: list[str] = []
    if any(name not in type_chain(types, deepest) for name in found):
        # A type found that is an ancestor of another found type is on that one's chain.
        leaves = [n for n in found if not any(n in type_chain(types, m)[1:] for m in found)]
        shared = [
            t for t in type_chain(types, deepest) if all(t in type_chain(types, n) for n in leaves)
        ]
        if not shared:
            problem = _made_by(
                ExitCode.TYPE_COLLISION,
                f"{group[0].id} was found as {', '.join(found)}, which do not lie on one type "
                "chain",
                {"id": group[0].id, "types": ", ".join(found)},
                group,
                "two things share one id: either a rule's id reaches too wide, or the types "
                "need one parent",
            )
            raise TypeCollision([problem])
        deepest = shared[0]
        conflict = sorted(
            {
                f"{n.type} by {n.pack}/{n.rule}"
                for n in group
                if n.type not in type_chain(types, deepest)
            }
        )
    values: dict[str, list[tuple[tuple[str, int, str, str], Any]]] = {}
    named: dict[tuple[str, str, str], set[str]] = {}
    minted = {(node.pack, node.rule, node.confidence) for node in group}
    for node in attributed:
        sets = named.setdefault((node.pack, node.rule, node.confidence), set())
        for name, value, line in node.attributes:
            values.setdefault(name, []).append(((node.file, line, node.pack, node.rule), value))
            sets.add(name)
    result: dict[str, Any] = {
        "id": group[0].id,
        "type": deepest,
        "state": "mapped",
        "locations": [
            {"file": f, "line": n} for f, n in sorted({(node.file, node.line) for node in group})
        ],
        "provenance": [
            {
                "pack": p,
                "rule": r,
                "confidence": c,
                "sets": [*(("id", "type") if (p, r, c) in minted else ()), *sorted(names)],
            }
            for (p, r, c), names in sorted(named.items())
        ],
    }
    attributes = {name: _attribute(contributions) for name, contributions in values.items()}
    if conflict:
        attributes[TYPE_CONFLICT] = conflict
    if attributes:
        result["attributes"] = dict(sorted(attributes.items()))
    return result


def _attribute(contributions: Iterable[tuple[tuple[str, int, str, str], Any]]) -> Any:
    """The value when every contribution agrees; otherwise every contribution, none winning, in
    file, line, pack, rule and value order, one entry per place and value."""
    ordered = sorted(contributions, key=lambda item: (item[0], json.dumps(item[1], sort_keys=True)))
    if len({json.dumps(value, sort_keys=True) for _, value in ordered}) == 1:
        return ordered[0][1]
    entries: list[dict[str, Any]] = []
    for (f, n, _, _), value in ordered:
        entry = {"file": f, "line": n, "value": value}
        if entry not in entries:
            entries.append(entry)
    return {"differs": entries}


def _illegal_ends(
    key: tuple[str, str, str],
    group: Sequence[FoundEdge],
    merged: Mapping[str, Mapping[str, Any]],
    edge_kinds: Mapping[str, EdgeKind],
    types: Mapping[str, TypeInfo],
    found: set[str],
) -> list[Problem]:
    """One problem per end a rule found whose type the edge's kind does not allow there."""
    kind, source, target = key
    problems: list[Problem] = []
    for at, end, allowed in (
        ("from", source, edge_kinds[kind].from_types),
        ("to", target, edge_kinds[kind].to_types),
    ):
        found_type = merged[end]["type"]
        if end in found and not set(allowed) & set(type_chain(types, found_type)):
            problems.append(
                _made_by(
                    ExitCode.EDGE_ILLEGAL,
                    f"the edge {kind} from {source} to {target} needs {end} to be one of "
                    f"{', '.join(allowed)}, and it is {found_type}",
                    {"kind": kind, "from": source, "to": target, "end": at},
                    group,
                    f"the types the kind {kind} declares{_in(edge_kinds[kind])} at its {at} "
                    "end do not allow "
                    f"{found_type}: either the rule reaches too wide, or the kind is declared "
                    "too narrow",
                )
            )
    return problems


def _in(kind: EdgeKind) -> str:
    """``" in <pack>"``, naming the pack that declared the kind first; ``""`` when none is
    recorded."""
    return f" in {kind.pack}" if kind.pack else ""


def _made_by(
    code: ExitCode,
    stated: str,
    detail: Mapping[str, Any],
    group: Sequence[FoundEdge] | Sequence[FoundNode],
    hint: str,
) -> Problem:
    """The problem of one illegal edge or one collision: what is wrong, each rule that made it at
    its first place, then the hint; the detail lists every place by pack, rule, file and line."""
    places = sorted({(e.pack, e.rule, e.file, e.line) for e in group})
    first: dict[tuple[str, str], str] = {}
    for pack, rule, file, line in places:
        first.setdefault((pack, rule), f"{pack}/{rule} at {file}:{line}")
    return Problem(
        code,
        f"{stated}; made by {', '.join(first.values())}; {hint}",
        {
            **detail,
            "made_by": [{"pack": p, "rule": r, "file": f, "line": n} for p, r, f, n in places],
            "hint": hint,
        },
    )


def _edge(key: tuple[str, str, str], group: Sequence[FoundEdge]) -> dict[str, Any]:
    kind, source, target = key
    places = sorted({(edge.file, edge.line) for edge in group})
    values: dict[str, list[tuple[tuple[str, int, str, str], Any]]] = {}
    sets: dict[tuple[str, str, str], set[str]] = {}
    for e in group:
        row = sets.setdefault((e.pack, e.rule, e.confidence), set())
        for name, value in e.attributes:
            values.setdefault(name, []).append(((e.file, e.line, e.pack, e.rule), value))
            row.add(name)
    written: dict[str, Any] = {
        "kind": kind,
        "from": source,
        "to": target,
        "occurrences": len(places),
        "locations": [{"file": f, "line": n} for f, n in places],
        "provenance": [
            {"pack": p, "rule": r, "confidence": c, **({"sets": sorted(names)} if names else {})}
            for (p, r, c), names in sorted(sets.items())
        ],
    }
    if values:
        written["attributes"] = {name: _attribute(values[name]) for name in sorted(values)}
    return written


def hierarchy(
    used: set[str], parent_of: Callable[[str], str | None]
) -> list[dict[str, str | None]]:
    """The used types and every ancestor of them, each with its parent, sorted by type."""
    closure: set[str] = set()
    pending = sorted(used)
    while pending:
        name = pending.pop()
        if name not in closure:
            closure.add(name)
            parent = parent_of(name)
            if parent is not None:
                pending.append(parent)
    return [{"type": name, "parent": parent_of(name)} for name in sorted(closure)]


def render(document: Mapping[str, object]) -> str:
    """The canonical text: sorted keys, ASCII, no indentation, one trailing LF, and one member per
    line at the top two levels, so each node, edge or cover row is one line."""

    def compact(value: object) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    def member(value: object) -> str:
        if isinstance(value, Mapping) and value:
            rows = [f"{compact(key)}:{compact(value[key])}" for key in sorted(value)]
            return "{\n" + ",\n".join(rows) + "\n}"
        if isinstance(value, (list, tuple)) and value:
            return "[\n" + ",\n".join(compact(item) for item in value) + "\n]"
        return compact(value)

    if not document:
        return "{}\n"
    rows = [f"{compact(key)}:{member(document[key])}" for key in sorted(document)]
    return "{\n" + ",\n".join(rows) + "\n}\n"
