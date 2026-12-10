"""Tests for ``{line}`` in a rule's templates: the engine fills it with the line the fire sits at,
the same line the record's location shows, on text, data and tree rules.

So rows of a table-like file that share every key cell still give one node each. A map rule has
no line of its own, and a template of one that names ``line`` is refused. The packs are invented,
so they are also the proof that a third-party pack reaches the line with no engine change. Every
name here is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

TEXT_PACK = """\
pack: acme
version: 0.0.1
depends: []
folders:
  src: ./**
files:
  types:
    tab:
      endings: [tab]
      reader: text
"""

ROW = r"(?m)^(?<kit>\w+)\t(?<size>\w+)$"
LIST = r"(?m)^set (?<owner>\w+):[ \t]*(?<names>[^\n]*(?:\n[ \t]+[^\n]*)*)"

TEXT_RULES = rf"""
node_types:
- {{name: acme.row, id_namespace: acme.row}}
- {{name: acme.size, id_namespace: acme.size}}
- {{name: acme.item, id_namespace: acme.item}}
- {{name: acme.loose, id_namespace: acme.loose}}
edge_kinds:
- {{kind: sizes, cause: none, from: acme.size, to: acme.row}}
rules:
- rule: row
  reads: file
  in: [src]
  match: {{file: rows, filetype: tab, text: '{ROW}'}}
  id: {{template: '{{kit}}:{{line}}'}}
  emits: [{{node: {{type: acme.row}}}}, {{attribute: {{name: at, template: '{{line}}'}}}}]
  confidence: declared
- rule: size
  reads: file
  in: [src]
  match: {{file: rows, filetype: tab, text: '{ROW}'}}
  id: {{from: {{capture: size}}}}
  emits: [{{node: {{type: acme.size}}}}]
  confidence: declared
- rule: sizes
  reads: file
  in: [src]
  match: {{file: rows, filetype: tab, text: '{ROW}'}}
  id: {{from: {{capture: size}}}}
  emits: [{{edge: {{kind: sizes, from: this_node, to: {{template: '{{kit}}:{{line}}'}}}}}}]
  confidence: declared
- rule: item
  reads: file
  in: [src]
  match: {{file: lists, filetype: tab, text: '{LIST}', split: {{group: names, on: '\s*,\s*'}}}}
  id: {{template: '{{names}}@{{line}}'}}
  line: {{capture: names}}
  emits: [{{node: {{type: acme.item}}}}]
  confidence: declared
- rule: loose
  reads: file
  in: [src]
  match: {{file: lists, filetype: tab, text: '{LIST}', split: {{group: names, on: '\s*,\s*'}}}}
  id: {{template: '{{names}}@{{line}}'}}
  emits: [{{node: {{type: acme.loose}}}}]
  confidence: declared
"""

ROWS = "drill\tsmall\nsaw\tlarge\ndrill\tsmall\n"
LISTS = "set totals: ledger, cash\nset wide: alpha,\n  beta\n"

DATA_PACK = """\
pack: acme
version: 0.0.1
depends: []
folders:
  src: ./**
files:
  types:
    cfg:
      endings: [cfg]
      reader: data
      format: yaml
"""

DATA_RULES = """
node_types:
- {name: acme.job, id_namespace: acme.job}
- {name: acme.file, id_namespace: acme.file}
rules:
- rule: job
  reads: file
  in: [src]
  match: {file: '*', filetype: cfg, each: 'jobs.*'}
  id: {template: '{key}:{line}'}
  emits: [{node: {type: acme.job}}]
  confidence: declared
- rule: whole
  reads: file
  in: [src]
  match: {file: '*', filetype: cfg}
  id: {template: '{file_stem}:{line}'}
  emits: [{node: {type: acme.file}}]
  confidence: declared
"""

JOBS = "jobs:\n  build:\n    run: a\n  test:\n    run: b\n"

TREE_PACK = """\
pack: acme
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
  resolve:
  - full_if_prefixed: "\\\\"
  - bound_first_segment
  - prefix_with: namespace
  comment: comment
  annotation:
    line_prefix: '[ \\t]*(?:/\\*+|\\*)?[ \\t]*'
    sigil: '@'
    arguments: '()'
    groups: '{}'
    quote: '"'
    key_value: '='
    entry_separator: ','
    margin: " \\t\\r\\n*"
"""

TREE_RULES = r"""
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.ref, id_namespace: acme.ref}
- {name: acme.thing, id_namespace: acme.thing}
- {name: acme.spot, id_namespace: acme.spot}
edge_kinds:
- {kind: calls_at, cause: none, from: acme.fn, to: acme.spot}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: declared_name, template: '{declared_name}:{line}'}
  emits: [{node: {type: acme.fn}}, {attribute: {name: at, template: '{line}'}}]
  confidence: declared
- rule: ref
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id:
    from: [declared_name, {docblock: '@ref\s+(?<target>\w+)', each: true}]
    template: '{declared_name}.{target}:{line}'
  emits: [{node: {type: acme.ref}}]
  confidence: declared
- rule: thing
  reads: file
  in: [source]
  match: {annotation: Thing, filetype: php, where: [{applies_to: class_declaration}]}
  id: {from: {annotation_key: id}, template: '{value}:{line}'}
  emits: [{node: {type: acme.thing}}]
  confidence: declared
- rule: call
  reads: file
  in: [source]
  match: {reference: function_call_expression, name_child: function, filetype: php}
  emits:
  - edge:
      kind: calls_at
      from: enclosing_declaration
      to: {type: acme.spot, template: 'at{line}'}
      attributes: {at: {template: '{line}'}}
  confidence: declared
"""

SOURCE = """\
<?php
namespace Acme;

/**
 * @Thing(id = "box")
 */
class Box {}

/**
 * @ref ledger
 * @ref ledger
 */
function f() {
  g();
}
"""


def _run(root: Path) -> MapReport:
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def _plant(root: Path, manifest: str, rules: str, sources: dict[str, str]) -> None:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(manifest)
    (pack / "rules" / "r.yaml").write_text(rules)
    for name, text in sources.items():
        (root / name).write_text(text)


def _map(root: Path, manifest: str, rules: str, sources: dict[str, str]) -> Any:
    _plant(root, manifest, rules, sources)
    report = _run(root)
    assert report.problems == () and report.not_executed == (), report
    return json.loads((root / "map.json").read_text())


def _problems(root: Path, manifest: str, rules: str, sources: dict[str, str]) -> list[str]:
    _plant(root, manifest, rules, sources)
    return [problem.message for problem in _run(root).problems]


def _nodes(document: Any, kind: str) -> list[tuple[str, int]]:
    return sorted(
        (n["id"], n["locations"][0]["line"]) for n in document["nodes"] if n["type"] == kind
    )


def _line_matches_location(nodes: list[tuple[str, int]]) -> bool:
    return all(node_id.rsplit(":", 1)[-1].rsplit("@", 1)[-1] == str(at) for node_id, at in nodes)


def test_rows_with_equal_key_cells_give_one_node_each_at_their_line(tmp_path: Path) -> None:
    document = _map(tmp_path, TEXT_PACK, TEXT_RULES, {"rows.tab": ROWS})
    rows = _nodes(document, "acme.row")
    assert rows == [("acme.row::drill:1", 1), ("acme.row::drill:3", 3), ("acme.row::saw:2", 2)]
    assert {n["id"]: n["attributes"]["at"] for n in document["nodes"] if "attributes" in n} == {
        "acme.row::drill:1": "1",
        "acme.row::saw:2": "2",
        "acme.row::drill:3": "3",
    }


def test_an_edge_end_naming_line_joins_the_node_another_rule_made(tmp_path: Path) -> None:
    document = _map(tmp_path, TEXT_PACK, TEXT_RULES, {"rows.tab": ROWS})
    found = {n["id"] for n in document["nodes"]}
    ends = sorted((e["from"], e["to"]) for e in document["edges"] if e["kind"] == "sizes")
    assert ends == [
        ("acme.size::large", "acme.row::saw:2"),
        ("acme.size::small", "acme.row::drill:1"),
        ("acme.size::small", "acme.row::drill:3"),
    ]
    assert {to for _, to in ends} <= found


def test_inside_a_split_line_is_the_line_the_item_sits_at(tmp_path: Path) -> None:
    """With ``line`` naming the split group, an item sits at its own line; without it, at the
    match's line. Either way ``{line}`` is the line the record shows."""
    document = _map(tmp_path, TEXT_PACK, TEXT_RULES, {"lists.tab": LISTS})
    items = _nodes(document, "acme.item")
    assert items == [
        ("acme.item::alpha@2", 2),
        ("acme.item::beta@3", 3),
        ("acme.item::cash@1", 1),
        ("acme.item::ledger@1", 1),
    ]
    loose = _nodes(document, "acme.loose")
    assert ("acme.loose::beta@2", 2) in loose
    assert _line_matches_location(items) and _line_matches_location(loose)


def test_a_data_rule_names_the_line_of_its_entry_and_line_1_for_the_whole_file(
    tmp_path: Path,
) -> None:
    document = _map(tmp_path, DATA_PACK, DATA_RULES, {"ci.cfg": JOBS})
    assert _nodes(document, "acme.job") == [("acme.job::build:2", 2), ("acme.job::test:4", 4)]
    assert _nodes(document, "acme.file") == [("acme.file::ci:1", 1)]


def test_tree_rules_name_the_line_their_record_sits_at(tmp_path: Path) -> None:
    document = _map(tmp_path, TREE_PACK, TREE_RULES, {"a.php": SOURCE})
    assert _nodes(document, "acme.fn") == [("acme.fn::f:13", 13)]
    assert [n["attributes"]["at"] for n in document["nodes"] if n["type"] == "acme.fn"] == ["13"]
    # Two equal docblock matches give two nodes, each at its match's line.
    assert _nodes(document, "acme.ref") == [
        ("acme.ref::f.ledger:10", 10),
        ("acme.ref::f.ledger:11", 11),
    ]
    assert _nodes(document, "acme.thing") == [("acme.thing::box:5", 5)]
    [call] = [e for e in document["edges"] if e["kind"] == "calls_at"]
    at = call["locations"][0]["line"]
    assert (at, call["to"], call["attributes"]["at"]) == (14, "acme.spot::at14", "14")
    assert call["from"] == "acme.fn::f:13"


def test_a_map_rule_naming_line_is_refused(tmp_path: Path) -> None:
    rules = TEXT_RULES.replace(
        "edge_kinds:\n",
        "edge_kinds:\n- {kind: placed, cause: none, from: acme.row, to: acme.size}\n",
    )
    rules += """\
- rule: placed
  reads: map
  match:
    node_type: acme.row
    follow:
    - id_matches: '::(?<kit>\\w+):'
  emits:
  - edge: {kind: placed, from: matched_node, to: {template: 'acme.size::{kit}{line}'}}
  confidence: inferred
"""
    assert _problems(tmp_path, TEXT_PACK, rules, {"rows.tab": ROWS}) == [
        "acme/rules/r.yaml: the rule placed cannot be executed: a template names line, which a "
        "map rule does not give: its fire makes a record at each location of the node it "
        "matched, not at one line"
    ]


def test_a_value_named_line_is_refused_on_text_and_data_rules(tmp_path: Path) -> None:
    text = TEXT_RULES.replace(
        "  id: {template: '{kit}:{line}'}\n",
        "  id: {template: '{kit}:{line}'}\n  values: {line: {template: '{kit}'}}\n",
    )
    data = DATA_RULES.replace(
        "  id: {template: '{key}:{line}'}\n",
        "  id: {template: '{key}:{line}'}\n  values: {line: {template: '{key}'}}\n",
    )
    (tmp_path / "text").mkdir()
    (tmp_path / "data").mkdir()
    assert _problems(tmp_path / "text", TEXT_PACK, text, {"rows.tab": ROWS}) == [
        "acme/rules/r.yaml: the rule row cannot be executed: the value line of a text rule has a "
        "name the engine gives"
    ]
    assert _problems(tmp_path / "data", DATA_PACK, data, {"ci.cfg": JOBS}) == [
        "acme/rules/r.yaml: the rule job cannot be executed: the value line of a file rule has a "
        "name the engine gives"
    ]


def test_a_path_value_named_line_is_refused(tmp_path: Path) -> None:
    manifest = TEXT_PACK + (
        "      path_values:\n        line: {pattern: '(?<d>\\w+)', template: '{d}'}\n"
    )
    assert _problems(tmp_path, manifest, TEXT_RULES, {"rows.tab": ROWS}) == [
        "acme/pack.yaml: the path value line of the file type tab is a name the engine or a rule "
        "already fills"
    ]
