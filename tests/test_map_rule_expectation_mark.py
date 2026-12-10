"""A map rule that writes only attributes runs in the one last pass, so an ``unless`` chain on an
edge another map rule makes, in any pass, sees that edge: an expectation mark ("every widget has a
kind; say so where none was found") is written only on the nodes that lack the edge."""

from __future__ import annotations

import json
from pathlib import Path

from test_demo_a_support import plant

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: inv
version: 0.0.1
depends: []
folders:
  shop: ./shop
files:
  types:
    shop:
      endings: [shop]
      reader: text
"""

#: ``widget <name> <kind>`` finds a widget, ``kind <name>`` a kind, and ``alias <name> <other>`` a
#: name for a kind or for another alias. ``widget_of_kind`` joins a widget to its kind in pass 1,
#: through an alias in pass 2, and through an alias of an alias in pass 3. EXPECT is the rule under
#: test.
RULES = r"""node_types:
- {name: inv.widget, id_namespace: inv.widget}
- {name: inv.kind, id_namespace: inv.kind}
- {name: inv.alias, id_namespace: inv.alias}
- {name: inv.kind_name, id_namespace: inv.kind_name}
edge_kinds:
- {kind: widget_of_kind, from: inv.widget, to: inv.kind}
- {kind: names_kind, from: inv.alias, to: inv.kind_name}
- {kind: alias_to, from: inv.alias, to: inv.kind}
attributes:
- {name: kind_lookup, on: [inv.widget], mark: kind not found}
rules:
- rule: widget
  reads: file
  in: [shop]
  match: {file: '*', filetype: shop, text: '(?m)^widget (?<name>\w+) (?<kind>\w+)'}
  id: {template: '{name}.{kind}'}
  emits: [{node: {type: inv.widget}}]
  confidence: declared
- rule: kind
  reads: file
  in: [shop]
  match: {file: '*', filetype: shop, text: '(?m)^kind (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: inv.kind}}]
  confidence: declared
- rule: alias
  reads: file
  in: [shop]
  match: {file: '*', filetype: shop, text: '(?m)^alias (?<name>\w+) \w+'}
  id: {from: {capture: name}}
  emits: [{node: {type: inv.alias}}]
  confidence: declared
- rule: alias_names
  reads: file
  in: [shop]
  match: {file: '*', filetype: shop, text: '(?m)^alias (?<name>\w+) (?<k>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: names_kind, from: this_node, to: {template: '{k}', type: inv.kind_name}}}]
  confidence: declared
- rule: alias_direct
  reads: map
  match:
    node_type: inv.alias
    follow: [{edge: names_kind}, {id_matches: '::(?<k>\w+)$'}, {node: 'inv.kind::{k}'}]
  emits: [{edge: {kind: alias_to, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: alias_hop
  reads: map
  match:
    node_type: inv.alias
    follow:
    - edge: names_kind
    - id_matches: '::(?<k>\w+)$'
    - node: 'inv.alias::{k}'
    - edge: alias_to
  emits: [{edge: {kind: alias_to, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: widget_of_kind
  reads: map
  match:
    node_type: inv.widget
    where: [{id_matches: '^inv\.widget::\w+\.(?<kind>\w+)$'}]
    follow: [{node: 'inv.kind::{kind}'}]
  emits: [{edge: {kind: widget_of_kind, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: widget_via_alias
  reads: map
  match:
    node_type: inv.widget
    where: [{id_matches: '^inv\.widget::\w+\.(?<kind>\w+)$'}]
    follow: [{node: 'inv.alias::{kind}'}, {edge: alias_to}]
  emits: [{edge: {kind: widget_of_kind, from: this_node, to: matched_node}}]
  confidence: inferred
EXPECT"""

UNLESS = r"""- rule: kind_missing
  reads: map
  match:
    node_type: inv.widget
    unless: [[{edge: widget_of_kind}]]
  emits: [{attribute: {name: kind_lookup, template: not found}}]
  confidence: inferred
"""

UNLESS_MATCHED = r"""- rule: kind_missing
  reads: map
  match:
    node_type: inv.widget
    where: [{id_matches: '^inv\.widget::(?<w>[\w.]+)$'}]
    follow: [{node: 'inv.widget::{w}'}]
    unless_matched: [[{edge: widget_of_kind}]]
  emits: [{attribute: {name: kind_lookup, template: not found, target: matched_node}}]
  confidence: inferred
"""

#: ``w1`` reaches its kind in pass 1, ``w3`` in pass 2, ``w4`` in pass 3; ``w2`` never.
SHOP = (
    "kind red\n"
    "alias crimson red\n"
    "alias scarlet crimson\n"
    "widget w1 red\n"
    "widget w2 blue\n"
    "widget w3 crimson\n"
    "widget w4 scarlet\n"
)


def _map(root: Path, expect: str = UNLESS, output: str = "m.json"):
    plant(
        root,
        {
            ".periplus/packs/inv@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/inv@0.0.1/rules/inv.yaml": RULES.replace("EXPECT", expect),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [inv@0.0.1]\n",
            "shop/a.shop": SHOP,
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path(output),
    )
    assert report.problems == () and report.not_executed == (), report
    return report, json.loads((root / output).read_text())


def _marked(document) -> list[str]:
    return [node["id"] for node in document["nodes"] if "kind_lookup" in node.get("attributes", {})]


def test_an_unless_on_an_edge_another_map_rule_makes_marks_only_the_widget_without_it(
    tmp_path: Path,
) -> None:
    _, document = _map(tmp_path)
    assert _marked(document) == ["inv.widget::w2.blue"]
    kinds = [(e["from"], e["to"]) for e in document["edges"] if e["kind"] == "widget_of_kind"]
    assert [source for source, _ in kinds] == [
        "inv.widget::w1.red",
        "inv.widget::w3.crimson",
        "inv.widget::w4.scarlet",
    ]


def test_an_unless_matched_chain_marks_only_the_widget_without_the_edge(tmp_path: Path) -> None:
    _, document = _map(tmp_path, UNLESS_MATCHED)
    assert _marked(document) == ["inv.widget::w2.blue"]


def test_the_attribute_rule_fires_in_the_last_pass_after_a_pass_that_added_nothing(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path)
    assert report.map_passes == (
        (1, (("inv", "alias_direct", 1), ("inv", "widget_of_kind", 1))),
        (2, (("inv", "alias_hop", 1), ("inv", "widget_via_alias", 1))),
        (3, (("inv", "widget_via_alias", 1),)),
        (4, ()),
        (5, (("inv", "kind_missing", 1),)),
    ), report.map_passes


#: Writes the attribute beside an edge, which another map rule may read, so it runs in the passes.
BESIDE = r"""- rule: kind_found
  reads: map
  match:
    node_type: inv.widget
    where: [{id_matches: '^inv\.widget::\w+\.(?<kind>\w+)$'}]
    follow: [{node: 'inv.kind::{kind}'}]
  emits:
  - edge: {kind: widget_of_kind, from: this_node, to: matched_node}
  - attribute: {name: kind_lookup, template: found}
  confidence: inferred
"""


def test_a_rule_writing_an_attribute_beside_an_edge_fires_in_the_first_pass(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path, BESIDE)
    assert ("inv", "kind_found", 1) in dict(report.map_passes)[1], report.map_passes
