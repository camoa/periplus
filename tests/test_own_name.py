"""A node type's ``own_name``: an end no rule finds, whose name starts as one of the project's own
does, takes the type the declaration gives and not the type of an outside name."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from periplus import cli
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: yard
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    fleet:
      endings: [fleet]
      reader: text
"""
RULES = r"""node_types:
- {name: yard.name, id_namespace: yard, abstract: true}
- {name: yard.dock, id_namespace: yard, parent: yard.name}
- name: yard.outside
  id_namespace: yard
  parent: yard.name
  own_name: {of: yard.dock, separator: '.', type: yard.unread}
- {name: yard.unread, id_namespace: yard, parent: yard.name}
- {name: yard.elsewhere, id_namespace: yard.elsewhere}
- {name: yard.ship, id_namespace: yard.ship}
edge_kinds:
- {kind: moors, from: yard.ship, to: yard.name}
rules:
- rule: dock
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^dock (?<name>\S+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: yard.dock}}]
  confidence: declared
- rule: ship
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<ship>\w+) at (?<at>\S+)'}
  id: {from: {capture: ship}}
  emits: [{node: {type: yard.ship}}]
  confidence: declared
- rule: ship_moors
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<ship>\w+) at (?<at>\S+)'}
  id: {from: {capture: ship}}
  emits:
  - edge:
      kind: moors
      from: this_node
      to:
        template: '{at}'
        types: [yard.outside, yard.dock]
        on_miss: unresolved
        on_miss_type: yard.outside
  confidence: declared
"""
FLEET = """\
dock north.pier
ship A at north.pier
ship B at north.pier.crane
ship C at north.quay
ship D at northern.pier
ship E at lib.north.pier
"""


def _project(root: Path, rules: str = RULES) -> Path:
    pack = root / ".periplus" / "packs" / "yard@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [yard@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "yard.yaml").write_text(rules)
    (root / "yard").mkdir()
    (root / "yard" / "one.fleet").write_text(FLEET)
    return root


def _map(root: Path) -> MapReport:
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def test_a_missed_end_that_starts_as_the_projects_names_do_takes_the_declared_type(
    tmp_path: Path,
) -> None:
    report = _map(_project(tmp_path))

    assert report.problems == (), report
    nodes = json.loads((tmp_path / "map.json").read_text())["nodes"]
    assert {n["id"]: (n["type"], n["state"]) for n in nodes if n["type"] != "yard.ship"} == {
        "yard::north.pier": ("yard.dock", "mapped"),
        "yard::north.pier.crane": ("yard.unread", "unresolved"),
        "yard::north.quay": ("yard.unread", "unresolved"),
        "yard::northern.pier": ("yard.outside", "unresolved"),
        "yard::lib.north.pier": ("yard.outside", "unresolved"),
    }


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ("type: yard.elsewhere", "whose id namespace is yard.elsewhere and not yard"),
        ("type: yard.nothing", "yard.nothing"),
    ],
)
def test_a_type_the_id_cannot_have_is_refused(
    given: str,
    said: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _project(tmp_path, RULES.replace("type: yard.unread}", given + "}"))
    monkeypatch.chdir(root)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(root / "config"))

    assert cli.main(["validate", "yard"]) != 0
    assert said in capsys.readouterr().out


ALONG = (
    RULES.replace("type: yard.unread}", "type: yard.unread, along: [annexes]}", 1).replace(
        "edge_kinds:\n", "edge_kinds:\n- {kind: annexes, from: yard.dock, to: yard.dock}\n", 1
    )
    + r"""- rule: dock_annexes
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^dock (?<name>\S+) annexes (?<other>\S+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: annexes, from: this_node, to: {template: '{other}', types: [yard.dock]}}}]
  confidence: declared
"""
)


def _moored(root: Path, rules: str, fleet: str) -> tuple[dict[str, str], dict[str, str]]:
    """Where each ship moors, and the type of each node no rule found, on a map of ``fleet``."""
    _project(root, rules)
    (root / "yard" / "one.fleet").write_text(fleet)
    report = _map(root)
    assert report.problems == (), report
    document = json.loads((root / "map.json").read_text())
    moors = {e["from"][-1]: e["to"] for e in document["edges"] if e["kind"] == "moors"}
    return moors, {n["id"]: n["type"] for n in document["nodes"] if n["state"] == "unresolved"}


def test_a_name_a_thing_takes_over_ends_at_the_thing_that_holds_it(tmp_path: Path) -> None:
    moors, missed = _moored(
        tmp_path,
        ALONG,
        "dock a annexes b\ndock b annexes c\ndock c annexes a\ndock c.crane\n"
        "ship A at a.crane\nship B at b.crane\nship C at a.quay\nship D at c.crane\n",
    )

    assert moors == {
        "A": "yard::c.crane",
        "B": "yard::c.crane",
        "C": "yard::a.quay",
        "D": "yard::c.crane",
    }
    assert missed == {"yard::a.quay": "yard.unread"}


def test_the_first_kind_listed_wins_and_two_holders_by_one_kind_leave_the_end_open(
    tmp_path: Path,
) -> None:
    """a borrows from x before it annexes b; d annexes b and x, which each hold a crane."""
    rules = ALONG.replace("along: [annexes]", "along: [borrows, annexes]").replace(
        "- {kind: annexes,", "- {kind: borrows, from: yard.dock, to: yard.dock}\n- {kind: annexes,"
    )
    rules += rules[rules.index("- rule: dock_annexes") :].replace("annexes", "borrows")
    moors, missed = _moored(
        tmp_path,
        rules,
        "dock a annexes b\ndock a borrows x\ndock b.crane\ndock x.crane\n"
        "dock d annexes b\ndock d annexes x\nship A at a.crane\nship D at d.crane\n",
    )

    assert moors == {"A": "yard::x.crane", "D": "yard::d.crane"}
    assert missed == {"yard::d.crane": "yard.outside"}


def test_a_map_rule_reads_the_end_the_name_was_taken_over_from(tmp_path: Path) -> None:
    """A ``node`` step no longer meets a name the code only wrote, and a map rule's own end
    follows too."""
    rules = ALONG.replace(
        "edge_kinds:\n",
        "edge_kinds:\n- {kind: near, from: yard.ship, to: yard.dock}\n"
        "- {kind: also, from: yard.ship, to: yard.name}\n",
        1,
    )
    rules += r"""- rule: ship_near
  reads: map
  match:
    node_type: yard.ship
    follow: [{edge: moors}]
  emits: [{edge: {kind: near, from: this_node, to: matched_node}}]
  confidence: declared
- rule: ship_also
  reads: map
  match:
    node_type: yard.ship
    where: [{id_matches: '^yard\.ship::(?<ship>.+)$'}]
  emits:
  - edge:
      kind: also
      from: this_node
      to: {template: 'b.crane', types: [yard.outside], on_miss: unresolved}
  confidence: declared
"""
    _moored(
        tmp_path, rules, "dock a annexes b\ndock b annexes c\ndock c.crane\nship A at a.crane\n"
    )

    edges = json.loads((tmp_path / "map.json").read_text())["edges"]
    assert {(e["kind"], e["to"]) for e in edges if e["kind"] in ("near", "also")} == {
        ("near", "yard::c.crane"),
        ("also", "yard::c.crane"),
    }


def test_an_along_kind_no_pack_declares_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, ALONG.replace("along: [annexes]", "along: [joins]"))
    monkeypatch.chdir(root)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(root / "config"))

    assert cli.main(["validate", "yard"]) != 0
    assert "lists the edge kind joins, which no rutter declares" in capsys.readouterr().out
