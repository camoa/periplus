"""Load a written map and index it in memory.

The map is read whole on every call: a 15 MB map loads in about 0.2 s, so there is no index file
and no cache to go stale.
"""

from __future__ import annotations

import difflib
import json
import re
import shlex
from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, TypeGuard

from periplus.engine.select import _glob
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.layout import PROJECT_MARKER
from periplus.mapshared import _DEFAULT_MAP, SHEETS, short_digest
from periplus.mapshared import MAP_SCHEMA as MAP_SCHEMA
from periplus.settings import find_project_root

__all__ = [
    "STAND_INS",
    "LeftOut",
    "MapIndex",
    "MapNotFound",
    "NodeNotFound",
    "NotAMap",
    "as_json",
    "as_text",
    "causes",
    "damaged",
    "is_cover",
    "is_whole",
    "load_document",
    "load_map",
    "map_flag",
    "reading_fields",
    "out_problem",
    "reads",
    "sheet_folder_problem",
]


class MapNotFound(HarnessError):
    """No map file is there to read."""

    code = ExitCode.MAP_NOT_FOUND


class NotAMap(HarnessError):
    """The file is not JSON, has no map's outline, or holds a malformed node, edge or type row."""

    code = ExitCode.NOT_A_MAP


class NodeNotFound(HarnessError):
    """An id names no node in the map."""

    code = ExitCode.NODE_NOT_FOUND


#: The most nodes a walk adds at one node because they stand for it across realizing edges.
STAND_INS = 8


class MapIndex:
    """A loaded map with its edges indexed by end and its type hierarchy by parent."""

    def __init__(self, document: Mapping[str, Any], given: Path | None = None) -> None:
        """Index ``document``, which has the map outline ``load_map`` checks; ``given`` is the
        ``--map`` path it was read from, which each command a report suggests carries."""
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in document["nodes"]}
        self._outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._incoming: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for edge in document["edges"]:
            self._outgoing[edge["from"]].append(edge)
            self._incoming[edge["to"]].append(edge)
        self._parents: dict[str, str | None] = {}
        self._subtypes: dict[str, list[str]] = defaultdict(list)
        for row in document.get("type_hierarchy", []):
            parent = row.get("parent")
            self._parents[row["type"]] = parent
            if parent is not None:
                self._subtypes[parent].append(row["type"])
        self.edges: list[dict[str, Any]] = list(document["edges"])
        self.given = given
        # The realizing kinds whose from end is the concrete one, those whose to end is, and all.
        self._concrete_from = frozenset(as_text(k) for k in document.get("realizing_kinds", ()))
        self._concrete_to = frozenset(as_text(k) for k in document.get("realizing_to_kinds", ()))
        self.realizing = self._concrete_from | self._concrete_to
        #: The kinds whose from end belongs to the container at the to end.
        self.grouping = frozenset(as_text(k) for k in document.get("grouping_kinds", ()))
        self._causes = causes(document)
        #: The kinds whose from ends a change to the to end reaches, beside the to end a change to
        #: the from end does.
        self.both_ways = frozenset(as_text(k) for k in document.get("cause_both_kinds", ()))
        #: Whether the map has any cause list; one written before them walks by raw direction.
        self.declares_causes = any(
            f"cause_{cause}_kinds" in document for cause in ("from", "to", "none", "touch")
        )
        self._supporting = [
            (as_text(p), _glob(as_text(p))) for p in document.get("supporting_paths", ())
        ]
        self._support: dict[str, str | None] = {}
        #: Each part type ``periplus map`` found over the whole map, with its share in percent;
        #: ``None`` for a map written before the list, whose part types are counted over itself.
        self.part_types: Mapping[str, int] | None = document.get("part_types")
        #: The mark text of each attribute name the map's ``marks`` header names.
        self.mark_texts: dict[str, str] = {
            as_text(name): as_text(text) for name, text in document.get("marks", {}).items()
        }

    def outgoing(self, id: str) -> list[dict[str, Any]]:
        """The edges leaving ``id``, in map order."""
        return list(self._outgoing.get(id, ()))

    def incoming(self, id: str) -> list[dict[str, Any]]:
        """The edges arriving at ``id``, in map order."""
        return list(self._incoming.get(id, ()))

    def parent(self, type: str) -> str | None:
        """The type ``type`` descends from, or ``None`` for a root or an unlisted type."""
        return self._parents.get(type)

    def subtypes(self, type: str) -> list[str]:
        """The types whose parent is ``type``, sorted."""
        return sorted(self._subtypes.get(type, ()))

    def supporting(self, id: str) -> str | None:
        """The first of the map's ``supporting_paths`` that the file of the node's first location
        matches, or ``None``: the node is not supporting code."""
        if id not in self._support:
            locations = self.nodes[id]["locations"]
            file = as_text(locations[0]["file"]).removeprefix("./") if locations else None
            self._support[id] = next(
                (text for text, pattern in self._supporting if file and pattern.fullmatch(file)),
                None,
            )
        return self._support[id]

    def marks(self, id: str) -> tuple[str, ...]:
        """The mark text of each attribute the node holds that the map's ``marks`` header names,
        in attribute-name order; empty for a map without the header."""
        held = self.nodes[id].get("attributes", {})
        return tuple(self.mark_texts[name] for name in sorted(held) if name in self.mark_texts)

    def declaration_at_to(self, kind: str) -> bool:
        """Whether an edge of ``kind`` runs from a form to the declaration that sets it off."""
        return kind in self._concrete_from and self._causes.get(kind) == "to"

    def cause(self, kind: str) -> str | None:
        """Which end of an edge of ``kind`` sets off the other: ``from``, ``to``, ``none`` for
        neither, ``touch`` when the from end only points at the to end, or ``None`` when the map
        lists the kind under no cause, as every kind of a map written before the cause lists."""
        return self._causes.get(kind)

    def realized(self, kind: str, outward: bool) -> bool:
        """Whether an edge of ``kind``, seen from its from end (``outward``) or its to end, leads to
        the concrete end of a realizing edge."""
        return kind in (self._concrete_to if outward else self._concrete_from)

    def stand_ins(
        self, id: str, inward: bool = False
    ) -> tuple[list[tuple[str, dict[str, Any], str]], int]:
        """The mapped nodes that stand for ``id`` across realizing edges, as (node, edge, the node
        it stands for), breadth first and by (kind, id) at each step, at most ``STAND_INS``; and
        how many more there are.

        The concrete end of a realizing edge stands for the other: the forms of a declaration.
        ``inward`` turns it around: the declarations a form stands for. A node outside the project
        stands for nothing, and nothing stands for it: every class built on a framework would
        stand for its interface.
        """
        found: list[tuple[str, dict[str, Any], str]] = []
        if self.nodes[id]["state"] != "mapped":
            return found, 0
        seen = {id}
        step = [id]
        while step:
            following: list[str] = []
            for at in step:
                held = sorted(
                    [
                        *(
                            (e, "from")
                            for e in self.incoming(at)
                            if self.realized(e["kind"], False)
                        ),
                        *((e, "to") for e in self.outgoing(at) if self.realized(e["kind"], True)),
                    ]
                    if not inward
                    else [
                        *((e, "to") for e in self.outgoing(at) if self.realized(e["kind"], False)),
                        *((e, "from") for e in self.incoming(at) if self.realized(e["kind"], True)),
                    ],
                    key=lambda pair: (pair[0]["kind"], pair[0][pair[1]]),
                )
                for edge, end in held:
                    other = as_text(edge[end])
                    if other in seen or self.nodes[other]["state"] != "mapped":
                        continue
                    seen.add(other)
                    found.append((other, edge, at))
                    following.append(other)
            step = following
        return found[:STAND_INS], max(0, len(found) - STAND_INS)

    def node(self, id: str) -> dict[str, Any]:
        """The node with this id, or ``NodeNotFound`` naming the id and the closest ids."""
        found = self.nodes.get(id)
        if found is not None:
            return found
        close = difflib.get_close_matches(id, sorted(self.nodes), n=5)
        hint = f"; close ids: {', '.join(close)}" if close else ""
        find = f"periplus find{map_flag(self.given)}"
        raise NodeNotFound(
            f"no node has the id '{id}'{hint}; {find} searches the ids",
            {"id": id},
        )


def load_document(start: Path, map_path: Path | None) -> tuple[Path, Any]:
    """Read the map at ``map_path``, or at ``<root>/.periplus/map.json`` when none is given.

    Returns the path and the parsed document. Only the outline is checked: the full schema check
    took 3.1 s of a 3.8 s run on a real site's map, and ``periplus check-map`` runs it.
    """
    path, document = _read(start, map_path)
    version = document.get("periplus_map_version") if isinstance(document, dict) else None
    if not (
        is_whole(version)
        and version >= 0
        and isinstance(document.get("nodes"), list)
        and isinstance(document.get("edges"), list)
    ):
        raise NotAMap(
            f"{path} is not a periplus map: it needs periplus_map_version, nodes and edges",
            {"path": str(path)},
        )
    return path, document


def load_map(start: Path, map_path: Path | None) -> MapIndex:
    """Read the map as ``load_document`` does and index it in memory."""
    try:
        return MapIndex(load_document(start, map_path)[1], map_path)
    except (KeyError, TypeError) as error:
        raise damaged(start, map_path, error) from error


def map_flag(map_path: Path | None) -> str:
    """The `` --map PATH`` a suggested command carries when the run was given one, else empty."""
    return "" if map_path is None else f" --map {shlex.quote(str(map_path))}"


def damaged(start: Path, map_path: Path | None, error: Exception) -> NotAMap:
    """The ``NotAMap`` for a field a navigation command read from a map ``load_map`` accepted."""
    path = _locate(start, map_path)
    check = f"periplus check-map{map_flag(map_path)}"
    return NotAMap(
        f"{path} is damaged: a node, edge or type_hierarchy row or field is missing or malformed "
        f"({type(error).__name__}: {error}); run {check} for the exact error",
        {"path": str(path)},
    )


@contextmanager
def reading_fields(start: Path, map_path: Path | None) -> Iterator[None]:
    """Raise ``damaged``'s ``NotAMap`` for what a missing or malformed map field raises inside.

    ``load_map`` checks only the outline, so a command building its report from node and edge
    fields wraps that building in this, and nothing else.
    """
    try:
        yield
    except (KeyError, TypeError, AttributeError) as error:
        raise damaged(start, map_path, error) from error


def as_json(document: Any) -> str:
    """``document`` as a navigation command's ``--json`` output prints it."""
    return json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def causes(document: Mapping[str, Any]) -> dict[str, str]:
    """The cause of each kind the map's ``cause_<end>_kinds`` lists name, by kind."""
    return {
        as_text(kind): cause
        for cause in ("from", "to", "none", "touch")
        for kind in document.get(f"cause_{cause}_kinds", ())
    }


def as_text(value: Any) -> str:
    """``value``, which a report prints as text; a ``TypeError`` when the map holds a non-string."""
    if not isinstance(value, str):
        raise TypeError(f"expected a string, got {type(value).__name__} {value!r}")
    return value


def is_whole(value: object) -> TypeGuard[int | float]:
    """Whether ``value`` is a whole number, as the schema's ``integer`` is; a ``bool`` is not.

    A float with a whole value such as ``7.0`` counts, and is not converted.
    """
    if isinstance(value, bool):
        return False
    return isinstance(value, int) or (isinstance(value, float) and value.is_integer())


def _locate(start: Path, map_path: Path | None) -> Path:
    """``map_path``, or the default map under the project root above ``start``."""
    if map_path is not None:
        return map_path
    root = find_project_root(start)
    if root is None:
        raise MapNotFound(
            f"no {PROJECT_MARKER}/ directory at or above {start}; "
            "run periplus map first or pass --map",
            {"start": str(start)},
        )
    return root / PROJECT_MARKER / _DEFAULT_MAP


#: The largest file ``LeftOut.naming`` reads.
_MOST_BYTES = 1_000_000


def inputs_path(map_path: Path) -> Path:
    """The inputs record of the map at ``map_path``: beside it, named as the map with a last
    ``.json`` replaced by ``.inputs.json``, or with ``.inputs.json`` added."""
    return map_path.with_name(map_path.name.removesuffix(".json") + ".inputs.json")


@dataclass(frozen=True, slots=True)
class LeftOut:
    """What the map run left out, from the inputs record beside the map, both empty when there is
    no record of this very map: by the last word of a name it has no edge for, how many places in
    each file; and the project files it did not read, with the folder they are in."""

    names: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    not_read: tuple[str, ...] = ()
    root: Path = Path()

    def written_name(self, node: Mapping[str, Any]) -> str:
        """The name of ``node`` as the line that declares it, or its file's name, writes it: the
        longest end of its id found there, else its last word."""
        name = as_text(node["id"]).split("::", 1)[-1]
        ends = [name[m.start() :] for m in re.finditer(r"(?<!\w)\w", name)] or [name]
        for loc in node.get("locations", [])[:1]:
            file = self.root / as_text(loc["file"])
            try:
                lines = file.read_text(encoding="utf-8", errors="replace").split("\n")
            except OSError:
                break
            said = f"{lines[loc['line'] - 1] if loc['line'] <= len(lines) else ''}\n{file.name}"
            return next((end for end in ends if end in said), ends[-1])
        return ends[-1]

    def naming(self, words: Collection[str]) -> tuple[str, ...]:
        """The files not read that hold one of the words as a whole word, in order. A file that is
        gone, larger than ``_MOST_BYTES`` or no text is passed over."""
        if not words or not self.not_read:
            return ()
        sought = re.compile(
            rf"(?<!\w)(?:{'|'.join(re.escape(w) for w in sorted(words))})(?!\w)".encode()
        )
        found = []
        for path in self.not_read:
            file = self.root / path
            try:
                held = b"" if file.stat().st_size > _MOST_BYTES else file.read_bytes()
            except OSError:
                continue
            if b"\0" not in held[:8192] and sought.search(held):
                found.append(path)
        return tuple(found)


def left_out(start: Path, map_path: Path | None) -> LeftOut:
    """What the run that built the map left out."""
    path = _locate(start, map_path)
    try:
        record = json.loads(inputs_path(path).read_text(encoding="utf-8"))
        if record["map"] != short_digest(path.read_bytes()):
            return LeftOut()
        return LeftOut(
            {
                str(w): {str(f): int(n) for f, n in at.items()}
                for w, at in record["skipped_names"].items()
            },
            tuple(str(file) for file in record["not_read"]),
            path.parent / str(record["root"]),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return LeftOut()


def _read(start: Path, map_path: Path | None) -> tuple[Path, Any]:
    """Find the map as ``load_map`` does and parse it as JSON, unchecked; a cover is read with
    its sheets as the one document they hold."""
    map_path = _locate(start, map_path)
    document = _parse(map_path)
    if is_cover(document):
        try:
            return map_path, _whole(map_path, document, _sheets(map_path, document))
        except (KeyError, TypeError, AttributeError) as error:
            raise NotAMap(
                f"{map_path} is a damaged cover ({type(error).__name__}: {error}); "
                "run periplus map",
                {"path": str(map_path)},
            ) from error
    return map_path, document


def _parse(map_path: Path) -> Any:  # noqa: ANN401 - parsed JSON
    """The JSON in the file at ``map_path``, unchecked."""
    if not map_path.is_file():
        raise MapNotFound(f"no map at {map_path}; run periplus map", {"path": str(map_path)})
    try:
        return json.loads(map_path.read_text(encoding="utf-8"))
    except OSError as error:
        raise MapNotFound(f"cannot read {map_path}: {error}", {"path": str(map_path)}) from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise NotAMap(f"{map_path} is not JSON: {error}", {"path": str(map_path)}) from error


def is_cover(document: object) -> bool:
    """Whether a parsed map file is a cover, whose sheets hold the nodes and edges."""
    return isinstance(document, dict) and "periplus_cover_version" in document


def reads(target: Path, path: Path) -> bool:
    """Whether writing ``target`` would overwrite the map read from ``path``: the file itself or a
    sheet its cover lists."""
    if target.resolve() == path.resolve():
        return True
    # A sheet the read found exists, so a target that does not cannot be one.
    if not target.is_file():
        return False
    cover = _parse(path)
    return is_cover(cover) and target.resolve() in {
        (path.parent / row["file"]).resolve() for row in cover["sheets"]
    }


def sheet_folder_problem(flag: str, target: Path) -> Problem | None:
    """The problem with writing one map file to ``target`` under a project's sheet folder,
    ``.periplus/map/``, which the default map's writer alone writes; ``None`` elsewhere."""
    for folder in target.resolve().parents:
        if folder.name == SHEETS and folder.parent.name == PROJECT_MARKER:
            message = (
                f"{flag} {target} is under {folder}, where a map's sheets are written; "
                "choose another file"
            )
            return Problem(ExitCode.OUTPUT_UNWRITABLE, message, {"path": str(target)})
    return None


def out_problem(target: Path, path: Path) -> Problem | None:
    """Why ``--out`` may not write ``target`` when the map read is at ``path``, or ``None``."""
    if reads(target, path):
        message = f"--out {target} is the map being read; choose another file"
        return Problem(ExitCode.OUTPUT_UNWRITABLE, message, {"path": str(target)})
    return sheet_folder_problem("--out", target)


def _sheets(path: Path, cover: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Each sheet the cover at ``path`` lists, as its ``file`` and its parsed document."""
    return [
        (as_text(row["file"]), _sheet(path, as_text(row["file"]), row["digest"]))
        for row in cover["sheets"]
    ]


def _whole(path: Path, cover: Mapping[str, Any], sheets: list[tuple[str, Any]]) -> dict[str, Any]:
    """The map document the cover at ``path`` and its sheets hold, nodes by id and edges by (kind,
    from, to); ``NotAMap`` for a sheet listed twice or a node held by two sheets."""
    held: dict[str, str] = {}
    listed: set[str] = set()
    for file, sheet in sheets:
        if file in listed:
            raise NotAMap(
                f"{path} lists the sheet {file} twice; run periplus map",
                {"path": str(path), "sheet": file},
            )
        listed.add(file)
        for node in sheet["nodes"]:
            if node["id"] in held:
                raise NotAMap(
                    f"{path}: the node {node['id']} is in {held[node['id']]} and in {file}; "
                    "run periplus map",
                    {"path": str(path), "sheet": file},
                )
            held[node["id"]] = file
    nodes = [node for _, sheet in sheets for node in sheet["nodes"]]
    edges = [edge for _, sheet in sheets for edge in sheet["edges"]]
    return {
        **cover["map"],
        "nodes": sorted(nodes, key=lambda n: n["id"]),
        "edges": sorted(edges, key=lambda e: (e["kind"], e["from"], e["to"])),
    }


def _sheet(path: Path, file: str, digest: object) -> Any:  # noqa: ANN401 - parsed JSON
    """The sheet the cover at ``path`` lists as ``file``; ``NotAMap`` for one outside the cover's
    folder, missing, changed since the cover was written, or not JSON."""
    reason = "is outside the cover's folder"
    if not PurePosixPath(file).is_absolute() and ".." not in PurePosixPath(file).parts:
        try:
            data = (path.parent / file).read_bytes()
            reason = "does not match its digest"
            if short_digest(data) == digest:
                reason = "is not JSON"
                return json.loads(data.decode("utf-8"))
        except OSError:
            reason = "cannot be read"
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    raise NotAMap(
        f"{path} lists the sheet {file}, which {reason}; run periplus map",
        {"path": str(path), "sheet": file},
    )
