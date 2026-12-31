"""``periplus diff``: a thing or edge whose only changed field is ``locations`` moved, and is
counted, not listed, unless ``--moves``; a real change names each changed field with its old and
new value.

A tiny pair of maps:

- ``f::moved`` and ``f::also`` only move down a line: moved.
- ``r::route`` changes its attribute ``methods``, gains ``csrf``, loses ``path`` and keeps
  ``title``.
- ``f::shift`` moves and changes its type: changed, with the type, not the locations, detailed.
- the edge ``calls f::moved -> f::also`` only moves: moved.
- the edge ``calls f::also -> f::moved`` changes its confidence, ``registers f::shift ->
  r::route`` its attribute ``key``, and ``calls f::shift -> f::also`` its occurrences.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from _navigate import _document, _edge, _node, _prov
from jsonschema import Draft202012Validator

from periplus.cli import main
from periplus.navigate import diff

NAV = json.loads(
    (Path(__file__).parents[1] / "src/periplus/contract/schema/navigation.schema.json").read_text(
        encoding="utf-8"
    )
)


def _route(**attributes: Any) -> dict[str, Any]:
    return _node("r::route", "t.route", line=2, attributes=attributes)


def _pair(root: Path) -> tuple[Path, Path]:
    old_nodes = [
        _node("f::moved", "t.function", line=3),
        _node("f::also", "t.function", line=9),
        _node("f::shift", "t.function", line=5),
        _route(methods=["POST"], path="/q", title="Q"),
    ]
    new_nodes = [
        _node("f::moved", "t.function", line=4),
        _node("f::also", "t.function", line=10),
        _node("f::shift", "t.method", line=6),
        _route(methods=["GET"], csrf="TRUE", title="Q"),
    ]
    old_edges = [
        _edge("calls", "f::moved", "f::also", 3),
        _edge("calls", "f::also", "f::moved", 9),
        {**_edge("registers", "f::shift", "r::route", 5), "attributes": {"key": "#a"}},
        _edge("calls", "f::shift", "f::also", 5),
    ]
    new_edges = [
        _edge("calls", "f::moved", "f::also", 4),
        _edge("calls", "f::also", "f::moved", 9, _prov("declared")),
        {**_edge("registers", "f::shift", "r::route", 5), "attributes": {"key": "#b"}},
        _edge("calls", "f::shift", "f::also", 5, occurrences=3),
    ]
    old, new = root / "old.json", root / "new.json"
    old.write_text(json.dumps(_document(old_nodes, old_edges)), encoding="utf-8")
    new.write_text(json.dumps(_document(new_nodes, new_edges)), encoding="utf-8")
    return old, new


def test_a_move_is_counted_and_not_listed_as_changed(tmp_path: Path) -> None:
    report = diff.run(tmp_path, *_pair(tmp_path))
    assert report.things is not None and report.edges is not None

    assert [r.id for r in report.things["changed"].items] == ["f::shift", "r::route"]
    assert (report.things["moved"].total, report.things["moved"].items) == (2, ())
    assert [r.target for r in report.edges["changed"].items] == ["f::moved", "f::also", "r::route"]
    assert (report.edges["moved"].total, report.edges["moved"].items) == (1, ())


def test_the_count_lines_give_the_moves_and_the_report_names_the_option(tmp_path: Path) -> None:
    lines = diff.render_text(diff.run(tmp_path, *_pair(tmp_path))).splitlines()

    assert "things: 0 added, 0 removed, 2 changed, 2 moved" in lines
    assert "edges: 0 added, 0 removed, 2 changed, 1 moved" in lines
    assert "changed in the rule or its confidence alone: 1 edge (--by-rule lists them)" in lines
    assert "  changed by type: t.method 1, t.route 1" in lines
    assert not any("moved:" in line for line in lines)
    assert lines[-1] == "--moves lists the things and edges that only moved"


def test_moves_lists_them_after_the_changes(tmp_path: Path) -> None:
    lines = diff.render_text(diff.run(tmp_path, *_pair(tmp_path), moves=True)).splitlines()

    start = lines.index("things moved:")
    assert lines[start : start + 3] == [
        "things moved:",
        "  f::also  t.function  (locations)",
        "  f::moved  t.function  (locations)",
    ]
    assert lines[lines.index("edges moved:") + 1] == "  calls  f::moved -> f::also  (locations)"
    assert "--moves lists the things and edges that only moved" not in lines


def test_a_changed_thing_names_each_field_with_its_old_and_new_value(tmp_path: Path) -> None:
    lines = diff.render_text(diff.run(tmp_path, *_pair(tmp_path))).splitlines()

    start = lines.index("things changed:")
    assert lines[start : start + 7] == [
        "things changed:",
        "  f::shift  t.method  (locations, type)",
        '    type: "t.function" -> "t.method"',
        "  r::route  t.route  (attributes)",
        '    csrf: added "TRUE"',
        '    methods: ["POST"] -> ["GET"]',
        '    path: removed "/q"',
    ]


def test_a_changed_edge_names_each_field_with_its_old_and_new_value(tmp_path: Path) -> None:
    lines = diff.render_text(diff.run(tmp_path, *_pair(tmp_path))).splitlines()

    start = lines.index("edges changed:")
    assert lines[start : start + 5] == [
        "edges changed:",
        "  calls  f::shift -> f::also  (occurrences)",
        "    occurrences: 2 -> 3",
        "  registers  f::shift -> r::route  (attributes)",
        '    key: "#a" -> "#b"',
    ]


def test_the_limit_counts_real_changes_only(tmp_path: Path) -> None:
    lines = diff.render_text(diff.run(tmp_path, *_pair(tmp_path), limit=2)).splitlines()

    start = lines.index("things changed:")
    assert lines[start + 1].startswith("  f::shift")
    assert not any("showing" in line for line in lines[start:])


def test_json_carries_the_details_and_the_moves(tmp_path: Path) -> None:
    document = json.loads(diff.render_json(diff.run(tmp_path, *_pair(tmp_path))))

    route = document["things"]["changed"]["items"][1]
    assert route["fields"] == ["attributes"]
    assert route["details"] == [
        {"field": "attributes", "name": "csrf", "change": "added", "new": "TRUE"},
        {
            "field": "attributes",
            "name": "methods",
            "change": "changed",
            "old": ["POST"],
            "new": ["GET"],
        },
        {"field": "attributes", "name": "path", "change": "removed", "old": "/q"},
    ]
    shift = document["things"]["changed"]["items"][0]
    assert shift["details"] == [
        {"field": "type", "change": "changed", "old": "t.function", "new": "t.method"}
    ]
    assert document["things"]["moved"] == {"items": [], "total": 2, "shown": 0, "truncated": True}
    assert document["edges"]["moved"]["total"] == 1
    assert document["things"]["added"]["items"] == []
    assert list(Draft202012Validator(NAV).iter_errors(document)) == []


def test_json_with_moves_lists_them(tmp_path: Path) -> None:
    document = json.loads(diff.render_json(diff.run(tmp_path, *_pair(tmp_path), moves=True)))

    assert document["things"]["moved"]["items"] == [
        {
            "id": "f::also",
            "type": "t.function",
            "state": "mapped",
            "fields": ["locations"],
            "details": [],
        },
        {
            "id": "f::moved",
            "type": "t.function",
            "state": "mapped",
            "fields": ["locations"],
            "details": [],
        },
    ]
    assert list(Draft202012Validator(NAV).iter_errors(document)) == []


def test_by_rule_counts_the_moves_and_lists_them_only_when_asked(tmp_path: Path) -> None:
    hidden = diff.run(tmp_path, *_pair(tmp_path), by_rule=True)
    shown = diff.run(tmp_path, *_pair(tmp_path), by_rule=True, moves=True)
    assert hidden.rules is not None and shown.rules is not None

    (group,) = hidden.rules
    assert [r.row.id for r in group.things["changed"].items] == ["f::shift", "r::route"]
    assert (group.things["moved"].total, group.things["moved"].items) == (2, ())
    assert [r.row.id for r in shown.rules[0].things["moved"].items] == ["f::also", "f::moved"]
    text = diff.render_text(hidden)
    assert "php/r: things 0 added, 0 removed, 2 changed, 0 reassigned, 2 moved;" in text
    assert '      methods: ["POST"] -> ["GET"]\n' in text
    document = json.loads(diff.render_json(shown))
    assert document["by_rule"][0]["things"]["moved"]["shown"] == 2
    assert list(Draft202012Validator(NAV).iter_errors(document)) == []


def test_ids_of_changed_leave_the_moves_out_unless_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old, new = _pair(tmp_path)

    assert main(["diff", str(old), str(new), "--ids", "--change", "changed"]) == 0
    assert capsys.readouterr().out == "f::shift\nr::route\n"
    assert main(["diff", str(old), str(new), "--ids", "--change", "changed", "--moves"]) == 0
    assert capsys.readouterr().out == "f::also\nf::moved\nf::shift\nr::route\n"


def test_an_added_thing_and_an_edge_end_show_their_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    here = _node("f::here", "t.function", line=3)
    gone = _node("f::gone", "t.function", "boundary")
    fresh = _node("f::fresh", "t.function", "unresolved")
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text(json.dumps(_document([here, gone], [_edge("calls", "f::here", "f::gone", 3)])))
    new.write_text(json.dumps(_document([here, fresh], [_edge("calls", "f::here", "f::fresh", 3)])))

    main(["diff", str(old), str(new)])
    text = capsys.readouterr().out
    assert "  f::fresh  t.function  unresolved\n" in text
    assert "  f::gone  t.function  boundary\n" in text
    assert "  calls  f::here -> f::fresh (unresolved)\n" in text
    assert "  calls  f::here -> f::gone (boundary)\n" in text

    main(["diff", str(old), str(new), "--format", "json"])
    document = json.loads(capsys.readouterr().out)
    assert document["things"]["added"]["items"][0]["state"] == "unresolved"
    edge = document["edges"]["removed"]["items"][0]
    assert (edge["from_state"], edge["to_state"]) == ("mapped", "boundary")
    Draft202012Validator(NAV).validate(document)


def test_the_moves_hint_names_the_renumbered_things(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    one, other = (_node(f"f::run|part#{n}", "t.part", line=n, attributes={"n": n}) for n in (1, 2))
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text(json.dumps(_document([one, other], [])))
    new.write_text(json.dumps(_document([{**other, "id": one["id"]}], [])))

    main(["diff", str(old), str(new)])
    said = capsys.readouterr().out
    assert "things: 0 added, 1 removed, 0 changed, 1 renumbered, 0 moved" in said
    assert "--moves lists the things and edges that only moved or took another number" in said
    main(["diff", str(old), str(new), "--moves"])
    assert "f::run|part#1  t.part  mapped  (was f::run|part#2)" in capsys.readouterr().out


def _per_place(root: Path, name: str, node_id: str, line: int, *values: str) -> Path:
    """A map whose one edge writes a value for each line it stands on."""
    differs = [{"file": "f.txt", "line": line + n, "value": v} for n, v in enumerate(values)]
    edge = {**_edge("reads", node_id, "f::c", line), "attributes": {"read": {"differs": differs}}}
    path = root / name
    nodes = [_node("f::c", "t.function", line=1), _node(node_id, "t.function", line=line)]
    path.write_text(json.dumps(_document(nodes, [edge])), encoding="utf-8")
    return path


def test_a_value_written_per_line_that_only_moved_is_no_change(tmp_path: Path) -> None:
    old = _per_place(tmp_path, "old.json", "f::a", 3, "x", "y")
    moved = _per_place(tmp_path, "moved.json", "f::a", 8, "x", "y")
    other = _per_place(tmp_path, "other.json", "f::a", 8, "x", "z")
    report = diff.run(tmp_path, old, moved)
    assert (report.edges["changed"].total, report.edges["moved"].total) == (0, 1)
    assert diff.run(tmp_path, old, other).edges["changed"].total == 1


def test_a_value_written_per_line_that_only_moved_still_pairs_a_rename(tmp_path: Path) -> None:
    old = _per_place(tmp_path, "old.json", "f::a", 3, "x", "y")
    new = _per_place(tmp_path, "new.json", "f::b", 8, "x", "y")
    report = diff.run(tmp_path, old, new)
    assert [(r.old, r.new) for r in report.renames] == [("f::a", "f::b")]
