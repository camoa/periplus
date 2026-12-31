"""What the map writes in place of what the rules found: ids that name no line or column, and no
value beside a name a rutter's ``withheld_words`` say is not for the map.

The rules join by the ids they build, so both changes come after the last rule, to every id, edge
end and text attribute alike.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from periplus.engine.packload import Attribute, PlaceInId, RuleSet, TypeInfo
from periplus.engine.rules import FoundEdge, FoundNode

__all__ = ["without_copied_values", "written"]

#: What stands for a value the map does not hold.
HIDDEN = "…"

_NUMBER = re.compile(r"\d+")
#: Where a name may end inside a longer one.
_BREAK = re.compile(r"\W")
#: A user and password in a web address.
_LOGIN = re.compile(r"(://)[^/\s'\"@:]*:[^/\s'\"@]+@")


def without_copied_values(
    nodes: Sequence[FoundNode], attributes: Mapping[str, Attribute], words: Sequence[str]
) -> list[FoundNode]:
    """The nodes, each ``copies_value`` attribute left out where the node's name holds a word."""
    copied = {name for name, attribute in attributes.items() if attribute.copies_value}
    named = re.compile("|".join(words), re.IGNORECASE)
    kept = []
    for node in nodes:
        if any(name in copied for name, _, _ in node.attributes) and named.search(
            node.id.partition("::")[2]
        ):
            held = tuple(a for a in node.attributes if a[0] not in copied)
            node = replace(node, attributes=held)
        kept.append(node)
    return kept


def _hider(words: Sequence[str]) -> Callable[[str], str]:
    """The text with the quoted text right after a name that holds a word, and a login in a web
    address, written ``HIDDEN``."""
    if not words:
        return lambda text: text
    beside = re.compile(
        rf"((?:{'|'.join(words)})[\w-]*['\"`]?\s*(?:\]\s*)?(?:=>|={{1,3}}|:=|:|,|\()\s*)"
        r"(['\"`])(?:\\.|(?!\2).)+\2",
        re.IGNORECASE | re.DOTALL,
    )
    return lambda text: _LOGIN.sub(rf"\1{HIDDEN}@", beside.sub(rf"\1\2{HIDDEN}\2", text))


def _places(
    nodes: Sequence[FoundNode], edges: Sequence[FoundEdge], spaces: set[str]
) -> dict[str, tuple[str, int]]:
    """Where each id of the namespaces is first found: a node's own place, else its first edge's."""
    found: dict[str, tuple[str, int]] = {}
    ended: dict[str, tuple[str, int]] = {}
    for node in nodes:
        if node.id.partition("::")[0] in spaces and not node.attribute_only:
            place = (node.file, node.line)
            found[node.id] = min(found.get(node.id, place), place)
    for edge in edges:
        for end in (edge.source, edge.target, *edge.candidates):
            if end.partition("::")[0] in spaces:
                place = (edge.file, edge.line)
                ended[end] = min(ended.get(end, place), place)
    return {**ended, **found}


class _Stable:
    """The name each thing takes in place of one that states its place."""

    def __init__(
        self,
        nodes: Sequence[FoundNode],
        edges: Sequence[FoundEdge],
        types: Mapping[str, TypeInfo],
    ) -> None:
        stated = {i.id_namespace: i.place_in_id for i in types.values() if i.place_in_id}
        spaces = {space for space in stated if space}
        #: By id, where the thing is found and its declared place, for each id that states one.
        self.placed: dict[str, tuple[tuple[str, int], PlaceInId, re.Match[str]]] = {}
        for node_id, place in _places(nodes, edges, spaces).items():
            space, _, name = node_id.partition("::")
            declared = stated[space]
            at = declared.text.search(name) if declared else None
            if declared and at is not None:
                self.placed[node_id] = (place, declared, at)
        #: The id of the thing each name with a place belongs to, and by id the name written.
        self.owner = {i.partition("::")[2]: i for i in sorted(self.placed, reverse=True)}
        self.names: dict[str, str] = {}
        if self.placed:
            self.holders = self._holders(edges)
            self._number({node.id for node in nodes} - set(self.placed))

    def _holders(self, edges: Sequence[FoundEdge]) -> dict[str, str]:
        """By id, the thing its first ``holder`` kind that leads to one alone leads to."""
        kinds = {kind for _, declared, _ in self.placed.values() for kind in declared.holder}
        led: dict[tuple[str, str], set[str]] = {}
        for edge in edges:
            if edge.kind in kinds:
                for end, other in ((edge.source, edge.target), (edge.target, edge.source)):
                    if end in self.placed:
                        led.setdefault((edge.kind, end), set()).add(other)
        found = {}
        for node_id, (_, declared, _) in self.placed.items():
            alone = (led.get((kind, node_id), set()) for kind in declared.holder)
            holder = next((ends for ends in alone if len(ends) == 1), None)
            if holder is not None:
                found[node_id] = next(iter(holder))
        return found

    def _inside(self, name: str) -> str | None:
        """The thing whose name with its place is the longest start of ``name`` that ends before a
        character no name goes on with."""
        cuts = (at.start() for at in _BREAK.finditer(name))
        found = [cut for cut in cuts if name[:cut] in self.owner]
        return self.owner[name[: found[-1]]] if found else None

    def _needs(self, node_id: str) -> list[str]:
        """The things whose written names the one of ``node_id`` holds."""
        _, _, at = self.placed[node_id]
        holder = self.holders.get(node_id, "")
        before = self._inside(node_id.partition("::")[2][: at.start()] + "|")
        inner = holder if holder in self.placed else self._inside(holder.partition("::")[2])
        return [need for need in (before, inner) if need and need != node_id]

    def _number(self, used: set[str]) -> None:
        """Fill ``names``, each thing after those its name holds, else by file, line and the
        numbers of its place. Things that hold each other in a ring count from the file."""
        left = dict(
            sorted(
                self.placed.items(),
                key=lambda row: (
                    row[1][0],
                    [int(n) for n in _NUMBER.findall(row[1][2][0])],
                    row[0],
                ),
            )
        )
        while left:
            ready = [i for i in left if not any(need in left for need in self._needs(i))]
            if not ready:
                ready = list(left)
                for node_id in ready:
                    self.holders.pop(node_id, None)
            for node_id in ready:
                draft, space = self._draft(node_id), node_id.partition("::")[0]
                count = 1
                while f"{space}::{_numbered(draft, count)}" in used:
                    count += 1
                self.names[node_id] = _numbered(draft, count)
                used.add(f"{space}::{self.names[node_id]}")
                del left[node_id]

    def _draft(self, node_id: str) -> str:
        """The written name, ``{ordinal}`` left in it."""
        (file, _), declared, at = self.placed[node_id]
        name, holder = node_id.partition("::")[2], self.holders.get(node_id)
        held = self.of(holder).partition("::")[2] if holder else file
        start = self.of(f"::{name[: at.start()]}|")[2:-1]
        return start + declared.written.replace("{holder}", held) + name[at.end() :]

    def of(self, node_id: str) -> str:
        """``node_id`` as the map writes it."""
        if not self.names:
            return node_id
        space, mark, name = node_id.partition("::")
        if node_id in self.names:
            return f"{space}{mark}{self.names[node_id]}"
        inside = self._inside(name)
        if inside is None or inside not in self.names:
            return node_id
        return f"{space}{mark}{self.names[inside]}{name[len(inside.partition('::')[2]) :]}"


def _numbered(draft: str, count: int) -> str:
    if "{ordinal}" in draft:
        return draft.replace("{ordinal}", str(count))
    return draft if count == 1 else f"{draft}#{count}"


def _shown(value: Any, hide: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return hide(value)
    if isinstance(value, list):
        return [_shown(item, hide) for item in value]
    if isinstance(value, dict):
        return {key: _shown(item, hide) for key, item in value.items()}
    return value


def _ends(edge: FoundEdge) -> tuple[str, ...]:
    into = (edge.into[0],) if edge.into else ()
    return (edge.source, edge.target, *edge.candidates, *into)


def _hidden_apart(ids: set[str], hide: Callable[[str], str]) -> dict[str, str]:
    """By id, its text with the values hidden, for each id that holds one. Two ids that differ in
    a hidden value alone stay two: the second in order takes #2."""
    named: dict[str, str] = {}
    used = set(ids)
    for node_id in sorted(ids):
        if (shown := hide(node_id)) != node_id:
            count = 1
            while _numbered(shown, count) in used:
                count += 1
            named[node_id] = _numbered(shown, count)
            used.add(named[node_id])
    return named


def written(
    nodes: Sequence[FoundNode], edges: Sequence[FoundEdge], rule_set: RuleSet
) -> tuple[list[FoundNode], list[FoundEdge]]:
    """The nodes and edges with the ids and texts the map writes."""
    stable = _Stable(nodes, edges, rule_set.types)
    hide = _hider(rule_set.withheld_words)
    if not stable.names and not rule_set.withheld_words:
        return list(nodes), list(edges)

    # Each id once: one is an end of many edges.
    ids = {node.id for node in nodes}
    ids.update(end for edge in edges for end in _ends(edge))
    stated = {node_id: stable.of(node_id) for node_id in ids}
    named = _hidden_apart(set(stated.values()), hide)

    def of(node_id: str) -> str:
        name = stated[node_id]
        return named.get(name, name)

    def edge_written(edge: FoundEdge) -> FoundEdge:
        searched = edge.searched_for
        if searched:
            end = edge.source if edge.on_miss == "source" else edge.target
            whole = end.partition("::")[2] == searched
            searched = of(end).partition("::")[2] if whole else hide(searched)
        return replace(
            edge,
            source=of(edge.source),
            target=of(edge.target),
            searched_for=searched,
            into=(of(edge.into[0]), *edge.into[1:]) if edge.into else None,
            candidates=tuple(of(c) for c in edge.candidates),
            attributes=tuple((n, _shown(v, hide)) for n, v in edge.attributes),
        )

    return (
        [
            replace(
                node,
                id=of(node.id),
                attributes=tuple((n, _shown(v, hide), line) for n, v, line in node.attributes),
            )
            for node in nodes
        ],
        [edge_written(edge) for edge in edges],
    )
