"""``periplus path``: every shortest chain, the exact count, the limit, no path and the CLI tie."""

from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path

from _navigate import _document, _edge, _node
from jsonschema import Draft202012Validator

from periplus.cli import build_parser, main
from periplus.errors import ExitCode
from periplus.navigate import path

SCHEMA = Path(__file__).parents[1] / "src/periplus/contract/schema/navigation.schema.json"

# a->b->d, a->c->d, a->b->d via two kinds (calls, uses), a->d is absent; d->e; z is isolated.
EDGES = [
    ("calls", "x::a", "x::b"),
    ("calls", "x::a", "x::c"),
    ("calls", "x::b", "x::d"),
    ("uses", "x::b", "x::d"),
    ("calls", "x::c", "x::d"),
    ("calls", "x::d", "x::e"),
    ("calls", "x::d", "x::a"),
]


def _map(root: Path) -> Path:
    document = {
        "periplus_map_version": 0,
        "packs": [{"pack": "p", "version": "0.1.0"}],
        "roots": ["."],
        "nodes": [_node(f"x::{c}") for c in "abcdez"],
        "edges": [_edge(*e) for e in sorted(EDGES)],
    }
    target = root / "map.json"
    target.write_text(json.dumps(document), encoding="utf-8")
    return target


def test_every_shortest_chain_is_listed_in_order_and_the_total_is_exact(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::d", [], 10, _map(tmp_path))

    assert report.chains.total == 3
    assert [
        [(step.start, step.kind, step.end) for step in chain] for chain in report.chains.items
    ] == [
        [("x::a", "calls", "x::b"), ("x::b", "calls", "x::d")],
        [("x::a", "calls", "x::b"), ("x::b", "uses", "x::d")],
        [("x::a", "calls", "x::c"), ("x::c", "calls", "x::d")],
    ]


def test_the_limit_cuts_the_chains_but_the_total_counts_them_all(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::d", [], 2, _map(tmp_path))

    assert (report.chains.shown, report.chains.total) == (2, 3)
    assert "showing 2 of 3" in path.render_text(report)


def test_a_limit_of_zero_lists_all(tmp_path: Path) -> None:
    assert path.run(tmp_path, "x::a", "x::d", [], 0, _map(tmp_path)).chains.shown == 3


def test_kind_restricts_the_steps(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::d", ["uses", "calls"], 10, _map(tmp_path))
    only_uses = path.run(tmp_path, "x::a", "x::d", ["uses"], 10, _map(tmp_path))

    assert report.chains.total == 3
    assert only_uses.chains.total == 0


def test_longer_chains_are_not_listed_beside_shorter_ones(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::e", [], 10, _map(tmp_path))

    assert report.chains.total == 3
    assert all(len(chain) == 3 for chain in report.chains.items)


def test_the_direction_is_respected(tmp_path: Path) -> None:
    assert path.run(tmp_path, "x::e", "x::a", [], 10, _map(tmp_path)).chains.total == 0


def test_no_chain_is_an_empty_listing_a_line_saying_so_and_exit_zero(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::z", [], 10, _map(tmp_path))

    assert report.exit_code == ExitCode.OK
    assert report.chains.total == 0 and report.chains.items == ()
    assert "no path" in path.render_text(report)


def test_no_path_prints_a_hint_naming_the_reverse_query_and_each_ends_edges(
    tmp_path: Path,
) -> None:
    text = path.render_text(path.run(tmp_path, "x::e", "x::a", [], 10, _map(tmp_path)))

    hint = next(line for line in text.splitlines() if line.startswith("hint:"))
    assert "periplus path x::a x::e" in hint
    assert "periplus show x::e x::a" in hint
    assert "--kind" not in hint


def test_no_path_with_kind_says_the_kinds_narrowed_the_walk(tmp_path: Path) -> None:
    text = path.render_text(path.run(tmp_path, "x::e", "x::a", ["uses"], 10, _map(tmp_path)))

    assert "--kind" in next(line for line in text.splitlines() if line.startswith("hint:"))


def test_a_found_path_prints_no_hint(tmp_path: Path) -> None:
    text = path.render_text(path.run(tmp_path, "x::a", "x::d", [], 10, _map(tmp_path)))

    assert "hint:" not in text


def test_the_same_item_is_one_chain_of_no_steps(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::a", [], 10, _map(tmp_path))

    assert [len(chain) for chain in report.chains.items] == [0]
    assert report.chains.total == 1


def test_a_cycle_does_not_hang_the_search(tmp_path: Path) -> None:
    assert path.run(tmp_path, "x::d", "x::c", [], 10, _map(tmp_path)).chains.total == 1


def test_an_unknown_id_on_either_end_is_node_not_found(tmp_path: Path) -> None:
    where = _map(tmp_path)

    assert path.run(tmp_path, "x::q", "x::a", [], 10, where).exit_code == ExitCode.NODE_NOT_FOUND
    assert path.run(tmp_path, "x::a", "x::q", [], 10, where).exit_code == ExitCode.NODE_NOT_FOUND


def test_the_output_is_the_same_every_run(tmp_path: Path) -> None:
    where = _map(tmp_path)
    first = path.render_json(path.run(tmp_path, "x::a", "x::d", [], 10, where))

    assert first == path.render_json(path.run(tmp_path, "x::a", "x::d", [], 10, where))
    assert json.loads(first)["chains"]["items"][0][0] == {
        "from": "x::a",
        "kind": "calls",
        "attributes": {},
        "to": "x::b",
        "from_marks": [],
        "to_marks": [],
        "location": None,
        "source": None,
        "description": None,
        "backward": False,
    }


def test_the_format_choices_are_exactly_the_path_renderers() -> None:
    subcommands = next(
        a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)
    )
    fmt = next(a for a in subcommands.choices["path"]._actions if a.dest == "format")

    assert tuple(fmt.choices or ()) == tuple(path.RENDERERS)
    assert fmt.default == next(iter(path.RENDERERS))


def test_the_command_exits_with_the_report_code(tmp_path: Path) -> None:
    where = _map(tmp_path)

    assert main(["path", "x::a", "x::d", "--map", str(where)]) == 0
    assert main(["path", "x::a", "x::z", "--map", str(where)]) == 0
    assert main(["path", "x::a", "nope", "--map", str(where)]) == int(ExitCode.NODE_NOT_FOUND)


def test_the_hint_quotes_each_id_so_it_pastes_into_a_shell(tmp_path: Path) -> None:
    document = {
        "periplus_map_version": 0,
        "packs": [{"pack": "p", "version": "0.1.0"}],
        "roots": ["."],
        "nodes": [_node("x::a b"), _node("x::c d|e")],
        "edges": [],
    }
    (tmp_path / "map.json").write_text(json.dumps(document), encoding="utf-8")
    report = path.run(tmp_path, "x::a b", "x::c d|e", [], 10, tmp_path / "map.json")
    text = path.render_text(report)

    hint = next(line for line in text.splitlines() if line.startswith("hint:"))
    reverse = hint.split("run ", 1)[1].split(" for the reverse", 1)[0]
    assert shlex.split(reverse)[:4] == ["periplus", "path", "x::c d|e", "x::a b"], hint
    show = hint.split("and ", 1)[1].split(" for every", 1)[0]
    assert shlex.split(show)[:4] == ["periplus", "show", "x::a b", "x::c d|e"], hint


# a calls b and c, c calls e, and e sets off d; b and a hold d.
CAUSED = [
    ("calls", "x::a", "x::b"),
    ("holds", "x::b", "x::d"),
    ("calls", "x::a", "x::c"),
    ("calls", "x::c", "x::e"),
    ("runs_on", "x::d", "x::e"),
    ("holds", "x::a", "x::d"),
]


def _caused(root: Path) -> Path:
    document = _document(
        [_node(f"x::{c}") for c in "abcdez"],
        [_edge(*e) for e in sorted(CAUSED)],
        {"from": ["calls"], "to": ["runs_on"], "none": ["holds"]},
    )
    target = root / "map.json"
    target.write_text(json.dumps(document), encoding="utf-8")
    return target


def test_a_chain_of_causes_is_shown_first_and_says_what_it_is(tmp_path: Path) -> None:
    """a reaches e by calls in two steps; a link that only holds is not taken for one."""
    report = path.run(tmp_path, "x::a", "x::d", [], 10, _caused(tmp_path))
    lines = path.render_text(report).splitlines()

    assert lines[1] == (
        "1 shortest chain by which the first depends on the last: each thing calls, uses or "
        "reads the next, or (<--) is changed by it"
    )
    assert [(s.start, s.kind, s.end, s.backward) for s in report.chains.items[0]] == [
        ("x::a", "calls", "x::c", False),
        ("x::c", "calls", "x::e", False),
        ("x::e", "runs_on", "x::d", True),
    ]
    assert any("    x::e <--runs_on-- x::d" in line for line in lines)


def test_without_a_chain_of_causes_the_links_shown_say_they_are_not_one(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::b", "x::d", [], 10, _caused(tmp_path))
    document = json.loads(path.render_json(report))

    assert path.render_text(report).splitlines()[1:3] == [
        "1 shortest chain of links",
        "not a chain of calls: by holds, one thing does not set off the next; periplus legend says "
        "what each kind means",
    ]
    assert (document["chain"], document["joining_kinds"]) == ("links", ["holds"])


def test_any_link_takes_the_shortest_chain_whatever_its_kinds(tmp_path: Path) -> None:
    report = path.run(tmp_path, "x::a", "x::d", [], 10, _caused(tmp_path), any_link=True)

    assert [(s.kind) for s in report.chains.items[0]] == ["holds"]
    assert "not a chain of calls:" in path.render_text(report)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(json.loads(path.render_json(report))))
