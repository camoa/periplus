"""``periplus diff`` names a rename only for a thing the project declares, names every one of
them, and says when a thing gone and a new one may be one thing moved."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _navigate import _document, _edge, _node, _prov

from periplus.navigate import diff


def _diff(root: Path, *maps: tuple[list[dict[str, Any]], list[dict[str, Any]]]) -> diff.DiffReport:
    paths = []
    for name, (nodes, edges) in zip(("old.json", "new.json"), maps, strict=True):
        paths.append(root / name)
        paths[-1].write_text(json.dumps(_document(nodes, edges)), encoding="utf-8")
    report = diff.run(root, *paths)
    assert report.problems == ()
    return report


def _listed(report: diff.DiffReport, change: str) -> list[str]:
    assert report.things is not None and report.edges is not None
    ends = [f"{r.source} {r.target}" for r in report.edges[change].items]
    return [*(r.id for r in report.things[change].items), *ends]


def test_a_call_of_another_outside_function_is_no_rename(tmp_path: Path) -> None:
    def one(name: str) -> Any:
        nodes = [_node("fn::app.run", line=1), _node(f"fn::lib.{name}", state="boundary")]
        return nodes, [_edge("calls", "fn::app.run", f"fn::lib.{name}", 2)]

    report = _diff(tmp_path, one("stop"), one("halt"))
    assert report.renames == ()
    assert _listed(report, "added") == ["fn::lib.halt", "fn::app.run fn::lib.halt"]
    assert _listed(report, "removed") == ["fn::lib.stop", "fn::app.run fn::lib.stop"]


def test_each_renamed_thing_has_its_row_and_a_call_by_that_name_has_none(tmp_path: Path) -> None:
    """A class's method and the interface's, renamed in one change; ``$x->name`` in another
    method is a call by that name the map ties to neither."""

    def one(name: str) -> Any:
        nodes = [
            _node("type::Own", line=1),
            _node("type::Face", line=1, file="src/f.php"),
            _node(f"fn::Own::{name}", line=3),
            _node(f"fn::Face::{name}", line=3, file="src/f.php"),
            _node("fn::Own::run", line=9),
            _node(f"site::Own::run::$x->{name}", "t.site", line=10),
        ]
        edges = [
            _edge("has", "type::Own", f"fn::Own::{name}", 3),
            _edge("has", "type::Face", f"fn::Face::{name}", 3),
            _edge("fills", f"fn::Own::{name}", f"fn::Face::{name}", 3),
            _edge("calls", "fn::Own::run", f"fn::Own::{name}", 9),
            _edge("sites", "fn::Own::run", f"site::Own::run::$x->{name}", 10),
        ]
        return nodes, edges

    report = _diff(tmp_path, one("types"), one("kinds"))
    assert sorted(r.old for r in report.renames) == ["fn::Face::types", "fn::Own::types"]
    assert not any(_listed(report, change) for change in diff.LISTS)


def test_siblings_of_two_rules_that_swap_places_are_renumbered(tmp_path: Path) -> None:
    def one(*rules: str) -> Any:
        nodes = [_node("fn::run", line=1)]
        for at, rule in enumerate(rules, start=1):
            part = _node(f"part::run|part#{at}", "t.part", line=2 * at)
            nodes.append({**part, "provenance": [{**_prov("declared"), "rule": rule}]})
        return nodes, [_edge("holds", "fn::run", n["id"]) for n in nodes[1:]]

    report = _diff(tmp_path, one("arrow", "block"), one("block", "arrow"))
    assert report.things is not None
    assert (report.things["changed"].total, report.things["renumbered"].total) == (0, 2)


def test_another_rule_alone_is_counted_in_text_and_listed_in_json(tmp_path: Path) -> None:
    def one(rule: str) -> Any:
        found = {**_node("fn::run", line=1), "provenance": [{**_prov("declared"), "rule": rule}]}
        return [found], []

    report = _diff(tmp_path, one("first"), one("second"))
    text = diff.render_text(report)
    assert "things: 0 added, 0 removed, 0 changed, 0 moved" in text
    assert "provenance" not in text
    assert "changed in the rule or its confidence alone: 1 thing (--by-rule lists them)" in text
    [row] = json.loads(diff.render_json(report))["things"]["changed"]["items"]
    assert row["fields"] == ["provenance"]


def test_a_detail_that_says_the_new_name_is_no_change(tmp_path: Path) -> None:
    def one(name: str) -> Any:
        detail = {"found": "no mapped node of this name", "searched_for": f"app.{name}|d.Find"}
        nodes = [
            _node(f"fn::app.{name}", line=1),
            _node("fn::app.run", line=9),
            _node(f"val::app.{name}|d.Find", "t.val", "unresolved", unresolved_detail=detail),
        ]
        edges = [
            _edge("calls", f"fn::app.{name}", f"val::app.{name}|d.Find", 2),
            _edge("calls", "fn::app.run", f"fn::app.{name}", 9),
        ]
        return nodes, edges

    report = _diff(tmp_path, one("strip"), one("clean"))
    assert [r.new for r in report.renames] == ["fn::app.clean"]
    assert not any(_listed(report, change) for change in diff.LISTS)


def test_a_thing_gone_and_a_new_one_of_its_name_may_be_one_moved(tmp_path: Path) -> None:
    def one(space: str, file: str, calls: str) -> Any:
        nodes = [
            _node(f"type::{space}\\Slug", line=1, file=file),
            _node(f"fn::{space}\\Slug::make", "t.fn", line=2, file=file),
            _node(f"fn::lib.{calls}", "t.fn", "boundary"),
        ]
        edges = [_edge("calls", f"fn::{space}\\Slug::make", f"fn::lib.{calls}", 3, file=file)]
        return nodes, edges

    report = _diff(tmp_path, one("Old", "old/Slug.php", "a"), one("New", "new/Slug.php", "b"))
    text = diff.render_text(report)
    assert (
        "possibly moved: type::Old\\Slug -> type::New\\Slug  t.x  "
        "(file old/Slug.php -> new/Slug.php)" in text
    )
    # What the class holds goes with it, and the lists still hold both.
    assert text.count("possibly") == 1
    assert "type::New\\Slug" in _listed(report, "added")
    [said] = json.loads(diff.render_json(report))["possibly_moved"]
    assert said["files"] == {"old": "old/Slug.php", "new": "new/Slug.php"}


def test_the_one_thing_gone_and_the_one_new_of_a_holder_may_be_one_renamed(tmp_path: Path) -> None:
    def one(name: str, calls: str) -> Any:
        nodes = [
            _node("type::Own", line=1),
            _node(f"fn::Own::{name}", "t.fn", line=2),
            _node(f"fn::lib.{calls}", "t.fn", "boundary"),
        ]
        edges = [
            _edge("has", "type::Own", f"fn::Own::{name}", 2),
            _edge("calls", f"fn::Own::{name}", f"fn::lib.{calls}", 3),
        ]
        return nodes, edges

    text = diff.render_text(_diff(tmp_path, one("save", "a"), one("store", "b")))
    assert "possibly renamed: fn::Own::save -> fn::Own::store  t.fn" in text
    assert "lib.b" not in text.split("things added:")[0]


def test_numbered_calls_with_no_place_of_their_own_pair_by_the_lines_that_make_them(
    tmp_path: Path,
) -> None:
    """``g.Use`` on an untyped local is a thing with no location; only its call has a line."""

    def one(*lines: int) -> Any:
        ids = ["val::run|g.Use", *(f"val::run|g.Use#{n}" for n in range(2, len(lines) + 1))]
        nodes = [
            _node("fn::run", line=1),
            _node("fn::end", line=lines[-1] + 5),
            *(_node(i, "t.val", "unknown_boundary") for i in ids),
        ]
        return nodes, [_edge("calls", "fn::run", i, n) for i, n in zip(ids, lines, strict=True)]

    # The calls of lines 5, 10 and 15 stand at 5, 13 and 18 now, and the one at 8 is new.
    report = _diff(tmp_path, one(5, 10, 15), one(5, 8, 13, 18))
    assert _listed(report, "added") == ["val::run|g.Use#2", "fn::run val::run|g.Use#2"]
