"""Which thing of an old map is which of a new one, where the id changed but not the thing.

Two ids of one thing differ in two ways. An id that counts siblings, ``run::closure#2``, changes
when one before it is added or removed; the siblings of one holder are paired by what the map says
of them, in document order. And a rename changes the last word of an id, and with it every id
built on it; a thing gone and a new one in the same holder, whose facts are the same but for that
word, are one thing renamed. ``paired`` gives the old map with each such id written as the new map
writes it, so the two compare as any two maps do.
"""

from __future__ import annotations

import heapq
import json
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from periplus.navigate.mapfile import as_text
from periplus.navigate.sets import EdgeKey, Loaded

__all__ = ["Maybe", "Pairing", "Rename", "paired", "placeless"]

#: A sibling's count in an id, as ``run::closure#2``.
COUNTED = re.compile(r"#([1-9]\d*)(?!\w)")
_BREAK = re.compile(r"\W")
_LAST_WORD = re.compile(r"\w+$")
#: The fields of a record that name no fact of it: its id and where, how often and by what rule
#: the map found it.
_NOT_FACTS = frozenset({"id", "kind", "from", "to", "locations", "provenance", "occurrences"})
#: The most pairs of siblings one holder's alignment weighs; past it only equal runs pair.
_MOST_PAIRS = 250_000

Facts = Counter[str]


@dataclass(frozen=True, slots=True)
class Rename:
    """A thing whose last word alone changed: its old and new id, its type, and how many other
    things and edges changed their ids with it and nothing else."""

    old: str
    new: str
    type: str
    things: int = 0
    edges: int = 0
    #: The first file that declares it in each map, when they are two.
    files: tuple[str, str] | None = None


@dataclass(frozen=True, slots=True)
class Maybe:
    """A thing gone and a new one that may be one thing: ``moved`` when they share their last word
    and type under another holder or in another file, ``renamed`` when each is the only one of its
    holder and type that went or came. Both stay in the lists of what was removed and added."""

    how: str
    old: str
    new: str
    type: str
    files: tuple[str, str] | None = None


@dataclass(slots=True)
class Pairing:
    """The old map as the new one writes its ids: the records by the new ids, the old id of each
    thing that has another, and the renames. A thing of the old map that is gone keeps its own id,
    or, where the new map gives that id to another thing, one no map holds."""

    nodes: dict[str, dict[str, Any]]
    edges: dict[EdgeKey, dict[str, Any]]
    was: dict[str, str]
    renames: list[Rename] = field(default_factory=list)
    #: The new ids that changed by a rename, not by a count.
    renamed: set[str] = field(default_factory=set)
    maybe: list[Maybe] = field(default_factory=list)

    def old_id(self, node_id: str) -> str:
        """The id the old map gives the thing."""
        return self.was.get(node_id, node_id)


def _name(node_id: str) -> str:
    return node_id.partition("::")[2]


def _uncounted(text: str) -> str:
    return COUNTED.sub("", text)


def placeless(value: Any) -> Any:
    """An attribute's value; one the map writes for each place, as ``differs``, without the
    places."""
    if isinstance(value, dict) and set(value) == {"differs"}:
        return {"differs": [entry["value"] for entry in value["differs"]]}
    return value


def _rest(record: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of a record that name a fact of it, without places."""
    rest = {k: v for k, v in record.items() if k not in _NOT_FACTS}
    if "attributes" in rest:
        rest["attributes"] = {k: placeless(v) for k, v in rest["attributes"].items()}
    return rest


def _rules(record: Mapping[str, Any]) -> list[str]:
    return sorted({f"{row['pack']}/{row['rule']}" for row in record["provenance"]})


def _plain(value: Any) -> str:
    return _uncounted(json.dumps(value, sort_keys=True, ensure_ascii=False))


class _Side:
    """One map read by name: the facts of each thing, and which things a name starts."""

    def __init__(self, loaded: Loaded) -> None:
        self.nodes = loaded.nodes
        self.edges = loaded.edges
        self.packs = loaded.document.get("packs")
        self.names = {_name(node_id) for node_id in loaded.nodes}
        self.of: dict[str, list[EdgeKey]] = defaultdict(list)
        for key in loaded.edges:
            self.of[key[1]].append(key)
            if key[2] != key[1]:
                self.of[key[2]].append(key)

    def facts(self, ids: Iterable[str], word: str = "", rules: bool = False) -> Facts:
        """What the map says of the things, without counts and places; ``word`` left out of every
        id and value. With ``rules``, also the rules that found each thing."""
        said: Facts = Counter()
        for node_id in ids:
            node = self.nodes[node_id]
            if rules:
                said[f"{_plain(node_id)} by {_rules(node)}"] += 1
            said[f"{_plain(node_id)} {_plain(_rest(node))}"] += 1
            for key in self.of[node_id]:
                said[f"{_plain(key)} {_plain(_rest(self.edges[key]))}"] += 1
        if word:
            hide = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")
            hidden: Facts = Counter()
            for fact, count in said.items():
                hidden[hide.sub("\0", fact)] += count
            return hidden
        return said

    def place(self, ids: Iterable[str]) -> tuple[str, int]:
        """The first place of the things, else of the edges that join them, or no place."""
        ids = list(ids)
        own = [at for i in ids for at in self.nodes[i]["locations"]]
        joined = [at for i in ids for key in self.of[i] for at in self.edges[key]["locations"]]
        places = [(as_text(at["file"]), int(at["line"])) for at in own or joined]
        return min(places, default=("", 0))


class _Shifts:
    """How far the lines of each file moved, read off what both maps hold at one place each."""

    def __init__(self, old: Loaded, new: Loaded) -> None:
        lines: dict[str, dict[int, int]] = defaultdict(dict)
        sides: tuple[tuple[Mapping[Any, Any], Mapping[Any, Any]], ...] = (
            (old.nodes, new.nodes),
            (old.edges, new.edges),
        )
        for before, after in sides:
            for key, record in before.items():
                if key not in after or COUNTED.search(str(key)):
                    continue
                here, there = record["locations"], after[key]["locations"]
                if len(here) == len(there) == 1 and here[0]["file"] == there[0]["file"]:
                    lines[here[0]["file"]].setdefault(here[0]["line"], there[0]["line"])
        self._lines = {file: sorted(rows.items()) for file, rows in lines.items()}

    def fits(self, here: tuple[str, int], there: tuple[str, int]) -> bool:
        """Whether the line moved as the nearest one at or after it that both maps hold."""
        rows = self._lines.get(here[0], [])
        at = bisect_left(rows, (here[1], 0))
        return here[0] == there[0] and at < len(rows) and _shift(rows[at]) == there[1] - here[1]


def _shift(row: tuple[int, int]) -> int:
    return row[1] - row[0]


@dataclass(slots=True)
class _Sibling:
    ids: list[str]
    facts: Facts
    place: tuple[str, int]


def _aligned(
    old: Sequence[_Sibling], new: Sequence[_Sibling], shifts: _Shifts
) -> list[tuple[int, int]]:
    """The pairs of siblings that are one thing: the longest common run of equal facts in document
    order, the lines settling which of several equal ones; then, of those left, equal ones that
    changed places, and ones alike in part or alone between two pairs, which changed."""
    if [s.facts for s in old] == [s.facts for s in new]:
        return [(i, i) for i in range(len(old))]
    if not old or not new:
        return []
    if len(old) * len(new) > _MOST_PAIRS:
        pairs: list[tuple[int, int]] = []
        while len(pairs) < min(len(old), len(new)) and old[len(pairs)].facts == (
            new[len(pairs)].facts
        ):
            pairs.append((len(pairs), len(pairs)))
        return pairs
    pairs = _common_run(old, new, shifts)
    left, right = {i for i, _ in pairs}, {j for _, j in pairs}
    for i in range(len(old)):
        same = [j for j in range(len(new)) if j not in right and new[j].facts == old[i].facts]
        if i not in left and same:
            pairs.append((i, same[0]))
            left.add(i)
            right.add(same[0])
    return pairs + _changed_pairs(old, new, sorted(pairs))


def _common_run(
    old: Sequence[_Sibling], new: Sequence[_Sibling], shifts: _Shifts
) -> list[tuple[int, int]]:
    """A longest common subsequence by facts; among several, the one whose lines moved alike."""
    best = [[(0, 0)] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in range(len(old) - 1, -1, -1):
        for j in range(len(new) - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1])
            if old[i].facts == new[j].facts:
                best[i][j] = max(best[i][j], _with(old, new, shifts, best, i, j))
    pairs = []
    i = j = 0
    while i < len(old) and j < len(new):
        equal = old[i].facts == new[j].facts
        if equal and best[i][j] == _with(old, new, shifts, best, i, j):
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i][j + 1]:
            j += 1
        else:
            i += 1
    return pairs


def _with(
    old: Sequence[_Sibling],
    new: Sequence[_Sibling],
    shifts: _Shifts,
    best: Sequence[Sequence[tuple[int, int]]],
    i: int,
    j: int,
) -> tuple[int, int]:
    """The best run that pairs these two: how many pairs, and how many lines moved alike."""
    here, there = old[i].place, new[j].place
    alike = 2 * shifts.fits(here, there)
    if i + 1 < len(old) and j + 1 < len(new) and here[0] == there[0]:
        after = old[i + 1].place[1] - here[1], new[j + 1].place[1] - there[1]
        alike += after[0] == after[1]
    count, lines = best[i + 1][j + 1]
    return count + 1, lines + alike


def _changed_pairs(
    old: Sequence[_Sibling], new: Sequence[_Sibling], pairs: Sequence[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Of the siblings left between two pairs: as many old as new ones pair in order; else each
    old one pairs with the new one that shares most of what not every sibling says."""
    common = _shared([*old, *new])
    left = [i for i in range(len(old)) if i not in {i for i, _ in pairs}]
    right = [j for j in range(len(new)) if j not in {j for _, j in pairs}]
    ends = [(-1, -1), *_rising(pairs), (len(old), len(new))]
    found = []
    for (i0, j0), (i1, j1) in zip(ends, ends[1:], strict=False):
        gone = [i for i in left if i0 < i < i1]
        come = [j for j in right if j0 < j < j1]
        if len(gone) == len(come):
            found += list(zip(gone, come, strict=True))
            continue
        for i in gone:
            alike = [((old[i].facts - common) & (new[j].facts - common)).total() for j in come]
            if any(alike):
                j = come.pop(alike.index(max(alike)))
                found.append((i, j))
    return found


def _rising(pairs: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """The pairs that keep the order of both sides."""
    kept: list[tuple[int, int]] = []
    for i, j in pairs:
        if not kept or j > kept[-1][1]:
            kept.append((i, j))
    return kept


def _shared(siblings: Sequence[_Sibling]) -> Facts:
    shared = siblings[0].facts.copy()
    for sibling in siblings[1:]:
        shared &= sibling.facts
    return shared


class _Names:
    """The current name of each old thing, and the things each counted stem starts, by count."""

    def __init__(self, old: _Side, new: _Side) -> None:
        self.now = {node_id: node_id for node_id in old.nodes}
        stems = {
            name[: at.start()]
            for side in (old, new)
            for node_id in side.nodes
            for name in (_name(node_id),)
            for at in COUNTED.finditer(name)
        }
        self.queue = [(len(stem), stem) for stem in stems]
        heapq.heapify(self.queue)
        self.seen = stems
        self.starts: dict[str, set[str]] = defaultdict(set)
        self.new_starts: dict[str, list[str]] = defaultdict(list)
        for node_id in old.nodes:
            self.file(node_id, 0)
        for node_id in new.nodes:
            for stem in self._stems(_name(node_id), 0):
                self.new_starts[stem].append(node_id)

    def _stems(self, name: str, past: int) -> list[str]:
        cuts = [at.start() for at in _BREAK.finditer(name, past)] + [len(name)]
        return [name[:cut] for cut in cuts if name[:cut] in self.seen]

    def file(self, node_id: str, past: int) -> None:
        """Put the thing under each stem its name starts with, past that length."""
        name = _name(self.now[node_id])
        for at in COUNTED.finditer(name, past):
            if (stem := name[: at.start()]) not in self.seen:
                self.seen.add(stem)
                heapq.heappush(self.queue, (len(stem), stem))
        for stem in self._stems(name, past):
            self.starts[stem].add(node_id)


def _counted(stem: str, names: Mapping[str, str], goes_on: set[str] | None) -> dict[int, list[str]]:
    """The things of the stem by their count, 1 for one that states none and goes on as a counted
    one does; with ``goes_on`` ``None``, only those that state one."""
    found: dict[int, list[str]] = defaultdict(list)
    for node_id, name in names.items():
        at = COUNTED.match(name, len(stem))
        if at:
            found[int(at[1])].append(node_id)
        elif goes_on is not None and name[len(stem) : len(stem) + 1] in goes_on:
            found[1].append(node_id)
    return dict(sorted(found.items()))


def _by_count(old: _Side, new: _Side, shifts: _Shifts) -> dict[str, str]:
    """By old id, the id with each count the new map gives that sibling. A sibling that is gone
    takes a count no map holds when the new map gives its own to another."""
    names = _Names(old, new)
    # Other rutters may give one thing another rule, so the rules tell siblings apart only when
    # both maps were made with the same ones.
    rules = old.packs == new.packs
    while names.queue:
        _, stem = heapq.heappop(names.queue)
        here = {i: _name(names.now[i]) for i in names.starts[stem]}
        here = {i: name for i, name in here.items() if name.startswith(stem)}
        there = {i: _name(i) for i in names.new_starts[stem]}
        stated = [
            (at[1], name[at.end() : at.end() + 1])
            for name in (*here.values(), *there.values())
            if (at := COUNTED.match(name, len(stem)))
        ]
        # With no first sibling written #1, the first one's name is the bare stem.
        bare = all(count != "1" for count, _ in stated)
        goes_on = {after for _, after in stated} if bare else None
        before, after = _counted(stem, here, goes_on), _counted(stem, there, goes_on)
        if not (_whole(before) and _whole(after)):
            continue
        given = dict(_aligned(_siblings(before, old, rules), _siblings(after, new, rules), shifts))

        for index, count in enumerate(before):
            to = given.get(index)
            if to is None:
                said = f"#{count}\0" if index < len(after) else _said(count, bare)
            else:
                said = _said(list(after)[to], bare)
            if said != _said(count, bare):
                for node_id in before[count]:
                    _rewrite(names, node_id, stem, _said(count, bare), said)
    return {i: now for i, now in names.now.items() if now != i}


def _said(count: int, bare: bool) -> str:
    return "" if bare and count == 1 else f"#{count}"


def _rewrite(names: _Names, node_id: str, stem: str, was: str, said: str) -> None:
    space, _, name = names.now[node_id].partition("::")
    names.now[node_id] = f"{space}::{stem}{said}{name[len(stem) + len(was) :]}"

    names.file(node_id, len(stem) + len(said))


def _whole(counts: Mapping[int, Any]) -> bool:
    """Whether the counts are of siblings: one of each number from 1 on. A number a name happens
    to hold, as an issue's, is none."""
    return list(counts) == list(range(1, len(counts) + 1))


def _siblings(counts: Mapping[int, list[str]], side: _Side, rules: bool) -> list[_Sibling]:
    return [
        _Sibling(ids, side.facts(ids, rules=rules), side.place(ids)) for ids in counts.values()
    ]


def _declared(side: _Side, node_id: str) -> bool:
    """Whether the project declares the thing under its last word: it is mapped, and what its name
    goes on from is the thing that holds it. ``Shop::run::$cart->add`` goes on from a variable
    of ``Shop::run``, so it is a call by that name."""
    if side.nodes[node_id]["state"] != "mapped":
        return False
    head = re.sub(r"\W*\w+$", "", _name(node_id))
    if head in side.names:
        return True
    # A folder of a path holds the file, and is no thing whose variable the name goes on from.
    starts = (head[: at.start()] for at in _BREAK.finditer(head) if at[0] != "/")
    return not any(start in side.names for start in starts)


def _renames(old: _Side, new: _Side) -> list[tuple[str, str]]:
    """The names that changed in their last word alone, as (old, new), the shorter first: a thing
    the project declares gone and one that came, of one type and one holder, whose facts are the
    same but for the word. A thing the map says nothing of but its holder is too little to tell."""
    gone, come = old.nodes.keys() - new.nodes.keys(), new.nodes.keys() - old.nodes.keys()
    under = [_under(gone), _under(come)]
    groups: dict[tuple[str, str], tuple[list[str], list[str]]] = defaultdict(lambda: ([], []))
    for side, ids, at in ((old, gone, 0), (new, come, 1)):
        for node_id in ids:
            word = _LAST_WORD.search(node_id)
            if word and _declared(side, node_id):
                key = (node_id[: word.start()], as_text(side.nodes[node_id]["type"]))
                groups[key][at].append(node_id)
    found: list[tuple[str, str]] = []
    for (head, _), (left, right) in sorted(groups.items(), key=lambda row: (len(row[0][0]), row)):
        if not left or not right or any(_starts(name, _name(head)) for name, _ in found):
            continue
        facts = [
            {i: side.facts(names[_name(i)], i[len(head) :]) for i in ids}
            for side, ids, names in ((old, left, under[0]), (new, right, under[1]))
        ]
        for i, said in sorted(facts[0].items()):
            same = [j for j, other in facts[1].items() if other == said]
            twins = [k for k, other in facts[0].items() if other == said]
            if len(same) == len(twins) == 1 and _tells(old, i):
                found.append((_name(i), _name(same[0])))
    return found


def _under(ids: Iterable[str]) -> dict[str, list[str]]:
    """By name, the ids whose name starts with it and ends or breaks there."""
    found: dict[str, list[str]] = defaultdict(list)
    names = {_name(node_id) for node_id in ids}
    for node_id in ids:
        name = _name(node_id)
        for cut in [*(at.start() for at in _BREAK.finditer(name)), len(name)]:
            if name[:cut] in names:
                found[name[:cut]].append(node_id)
    return found


def _starts(name: str, longer: str) -> bool:
    return longer.startswith(name) and not re.match(r"\w", longer[len(name) :])


def _tells(side: _Side, node_id: str) -> bool:
    """Whether an edge joins the thing to one that is no holder of it."""
    name = _name(node_id)
    ends = {end for key in side.of[node_id] for end in key[1:]} - {node_id}
    return any(not _starts(_name(end), name) and not _starts(name, _name(end)) for end in ends)


def _by_rename(
    old: _Side, new: _Side, renames: Sequence[tuple[str, str]]
) -> list[tuple[str, dict[str, str]]]:
    """Each rename that is no part of another, by its new name, with the new id of each old thing
    it carries along: one built on the renamed name, one that writes the word and is held by
    what uses the renamed thing, as a call of it is, or a call by that name whose facts are the
    same but for it. Both ids must be of one map alone, and of one type. A thing renamed itself
    has its own row."""
    gone: dict[str, list[str]] = defaultdict(list)
    for node_id in old.nodes.keys() - new.nodes.keys():
        name = _name(node_id)
        for cut in [*(at.start() for at in _BREAK.finditer(name)), len(name)]:
            gone[name[:cut]].append(node_id)
    taken: set[str] = set()
    own = {name for name, _ in renames}
    found = []
    words: dict[tuple[str, str], dict[str, str]] = {}
    # The thing itself has more edges than a call that writes its name.
    ranked = [(-sum(len(old.of[i]) for i in gone[name]), name, to) for name, to in renames]
    for _, name, to in sorted(ranked):
        moved: dict[str, str] = {}

        def carry(
            node_id: str, anew: str, moved: dict[str, str] = moved, taken: set[str] = taken
        ) -> None:
            if (
                node_id not in taken
                and node_id not in new.nodes
                and anew in new.nodes
                and anew not in old.nodes
                and old.nodes[node_id]["type"] == new.nodes[anew]["type"]
            ):
                moved[node_id] = anew

        for node_id in gone[name]:
            space, _, longer = node_id.partition("::")
            carry(node_id, f"{space}::{to}{longer[len(name) :]}")
        head = len(_LAST_WORD.sub("", name))
        word = re.compile(rf"(?<!\w){re.escape(name[head:])}(?!\w)")
        users = {end for i in moved for key in old.of[i] for end in key[1:]}
        for end in sorted({end for i in users for key in old.of[i] for end in key[1:]}):
            if _name(end) not in own:
                carry(end, word.sub(to[head:], end))
        if any(_name(i) == name for i in moved):
            taken |= moved.keys()
            found.append((to, moved))
            words.setdefault((name[head:], to[head:]), moved)
    for node_id in sorted(old.nodes.keys() - new.nodes.keys() - taken):
        for (was, now), moved in words.items():
            anew = re.sub(rf"(?<!\w){re.escape(was)}$", now, node_id)
            if (
                anew != node_id
                and anew in new.nodes
                and anew not in old.nodes
                and not _declared(old, node_id)
                and old.facts([node_id], was) == new.facts([anew], now)
            ):
                moved[node_id] = anew
                break
    return found


def _rewritten(loaded: Loaded, moved: Mapping[str, str]) -> Loaded:
    """The map with each moved id written anew, in ids, ends and every value that is one or its
    name, as an ``unresolved_detail`` says what was looked for."""
    said = {_name(was): _name(now) for was, now in moved.items() if _BREAK.search(_name(was))}
    said |= moved

    def anew(value: Any) -> Any:
        if isinstance(value, str):
            return said.get(value, value)
        if isinstance(value, list):
            return [anew(item) for item in value]
        if isinstance(value, dict):
            return {key: anew(item) for key, item in value.items()}
        return value

    nodes = {moved.get(i, i): anew(node) for i, node in loaded.nodes.items()}
    edges = {
        (kind, moved.get(source, source), moved.get(target, target)): anew(edge)
        for (kind, source, target), edge in loaded.edges.items()
    }
    return replace(loaded, nodes=nodes, edges=edges)


def _files(old: _Side, was: str, new: _Side, now: str) -> tuple[str, str] | None:
    files = old.place([was])[0], new.place([now])[0]
    return files if files[0] != files[1] and all(files) else None


def _maybes(old: _Side, new: _Side) -> list[Maybe]:
    """Each thing gone that may be a new one, by what is the only one of its kind on both sides;
    what a thing found so holds goes with it unsaid."""
    gone, come = (
        [i for i in here.nodes.keys() - there.nodes.keys() if _declared(here, i)]
        for here, there in ((old, new), (new, old))
    )

    def alone(ids: Iterable[str], side: _Side, cut: int) -> dict[tuple[str, str], str]:
        """The things that alone have their type and their last word, or with ``cut`` 0 their
        holder."""
        found: dict[tuple[str, str], list[str]] = defaultdict(list)
        for i in ids:
            word = _LAST_WORD.search(i)
            holder = _name(i[: word.start()]) if word else ""
            if word and not holder.endswith("#") and (cut or holder):
                part = word[0] if cut else i[: word.start()]
                found[part, as_text(side.nodes[i]["type"])].append(i)
        return {key: held[0] for key, held in found.items() if len(held) == 1}

    said: dict[str, Maybe] = {}
    for how, cut in (("moved", 1), ("renamed", 0)):
        before, after = alone(gone, old, cut), alone(come, new, cut)
        for key in before.keys() & after.keys():
            was, now = before[key], after[key]
            if was not in said and now not in {m.new for m in said.values()}:
                said[was] = Maybe(how, was, now, key[1], _files(old, was, new, now))
    rows: list[Maybe] = []
    for row in sorted(said.values(), key=lambda m: (len(m.old), m.old)):
        if not any(
            _starts(_name(r.old), _name(row.old)) and _starts(_name(r.new), _name(row.new))
            for r in rows
        ):
            rows.append(row)
    return sorted(rows, key=lambda m: m.old)


def paired(old: Loaded, new: Loaded) -> Pairing:
    """The old map with the ids the new one gives the same things."""
    counts = _by_count(_Side(old), _Side(new), _Shifts(old, new))
    aligned = _rewritten(old, counts) if counts else old
    sides = _Side(aligned), _Side(new)
    names = _renames(*sides)
    renames = sorted(_by_rename(*sides, names)) if names else []
    moved = {before: after for _, ids in renames for before, after in ids.items()}
    result = _rewritten(aligned, moved) if moved else aligned
    back = {now: was for was, now in counts.items()}
    was = {now: before for now, before in back.items() if now not in moved}
    was |= {after: back.get(before, before) for before, after in moved.items()}
    pairing = Pairing(dict(result.nodes), dict(result.edges), was, renamed=set(moved.values()))
    counted: set[EdgeKey] = set()
    for to, ids in renames:
        held = set(ids.values())
        edges = {k for k in result.edges if k in new.edges and not held.isdisjoint(k[1:])}
        root = min(i for i in held if _name(i) == to)
        row = Rename(was[root], root, as_text(new.nodes[root]["type"]))
        files = _files(sides[0], next(i for i, n in ids.items() if n == root), sides[1], root)
        row = replace(row, things=len(held) - 1, edges=len(edges - counted), files=files)
        pairing.renames.append(row)
        counted |= edges
    maybe = _maybes(_Side(result) if moved else sides[0], sides[1])
    pairing.maybe += [replace(m, old=was.get(m.old, m.old)) for m in maybe]
    return pairing
