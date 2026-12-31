"""The walk by cause behind ``neighbors`` (what the starts set off) and ``affected`` (what sets
them off), and the tree those commands print."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from _navigate import _document, _edge, _node
from jsonschema import Draft202012Validator

from periplus import cli
from periplus.cli import main
from periplus.errors import ExitCode
from periplus.navigate import walk
from periplus.navigate.mapfile import MapIndex, short_digest

SCHEMA = Path(__file__).parents[1] / "src/periplus/contract/schema/navigation.schema.json"

CAUSES = {
    "from": ["calls"],
    "to": ["implements_hook"],
    "none": ["contains"],
    "touch": ["links_to"],
}

# a -calls-> b -calls-> d; c -implements_hook-> a; x -calls-> a; m -contains-> a;
# l -links_to-> a; a -uses_x-> u (undeclared).
EDGES = [
    ("calls", "x::a", "x::b", 3),
    ("calls", "x::b", "x::d", 4),
    ("implements_hook", "x::c", "x::a", 5),
    ("calls", "x::x", "x::a", 6),
    ("contains", "x::m", "x::a", 7),
    ("links_to", "x::l", "x::a", 8),
    ("uses_x", "x::a", "x::u", 9),
]


def _index(edges: list[tuple[Any, ...]] = EDGES, causes: Any = CAUSES) -> MapIndex:
    names = sorted({e[1] for e in edges} | {e[2] for e in edges})
    return MapIndex(
        _document([_node(n, line=1) for n in names], [_edge(*e) for e in edges], causes)
    )


def _write(root: Path, edges: list[tuple[Any, ...]] = EDGES, causes: Any = CAUSES) -> Path:
    names = sorted({e[1] for e in edges} | {e[2] for e in edges})
    document = _document([_node(n, line=1) for n in names], [_edge(*e) for e in edges], causes)
    path = root / "map.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _reached(index: MapIndex, start: str, toward: str, **options: Any) -> list[Any]:
    found = walk.cause_walk(index, [start], toward, **options)
    return [(r.id, r.hop, r.kind, r.backward) for r in found.rows]


# --- the walk -------------------------------------------------------------------------------


def test_off_follows_a_from_kind_forward() -> None:
    assert ("x::b", 1, "calls", False) in _reached(_index(), "x::a", "off")


def test_off_follows_a_to_kind_backward() -> None:
    assert ("x::c", 1, "implements_hook", True) in _reached(_index(), "x::a", "off")


def test_by_follows_a_from_kind_backward() -> None:
    assert ("x::x", 1, "calls", True) in _reached(_index(), "x::a", "by")


def test_by_follows_a_to_kind_forward() -> None:
    assert _reached(_index(), "x::c", "by") == [("x::a", 1, "implements_hook", False)] + [
        ("x::x", 2, "calls", True)
    ]


def test_a_none_kind_is_never_walked_either_way() -> None:
    index = _index()

    assert "x::m" not in [r[0] for r in _reached(index, "x::a", "by")]
    assert _reached(index, "x::m", "off") == []


def test_a_touch_kind_is_not_walked() -> None:
    index = _index()

    assert "x::l" not in [r[0] for r in _reached(index, "x::a", "by")]
    assert _reached(index, "x::l", "off") == []


def test_an_undeclared_kind_is_walked_by_raw_direction_and_named() -> None:
    index = _index()

    assert ("x::u", 1, "uses_x", False) in _reached(index, "x::a", "off")
    assert _reached(index, "x::u", "by")[0] == ("x::a", 1, "uses_x", True)
    assert walk.cause_walk(index, ["x::a"], "off").undeclared == ("uses_x",)


def test_off_goes_on_hop_by_hop_and_each_node_comes_once_at_its_nearest_hop() -> None:
    edges = [*EDGES, ("calls", "x::a", "x::d", 2)]

    assert [r[:2] for r in _reached(_index(edges), "x::a", "off")] == [
        ("x::b", 1),
        ("x::c", 1),
        ("x::d", 1),
        ("x::u", 1),
    ]


def test_a_tie_goes_to_the_parent_with_the_smaller_id() -> None:
    edges = [("calls", "x::s", "x::p2", 1), ("calls", "x::s", "x::p1", 1)]
    edges += [("calls", "x::p2", "x::z", 2), ("calls", "x::p1", "x::z", 3)]
    found = walk.cause_walk(_index(edges), ["x::s"], "off")

    assert next(r.via for r in found.rows if r.id == "x::z") == "x::p1"


HUB_EDGES = [
    ("calls", "x::a", "x::h", 1),
    ("calls", "x::h", "x::h1", 2),
    ("calls", "x::h", "x::h2", 3),
    ("calls", "x::h", "x::h3", 4),
]


def test_a_node_whose_fan_is_over_the_hub_limit_is_listed_but_not_walked_from() -> None:
    found = walk.cause_walk(_index(HUB_EDGES), ["x::a"], "off", hub=2)

    assert [(r.id, r.hub) for r in found.rows] == [("x::h", 3)]


def test_hub_zero_walks_through_every_hub() -> None:
    found = walk.cause_walk(_index(HUB_EDGES), ["x::a"], "off", hub=0)

    assert [r.id for r in found.rows] == ["x::h", "x::h1", "x::h2", "x::h3"]
    assert all(r.hub is None for r in found.rows)


def test_through_walks_one_named_hub() -> None:
    found = walk.cause_walk(_index(HUB_EDGES), ["x::a"], "off", hub=2, through=["x::h"])

    assert len(found.rows) == 4


def test_a_start_is_walked_from_whatever_its_fan() -> None:
    found = walk.cause_walk(_index(HUB_EDGES), ["x::h"], "off", hub=2)

    assert [r.id for r in found.rows] == ["x::h1", "x::h2", "x::h3"]


def test_the_fan_counts_only_the_edges_this_walk_would_follow() -> None:
    edges = [*HUB_EDGES[1:], ("calls", "x::a", "x::g", 1), ("calls", "x::g", "x::h", 1)]
    edges += [("calls", f"x::g{n}", "x::g", 1) for n in range(5)]
    found = walk.cause_walk(_index(edges), ["x::a"], "off", hub=2)

    assert [(r.id, r.hub) for r in found.rows if r.id in ("x::g", "x::h")] == [
        ("x::g", None),
        ("x::h", 3),
    ]


def test_several_starts_walk_as_one_set() -> None:
    found = walk.cause_walk(_index(), ["x::b", "x::c"], "by")

    assert [r.id for r in found.rows] == ["x::a", "x::x"]


# --- the commands ---------------------------------------------------------------------------


def _text(root: Path, *argv: str, edges: Any = EDGES, causes: Any = CAUSES) -> str:
    path = _write(root, edges, causes)
    report = walk.run_cause(
        root,
        list(argv[:1]),
        "off" if "--by" not in argv else "by",
        int(argv[argv.index("--depth") + 1]) if "--depth" in argv else 1,
        [],
        int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None,
        path,
        touch="--touch" in argv,
        full=True,
    )
    return walk.render_text(report)


CHAIN = [("calls", f"x::n{i}", f"x::n{i + 1}", i + 1) for i in range(4)]


def test_a_row_prints_id_type_state_kind_and_file_line_indented_by_hop(tmp_path: Path) -> None:
    lines = _text(tmp_path, "x::n0", "--depth", "2", edges=CHAIN).splitlines()

    assert "  x::n1  t.x  mapped  calls  src/a.php:1" in lines
    assert "    x::n2  t.x  mapped  calls  src/a.php:2" in lines


def test_a_row_reached_backward_says_rev(tmp_path: Path) -> None:
    assert (
        "  x::c  t.x  mapped  implements_hook (rev)  src/a.php:5"
        in _text(tmp_path, "x::a").splitlines()
    )


def test_a_child_prints_under_the_node_it_was_reached_from(tmp_path: Path) -> None:
    edges = [("calls", "x::s", "x::p1", 1), ("calls", "x::s", "x::p2", 2)]
    edges += [("calls", "x::p1", "x::q1", 3), ("calls", "x::p2", "x::q2", 4)]
    lines = _text(tmp_path, "x::s", "--depth", "2", edges=edges).splitlines()
    ids = [line.split()[0] for line in lines if line.startswith("  ")]

    assert ids == ["x::p1", "x::q1", "x::p2", "x::q2"]


def test_a_row_prints_no_source_line(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.php").write_text("<?php\nfoo();\nbar();\n", encoding="utf-8")

    assert "|" not in _text(tmp_path, "x::n0", edges=CHAIN)


def test_the_first_line_says_what_the_depth_left_out_and_the_command_for_all(
    tmp_path: Path,
) -> None:
    first = _text(tmp_path, "x::n0", "--depth", "2", edges=CHAIN).splitlines()[0]

    assert first == (
        "showing the 2 things within 2 hops (--depth N goes further), of 4 within 4 hops; "
        "all: periplus neighbors x::n0 --depth all --limit 0"
        f" --full --map {tmp_path / 'map.json'}"
    )


def test_a_whole_walk_has_no_showing_line(tmp_path: Path) -> None:
    text = _text(tmp_path, "x::n0", "--depth", "4", edges=CHAIN)

    assert text.splitlines()[0] == "periplus neighbors x::n0"
    assert "showing" not in text


def test_the_summary_leads_with_the_hops_asked_for_and_no_line_counts_a_farther_hop(
    tmp_path: Path,
) -> None:
    lines = _text(tmp_path, "x::n0", "--depth", "2", edges=CHAIN).splitlines()

    assert "sets off:   2 things within 2 hops; to the end 4 things within 4 hops" in lines
    assert not [line for line in lines if line.startswith("hop ")]


def test_over_the_budget_the_farthest_hops_become_count_lines_and_hop_one_stays(
    tmp_path: Path,
) -> None:
    lines = _text(tmp_path, "x::n0", "--depth", "4", "--limit", "10", edges=CHAIN).splitlines()

    assert lines[0].startswith("showing the 1 thing within 1 hop, of 4 within 4 hops; all: ")
    assert "  x::n1  t.x  mapped  calls  src/a.php:1" in lines
    assert [line for line in lines if line.startswith("hop ")] == [
        f"hop {n}: 1 thing (t.x 1)" for n in (2, 3, 4)
    ]


def test_limit_zero_has_no_budget(tmp_path: Path) -> None:
    text = _text(tmp_path, "x::n0", "--depth", "4", "--limit", "0", edges=CHAIN)

    assert "showing" not in text


def test_a_walk_says_in_one_line_what_the_defaults_left_out_and_the_flag_for_each(
    tmp_path: Path,
) -> None:
    edges = [*HUB_EDGES, ("links_to", "x::a", "x::t", 5), ("calls", "x::h1", "x::h4", 6)]
    path = _write(tmp_path, edges)

    def left(**options: Any) -> list[str]:
        report = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path, **options)
        lines = walk.render_text(report).splitlines()
        document = json.loads(walk.render_json(report))
        assert not list(Draft202012Validator(json.loads(SCHEMA.read_text())).iter_errors(document))
        said = document["left_out"]
        return [*[line for line in lines if line.startswith("not shown:")], said]

    assert left(hub=2) == [
        "not shown: 1 thing these only point at (--touch); 4 things past 1 hub (--through ID, or "
        "--hub 0)",
        {"touch": 1, "past_hubs": 4},
    ]
    assert left(touch=True) == [{"touch": 0, "past_hubs": 0}]


def test_no_line_speaks_of_hubs_when_the_walk_met_none(tmp_path: Path) -> None:
    assert "hub" not in "".join(_text(tmp_path, "x::n0", edges=CHAIN).splitlines(True)[1:])


def test_a_hub_row_says_how_many_links_were_not_walked(tmp_path: Path) -> None:
    path = _write(tmp_path, HUB_EDGES)
    report = walk.run_cause(tmp_path, ["x::a"], "off", 3, [], None, path, hub=2, full=True)

    assert "  x::h  t.x  mapped  calls  src/a.php:1  [hub: 3 links not walked]" in (
        walk.render_text(report).splitlines()
    )


def test_touch_adds_what_a_reached_node_points_at_one_hop_out_marked(tmp_path: Path) -> None:
    edges = [("calls", "x::a", "x::b", 1), ("links_to", "x::b", "x::t", 2)]
    edges += [("links_to", "x::t", "x::far", 3)]
    lines = _text(tmp_path, "x::a", "--touch", edges=edges).splitlines()

    assert "    x::t  t.x  mapped  links_to  src/a.php:2  [touch]" in lines
    assert not any("x::far" in line for line in lines)


def test_without_touch_no_touching_row_prints(tmp_path: Path) -> None:
    edges = [("calls", "x::a", "x::b", 1), ("links_to", "x::b", "x::t", 2)]

    assert "x::t" not in _text(tmp_path, "x::a", edges=edges)


def test_the_walk_names_the_kinds_it_walked_undeclared(tmp_path: Path) -> None:
    assert (
        "undeclared kinds, walked by raw direction: uses_x" in _text(tmp_path, "x::a").splitlines()
    )


def test_an_old_map_with_no_cause_lists_walks_as_before_and_says_so(tmp_path: Path) -> None:
    path = _write(tmp_path, causes=None)
    new = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path)
    old = walk.run(tmp_path, "x::a", "out", 1, [], 50, path)
    note = "warning: the map declares no cause directions; walked by raw direction, as --raw does"

    assert walk.render_text(new) == walk.render_text(old) + f"{note}\n"


def test_the_json_rows_carry_hop_kind_direction_and_the_node_reached_from(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path)
    report = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path)
    document = json.loads(walk.render_json(report))
    row = next(r for r in document["rows"] if r["id"] == "x::c")

    assert {k: row[k] for k in ("hop", "via_kind", "via_direction", "from", "file", "line")} == {
        "hop": 1,
        "via_kind": "implements_hook",
        "via_direction": "backward",
        "from": "x::a",
        "file": "src/a.php",
        "line": 5,
    }


def test_the_json_counts_every_hop_and_lists_the_hubs(tmp_path: Path) -> None:
    path = _write(tmp_path, HUB_EDGES)
    report = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path, hub=2)
    document = json.loads(walk.render_json(report))

    assert document["hops"] == [{"hop": 1, "things": 1, "by_type": {"t.x": 1}}]
    assert document["hubs"] == [{"id": "x::h", "hop": 1, "fan": 3}]


def test_the_json_matches_the_navigation_schema(tmp_path: Path) -> None:
    path = _write(tmp_path)
    report = walk.run_cause(tmp_path, ["x::a"], "by", 2, [], None, path, touch=True)
    document = json.loads(walk.render_json(report))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator({**schema, "anyOf": [{"$ref": "#/$defs/affected"}]})

    assert list(validator.iter_errors(document)) == []


# --- the command line -----------------------------------------------------------------------


def test_raw_keeps_the_old_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path)
    old = walk.render_text(walk.run(tmp_path, "x::a", "in", 2, [], 50, path))

    assert main(["affected", "x::a", "--raw", "--depth", "2", "--map", str(path)]) == 0
    assert capsys.readouterr().out == old


def test_depth_all_walks_to_the_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(tmp_path, CHAIN)

    assert main(["neighbors", "x::n0", "--depth", "all", "--full", "--map", str(path)]) == 0
    assert "x::n4" in capsys.readouterr().out


def test_hub_and_through_reach_the_walk(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(tmp_path, HUB_EDGES)
    argv = ["neighbors", "x::a", "--depth", "all", "--hub", "2", "--full", "--map", str(path)]

    assert main(argv) == 0
    assert "x::h1" not in capsys.readouterr().out
    assert main([*argv, "--through", "x::h"]) == 0
    assert "x::h1" in capsys.readouterr().out


def test_raw_with_a_cause_option_is_a_usage_error(tmp_path: Path) -> None:
    path = _write(tmp_path)

    with pytest.raises(SystemExit) as raised:
        main(["neighbors", "x::a", "--raw", "--touch", "--map", str(path)])
    assert raised.value.code == int(ExitCode.USAGE)


def test_the_help_states_the_walk_defaults() -> None:
    assert (cli.BUDGET, cli.HUB) == (walk.BUDGET, walk.HUB)


# --- how to read it ---------------------------------------------------------------------------

READ = "how to read a row: B with KIND, indented under A, says A KIND B"


def test_one_line_before_the_rows_says_how_to_read_them(tmp_path: Path) -> None:
    lines = _text(tmp_path, "x::n0", "--depth", "2", edges=CHAIN).splitlines()

    assert lines.index(READ) == lines.index("x::n0  t.x  mapped  start  src/a.php:1") - 1


def test_the_line_says_what_rev_means_when_a_row_holds_it(tmp_path: Path) -> None:
    assert f"{READ}; KIND (rev) says B KIND A" in _text(tmp_path, "x::a").splitlines()


def test_a_blank_attribute_does_not_print(tmp_path: Path) -> None:
    index = _index([("calls", "x::a", "x::b", 3)])
    index.edges[0]["attributes"] = {"priority": "  ", "tag": "", "key": "k"}
    path = tmp_path / "map.json"
    nodes = list(index.nodes.values())
    path.write_text(json.dumps(_document(nodes, index.edges, CAUSES)), encoding="utf-8")

    text = walk.render_text(walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path))

    assert "  b  t.x  mapped  calls [key: k]  :3" in text.splitlines()


# --- a walk that reached nothing --------------------------------------------------------------


def _open_map(root: Path) -> Path:
    nodes = [
        _node("x::a", line=1),
        _node("x::u", state="unresolved"),
        _node("x::v", state="unknown_boundary"),
        _node("x::alone", line=1, file="src/b.php"),
    ]
    edges = [_edge("calls", "x::a", "x::u", 2), _edge("calls", "x::a", "x::v", 3)]
    path = root / "map.json"
    path.write_text(json.dumps(_document(nodes, edges, CAUSES)), encoding="utf-8")
    return path


def _record(
    path: Path, names: dict[str, dict[str, int]], digest: str = "", not_read: Sequence[str] = ()
) -> None:
    digest = digest or short_digest(path.read_bytes())
    record = {"map": digest, "skipped_names": names, "not_read": list(not_read), "root": "."}
    path.with_name("map.inputs.json").write_text(json.dumps(record), encoding="utf-8")


def _affected(root: Path, path: Path, start: str) -> walk.CauseReport:
    report = walk.run_cause(root, [start], "by", 1, [], None, path)
    assert isinstance(report, walk.CauseReport)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    document = json.loads(walk.render_json(report))
    assert list(Draft202012Validator(schema).iter_errors(document)) == []
    return report


def test_zero_says_what_it_means_and_counts_what_the_map_leaves_open(tmp_path: Path) -> None:
    path = _open_map(tmp_path)
    _record(path, {"a": {"src/a.php": 3}, "b": {"src/a.php": 1}})
    report = _affected(tmp_path, path, "x::a")

    assert walk.render_text(report).splitlines()[2:4] == [
        "0 things: the map holds no link by which anything sets this off",
        "one may be missing: the short name a is written in 3 places in src/a.php where no rule "
        "could tell what it belongs to, listed when the map is built: "
        f"periplus map --output {path} | grep 'has no edge$' | grep -w a",
    ]
    zero = {"skipped": 3, "unknown_boundary": 0, "unresolved": 0}
    assert json.loads(walk.render_json(report))["zero"] == zero


def test_a_walk_that_reaches_things_says_where_the_name_has_no_edge(tmp_path: Path) -> None:
    path = _open_map(tmp_path)
    _record(path, {"u": {"src/a.php": 2, "src/b.php": 1}})
    report = _affected(tmp_path, path, "x::u")
    text = walk.render_text(report)

    assert "1 hop, 1 thing" in text and "0 things" not in text
    assert "one may be missing: the short name u is written in 3 places in src/a.php" in text
    assert json.loads(walk.render_json(report))["named_unjoined"] == 3


def test_zero_does_not_cite_the_links_that_leave_the_start(tmp_path: Path) -> None:
    """What x::a itself calls says nothing about what a change to x::a sets off."""
    text = walk.render_text(_affected(tmp_path, _open_map(tmp_path), "x::a"))

    assert "0 things" in text and "one may be missing" not in text


def test_zero_with_nothing_open_is_one_line(tmp_path: Path) -> None:
    text = walk.render_text(_affected(tmp_path, _open_map(tmp_path), "x::alone"))

    assert "0 things: the map holds no link by which anything sets this off" in text
    assert "one may be missing" not in text


def test_a_record_of_another_map_counts_no_skipped_match(tmp_path: Path) -> None:
    path = _open_map(tmp_path)
    _record(path, {"alone": {"src/b.php": 1}}, digest="0" * 16)

    assert "one may be missing" not in walk.render_text(_affected(tmp_path, path, "x::alone"))


def test_a_start_named_in_files_the_map_did_not_read_says_so(tmp_path: Path) -> None:
    path = _open_map(tmp_path)
    held = {"t/one.txt": "x alone;", "t/two.txt": "alone_too", "t/bin": "alone\0", "t/gone": ""}
    (tmp_path / "t").mkdir()
    for name, text in held.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "t/gone").unlink()
    _record(path, {}, not_read=sorted(held))
    report = _affected(tmp_path, path, "x::alone")

    said = "the name appears in 1 file the map did not read: t/one.txt"
    assert said in walk.render_text(report).splitlines()
    assert json.loads(walk.render_json(report))["named_unread"] == ["t/one.txt"]
    off = walk.run_cause(tmp_path, ["x::alone"], "off", 1, [], None, path)
    assert "the name appears" not in walk.render_text(off)


def test_the_name_searched_for_is_the_one_its_line_writes(tmp_path: Path) -> None:
    nodes = [_node("x::Box.open", line=2), _node("x::shop.settings", line=1, file="shop.settings")]
    path = tmp_path / "map.json"
    path.write_text(json.dumps(_document(nodes, [], CAUSES)), encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.php").write_text("Box\ndef open(self)\n", encoding="utf-8")
    (tmp_path / "shop.settings").write_text("a: 1\n", encoding="utf-8")
    (tmp_path / "one").write_text("b.open()", encoding="utf-8")
    (tmp_path / "two").write_text("settings", encoding="utf-8")
    _record(path, {}, not_read=["one", "two"])

    assert _affected(tmp_path, path, "x::Box.open").named_in == ("one",)
    assert _affected(tmp_path, path, "x::shop.settings").named_in == ()


def test_a_walk_that_reached_something_has_no_zero(tmp_path: Path) -> None:
    report = walk.run_cause(tmp_path, ["x::a"], "by", 1, [], None, _write(tmp_path))

    assert "0 things:" not in walk.render_text(report)
    assert json.loads(walk.render_json(report))["zero"] is None


# --- a call shown once ------------------------------------------------------------------------


def _calls(root: Path) -> Path:
    """``x::a`` calls ``x::shop.pay`` at line 3 and an unread name at line 4, each also held as
    the call is written; ``x::a:log`` at line 5 has no other row."""
    nodes = [
        _node("x::a", line=1),
        _node("x::shop.pay", line=9, file="src/b.php"),
        _node("x::shop.Cart.all", state="unresolved"),
        *(_node(f"y::a:{name}", state="referenced") for name in ("s.pay", "Cart.all", "log")),
        _node("y::a:other.pay", state="referenced"),
    ]
    edges = [
        _edge("calls", "x::a", "x::shop.pay", 3),
        _edge("calls", "x::a", "x::shop.Cart.all", 4),
        _edge("calls", "x::a", "y::a:s.pay", 3),
        _edge("calls", "x::a", "y::a:Cart.all", 4),
        _edge("calls", "x::a", "y::a:log", 5),
        _edge("calls", "x::a", "y::a:other.pay", 6),
    ]
    path = root / "map.json"
    path.write_text(json.dumps(_document(nodes, edges, CAUSES)), encoding="utf-8")
    return path


def test_a_call_two_rows_name_at_one_line_prints_once(tmp_path: Path) -> None:
    report = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, _calls(tmp_path))
    lines = walk.render_text(report).splitlines()

    assert "sets off:     1 hop, 6 things" in lines
    assert [line.split()[0] for line in lines if line.startswith("  ")] == [
        "shop.Cart.all",
        "shop.pay",
        "a:log",
        "a:other.pay",
        "+2",
    ]
    assert lines[-1] == (
        "  +2 more name a link shown above again, at its line, as the code writes it; "
        "--full lists them"
    )
    assert len(json.loads(walk.render_json(report))["rows"]) == 6


def test_full_lists_a_call_by_each_name(tmp_path: Path) -> None:
    path = _calls(tmp_path)
    report = walk.run_cause(tmp_path, ["x::a"], "off", 1, [], None, path, full=True)

    assert "y::a:s.pay" in walk.render_text(report)
    assert "more name a link" not in walk.render_text(report)


def test_supporting_code_prints_after_the_other_rows_of_a_thing(tmp_path: Path) -> None:
    nodes = [
        _node("x::a", line=1),
        _node("x::b", line=2, file="tests/b.php"),
        _node("x::c", line=3, file="src/c.php"),
    ]
    edges = [_edge("calls", "x::b", "x::a", 2), _edge("calls", "x::c", "x::a", 3)]
    path = tmp_path / "map.json"
    document = {**_document(nodes, edges, CAUSES), "supporting_paths": ["tests/**"]}
    path.write_text(json.dumps(document), encoding="utf-8")

    lines = walk.render_text(
        walk.run_cause(tmp_path, ["x::a"], "by", 1, [], None, path)
    ).splitlines()

    assert [line.split()[0] for line in lines if line.startswith("  ")] == ["c", "b"]
