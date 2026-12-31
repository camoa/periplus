"""``periplus diff --by-rule``: the changes grouped by the rule that made each record.

A tiny pair of maps. Rules: ``a/z``, ``a.b/c`` and ``a/y``; sorted by pack, then rule, they are
``a/y``, ``a/z``, ``a.b/c``, which a plain string sort of ``pack/rule`` would not give.

- ``f::keep`` is the same in both maps, so no rule lists it.
- ``f::gone`` (``a/z``) is removed.
- ``f::new`` is added, made by ``a/y`` and ``a.b/c``, so both list it.
- ``f::moved`` was made by ``a/z`` and is now made by ``a.b/c``, otherwise equal: reassigned.
- ``f::sure`` (``a/y``) changes only its confidence: changed, not reassigned.
- ``f::shift`` (``a/z``) changes its locations alone: moved, counted and not listed.
- the edge ``calls f::keep -> f::new`` is added by ``a/y``.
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


def _made(id: str, *rules: tuple[str, str], line: int = 1, confidence: str = "declared") -> Any:
    rows = [_prov(confidence, rule=rule, pack=pack) for pack, rule in rules]
    return _node(id, "t.function", line=line, provenance=rows)


def _pair(root: Path) -> tuple[Path, Path]:
    old_nodes = [
        _made("f::shift", ("a", "z"), line=3),
        _made("f::moved", ("a", "z")),
        _made("f::gone", ("a", "z")),
        _made("f::keep", ("a", "y")),
        _made("f::sure", ("a", "y")),
    ]
    new_nodes = [
        _made("f::shift", ("a", "z"), line=4),
        _made("f::moved", ("a.b", "c")),
        _made("f::keep", ("a", "y")),
        _made("f::sure", ("a", "y"), confidence="inferred"),
        _made("f::new", ("a.b", "c"), ("a", "y")),
    ]
    added = _edge("calls", "f::keep", "f::new", 2, _prov("inferred", rule="y", pack="a"))
    old, new = root / "old.json", root / "new.json"
    old.write_text(json.dumps(_document(old_nodes, [])), encoding="utf-8")
    new.write_text(json.dumps(_document(new_nodes, [added])), encoding="utf-8")
    return old, new


def _groups(report: diff.DiffReport) -> dict[str, dict[str, list[str]]]:
    assert report.rules is not None
    return {
        f"{group.pack}/{group.rule}": {
            change: [row.row.id for row in listing.items]
            for change, listing in group.things.items()
            if listing.items
        }
        for group in report.rules
    }


def test_each_rule_lists_the_things_it_made_that_changed(tmp_path: Path) -> None:
    report = diff.run(tmp_path, *_pair(tmp_path), by_rule=True)

    assert _groups(report) == {
        "a/y": {"added": ["f::new"], "changed": ["f::sure"]},
        "a/z": {"removed": ["f::gone"], "reassigned": ["f::moved"]},
        "a.b/c": {"added": ["f::new"], "reassigned": ["f::moved"]},
    }


def test_rules_are_sorted_by_pack_then_rule(tmp_path: Path) -> None:
    report = diff.run(tmp_path, *_pair(tmp_path), by_rule=True)
    assert report.rules is not None

    assert [(g.pack, g.rule) for g in report.rules] == [("a", "y"), ("a", "z"), ("a.b", "c")]


def test_edges_are_grouped_by_their_rule(tmp_path: Path) -> None:
    report = diff.run(tmp_path, *_pair(tmp_path), by_rule=True)
    assert report.rules is not None

    assert {
        f"{g.pack}/{g.rule}": [
            (r.row.kind, r.row.source, r.row.target) for r in g.edges["added"].items
        ]
        for g in report.rules
    } == {"a/y": [("calls", "f::keep", "f::new")], "a/z": [], "a.b/c": []}


def test_text_gives_each_rule_its_counts_then_its_lists(tmp_path: Path) -> None:
    old, new = _pair(tmp_path)

    lines = diff.render_text(diff.run(tmp_path, old, new, by_rule=True)).splitlines()

    start = lines.index("by rule: 3 rules")
    declared = '[{"confidence":"declared","sets":[]}]'
    assert lines[start:] == [
        "by rule: 3 rules",
        "a/y: things 1 added, 0 removed, 1 changed, 0 reassigned, 0 moved;"
        " edges 1 added, 0 removed, 0 changed, 0 reassigned, 0 moved",
        "  things added:",
        "    f::new  t.function  mapped",
        "  things changed:",
        "    f::sure  t.function  (provenance)",
        f'      provenance a/y: {declared} -> [{{"confidence":"inferred","sets":[]}}]',
        "  edges added:",
        "    calls  f::keep -> f::new",
        "a/z: things 0 added, 1 removed, 0 changed, 1 reassigned, 1 moved;"
        " edges 0 added, 0 removed, 0 changed, 0 reassigned, 0 moved",
        "  things removed:",
        "    f::gone  t.function  mapped",
        "  things reassigned:",
        "    f::moved  t.function  (provenance)  rules a/z -> a.b/c",
        f"      provenance a.b/c: added {declared}",
        f"      provenance a/z: removed {declared}",
        "a.b/c: things 1 added, 0 removed, 0 changed, 1 reassigned, 0 moved;"
        " edges 0 added, 0 removed, 0 changed, 0 reassigned, 0 moved",
        "  things added:",
        "    f::new  t.function  mapped",
        "  things reassigned:",
        "    f::moved  t.function  (provenance)  rules a/z -> a.b/c",
        f"      provenance a.b/c: added {declared}",
        f"      provenance a/z: removed {declared}",
        "--moves lists the things and edges that only moved",
    ]
    assert "things added:" not in lines[:start]


def test_text_without_the_option_has_no_rule_groups(tmp_path: Path) -> None:
    old, new = _pair(tmp_path)

    text = diff.render_text(diff.run(tmp_path, old, new))

    assert "by rule" not in text
    assert "things added:\n  f::new  t.function  mapped\n" in text


def test_json_carries_the_groups_and_each_records_provenance(tmp_path: Path) -> None:
    report = diff.run(tmp_path, *_pair(tmp_path), by_rule=True)

    document = json.loads(diff.render_json(report))

    assert [(g["pack"], g["rule"]) for g in document["by_rule"]] == [
        ("a", "y"),
        ("a", "z"),
        ("a.b", "c"),
    ]
    moved = document["by_rule"][2]["things"]["reassigned"]["items"][0]
    assert moved["id"] == "f::moved"
    assert [(p["pack"], p["rule"]) for p in moved["provenance"]["old"]] == [("a", "z")]
    assert [(p["pack"], p["rule"]) for p in moved["provenance"]["new"]] == [("a.b", "c")]
    edge = document["by_rule"][0]["edges"]["added"]["items"][0]
    assert edge["provenance"] == {"old": [], "new": [_prov("inferred", rule="y", pack="a")]}
    assert list(Draft202012Validator(NAV).iter_errors(document)) == []


def test_json_without_the_option_has_no_rule_groups(tmp_path: Path) -> None:
    document = json.loads(diff.render_json(diff.run(tmp_path, *_pair(tmp_path))))

    assert "by_rule" not in document


def test_the_command_takes_by_rule(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    old, new = _pair(tmp_path)

    assert main(["diff", str(old), str(new), "--by-rule"]) == 0

    assert "\nby rule: 3 rules\na/y: things 1 added" in capsys.readouterr().out


def test_by_rule_with_ids_is_refused(tmp_path: Path) -> None:
    old, new = _pair(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        main(["diff", str(old), str(new), "--by-rule", "--ids"])

    assert stopped.value.code == 2
