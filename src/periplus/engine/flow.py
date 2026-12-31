"""What the code writes about a name at one place: the tests that hold there, and the bindings
that may have given the name its value. The syntax is the manifest's ``grammar.flow`` block; the
reading is by order in the text and by the blocks around the place, never by a value."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tree_sitter import Node

    from periplus.engine.tree import ParsedFile

#: A path from a node to one below it: each step a field, a node type, or the place of a named
#: child, counted from 1.
Path = tuple[str | int, ...]


@dataclass(frozen=True, slots=True)
class Shape:
    """One entry of the block: a node type, the text a field of it must have, ``None`` for any,
    and the paths to the nodes it names, by the key the block gives each."""

    type: str
    given: tuple[str, re.Pattern[str]] | None
    paths: Mapping[str, Path]
    #: A binding with no name path: the token its names are written after and the one type of child
    #: that counts, ``""`` for any; and whether it binds them in the scope around its own.
    after: str = ""
    only: str = ""
    outer: bool = False
    #: Whether a binding's names are bound in the node it stands in alone, before it too.
    around: bool = False


@dataclass(frozen=True, slots=True)
class Flow:
    """The ``grammar.flow`` block of a file type, read."""

    scopes: frozenset[str]
    loops: frozenset[str]
    leaves: frozenset[str]
    wraps: frozenset[str]
    through: frozenset[str]
    shapes: Mapping[str, tuple[Shape, ...]]

    def named(self, key: str, node: Node) -> Shape | None:
        """The entry of the list ``key`` the node is an instance of."""
        return next((s for s in self.shapes.get(key, ()) if _is(node, s)), None)


#: The lists of the block whose entries are shapes, each with the paths an entry must give and
#: those it may.
SHAPES: Mapping[str, tuple[frozenset[str], frozenset[str]]] = {
    "binds": (frozenset(), frozenset({"name", "value", "in"})),
    "tests": (frozenset({"name", "is"}), frozenset()),
    "all_of": (frozenset({"left", "right"}), frozenset()),
    "any_of": (frozenset({"left", "right"}), frozenset()),
    "not": (frozenset({"of"}), frozenset()),
    "choices": (frozenset({"test", "then"}), frozenset({"else"})),
    "asserts": (frozenset({"test"}), frozenset()),
}


#: The lists of the block that hold node types.
FLOW_KINDS = ("scopes", "loops", "leaves", "wraps", "through")
#: The keys of an entry that name no node below it.
_NOT_PATHS = ("type", "with", "after", "only", "outer", "around")


def read_flow(block: object) -> Flow | None:
    """The block read; ``None`` without one. The schema has checked its shape."""
    if not isinstance(block, Mapping):
        return None

    def shape(entry: Mapping[str, Any]) -> Shape:
        given = entry.get("with")
        paths = {
            key: tuple(value) if isinstance(value, list) else (value,)
            for key, value in entry.items()
            if key not in _NOT_PATHS
        }
        tested = None if given is None else (str(given["field"]), re.compile(given["text"]))
        return Shape(
            str(entry["type"]),
            tested,
            paths,
            str(entry.get("after", "")),
            str(entry.get("only", "")),
            entry.get("outer") is True,
            entry.get("around") is True,
        )

    kinds = {key: frozenset(map(str, block.get(key, ()))) for key in FLOW_KINDS}
    return Flow(**kinds, shapes={key: tuple(map(shape, block.get(key, ()))) for key in SHAPES})


def flow_names(block: Mapping[str, Any]) -> tuple[list[str], list[str], list[str]]:
    """The node types, the fields and the names that may be either, that the block writes."""
    types = [str(name) for key in FLOW_KINDS for name in block.get(key, ())]
    fields, either = [], []
    for key in SHAPES:
        for entry in block.get(key, ()):
            types += [str(entry[key]) for key in ("type", "only") if key in entry]
            if "with" in entry:
                fields.append(str(entry["with"]["field"]))
            either += [
                step
                for name, path in entry.items()
                if name not in _NOT_PATHS
                for step in (path if isinstance(path, list) else [path])
                if isinstance(step, str)
            ]
    return types, fields, either


def _text(node: Node) -> str:
    return (node.text or b"").decode("utf-8", "replace")


def _is(node: Node, shape: Shape) -> bool:
    if node.type != shape.type:
        return False
    if shape.given is None:
        return True
    field, pattern = shape.given
    child = node.child_by_field_name(field)
    return child is not None and pattern.fullmatch(_text(child)) is not None


def _at(node: Node, path: Path) -> Node | None:
    found: Node | None = node
    for step in path:
        if found is None:
            return None
        if isinstance(step, int):
            named = [c for c in found.named_children if not c.is_extra]
            found = named[step - 1] if len(named) >= step else None
        else:
            child = found.child_by_field_name(step)
            found = child or next((c for c in found.named_children if c.type == step), None)
    return found


def _under(node: Node, path: Path, place: Node) -> bool:
    """Whether the place is in one of the nodes the path's last step reaches; a field may repeat,
    as the branches of an if do."""
    above = _at(node, path[:-1]) if len(path) > 1 else node
    if above is None:
        return False
    step = path[-1]
    reached: Sequence[Node | None]
    if isinstance(step, int):
        reached = [_at(above, (step,))]
    else:
        reached = above.children_by_field_name(step) or [_at(above, (step,))]
    return any(
        r is not None and r.start_byte <= place.start_byte and place.end_byte <= r.end_byte
        for r in reached
    )


def _scope(node: Node, flow: Flow) -> Node | None:
    at = node.parent
    while at is not None and at.type not in flow.scopes and at.parent is not None:
        at = at.parent
    return at


def _targets(node: Node, flow: Flow) -> Iterator[Node]:
    yield node
    if node.type in flow.through:
        for child in node.named_children:
            yield from _targets(child, flow)


def _bound(bind: Node, shape: Shape, flow: Flow) -> Iterator[Node]:
    """The names a binding gives a value."""
    if "name" in shape.paths:
        found = _at(bind, shape.paths["name"])
        if found is not None:
            yield from _targets(found, flow)
        return
    begun = not shape.after
    for child in bind.children:
        counts = child.is_named and shape.only in ("", child.type)
        if begun and counts and not _holds_in(shape, bind, child):
            yield from _targets(child, flow)
        begun = begun or child.type == shape.after


def _holds_in(shape: Shape, bind: Node, place: Node) -> bool:
    """Whether the place is in the part of the binding the name is bound for."""
    return "in" in shape.paths and _under(bind, shape.paths["in"], place)


#: Per scope and name: each binding of the name there, in the order written.
_Bindings = Mapping[tuple[int, str], list[tuple["Node", Shape]]]


def _bindings(parsed: ParsedFile, flow: Flow) -> _Bindings:
    if "read" not in parsed.flow_bindings:
        found: dict[tuple[int, str], list[tuple[Node, Shape]]] = {}
        for shape in flow.shapes.get("binds", ()):
            for bind in parsed.by_type.get(shape.type, ()):
                if not _is(bind, shape):
                    continue
                scope = _scope(bind, flow)
                if shape.outer and scope is not None:
                    scope = _scope(scope, flow)
                for name in _bound(bind, shape, flow):
                    key = (scope.id if scope is not None else 0, _text(name))
                    found.setdefault(key, []).append((bind, shape))
        for listed in found.values():
            listed.sort(key=lambda b: b[0].start_byte)
        parsed.flow_bindings["read"] = found
    read: _Bindings = parsed.flow_bindings["read"]
    return read


def _around(place: Node, node: Node) -> bool:
    return node.start_byte <= place.start_byte and place.end_byte <= node.end_byte


def _every(place: Node, flow: Flow, parsed: ParsedFile) -> list[tuple[Node, Shape]]:
    """Every binding of the name written at the place, in the scope the place is in."""
    scope = _scope(place, flow)
    return _bindings(parsed, flow).get((scope.id if scope is not None else 0, _text(place)), [])


def bindings_at(place: Node, flow: Flow, parsed: ParsedFile) -> list[tuple[Node, Shape]]:
    """The bindings that may have given the name written at the place its value: the one binding
    of the scope; of several, the nearest one written before the place in the same run of
    statements or in one around it, with no other binding between that the code may pass
    through; else every binding of the scope. A binding with ``around`` counts inside the node it
    stands in, before the others, and nowhere else."""
    scope = _scope(place, flow)
    every = [
        (bind, shape)
        for bind, shape in _every(place, flow, parsed)
        if not shape.around or (bind.parent is not None and _around(place, bind.parent))
    ]
    if len(every) < 2:
        return every
    at = place
    while at.parent is not None and at != scope:
        above = at.parent
        here = [b for b in every if b[1].around and b[0].parent == above]
        if here:
            return here
        before = at.prev_sibling
        while before is not None:
            inside = [b for b in every if _around(b[0], before)]
            if inside and not _other_branch(above, before, at, flow):
                settled = len(inside) == 1 and _always(before, inside[0][0], flow)
                return inside if settled else every
            before = before.prev_sibling
        around = [b for b in every if _around(b[0], above)]
        own = [b for b in around if b[0] == above and _holds_in(b[1], above, place)]
        if own and (above.type not in flow.loops or len(around) == len(own)):
            return own
        if around and above.type in flow.loops:
            return every
        at = above
    return every


def _always(node: Node, bind: Node, flow: Flow) -> bool:
    """Whether the code of the node always runs the binding inside it."""
    while node != bind:
        inner = [c for c in node.named_children if _around(bind, c)]
        if not inner or (len(node.named_children) > 1 and node.type not in flow.through):
            return False
        node = inner[0]
    return True


def _other_branch(above: Node, before: Node, at: Node, flow: Flow) -> bool:
    """Whether ``before`` is a branch of the choice that does not run when ``at`` does."""
    choice = flow.named("choices", above)
    if choice is None or "else" not in choice.paths:
        return False
    return _under(above, choice.paths["else"], at) and any(
        _under(above, choice.paths[key], before) for key in ("then", "else")
    )


def _proves(node: Node | None, truth: bool, flow: Flow) -> Iterator[tuple[Node, Shape]]:
    """The tests that hold when the condition is true, or when it is not."""
    if node is None:
        return
    turned = flow.named("not", node)
    if turned is not None:
        yield from _proves(_at(node, turned.paths["of"]), not truth, flow)
        return
    joined = flow.named("all_of" if truth else "any_of", node)
    if joined is not None:
        yield from _proves(_at(node, joined.paths["left"]), truth, flow)
        yield from _proves(_at(node, joined.paths["right"]), truth, flow)
        return
    test = flow.named("tests", node) if truth else None
    if test is not None:
        yield node, test
    elif node.type in flow.wraps:
        inner = [c for c in node.named_children if not c.is_extra]
        if len(inner) == 1:
            yield from _proves(inner[0], truth, flow)


def _leaves(node: Node | None, flow: Flow) -> bool:
    """Whether the code of a branch ends by leaving it."""
    while node is not None and node.type not in flow.leaves:
        named = [c for c in node.named_children if not c.is_extra]
        if not named or (len(named) > 1 and flow.named("choices", node) is not None):
            return False
        node = named[-1]
    return node is not None


def _after(before: Node, flow: Flow) -> Iterator[tuple[Node, Shape]]:
    """The tests that hold after a statement: those of a branch that leaves, and of an assert."""
    choice = flow.named("choices", before)
    if choice is not None:
        other = _at(before, choice.paths["else"]) if "else" in choice.paths else None
        if (
            before.type not in flow.loops
            and other is None
            and _leaves(_at(before, choice.paths["then"]), flow)
        ):
            yield from _proves(_at(before, choice.paths["test"]), False, flow)
        return
    at = before
    while (shape := flow.named("asserts", at)) is None:
        named = [c for c in at.named_children if not c.is_extra]
        if len(named) != 1:
            return
        at = named[0]
    yield from _proves(_at(at, shape.paths["test"]), True, flow)


def _held(place: Node, flow: Flow) -> Iterator[list[tuple[Node, Shape]]]:
    """The tests that hold at the place, the nearest condition first, those of one condition
    together."""
    at = place
    while at.parent is not None and at.type not in flow.scopes:
        above = at.parent
        for key, truth in (("all_of", True), ("any_of", False)):
            joined = flow.named(key, above)
            if joined is not None and _under(above, joined.paths["right"], place):
                yield list(_proves(_at(above, joined.paths["left"]), truth, flow))
        choice = flow.named("choices", above)
        if choice is not None:
            if _under(above, choice.paths["then"], place):
                yield list(_proves(_at(above, choice.paths["test"]), True, flow))
            elif "else" in choice.paths and _under(above, choice.paths["else"], place):
                yield list(_proves(_at(above, choice.paths["test"]), False, flow))
        before = at.prev_sibling
        while before is not None:
            yield list(_after(before, flow))
            before = before.prev_sibling
        at = above


def _still(test: Node, place: Node, binds: Sequence[tuple[Node, Shape]], flow: Flow) -> bool:
    """Whether no binding of the name runs between the test and the place. In a loop the test
    stands outside of, one written after the place may have run too."""
    begun, last = test.end_byte, place.start_byte
    loop = place.parent
    while loop is not None and not _around(test, loop):
        if loop.type in flow.loops:
            last = max(last, loop.end_byte)
        loop = loop.parent
    return not any(begun <= b.start_byte < last for b, _ in binds)


def tested_at(place: Node, flow: Flow, parsed: ParsedFile) -> list[str]:
    """What the nearest condition that holds at the place and tests the name written there says
    the name is, each as written; empty when none does, or a binding between takes it back."""
    name = _text(place)
    binds = _every(place, flow, parsed)
    for tests in _held(place, flow):
        found: dict[str, None] = {}
        for test, shape in tests:
            named, written = _at(test, shape.paths["name"]), _at(test, shape.paths["is"])
            if named is not None and written is not None and _text(named) == name:
                if not _still(test, place, binds, flow):
                    return []
                found[_text(written)] = None
        if found:
            return list(found)
    return []


@dataclass(frozen=True, slots=True)
class FlowTest:
    """A reference rule's condition on what the code writes about a child: ``key`` the condition,
    the types of the bindings it asks for, and the name its capture goes under."""

    key: str
    child: str
    types: frozenset[str] = frozenset()
    fills: str = ""


#: The conditions of a reference rule that read ``grammar.flow``, and the keys each takes.
FLOW_TESTS: Mapping[str, tuple[str, ...]] = {
    "tested": ("child", "as"),
    "not_tested": ("child",),
    "bound_by": ("child", "types", "as"),
    "maybe_bound_by": ("child", "types"),
    "ever_bound_by": ("child", "types"),
}


def flow_values(
    test: FlowTest, place: Node, flow: Flow, parsed: ParsedFile
) -> dict[str, str] | None:
    """The capture the condition makes at the place; ``None`` when it does not hold."""
    if test.key in ("tested", "not_tested"):
        # Several rules ask it of one place.
        known = parsed.flow_bindings.setdefault("tested", {})
        written = known.get(place.id)
        if written is None:
            written = known[place.id] = tested_at(place, flow, parsed)
        if test.key == "not_tested":
            return None if written else {}
        if len(written) != 1:
            return None
        return {test.fills: written[0]} if test.fills else {}
    ever = test.key == "ever_bound_by"
    binds = _every(place, flow, parsed) if ever else bindings_at(place, flow, parsed)
    fits = [bind.type in test.types for bind, _ in binds]
    if not (fits and all(fits) if test.key == "bound_by" else any(fits)):
        return None
    if not test.fills:
        return {}
    values = {
        parsed.code_of(value)
        for bind, shape in binds
        if "value" in shape.paths and (value := _at(bind, shape.paths["value"])) is not None
    }
    return {test.fills: values.pop()} if len(values) == 1 else None
