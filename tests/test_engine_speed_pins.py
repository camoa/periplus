"""Pins the behaviour the engine speed fixes could change: the end check on each written edge,
which nodes a map rule visits and in what order, when a node a map rule made becomes visible, and
which files a rule picks."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_demo_a_support import plant

import periplus.engine.packload as packload_module
import periplus.engine.rules as rules_module
import periplus.engine.tree as tree_module
import periplus.manifest as manifest_module
import periplus.map as map_module
import periplus.settings as settings_module
import periplus.validate as validate_module
from periplus.engine.emit import EdgeIllegal, build_document
from periplus.engine.packload import Boundary, BoundaryEntry, EdgeKind, TypeInfo, unexecuted
from periplus.engine.rules import FoundEdge, FoundNode
from periplus.engine.tree import ParsedFile
from periplus.map import run
from periplus.preflight import check_runtime_dependencies
from periplus.yamlread import load_file

TYPES = {
    "t.a": TypeInfo("t.a", "t.a", None, "p"),
    "t.b": TypeInfo("t.b", "t.b", None, "p"),
}
KINDS = {"k": EdgeKind("k", ("t.a",), ("t.a",), pack="q")}


def _node(node_id: str, kind: str) -> FoundNode:
    return FoundNode(node_id, kind, "f", 1, "p", "r", "declared")


def _build(nodes: list[FoundNode], edges: list[FoundEdge]) -> dict:
    document, _ = build_document(nodes, edges, TYPES, KINDS, [], "0", "s")
    return document


def test_an_edge_from_a_found_node_of_a_type_its_kind_refuses_raises() -> None:
    edge = FoundEdge("k", "t.b::x", "t.a::y", "f", 2, "p", "r", "declared")
    with pytest.raises(EdgeIllegal, match="needs t.b::x to be one of t.a, and it is t.b"):
        _build([_node("t.b::x", "t.b"), _node("t.a::y", "t.a")], [edge])


def test_an_illegal_edge_names_every_rule_that_made_it_and_each_place() -> None:
    edges = [
        FoundEdge("k", "t.b::x", "t.a::y", "f2", 9, "p", "r2", "declared"),
        FoundEdge("k", "t.b::x", "t.a::y", "f1", 7, "p", "r1", "declared"),
        FoundEdge("k", "t.b::x", "t.a::y", "f1", 4, "p", "r1", "declared"),
    ]
    with pytest.raises(EdgeIllegal) as raised:
        _build([_node("t.b::x", "t.b"), _node("t.a::y", "t.a")], edges)
    [problem] = raised.value.problems
    assert "; made by p/r1 at f1:4, p/r2 at f2:9; " in problem.message, problem.message
    assert problem.detail["made_by"] == [
        {"pack": "p", "rule": "r1", "file": "f1", "line": 4},
        {"pack": "p", "rule": "r1", "file": "f1", "line": 7},
        {"pack": "p", "rule": "r2", "file": "f2", "line": 9},
    ]
    hint = problem.detail["hint"]
    assert "the kind k declares in q at its from end" in hint, hint
    assert "k" in hint and "t.b" in hint and problem.message.endswith(f"; {hint}"), problem


def test_each_illegal_end_is_its_own_problem_naming_its_end() -> None:
    edges = [
        FoundEdge("k", "t.a::x", "t.b::y", "f", 1, "p", "r", "declared"),
        FoundEdge("k", "t.b::y", "t.b::z", "f", 2, "p", "r", "declared"),
    ]
    nodes = [_node("t.a::x", "t.a"), _node("t.b::y", "t.b"), _node("t.b::z", "t.b")]
    with pytest.raises(EdgeIllegal) as raised:
        _build(nodes, edges)
    assert [(p.detail["from"], p.detail["to"], p.detail["end"]) for p in raised.value.problems] == [
        ("t.a::x", "t.b::y", "to"),
        ("t.b::y", "t.b::z", "from"),
        ("t.b::y", "t.b::z", "to"),
    ]
    assert "at its to end" in raised.value.problems[0].detail["hint"]


def test_a_refused_boundary_name_and_a_refused_found_end_are_reported_together() -> None:
    listed = {"t.a::z": [BoundaryEntry("p", "g", "t.b", None, ())]}
    edges = [
        FoundEdge("k", "t.a::x", "t.a::z", "f", 1, "p", "r", "declared"),
        FoundEdge("k", "t.b::y", "t.a::x", "f", 2, "p", "r", "declared"),
    ]
    with pytest.raises(EdgeIllegal) as raised:
        build_document(
            [_node("t.a::x", "t.a"), _node("t.b::y", "t.b")],
            edges,
            TYPES,
            KINDS,
            [],
            "0",
            "s",
            boundary=Boundary(listed),
        )
    assert [
        (p.detail["from"], p.detail["end"], p.detail.get("group")) for p in raised.value.problems
    ] == [
        ("t.a::x", "to", "g"),
        ("t.b::y", "from", None),
    ]


def test_one_more_is_singular() -> None:
    nodes = [_node("t.a::y", "t.a"), *(_node(f"t.b::x{i:02}", "t.b") for i in range(11))]
    edges = [
        FoundEdge("k", f"t.b::x{i:02}", "t.a::y", "f", i + 1, "p", "r", "declared")
        for i in range(11)
    ]
    with pytest.raises(EdgeIllegal) as raised:
        _build(nodes, edges)
    assert raised.value.problems[-1].message.endswith("; 1 more is not listed")


def test_every_illegal_edge_is_reported_in_order_up_to_ten() -> None:
    nodes = [_node("t.a::y", "t.a"), *(_node(f"t.b::x{i:02}", "t.b") for i in range(12))]
    edges = [
        FoundEdge("k", f"t.b::x{i:02}", "t.a::y", "f", i + 1, "p", "r", "declared")
        for i in reversed(range(12))
    ]
    with pytest.raises(EdgeIllegal) as raised:
        _build(nodes, edges)
    problems = raised.value.problems
    assert [p.detail["from"] for p in problems] == [f"t.b::x{i:02}" for i in range(10)]
    assert problems[-1].detail["more"] == 2, problems[-1]
    assert problems[-1].message.endswith("; 2 more are not listed"), problems[-1].message
    assert not any("more" in p.detail for p in problems[:-1])


def test_an_end_no_rule_found_is_not_checked_and_becomes_referenced() -> None:
    edge = FoundEdge("k", "t.a::x", "t.a::y", "f", 2, "p", "r", "declared")
    document = _build([_node("t.a::x", "t.a")], [edge])
    assert [(n["id"], n["state"]) for n in document["nodes"]] == [
        ("t.a::x", "mapped"),
        ("t.a::y", "referenced"),
    ]
    assert [(e["from"], e["to"]) for e in document["edges"]] == [("t.a::x", "t.a::y")]


MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders:
  yard: ./yard
  other: ./other
files:
  types:
    yard:
      endings: [yard]
      reader: text
    note:
      endings: [note]
      reader: text
"""

#: ``base``, ``kid`` and ``alpha`` lines declare nodes; ``alpha`` and ``kid`` sit below ``base``,
#: and their declaration order differs from their ids' order. The line ``kid a`` also draws a
#: ``tagged`` edge to ``own.tag::a``, so the map rules know that id and not ``own.tag::z``.
RULES = r"""node_types:
- {name: own.base, id_namespace: own.base}
- {name: own.kid, parent: own.base, id_namespace: own.kid}
- {name: own.alpha, parent: own.base, id_namespace: own.alpha}
- {name: own.tag, id_namespace: own.tag}
- {name: own.note, id_namespace: own.note}
edge_kinds:
- {kind: seen, from: [own.base, own.tag], to: [own.base, own.tag]}
- {kind: tagged, from: own.kid, to: own.tag}
rules:
- rule: base
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^base (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.base}}]
  confidence: declared
- rule: kid
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^kid (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.kid}}]
  confidence: declared
- rule: kid_tagged
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^kid (?<name>a)$'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: tagged, from: this_node, to: {from: {capture: name}}}}]
  confidence: declared
- rule: alpha
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^alpha (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.alpha}}]
  confidence: declared
- rule: yard_note
  reads: file
  in: [yard]
  match: {file: '*', filetype: note, text: '(?m)^note (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.note}}]
  confidence: declared
- rule: note
  reads: file
  in: [yard, other]
  match: {file: 'n*', filetype: note, text: '(?m)^note (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.note}}]
  confidence: declared
- rule: seen_base
  reads: map
  match:
    node_type: own.base
    follow: [{id_matches: '.'}]
  emits: [{edge: {kind: seen, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: tag
  reads: map
  match:
    node_type: own.kid
    where: [{id_matches: '^own\.kid::(?<name>.+)$'}]
  id: {template: '{name}'}
  emits: [{node: {type: own.tag}}]
  confidence: inferred
- rule: seen_tag
  reads: map
  match:
    node_type: own.tag
    follow: [{id_matches: '.'}]
  emits: [{edge: {kind: seen, from: this_node, to: matched_node}}]
  confidence: inferred
"""


def _run(root: Path, monkeypatch: pytest.MonkeyPatch):
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": "kid z\nbase m\nalpha q\nkid a\n",
            "yard/n1.note": "note one\n",
            "yard/x.note": "note skipped\n",
            "other/n2.note": "note two\n",
        },
    )
    seen: list = []
    real = map_module.run_map_rules

    def spy(*args, **kwargs):
        result = real(*args, **kwargs)
        seen.append(result)
        return result

    monkeypatch.setattr(map_module, "run_map_rules", spy)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    return report, seen[0], json.loads((root / "map.json").read_text())


def test_a_rule_on_a_parent_type_visits_child_types_in_id_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, (_, made_edges, _, _, _, _, _), _ = _run(tmp_path, monkeypatch)
    sources = [edge.source for edge in made_edges if edge.rule == "seen_base"]
    assert sources == ["own.alpha::q", "own.base::m", "own.kid::a", "own.kid::z"]


def test_a_node_a_map_rule_made_is_read_only_in_a_later_pass_and_only_when_known(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, (made_nodes, made_edges, fires, passes, _, _, _), _ = _run(tmp_path, monkeypatch)
    assert [node.id for node in made_nodes] == ["own.tag::a", "own.tag::z"]
    assert [(e.rule, e.source) for e in made_edges] == [
        ("seen_base", "own.alpha::q"),
        ("seen_base", "own.base::m"),
        ("seen_base", "own.kid::a"),
        ("seen_base", "own.kid::z"),
        ("seen_tag", "own.tag::a"),
    ]
    assert passes == [
        (1, (("own", "seen_base", 4), ("own", "tag", 2))),
        (2, (("own", "seen_tag", 1),)),
        (3, ()),
    ]
    assert fires[("own", "seen_tag")] == 1
    assert report.map_passes == tuple(passes)


def test_each_rule_picks_its_own_files_by_folder_type_and_glob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, _, document = _run(tmp_path, monkeypatch)
    notes = sorted(
        (n["id"], n["locations"][0]["file"]) for n in document["nodes"] if n["type"] == "own.note"
    )
    assert notes == [
        ("own.note::one", "yard/n1.note"),
        ("own.note::skipped", "yard/x.note"),
        ("own.note::two", "other/n2.note"),
    ]
    assert report.opened == ("other/n2.note", "yard/a.yard", "yard/n1.note", "yard/x.note")
    assert report.selected == 4


PROBE = """\
pack: probe
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
folders:
  source: ./**
files:
  extensions: [php]
identity:
  qualified_name: {parts: [namespace, declared_name], separator: "\\\\"}
  namespace: {declaration: namespace_definition, name_child: name}
  written_names: [name, qualified_name, namespace_name]
"""

PROBE_RULES = """\
node_types:
- {name: probe.class, id_namespace: probe.class}
- {name: probe.method, id_namespace: probe.method}
- {name: probe.variable, id_namespace: probe.variable}
edge_kinds:
- {kind: probe_in_class, from: probe.variable, to: probe.class}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: probe.class}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.method}}]
  confidence: declared
- rule: variable
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id:
    from: [enclosing_type, enclosing_method, declared_name]
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'
  emits: [{node: {type: probe.variable}}]
  confidence: declared
- rule: tie
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id:
    from: [enclosing_type, enclosing_method, declared_name]
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'
  emits:
  - edge: {kind: probe_in_class, from: this_node, to: enclosing_class}
  confidence: declared
"""

THING = """\
<?php

namespace App;

class Thing
{
    public function run(Box $box)
    {
    }
}
"""


SIDE = """\
pack: side
version: 0.0.1
depends: [probe]
"""

#: A holder rule of its own on the class, and an edge from probe's parameter node to it.
SIDE_RULES = """\
node_types:
- {name: side.shell, id_namespace: side.shell}
edge_kinds:
- {kind: side_in_shell, from: probe.variable, to: side.shell}
rules:
- rule: shell
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: side.shell}}]
  confidence: declared
- rule: side_tie
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id:
    from: [enclosing_type, enclosing_method, declared_name]
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'
  emits:
  - edge: {kind: side_in_shell, from: this_node, to: enclosing_class}
  confidence: declared
"""


def test_each_pack_reads_the_holder_rules_of_its_own_packs(tmp_path: Path) -> None:
    """side's holder rule is not probe's to read, and side reads both."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [probe@0.0.1, side@0.0.1]\n",
            ".periplus/packs/probe@0.0.1/pack.yaml": PROBE,
            ".periplus/packs/probe@0.0.1/rules/main.yaml": PROBE_RULES,
            ".periplus/packs/side@0.0.1/pack.yaml": SIDE,
            ".periplus/packs/side@0.0.1/rules/side.yaml": SIDE_RULES,
            "Thing.php": THING,
        },
    )
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    edges = json.loads((tmp_path / "map.json").read_text())["edges"]
    assert sorted((e["kind"], e["to"]) for e in edges) == [
        ("probe_in_class", "probe.class::App\\Thing"),
        ("side_in_shell", "side.shell::App\\Thing"),
    ]


def test_a_reference_rule_s_enclosing_declaration_rules_are_found_once_per_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """php_basic's reference rules each read both files, and look over the rules once."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n",
            "One.php": THING,
            "Two.php": THING.replace("Thing", "Other"),
        },
    )
    calls: list[str] = []
    real = rules_module._enclosers

    def spy(rule, *args):
        calls.append(rule.name)
        return real(rule, *args)

    monkeypatch.setattr(rules_module, "_enclosers", spy)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    assert calls
    assert len(calls) == len(set(calls)), sorted(calls)


TWINS = r"""node_types:
- {name: own.base, id_namespace: own.base}
- {name: own.twin, id_namespace: own.twin}
rules:
- rule: base
  reads: file
  in: [yard]
  match: &same {file: '*', filetype: yard, text: '(?m)^base (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.base}}]
  confidence: declared
- rule: twin
  reads: file
  in: [yard]
  match: *same
  id: {from: {capture: name}}
  emits: [{node: {type: own.twin}}]
  confidence: declared
"""


def test_text_rules_that_share_a_pattern_search_each_file_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": TWINS,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": "base m\n",
            "yard/b.yard": "base n\n",
        },
    )
    searched: list[str] = []
    real = rules_module._outside

    def spy(pattern, text, *args):
        searched.append(text)
        return real(pattern, text, *args)

    monkeypatch.setattr(rules_module, "_outside", spy)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    ids = sorted(n["id"] for n in json.loads((tmp_path / "map.json").read_text())["nodes"])
    assert ids == ["own.base::m", "own.base::n", "own.twin::m", "own.twin::n"]
    assert sorted(searched) == ["base m\n", "base n\n"]


def test_a_document_is_walked_once_for_all_the_unexecuted_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = {"embedded_regions": [{"close": "x"}], "edge_kinds": [{"confidence": "x"}]}
    walks: list[object] = []
    real = packload_module._held

    def spy(value, *args):
        if value is document:
            walks.append(value)
        real(value, *args)

    monkeypatch.setattr(packload_module, "_held", spy)
    assert unexecuted(document, "file.") == ["edge_kinds.*.confidence", "embedded_regions"]
    assert len(walks) == 1


MEMBERS = """\
<?php

namespace App;

class Many
{
    public function a() { $this->b(); }
    public function b() { $this->c(); }
    public function c() { $this->a(); }
}
"""


def test_a_tree_node_s_children_are_scanned_once_for_each_set_of_body_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Walks from each call up to the class ask the class body the same question, and the
    question is answered once."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n",
            "Many.php": MEMBERS,
        },
    )
    scans: list[int] = []
    asked: list[tuple[int, frozenset[str]]] = []
    real_any, real_has = any, ParsedFile.has_child_of

    def counting_any(items):
        code = getattr(items, "gi_code", None)
        if code is not None and code.co_qualname.startswith("ParsedFile.has_child_of"):
            scans.append(1)
        return real_any(items)

    def spy(self, node, types):
        asked.append((node.id, types))
        return real_has(self, node, types)

    monkeypatch.setattr(tree_module, "any", counting_any, raising=False)
    monkeypatch.setattr(ParsedFile, "has_child_of", spy)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    assert len(asked) > len(set(asked))
    assert len(scans) == len(set(asked))


def test_a_rule_s_packs_are_worked_out_once_whatever_the_number_of_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = rules_module._within

    def counted(files: int) -> int:
        root = tmp_path / str(files)
        sources = {f"S{n}.php": THING.replace("Thing", f"Thing{n}") for n in range(files)}
        plant(root, {".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n"})
        plant(root, sources)
        calls: list[str] = []

        def spy(pack, packs):
            if sys._getframe(1).f_code.co_name == "run_file_rules":
                calls.append(pack)
            return real(pack, packs)

        monkeypatch.setattr(rules_module, "_within", spy)
        report = run(
            start=root,
            env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
            dependencies=check_runtime_dependencies(),
            output=Path("map.json"),
        )
        assert report.problems == (), report.problems
        return len(calls)

    assert counted(1) == counted(3)


@pytest.mark.fresh_rutters
def test_each_yaml_file_of_a_run_is_parsed_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The settings, each pack's manifest and each of its rule files: one parse each."""
    plant(tmp_path, {".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n"})
    plant(tmp_path, {"One.php": THING})
    parsed: list[str] = []

    def spy(opener):
        with opener() as stream:
            parsed.append(str(stream.name))
        return load_file(opener)

    for module in (settings_module, manifest_module, validate_module):
        monkeypatch.setattr(module, "load_file", spy)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    assert any(name.endswith("pack.yaml") for name in parsed), parsed
    assert len(parsed) == len(set(parsed)), sorted(parsed)


def test_the_finished_map_asks_each_type_once_for_the_ids_a_rule_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The check after the passes asks whether a type is matched once per type, not once per id."""
    real = rules_module._allows
    calls: list[str] = []

    def counted(rule_set, name, allowed):
        calls.append(name)
        return real(rule_set, name, allowed)

    monkeypatch.setattr(rules_module, "_allows", counted)
    rule_set = SimpleNamespace(types=TYPES)
    rule = SimpleNamespace(matches_type="t.a")

    def matched(count: int) -> list[str]:
        nodes = [_node(f"t.a::{n}", "t.a") for n in range(count)] + [_node("t.b::x", "t.b")]
        finished = rules_module._Finished(nodes, [], [], [], {n.id for n in nodes})
        calls.clear()
        ids = finished.matched(rule, rule_set)
        assert finished.matched(rule, rule_set) == ids
        return ids

    assert matched(1) == ["t.a::0"]
    one = len(calls)
    assert matched(50) == sorted(f"t.a::{n}" for n in range(50))
    assert len(calls) == one


class _CountedRule(dict):
    """A rule entry that counts each read of a key."""

    reads = 0

    def get(self, key, default=None):
        _CountedRule.reads += 1
        return super().get(key, default)


def _entry(match: object, node_type: str = "t.a") -> _CountedRule:
    return _CountedRule(match=match, id="x", emits=[{"node": {"type": node_type}}])


def test_an_edge_rule_s_twin_is_found_without_reading_every_node_rule() -> None:
    """Finding the twins of a pack's rules reads a few node rules per rule, not all of them."""

    def reads(count: int) -> int:
        entries = [_entry({"name": f"n{n}"}) for n in range(count)]
        nodes = packload_module.node_rules(entries)
        _CountedRule.reads = 0
        for n, entry in enumerate(entries):
            edge = _CountedRule(match={"name": f"n{n}"}, id="x", emits=[{"edge": {}}])
            assert packload_module.twin_type(edge, nodes) == "t.a"
            assert packload_module.twin_type(entry, nodes) is None
        return _CountedRule.reads

    assert reads(400) <= 400 * 40


def test_an_edge_rule_s_twin_is_the_first_equal_node_rule_and_never_itself() -> None:
    first = _entry({"name": "a"}, "t.first")
    second = _entry({"name": "a"}, "t.second")
    other = _entry({"name": "b"}, "t.other")
    nodes = packload_module.node_rules([other, first, second])
    assert packload_module.twin_type(dict(match={"name": "a"}, id="x"), nodes) == "t.first"
    assert packload_module.twin_type(first, nodes) == "t.second"
    assert packload_module.twin_type(dict(match={"name": "a"}, id="y"), nodes) is None
    assert packload_module.twin_type(dict(match={"name": "c"}, id="x"), nodes) is None


def test_an_edge_rule_s_twin_matches_values_that_compare_equal() -> None:
    """``1``, ``1.0`` and ``True`` are equal values, so a rule that writes one twins one that
    writes another, as ``==`` says; a list matches only in the same order."""
    nodes = packload_module.node_rules(
        [_entry({"depth": 1, "names": ["a", "b"]}, "t.one"), _entry({"names": ["b", "a"]}, "t.two")]
    )
    edge = dict(match={"depth": True, "names": ["a", "b"]}, id="x")
    assert packload_module.twin_type(edge, nodes) == "t.one"
    assert (
        packload_module.twin_type(dict(match={"depth": 1.0, "names": ["a", "b"]}, id="x"), nodes)
        == "t.one"
    )
    assert packload_module.twin_type(dict(match={"names": ["b", "a"]}, id="x"), nodes) == "t.two"


def test_a_pattern_is_compiled_once_and_a_bad_one_raises_each_time() -> None:
    """A rutter holds more patterns than ``re`` keeps compiled, so a pattern seen again after
    many others is still not compiled again."""
    from periplus.engine.pattern import compile_pattern

    first = compile_pattern(r"(?<word>\w+)-x")
    for n in range(2000):
        compile_pattern(rf"(?<word>\w+)-{n}")
    assert compile_pattern(r"(?<word>\w+)-x") is first
    assert compile_pattern(r"(?<word>\w+)-x").groupindex == {"word": 1}
    for _ in range(2):
        with pytest.raises(re.error):
            compile_pattern(r"(unclosed")
