"""``periplus diff`` pairs a thing whose id alone changed: numbered siblings by what the map says
of them, and a thing whose last word changed with the thing that took its place."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _navigate import _document, _edge, _node

from periplus.navigate import diff


def _map(path: Path, calls: list[str], *more: str, name: str = "run") -> Path:
    """A function with one numbered part for each word of ``calls``, five lines each, that calls
    that word; a part ``-`` calls nothing. Each part serves the route of its word."""
    run = f"fn::kit.{name}"
    nodes = [_node(run, "kit.fn", line=1), _node("fn::kit.end", "kit.fn", line=100 + len(calls))]
    edges = []
    for at, word in enumerate(calls, start=1):
        part, line = f"part::kit.{name}|part#{at}", 5 * at
        nodes.append(_node(part, "kit.part", line=line))
        edges.append(_edge("holds", run, part, line))
        if word != "-":
            nodes += [_node(f"fn::lib.{word}", "kit.fn"), _node(f"r::/{word}", "kit.route")]
            edges.append(_edge("calls", part, f"fn::lib.{word}", line + 1))
            edges.append(_edge("serves", f"r::/{word}", part, line))
    for caller in more:
        nodes.append(_node(f"fn::{caller}", "kit.fn"))
        edges.append(_edge("calls", f"fn::{caller}", run))
    unique = list({n["id"]: n for n in nodes}.values())
    path.write_text(json.dumps(_document(unique, edges, {"none": ["holds"]})), encoding="utf-8")
    return path


def _diff(root: Path, old: list[str], new: list[str]) -> diff.DiffReport:
    report = diff.run(root, _map(root / "old.json", old), _map(root / "new.json", new), moves=True)
    assert report.problems == ()
    assert report.things is not None and report.edges is not None
    return report


def _parts(report: diff.DiffReport, change: str) -> list[str]:
    assert report.things is not None
    return [r.id.partition("|")[2] for r in report.things[change].items if r.type == "kit.part"]


def _numbers(report: diff.DiffReport) -> dict[str, str]:
    assert report.things is not None
    rows = report.things["renumbered"].items
    return {(r.was or "").partition("|")[2]: r.id.partition("|")[2] for r in rows}


def _calls(report: diff.DiffReport, change: str) -> list[tuple[str, str]]:
    assert report.edges is not None
    return [
        (r.source.partition("|")[2], r.target)
        for r in report.edges[change].items
        if r.kind == "calls"
    ]


@pytest.mark.parametrize(
    ("old", "new", "added", "removed", "numbers"),
    [
        (["a", "b", "c"], ["a", "x", "b", "c"], [2], [], {2: 3, 3: 4}),
        (["a", "b", "c", "d"], ["a", "c", "d"], [], [2], {3: 2, 4: 3}),
        (["a", "b", "c"], ["x", "a", "b", "y", "c"], [1, 4], [], {1: 2, 2: 3, 3: 5}),
        (["a", "b", "c"], ["b", "a", "c"], [], [], {1: 2, 2: 1}),
    ],
    ids=["insert in the middle", "remove from the middle", "insert two", "swap two"],
)
def test_siblings_pair_by_what_they_are(
    tmp_path: Path,
    old: list[str],
    new: list[str],
    added: list[int],
    removed: list[int],
    numbers: dict[int, int],
) -> None:
    report = _diff(tmp_path, old, new)
    assert _parts(report, "added") == [f"part#{n}" for n in added]
    assert _parts(report, "removed") == [f"part#{n}" for n in removed]
    assert _numbers(report) == {f"part#{a}": f"part#{b}" for a, b in numbers.items()}
    assert report.edges is not None
    assert not report.edges["changed"].items
    words = [new[n - 1] for n in added]
    assert _calls(report, "added") == [
        (f"part#{n}", f"fn::lib.{w}") for n, w in zip(added, words, strict=True)
    ]


def test_an_insert_beside_an_edited_sibling_names_both(tmp_path: Path) -> None:
    report = _diff(tmp_path, ["a", "b", "c"], ["a", "x", "b", "e"])
    assert _parts(report, "added") == ["part#2"]
    assert _numbers(report) == {"part#2": "part#3", "part#3": "part#4"}
    assert _calls(report, "added") == [("part#2", "fn::lib.x"), ("part#4", "fn::lib.e")]
    assert _calls(report, "removed") == [("part#3", "fn::lib.c")]


def test_siblings_the_map_says_nothing_of_pair_by_how_their_lines_moved(tmp_path: Path) -> None:
    old, new = (_map(tmp_path / name, ["-"] * n) for name, n in (("old.json", 3), ("new.json", 4)))
    document = json.loads(new.read_text(encoding="utf-8"))
    # The parts of lines 5, 10 and 15 stand at 5, 12 and 17 now, and the one at 8 is new.
    for node in document["nodes"]:
        if node["type"] == "kit.part":
            node["locations"][0]["line"] = [5, 8, 12, 17][int(node["id"][-1]) - 1]
    new.write_text(json.dumps(document), encoding="utf-8")
    assert _parts(diff.run(tmp_path, old, new, moves=True), "added") == ["part#2"]


def test_a_number_that_counts_no_sibling_pairs_nothing(tmp_path: Path) -> None:
    for name, number in (("old.json", 111), ("new.json", 222)):
        nodes = [_node(f"hue::ink#{number}", "kit.hue")]
        (tmp_path / name).write_text(json.dumps(_document(nodes, [])), encoding="utf-8")
    report = diff.run(tmp_path, tmp_path / "old.json", tmp_path / "new.json")
    assert report.things is not None
    assert [r.id for r in report.things["added"].items] == ["hue::ink#222"]
    assert [r.id for r in report.things["removed"].items] == ["hue::ink#111"]


def test_a_renamed_thing_is_said_once_with_what_its_name_carries(tmp_path: Path) -> None:
    old = _map(tmp_path / "old.json", ["a", "b"], "lib.use")
    new = _map(tmp_path / "new.json", ["a", "b"], "lib.use", name="go")
    report = diff.run(tmp_path, old, new)
    assert report.things is not None and report.edges is not None
    assert [(r.old, r.new, r.things, r.edges) for r in report.renames] == [
        ("fn::kit.run", "fn::kit.go", 2, 7)
    ]
    assert not any(report.things[c].total or report.edges[c].total for c in diff.LISTS)
    text = diff.render_text(report)
    assert "renamed: fn::kit.run -> fn::kit.go  kit.fn  (with 2 things and 7 edges" in text
    [said] = json.loads(diff.render_json(report))["renamed"]
    assert (said["old"], said["new"]) == ("fn::kit.run", "fn::kit.go")
    assert diff.listed(report) == ["fn::kit.go", "fn::kit.run"]


def test_a_thing_that_took_another_s_place_with_other_facts_is_no_rename(tmp_path: Path) -> None:
    old = _map(tmp_path / "old.json", ["a"], "lib.use")
    new = _map(tmp_path / "new.json", ["b"], "lib.use", name="go")
    assert diff.run(tmp_path, old, new).renames == ()


def test_the_edges_that_tie_an_added_thing_to_its_holder_are_one_line(tmp_path: Path) -> None:
    old, new = _map(tmp_path / "old.json", ["a"]), _map(tmp_path / "new.json", ["a", "b"])
    text = diff.render_text(diff.run(tmp_path, old, new))
    assert "  calls  part::kit.run|part#2 -> fn::lib.b" in text
    assert "  holds  " not in text
    assert "  and 1 edge between the things above and what holds them or they hold: holds 1" in text
    assert "  holds  " in diff.render_text(diff.run(tmp_path, old, new, limit=0))
