"""``periplus check-map``: check a written map against the map schema.

The navigation commands check only a map's outline, so a deep schema error is reported here. The
map is found as ``load_map`` finds it, and the errors are sorted as ``periplus map`` sorts them.
A cover is checked against the cover schema, each sheet against the sheet schema, the document
they hold against the map schema, and then the sheets against each other and the layout rule.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from periplus.errors import ExitCode, HarnessError, Problem
from periplus.layout import PROJECT_MARKER
from periplus.mapshared import _DEFAULT_MAP, MAP_SCHEMA, SHEETS, first_error
from periplus.navigate.mapfile import _locate, _parse, _sheets, _whole, is_cover
from periplus.report import _escape, _json_problem, error_line
from periplus.validate import _schema

__all__ = ["RENDERERS", "CheckReport", "render_json", "render_text", "run"]


@dataclass(frozen=True, slots=True)
class CheckReport:
    """The map checked, or ``None`` when none was found, and what is wrong with it."""

    map_path: str | None
    problems: tuple[Problem, ...]

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)


#: What a cover holds. The ``map`` header and the sheets' nodes and edges are checked as the map
#: document they rebuild, against the map schema.
_COVER_SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["map", "periplus_cover_version", "sheets", "unit_types"],
    "properties": {
        "map": {"type": "object", "propertyNames": {"not": {"enum": ["nodes", "edges"]}}},
        "periplus_cover_version": {"const": 0},
        "sheets": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["digest", "edges", "file", "folder", "nodes", "unit"],
                "properties": {
                    "digest": {"type": "string", "pattern": "^[0-9a-f]{16}$"},
                    "edges": {"type": "integer", "minimum": 0},
                    "file": {"type": "string"},
                    "folder": {"type": ["string", "null"]},
                    "nodes": {"type": "integer", "minimum": 0},
                    "unit": {"type": ["string", "null"]},
                },
            },
        },
        "unit_types": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
    },
}

#: What a sheet holds; ``$defs`` is the map schema's, added when it is read.
_SHEET_SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["edges", "nodes", "periplus_sheet_version"],
    "properties": {
        "edges": {"type": "array", "items": {"$ref": "#/$defs/edge"}},
        "nodes": {"type": "array", "items": {"$ref": "#/$defs/node"}},
        "periplus_sheet_version": {"const": 0},
    },
}


def run(start: Path, map_path: Path | None) -> CheckReport:
    """Check the map at ``map_path``, or at ``<root>/.periplus/map.json`` when none is given."""
    try:
        path = _locate(start, map_path)
        document = _parse(path)
        if is_cover(document):
            wrong = _cover_problem(path, document)
            if wrong is not None:
                problem = Problem(ExitCode.NOT_A_MAP, wrong, {"path": str(path)})
                return CheckReport(str(path), (problem,))
            return CheckReport(str(path), ())
    except HarnessError as error:
        found = error.detail.get("path")
        return CheckReport(str(found) if found is not None else None, (error.problem(),))
    wrong = _map_problem(path, document)
    # A single file at the default map's place has no sheets, so each one beside it is stray.
    if wrong is None and path.name == _DEFAULT_MAP and path.parent.name == PROJECT_MARKER:
        wrong = _stray(path, set(), "the map is one file")
    if wrong is not None:
        problem = Problem(ExitCode.NOT_A_MAP, wrong, {"path": str(path)})
        return CheckReport(str(path), (problem,))
    return CheckReport(str(path), ())


def _map_problem(path: Path, document: object) -> str | None:
    """The first map schema error in ``document``, read from ``path``, as a message."""
    invalid = first_error(Draft202012Validator(_schema(MAP_SCHEMA)).iter_errors(document))
    return None if invalid is None else f"{path} does not match the map schema: {invalid.message}"


def _cover_problem(path: Path, cover: Mapping[str, Any]) -> str | None:
    """The first thing wrong with the cover at ``path`` and its sheets, as a message; ``NotAMap``
    for a sheet the reader refuses."""
    invalid = first_error(Draft202012Validator(_COVER_SCHEMA).iter_errors(cover))
    if invalid is not None:
        return f"{path} does not match the cover schema: {invalid.message}"
    sheets = _sheets(path, cover)
    wrong = _sheet_schema_problem(path, sheets)
    if wrong is not None:
        return wrong
    document = _whole(path, cover, sheets)
    wrong = _map_problem(path, document)
    if wrong is not None:
        return wrong
    held = {node["id"]: file for file, sheet in sheets for node in sheet["nodes"]}
    return (
        _edge_problem(path, sheets, held)
        or _layout_problem(path, cover, document, held, dict(sheets))
        or _counts_problem(path, document)
        or _stray(path, {file for file, _ in sheets}, "the cover does not list it")
    )


def _sheet_schema_problem(path: Path, sheets: list[tuple[str, Any]]) -> str | None:
    """The first sheet the cover at ``path`` lists that does not match the sheet schema."""
    sheet_schema = Draft202012Validator({**_SHEET_SCHEMA, "$defs": _schema(MAP_SCHEMA)["$defs"]})
    for file, sheet in sheets:
        invalid = first_error(sheet_schema.iter_errors(sheet))
        if invalid is not None:
            return (
                f"{path} lists the sheet {file}, which does not match the sheet schema: "
                f"{invalid.message}"
            )
    return None


def _edge_problem(path: Path, sheets: list[tuple[str, Any]], held: Mapping[str, str]) -> str | None:
    """The first edge that names a node no sheet holds, or that sits in a sheet other than its
    ``from`` node's; ``held`` gives the sheet of each node."""
    for file, sheet in sheets:
        for edge in sheet["edges"]:
            for end in (edge["from"], edge["to"]):
                if end not in held:
                    return (
                        f"{path}: {file} holds an edge that names {end}, which no sheet holds; "
                        "run periplus map"
                    )
            if held[edge["from"]] != file:
                return (
                    f"{path}: {file} holds an edge from {edge['from']}, whose node is in "
                    f"{held[edge['from']]}; run periplus map"
                )
    return None


def _layout_problem(
    path: Path,
    cover: Mapping[str, Any],
    document: Mapping[str, Any],
    held: Mapping[str, str],
    bodies: Mapping[str, Any],
) -> str | None:
    """The first node in a sheet other than the one the layout gives it, or the first cover row
    that differs from its sheet or from the layout's row."""
    from periplus.sheets import homes

    laid, rows = homes(document, cover["unit_types"])
    for id in sorted(held):
        if held[id] != laid[id]:
            return (
                f"{path}: {held[id]} holds the node {id}, which the layout puts in {laid[id]}; "
                "run periplus map"
            )
    for row in cover["sheets"]:
        wrong = _row_problem(path, row, bodies[row["file"]], rows)
        if wrong is not None:
            return wrong
    return None


def _row_problem(
    path: Path, row: Mapping[str, Any], body: Mapping[str, Any], rows: Mapping[str, Any]
) -> str | None:
    """What the cover row says that its sheet ``body`` or the layout's ``rows`` do not."""
    file = row["file"]
    for key in ("nodes", "edges"):
        if row[key] != len(body[key]):
            return (
                f"{path}: its row for {file} says {key} {row[key]}, and the sheet holds "
                f"{len(body[key])}; run periplus map"
            )
    if file not in rows:
        return f"{path}: lists the sheet {file}, which the layout does not give; run periplus map"
    for key in ("folder", "unit"):
        if row[key] != rows[file][key]:
            return (
                f"{path}: its row for {file} says {key} {json.dumps(row[key])}, and the "
                f"layout gives {json.dumps(rows[file][key])}; run periplus map"
            )
    return None


def _counts_problem(path: Path, document: Mapping[str, Any]) -> str | None:
    """A message when the cover header's counts differ from its sheets' nodes and edges."""
    from periplus.engine.emit import counts

    if document.get("counts") != counts(document["nodes"], document["edges"]):
        return (
            f"{path}: its counts do not match the nodes and edges its sheets hold; run periplus map"
        )
    return None


def _stray(path: Path, listed: set[str], why: str) -> str | None:
    """The first ``.json`` file under the sheets folder beside the map at ``path`` that ``listed``
    does not hold, as a message saying ``why`` it is stray."""
    stray = sorted(
        found.relative_to(path.parent).as_posix()
        for found in (path.parent / SHEETS).rglob("*.json")
        if found.is_file()
    )
    for file in stray:
        if file not in listed:
            return f"{path}: {file} is under {SHEETS}/ and {why}; delete it"
    return None


def render_text(report: CheckReport) -> str:
    """One line: the map matches the schema, or the problem."""
    if not report.problems and report.map_path is not None:
        return f"{_escape(report.map_path)} matches the map schema\n"
    return "".join(f"{error_line(problem)}\n" for problem in report.problems)


def render_json(report: CheckReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    payload = {
        "map": report.map_path,
        "valid": not report.problems,
        "problems": [_json_problem(p) for p in report.problems],
    }
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


#: The formats ``check-map --format`` offers. ``cli.build_parser`` writes the same two names as a
#: literal, because ``cli`` may not import this module.
RENDERERS: Mapping[str, Callable[[CheckReport], str]] = {
    "text": render_text,
    "json": render_json,
}
