"""The cut-list envelope every list-returning navigation command shares."""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Generic, Never, TypeVar

from periplus.errors import Problem
from periplus.report import _escape, error_line

__all__ = [
    "NONE",
    "Listing",
    "attribute_text",
    "cut",
    "edge_attributes",
    "first_location",
    "footer",
    "kind_warnings",
    "mark_text",
    "marked_text",
    "payload",
    "place",
    "problem_lines",
    "value_text",
]


Row_co = TypeVar("Row_co", covariant=True)
Row = TypeVar("Row")


@dataclass(frozen=True, slots=True)
class Listing(Generic[Row_co]):
    """Some items of a longer list: what is shown, how many there were, and whether it was cut."""

    items: tuple[Row_co, ...]
    total: int
    shown: int
    truncated: bool


#: The listing of a report that stopped before it listed anything.
NONE: Listing[Never] = Listing((), 0, 0, False)


def first_location(item: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The item's first location, or ``None`` when it has none."""
    locations = item["locations"]
    return locations[0] if locations else None


def place(location: Mapping[str, Any]) -> str:
    """A location as ``file:line``."""
    return f"{location['file']}:{location['line']}"


def edge_attributes(edge: Mapping[str, Any]) -> dict[str, Any]:
    """The attributes the edge holds, by name; empty when it holds none."""
    held = edge.get("attributes")
    return dict(held) if isinstance(held, Mapping) else {}


def value_text(value: Any, separators: tuple[str, str] = (", ", ": ")) -> str:
    """A value as one line of JSON, its backslashes single, as the code writes them, unless the
    line escapes another character with one, as a line break."""
    line = json.dumps(value, sort_keys=True, separators=separators)
    if "\\" in line.replace("\\\\", "").replace('\\"', ""):
        return line
    return line.replace("\\\\", "\\")


def attribute_text(attributes: Mapping[str, Any]) -> str:
    """An edge's attributes as a row prints them after its kind: `` [name: value]`` each, by
    name. A value that differs by place prints each value once, in the order of its places, and
    a blank value, which says nothing, does not print."""
    shown = []
    for name, value in sorted(attributes.items()):
        if (
            isinstance(value, Mapping)
            and set(value) == {"differs"}
            and isinstance(value["differs"], list)
        ):
            items = [e.get("value") if isinstance(e, Mapping) else e for e in value["differs"]]
        else:
            items = [value]
        texts = [i if isinstance(i, str) else value_text(i) for i in items]
        said = ", ".join(dict.fromkeys(text for text in texts if text.strip()))
        shown += [f" [{_escape(name)}: {_escape(said)}]"] if said else []
    return "".join(shown)


def mark_text(marks: Sequence[str]) -> str:
    """A node's marks as a row prints them after its other suffixes: ``  [mark]`` each."""
    return "".join(f"  [{_escape(mark)}]" for mark in marks)


def marked_text(marks: Sequence[str], supporting: bool) -> str:
    """A row's marks, then ``  [supporting code]`` when its node is in supporting code."""
    return mark_text(marks) + ("  [supporting code]" if supporting else "")


def kind_warnings(kinds: Collection[str], held: set[str]) -> tuple[str, ...]:
    """One warning for each asked kind the map holds no edge of, in sorted order."""
    return tuple(f"the map holds no edge of kind '{kind}'" for kind in sorted(set(kinds) - held))


def cut(items: Sequence[Row], limit: int) -> Listing[Row]:
    """The first ``limit`` items, in the order given. A limit of 0 keeps every item."""
    if limit < 0:
        raise ValueError(f"limit must be 0 or more, not {limit}")
    kept = tuple(items) if limit == 0 else tuple(items[:limit])
    return Listing(items=kept, total=len(items), shown=len(kept), truncated=len(kept) < len(items))


def payload(listing: Listing[Row], project: Callable[[Row], Any]) -> dict[str, Any]:
    """The JSON fragment for a listing: ``items`` as ``project`` makes them, and the counts."""
    return {
        "items": [project(item) for item in listing.items],
        "total": listing.total,
        "shown": listing.shown,
        "truncated": listing.truncated,
    }


def footer(listing: Listing[Any]) -> str | None:
    """``showing N of M`` when the list was cut, and ``None`` when nothing was left out."""
    return f"showing {listing.shown} of {listing.total}" if listing.truncated else None


def problem_lines(problems: Sequence[Problem]) -> list[str]:
    """Each problem as ``error CODE: message``, then its ``lines`` detail one per line, indented,
    then its tie ``candidates`` as ``id  type  file:line``, each escaped, and how many were
    left out.

    The ``lines`` detail is escaped where it is built, so a separator inside it is a line break
    and never part of an id; it is printed as given.
    """
    lines = []
    for problem in problems:
        lines.append(error_line(problem))
        extra = problem.detail.get("lines")
        lines += [f"  {line}" for line in extra.split("\n")] if extra else []
        candidates = problem.detail.get("candidates", ())
        lines += [
            f"  {_escape(c['id'])}  {_escape(c['type'])}  {_escape(c['location'] or 'no location')}"
            for c in candidates
        ]
        left = problem.detail.get("total", 0) - len(candidates)
        if left > 0:
            listed = f": {_escape(find)} lists them" if (find := problem.detail.get("find")) else ""
            lines.append(f"  and {left} more{listed}")
    return lines
