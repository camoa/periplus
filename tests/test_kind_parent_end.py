"""A kind whose from end names a parent type carries a map rule's edge from a node of a child type,
and a later map rule that starts from the parent type follows it."""

from __future__ import annotations

import json
from pathlib import Path

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: chain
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
- {name: chain.vessel, id_namespace: chain.vessel}
- {name: chain.ship, id_namespace: chain.ship, parent: chain.vessel}
- {name: chain.port, id_namespace: chain.port}
edge_kinds:
- {kind: docks_at, from: chain.vessel, to: chain.port, cause: none}
- {kind: served_by, from: chain.port, to: chain.vessel}
rules:
- rule: ship
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<name>\w+) (?<port>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: chain.ship}}]
  confidence: declared
- rule: port
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<name>\w+) (?<port>\w+)'}
  id: {from: {capture: port}}
  emits: [{node: {type: chain.port}}]
  confidence: declared
- rule: ship_docks
  reads: map
  match:
    node_type: chain.ship
    where: [{id_matches: '^chain\.ship::(?<name>\w+)$'}]
  emits: [{edge: {kind: docks_at, from: this_node, to: {template: 'Rome', type: chain.port}}}]
  confidence: declared
- rule: port_serves
  reads: map
  match:
    node_type: chain.vessel
    follow: [{edge: docks_at}]
  emits: [{edge: {kind: served_by, from: matched_node, to: this_node}}]
  confidence: declared
"""


def test_a_child_type_carries_an_edge_of_a_kind_that_names_its_parent(tmp_path: Path) -> None:
    pack = tmp_path / ".periplus" / "packs" / "chain@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [chain@0.0.1]\n"
    )
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "chain.yaml").write_text(RULES)
    (tmp_path / "yard").mkdir()
    (tmp_path / "yard" / "one.fleet").write_text("ship Alpha Rome\n")
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report
    assert report.skipped == (), report.skipped
    edges = json.loads((tmp_path / "map.json").read_text())["edges"]
    assert sorted((e["kind"], e["from"], e["to"]) for e in edges) == [
        ("docks_at", "chain.ship::Alpha", "chain.port::Rome"),
        ("served_by", "chain.port::Rome", "chain.ship::Alpha"),
    ]
