"""A map with two or more units written as a cover and sheets.

The layout is a function of the map document and the unit types alone. Each unit folder is one
sheet, holding the files at or below it that no nearer unit folder holds. Each other folder is one
sheet, holding its own files. Nodes with no location are one sheet. A node lives in the sheet of
its first location's file, an edge in its from node's.
"""

from __future__ import annotations

import json
import os
import posixpath
import stat
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from periplus.engine.emit import render
from periplus.mapshared import SHEETS, short_digest

__all__ = [
    "cover_and_sheets",
    "delete_stale",
    "homes",
    "leftovers",
    "listed_sheets",
    "replace_file",
    "sheet_files",
    "splits",
    "write_split",
]

#: The ending of every sheet file.
SHEET_ENDING = ".json"
_Row = dict[str, Any]
#: A sheet's text and its node and edge counts.
_Sheet = tuple[str, int, int]


def _escaped(path: str) -> str:
    """``path`` with a ``~`` added to each segment that ends in ``.json`` or ``~`` or starts with
    ``@``, so no source path takes a reserved name or a sheet's name."""
    return "/".join(
        f"{part}~" if part.endswith((SHEET_ENDING, "~")) or part.startswith("@") else part
        for part in path.split("/")
    )


def _folder_sheet(folder: str) -> str:
    return f"{SHEETS}/@root.json" if folder == "" else f"{SHEETS}/{_escaped(folder)}{SHEET_ENDING}"


def _unit_nodes(document: Mapping[str, Any], unit_types: Iterable[str]) -> list[Mapping[str, Any]]:
    """The mapped nodes whose type ``unit_types`` lists, or a type below one it lists."""
    parents = {row["type"]: row.get("parent") for row in document.get("type_hierarchy", ())}
    named = set(unit_types)

    def is_unit(node_type: str | None) -> bool:
        seen: set[str] = set()
        while node_type is not None and node_type not in seen:
            if node_type in named:
                return True
            seen.add(node_type)
            node_type = parents.get(node_type)
        return False

    return [n for n in document["nodes"] if n["state"] == "mapped" and is_unit(n["type"])]


def splits(document: Mapping[str, Any], unit_types: Iterable[str]) -> bool:
    """Whether the default map is written as a cover and sheets: it holds two or more units."""
    return len(_unit_nodes(document, unit_types)) >= 2


def _unit_folders(document: Mapping[str, Any], unit_types: Iterable[str]) -> dict[str, str]:
    """Each unit folder with the least id of the mapped unit nodes located in it."""
    found: dict[str, str] = {}
    for node in _unit_nodes(document, unit_types):
        for location in node["locations"]:
            folder = posixpath.dirname(location["file"])
            found[folder] = min(found.get(folder, node["id"]), node["id"])
    return found


def _group(file: str, units: Mapping[str, str]) -> str:
    """The nearest unit folder at or above ``file``; ``""`` when none is, or the root is one."""
    folder = posixpath.dirname(file)
    while folder not in units and folder:
        folder = posixpath.dirname(folder)
    return folder


class _Layout:
    def __init__(self, document: Mapping[str, Any]) -> None:
        self.edges: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for edge in document["edges"]:
            self.edges[edge["from"]].append(edge)
        self.sheets: dict[str, tuple[str, _Row]] = {}
        #: The sheet names laid out so far, case-folded, since some file systems ignore case.
        self.folded: set[str] = set()
        #: The sheet each node is laid out in, by id.
        self.homes: dict[str, str] = {}

    def body(self, nodes: Sequence[dict[str, Any]]) -> _Sheet:
        edges = sorted(
            (e for n in nodes for e in self.edges.get(n["id"], ())),
            key=lambda e: (e["kind"], e["from"], e["to"]),
        )
        text = render({"edges": edges, "nodes": list(nodes), "periplus_sheet_version": 0})
        return text, len(nodes), len(edges)

    def add(
        self,
        file: str,
        held: Sequence[dict[str, Any]],
        sheet: _Sheet,
        folder: str | None,
        unit: str | None,
    ) -> None:
        if file.casefold() in self.folded:
            raise RuntimeError(f"engine fault: two sheets named {file} in one layout")
        self.folded.add(file.casefold())
        text, nodes, edges = sheet
        self.homes.update((node["id"], file) for node in held)
        self.sheets[file] = (
            text,
            {
                "digest": short_digest(text.encode("utf-8")),
                "edges": edges,
                "file": file,
                "folder": folder,
                "nodes": nodes,
                "unit": unit,
            },
        )


def _laid_out(document: Mapping[str, Any], unit_types: Sequence[str]) -> _Layout:
    units = _unit_folders(document, unit_types)
    layout = _Layout(document)
    # Keyed by the sheet name case-folded: folders whose names differ only by case share the
    # sheet of the first in sorted order, so the layout is the same on every file system. The
    # sheet's unit is that of the first folder in the group that is a unit.
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    grouped: dict[str, set[str]] = defaultdict(set)
    unlocated: list[dict[str, Any]] = []
    for node in document["nodes"]:
        if node["locations"]:
            file = node["locations"][0]["file"]
            unit = _group(file, units)
            folder = unit if unit in units else posixpath.dirname(file)
            key = _folder_sheet(folder).casefold()
            grouped[key].add(folder)
            groups[key].append(node)
        else:
            unlocated.append(node)
    for key in sorted(groups):
        held, folder = groups[key], min(grouped[key])
        node_id = next((units[f] for f in sorted(grouped[key]) if f in units), None)
        layout.add(_folder_sheet(folder), held, layout.body(held), folder, node_id)
    if unlocated:
        layout.add(f"{SHEETS}/@unlocated.json", unlocated, layout.body(unlocated), None, None)
    return layout


def homes(
    document: Mapping[str, Any], unit_types: Sequence[str]
) -> tuple[dict[str, str], dict[str, _Row]]:
    """The sheet the layout gives each node, by id, and the cover row of each sheet, by file."""
    layout = _laid_out(document, unit_types)
    return layout.homes, {file: row for file, (_, row) in layout.sheets.items()}


def cover_and_sheets(
    document: Mapping[str, Any], unit_types: Sequence[str]
) -> tuple[str, dict[str, str]]:
    """The cover's text and each sheet's text by its path from the cover's folder."""
    layout = _laid_out(document, unit_types)
    cover = {
        "map": {k: v for k, v in document.items() if k not in ("nodes", "edges")},
        "periplus_cover_version": 0,
        "sheets": [layout.sheets[file][1] for file in sorted(layout.sheets)],
        "unit_types": sorted(set(unit_types)),
    }
    return render(cover), {file: text for file, (text, _) in layout.sheets.items()}


def listed_sheets(cover_path: Path) -> set[str]:
    """The sheets the cover at ``cover_path`` lists under the sheets folder; empty for a single
    file, a missing one or one that is not a cover."""
    try:
        cover = json.loads(cover_path.read_text(encoding="utf-8"))
        rows = cover["sheets"] if "periplus_cover_version" in cover else []
        files = {row["file"] for row in rows}
    except (OSError, ValueError, TypeError, KeyError):
        return set()
    return {
        f
        for f in files
        if isinstance(f, str)
        and f.startswith(f"{SHEETS}/")
        and f.endswith(SHEET_ENDING)
        and ".." not in f.split("/")
    }


def replace_file(path: Path, data: bytes) -> None:
    """Write ``data`` to a temporary file beside ``path``, or beside the file a link at ``path``
    names, and rename it into place; a file already there keeps its mode."""
    if path.is_symlink():
        path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(data)
    if path.exists():
        temporary.chmod(stat.S_IMODE(path.stat().st_mode))
    temporary.replace(path)


def leftovers(folder: Path) -> set[str]:
    """The temporary sheet files an interrupted write left under ``folder``'s sheets folder, as
    paths from ``folder``."""
    return {
        found.relative_to(folder).as_posix()
        for found in (folder / SHEETS).rglob(".*.json.tmp")
        if found.is_file()
    }


def write_split(target: Path, cover: str, sheets: Mapping[str, str]) -> None:
    """Write each sheet and then the cover at ``target``."""
    for file in sorted(sheets):
        replace_file(target.parent / file, sheets[file].encode("utf-8"))
    replace_file(target, cover.encode("utf-8"))


def sheet_files(folder: Path) -> set[str]:
    """Every ``.json`` file under ``folder``'s sheets folder, as paths from ``folder``; a linked
    folder is not entered, and a sheets folder that is itself a link gives none."""
    root = folder / SHEETS
    if root.is_symlink():
        return set()
    return {
        (Path(here) / name).relative_to(folder).as_posix()
        for here, _, names in os.walk(root)
        for name in names
        if name.endswith(SHEET_ENDING)
    }


def delete_stale(folder: Path, stale: Iterable[str]) -> None:
    """Delete each sheet in ``stale``, a path from ``folder``, and the folders left empty."""
    for file in sorted(stale):
        path = folder / file
        path.unlink(missing_ok=True)
        parent = path.parent
        while parent != folder and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
