"""Short names a reader can paste back: a tail of an id that names that node alone."""

from __future__ import annotations

import re
from collections import Counter

from periplus.navigate.mapfile import MapIndex, as_text

__all__ = ["Names"]

#: A character other than a letter, digit, underscore or whitespace before one of the first three,
#: or a ``::`` before a thing's own mark, as in ``run::$x``:
#: ``resolve`` takes a tail that starts after it. A space starts none: a name with spaces is one
#: phrase.
_CUT = re.compile(r"[^\w\s](?=\w)|::(?=\S)")

#: Between a holder and what it holds, or between the parts of a namespace: a label may start after.
_JOINT = re.compile(r"::|\\")
#: What no name holds: a position, as ``@12``, a count, as ``#1``, a mark of code, or a digit in
#: front.
_NAMELESS = re.compile(r"@\d|#\d|[{}();=]|\A\W*\d")

#: Each closing bracket and its opening one.
_BRACKETS = {"}": "{", ")": "(", "]": "["}
_BRACKET = re.compile(r"[{}()\[\]]")


def _inside_brackets(name: str) -> list[bool]:
    """For each place in ``name``, whether the tail from there closes a bracket it never opened,
    so a cut there is inside a bracketed part.

    One pass from the end over the brackets: for each kind, the lowest depth any start of the
    tail reaches, opening counted up and closing down, is 0 or that of the tail one bracket on,
    moved by this bracket. Each place takes the answer of the first bracket at or after it."""
    brackets = [found.start() for found in _BRACKET.finditer(name)]
    lowest = dict.fromkeys(_BRACKETS.values(), 0)
    answers = []
    for place in reversed(brackets):
        character = name[place]
        if character in lowest:
            lowest[character] = min(0, lowest[character] + 1)
        else:
            lowest[_BRACKETS[character]] -= 1
        answers.append(any(depth < 0 for depth in lowest.values()))
    inside = [False] * (len(name) + 1)
    start = 0
    for place, answer in zip(brackets, reversed(answers), strict=True):
        if answer:
            inside[start : place + 1] = [True] * (place + 1 - start)
        start = place + 1
    return inside


class Names:
    """The label a row prints for each node: the shortest tail of its id that keeps the thing's own
    name whole (``_labels``) and that ``resolve`` takes back to this node alone; the full id when
    none does. Also each node's owner and the node it nests inside. Each table is built once a
    run, on first use."""

    def __init__(self, index: MapIndex) -> None:
        self.index = index
        self._count: Counter[str] | None = None
        self._short: dict[str, str] = {}
        self._owners: dict[str, str] | None = None

    def owner(self, node_id: str) -> str | None:
        """The node whose id, after its first ``::``, is ``node_id``'s name before its last
        ``::``, a mapped one first, then the smallest id; ``None`` when there is none."""
        name = node_id.split("::", 1)[-1]
        if "::" not in name:
            return None
        return self._by_name().get(name.rsplit("::", 1)[0])

    def holder(self, node_id: str) -> str | None:
        """The node ``node_id`` nests inside: the owner of the longest part of its name before one
        of its ``::`` that names a node, chosen as ``owner`` chooses; ``None`` when none does."""
        parts = node_id.split("::", 1)[-1].split("::")
        names = self._by_name()
        for cut in range(len(parts) - 1, 0, -1):
            found = names.get("::".join(parts[:cut]))
            if found is not None:
                return found
        return None

    def _by_name(self) -> dict[str, str]:
        """Each name, an id after its first ``::``, to its node: a mapped one first, then the
        smallest id."""
        if self._owners is None:
            best: dict[str, tuple[bool, str]] = {}
            for i, node in self.index.nodes.items():
                key = (node["state"] != "mapped", i)
                bare = as_text(i).split("::", 1)[-1]
                if bare not in best or key < best[bare]:
                    best[bare] = key
            self._owners = {bare: key[1] for bare, key in best.items()}
        return self._owners

    @staticmethod
    def _tail_set(node_id: str) -> set[str]:
        """Each tail of the id's name that a short name may be."""
        name = node_id.split("::", 1)[-1]
        inside = _inside_brackets(name)
        return {name, *(name[c.end() :] for c in _CUT.finditer(name) if not inside[c.end()])}

    def _labels(self, node_id: str) -> list[str]:
        """Each tail of the id's name a row may print, shortest first, the whole name last.

        A label never starts inside the thing's own name, so ``config.factory`` stays whole. It
        starts after a ``::`` or a backslash, or after another separator when the text before it
        names a thing of another type in the same file, as a module does in
        ``shop.tools.helper``. A part with no name of its own, as ``closure#1``, keeps
        the text of what holds it in front.
        """
        name = node_id.split("::", 1)[-1]
        inside = _inside_brackets(name)
        joints = {found.end() for found in _JOINT.finditer(name)}
        starts = [
            at
            for at in sorted({0, *joints, *(c.end() for c in _CUT.finditer(name))}, reverse=True)
            if not inside[at] and (at in joints or at == 0 or self._names_holder(node_id, name, at))
        ]
        return [name[at:] for at in starts if at == 0 or self._named(name[at:])]

    @staticmethod
    def _named(tail: str) -> bool:
        """Whether the first part of ``tail`` is a name and not a position or a piece of code."""
        return not _NAMELESS.search(tail.split("::", 1)[0])

    def _names_holder(self, node_id: str, name: str, at: int) -> bool:
        """Whether ``name`` before the separator in front of ``at`` names a thing of another type
        in a file of ``node_id``."""
        other = self._by_name().get(name[: at - 1])
        if other is None:
            return False
        node, held_by = self.index.nodes[node_id], self.index.nodes[other]
        if node["type"] == held_by["type"]:
            return False
        files = {loc["file"] for loc in node["locations"]}
        return any(loc["file"] in files for loc in held_by["locations"])

    def short(self, node_id: str) -> str:
        """The shortest label of ``node_id`` that ``resolve`` takes back to it alone, or
        ``node_id`` itself."""
        if node_id not in self._short:
            if self._count is None:
                self._count = Counter(
                    t.casefold() for i in self.index.nodes for t in self._tail_set(as_text(i))
                )
            self._short[node_id] = next(
                (
                    label
                    for label in self._labels(node_id)
                    if self._count[label.casefold()] == 1
                    and (label not in self.index.nodes or label == node_id)
                ),
                node_id,
            )
        return self._short[node_id]
