"""A pass runs a map rule only on the nodes whose walk may read an edge or a node an earlier pass
made, and gives the map a full rerun would give."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from test_demo_a_support import mapped, plant

import periplus.engine.rules as rules_module

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files: {types: {yard: {endings: [yard], reader: text}}}
"""

#: ``next a b`` links two stops; ``far`` runs from a stop to each stop its links reach, one link
#: further in each pass; ``far_site`` places a copy of a ``far`` edge at that edge's own lines.
RULES = r"""node_types:
- {name: own.stop, id_namespace: own.stop}
edge_kinds:
- {kind: next, from: own.stop, to: own.stop}
- {kind: far, from: own.stop, to: own.stop}
- {kind: far_site, from: own.stop, to: own.stop}
rules:
- rule: stop
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^stop (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.stop}}]
  confidence: declared
- rule: next
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^next (?<name>\w+) (?<to>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: next, from: this_node, to: {from: {capture: to}}}}]
  confidence: declared
- rule: near
  reads: map
  match: {node_type: own.stop, follow: [{edge: next}, {place: edge}]}
  emits: [{edge: {kind: far, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: further
  reads: map
  match: {node_type: own.stop, follow: [{edge: far}, {place: edge}, {edge: next}]}
  emits: [{edge: {kind: far, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: far_site
  reads: map
  match: {node_type: own.stop, follow: [{edge: far}, {place: edge}]}
  emits: [{edge: {kind: far_site, from: this_node, to: matched_node}}]
  confidence: inferred
"""

#: One line of four stops, a loop back that adds a second line to edges already made, and a
#: hundred stops no link names.
YARD = "stop a\nstop b\nstop c\nstop d\nnext a b\nnext b c\nnext c d\nnext a c\n" + "".join(
    f"stop lone{n}\n" for n in range(100)
)


def _plant(root: Path) -> None:
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )


def test_a_later_pass_visits_only_what_the_pass_before_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _plant(tmp_path)
    visits: Counter[str] = Counter()
    visit = rules_module._map_node

    def counted(run, index, rule, node_id, *rest):  # type: ignore[no-untyped-def]
        visits[node_id.removeprefix("own.stop::")] += 1
        return visit(run, index, rule, node_id, *rest)

    monkeypatch.setattr(rules_module, "_map_node", counted)
    document = mapped(tmp_path)
    assert visits["lone7"] == 0, "a rule walked from a stop that has no edge its walk starts with"
    assert visits["a"] > 3
    sites = {
        (e["kind"], e["from"][-1], e["to"][-1]): [p["line"] for p in e["locations"]]
        for e in document["edges"]
        if e["kind"] != "next"
    }
    expected = {
        ("a", "b"): [5],
        ("a", "c"): [5, 8],
        ("a", "d"): [5, 8],
        ("b", "c"): [6],
        ("b", "d"): [6],
        ("c", "d"): [7],
    }
    assert sites == {(k, *ends): at for ends, at in expected.items() for k in ("far", "far_site")}


#: ``copy`` makes a node no file rule names; ``wide`` reads by prefix, so such a node may stop it.
MAKES_A_NODE = (
    RULES.replace("edge_kinds:", "- {name: own.copy, id_namespace: own.copy}\nedge_kinds:")
    + r"""- rule: copy
  reads: map
  match: {node_type: own.stop, where: [{id_matches: '^own\.stop::(?<name>a)$'}]}
  id: {template: '{name}'}
  emits: [{node: {type: own.copy}}]
  confidence: inferred
- rule: wide
  reads: map
  match:
    node_type: own.stop
    where: [{id_matches: '^own\.stop::(?<name>.+)$'}]
    follow: [{prefixes: {of: '{name}/x', on: '/', as: box, node: 'own.copy::{box}'}}]
  emits: [{edge: {kind: far_site, from: this_node, to: matched_node}}]
  confidence: inferred
"""
)


def test_a_made_node_no_file_rule_names_reruns_only_the_walks_that_named_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _plant(tmp_path)
    (tmp_path / ".periplus/packs/own@0.0.1/rules/own.yaml").write_text(MAKES_A_NODE)
    visits: Counter[tuple[str, str]] = Counter()
    visit = rules_module._map_node

    def counted(run, index, rule, node_id, *rest):  # type: ignore[no-untyped-def]
        visits[(rule.name, node_id)] += 1
        return visit(run, index, rule, node_id, *rest)

    monkeypatch.setattr(rules_module, "_map_node", counted)
    assert "own.copy::a" in {n["id"] for n in mapped(tmp_path)["nodes"]}
    assert visits[("wide", "own.stop::a")] == 2, "its walk named own.copy::a before a pass made it"
    assert visits[("wide", "own.stop::lone7")] == 1
    assert visits[("copy", "own.stop::a")] == 1


#: ``express`` gives the found stop ``a`` a type below its own in the first pass; ``typed`` reads
#: that type, so only a later pass can run it.
GIVES_A_TYPE = (
    RULES.replace(
        "edge_kinds:",
        "- {name: own.express, id_namespace: own.stop, parent: own.stop}\nedge_kinds:\n"
        "- {kind: typed, from: own.stop, to: own.stop}",
    )
    + r"""- rule: express
  reads: map
  match: {node_type: own.stop, where: [{id_matches: '^own\.stop::(?<name>a)$'}]}
  id: {template: '{name}'}
  emits: [{node: {type: own.express}}]
  confidence: inferred
- rule: typed
  reads: map
  match: {node_type: own.express, follow: [{edge: next}]}
  emits: [{edge: {kind: typed, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: seen
  reads: map
  match: {node_type: own.stop, where: [{id_matches: '^own\.stop::(?<name>\w+)$'}]}
  emits: [{edge: {kind: typed, from: this_node, to: this_node}}]
  confidence: inferred
"""
)


def test_a_new_type_of_a_found_node_reruns_only_the_walks_from_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _plant(tmp_path)
    (tmp_path / ".periplus/packs/own@0.0.1/rules/own.yaml").write_text(GIVES_A_TYPE)
    visits: Counter[tuple[str, str]] = Counter()
    visit = rules_module._map_node

    def counted(run, index, rule, node_id, *rest):  # type: ignore[no-untyped-def]
        visits[(rule.name, node_id)] += 1
        return visit(run, index, rule, node_id, *rest)

    monkeypatch.setattr(rules_module, "_map_node", counted)
    edges = {(e["kind"], e["from"], e["to"]) for e in mapped(tmp_path)["edges"]}
    assert ("typed", "own.stop::a", "own.stop::b") in edges
    assert visits[("seen", "own.stop::a")] == 2
    assert visits[("seen", "own.stop::lone7")] == 1
