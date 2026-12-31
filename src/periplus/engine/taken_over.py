"""An edge end that names a thing by one that takes it over, as a class does a parent's member."""

from __future__ import annotations

from collections.abc import Container, Iterable, Mapping, Sequence
from dataclasses import replace

from periplus.engine.packload import TypeInfo
from periplus.engine.rules import FoundEdge

__all__ = ["ends_taken_over"]

#: What a walk up from one holder found: no such name, or two by one kind, which says neither.
_NONE, _SEVERAL = "", "\0"


def ends_taken_over(
    edges: Sequence[FoundEdge],
    leading: Iterable[FoundEdge],
    found: Container[str],
    types: Mapping[str, TypeInfo],
) -> list[FoundEdge]:
    """``edges``, with each end that no id of ``found`` is moved to the thing it is taken over
    from: when the end's type has ``own_name`` with ``along``, those kinds of ``leading`` run from
    what its name starts as to a holder of the rest. The kinds are tried in the order listed, each
    holder's own line to its end before the next kind; two holders by one kind leave the end as it
    is."""
    rules = {
        info.id_namespace: (info.own_name[1], info.own_name_along)
        for info in types.values()
        if info.own_name and info.own_name_along and info.id_namespace
    }
    if not rules:
        return list(edges)
    kinds = {kind for _, along in rules.values() for kind in along}
    up: dict[tuple[str, str], set[str]] = {}
    for edge in leading:
        if edge.kind in kinds:
            source, target = (i.partition("::")[2] for i in (edge.source, edge.target))
            up.setdefault((source, edge.kind), set()).add(target)

    def holder(end: str) -> str:
        space, _, name = end.partition("::")
        if space not in rules or end in found:
            return _NONE
        separator, along = rules[space]
        first, _, rest = name.partition(separator)
        return _held(first, f"{separator}{rest}", space, along, up, found, {first}) if rest else ""

    moved = []
    for edge in edges:
        # The first candidate a rule found is where the end lands; none of them is then missed.
        targets = edge.candidates or (edge.target,)
        if edge.on_miss != "source" and not any(t in found for t in targets):
            over = next((h for t in targets if (h := holder(t)) not in (_NONE, _SEVERAL)), "")
            if over:
                edge = replace(edge, target=over, candidates=(), target_type="")
        if edge.source not in found and (over := holder(edge.source)) not in (_NONE, _SEVERAL):
            edge = replace(edge, source=over, source_type="")
        moved.append(edge)
    return moved


def _held(
    name: str,
    rest: str,
    space: str,
    along: Sequence[str],
    up: Mapping[tuple[str, str], set[str]],
    found: Container[str],
    seen: set[str],
) -> str:
    """The id that holds ``rest`` in the nearest thing ``name`` takes names over from."""
    for kind in along:
        held = set()
        for other in sorted(up.get((name, kind), ())):
            if other in seen:
                continue
            its = f"{space}::{other}{rest}"
            held.add(
                its if its in found else _held(other, rest, space, along, up, found, {*seen, other})
            )
        held.discard(_NONE)
        if held:
            return held.pop() if len(held) == 1 else _SEVERAL
    return _NONE
