"""Tests for ``split``: one captured value that holds a list, cut by a separator pattern, gives one
fire per item, with ``index`` the item's number from 1.

Two rule kinds take it: a text rule, as ``match.split``, and a tree declaration rule's docblock
source. The packs are invented, so they are also the proof that a third-party pack reads every item
with no engine change. Every name here is invented.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from periplus.engine import packload
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

SEP = r"\s*,\s*"

TEXT_PACK = """\
pack: acme
version: 0.0.1
depends: []
folders:
  src: ./**
files:
  types:
    lst:
      endings: [lst]
      reader: text
"""

# A list runs to the end of its line and over the indented lines below it.
LIST = r"(?m)^set (?<owner>\w+):[ \t]*(?<names>[^\n]*(?:\n[ \t]+[^\n]*)*)"

TEXT_RULES = rf"""
node_types:
- {{name: acme.owner, id_namespace: acme.owner}}
- {{name: acme.name, id_namespace: acme.name}}
- {{name: acme.whole, id_namespace: acme.whole}}
edge_kinds:
- {{kind: lists, cause: none, from: acme.owner, to: acme.name}}
rules:
- rule: owner
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: '{LIST}'}}
  id: {{from: {{capture: owner}}}}
  emits: [{{node: {{type: acme.owner}}}}]
  confidence: declared
- rule: name
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: '{LIST}', split: {{group: names, on: '{SEP}'}}}}
  id: {{template: '{{names}}'}}
  line: {{capture: names}}
  emits: [{{node: {{type: acme.name}}}}, {{attribute: {{name: position, template: '{{index}}'}}}}]
  confidence: declared
- rule: lists
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: '{LIST}', split: {{group: names, on: '{SEP}'}}}}
  id: {{from: {{capture: owner}}}}
  emits: [{{edge: {{kind: lists, from: this_node, to: {{from: {{capture: names}}}}}}}}]
  confidence: declared
- rule: whole
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: '{LIST}'}}
  id: {{template: '{{owner}}'}}
  emits: [{{node: {{type: acme.whole}}}}, {{attribute: {{name: names, template: '{{names}}'}}}}]
  confidence: declared
"""

TEXT = """\
set totals: ledger, , journal ,cash,
set empty:
set wide: alpha,
  beta
note: a, b, c
"""


def _run(root: Path) -> MapReport:
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def _plant(root: Path, manifest: str, rules: str, name: str, source: str) -> None:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(manifest)
    (pack / "rules" / "r.yaml").write_text(rules)
    (root / name).write_text(source)


def _map(root: Path, manifest: str, rules: str, name: str, source: str) -> tuple[MapReport, Any]:
    _plant(root, manifest, rules, name, source)
    report = _run(root)
    assert report.problems == () and report.not_executed == (), report
    return report, json.loads((root / "map.json").read_text())


def _nodes(document: Any, kind: str) -> list[tuple[str, int, str]]:
    return sorted(
        (n["id"], n["locations"][0]["line"], n.get("attributes", {}).get("position", ""))
        for n in document["nodes"]
        if n["type"] == kind
    )


def _edges(document: Any, kind: str) -> list[tuple[str, str, int]]:
    return sorted(
        (e["from"], e["to"], e["locations"][0]["line"])
        for e in document["edges"]
        if e["kind"] == kind
    )


def test_a_text_rule_fires_once_per_item_at_its_line_and_an_empty_item_counts(
    tmp_path: Path,
) -> None:
    """``ledger, , journal ,cash,``: the empty second and fifth items make nothing and still count,
    the separator takes the spaces, and ``beta`` sits at its own line."""
    _, document = _map(tmp_path, TEXT_PACK, TEXT_RULES, "inv.lst", TEXT)
    assert _nodes(document, "acme.name") == [
        ("acme.name::alpha", 3, "1"),
        ("acme.name::beta", 4, "2"),
        ("acme.name::cash", 1, "4"),
        ("acme.name::journal", 1, "3"),
        ("acme.name::ledger", 1, "1"),
    ]


def test_a_text_rule_edge_end_from_the_split_group_sits_at_the_items_line(
    tmp_path: Path,
) -> None:
    _, document = _map(tmp_path, TEXT_PACK, TEXT_RULES, "inv.lst", TEXT)
    assert _edges(document, "lists") == [
        ("acme.owner::totals", "acme.name::cash", 1),
        ("acme.owner::totals", "acme.name::journal", 1),
        ("acme.owner::totals", "acme.name::ledger", 1),
        ("acme.owner::wide", "acme.name::alpha", 3),
        ("acme.owner::wide", "acme.name::beta", 4),
    ]


def test_without_split_the_value_is_read_whole_and_an_empty_list_makes_nothing(
    tmp_path: Path,
) -> None:
    report, document = _map(tmp_path, TEXT_PACK, TEXT_RULES, "inv.lst", TEXT)
    whole = {
        n["id"]: n.get("attributes", {}).get("names")
        for n in document["nodes"]
        if n["type"] == "acme.whole"
    }
    assert whole["acme.whole::totals"] == "ledger, , journal ,cash,", whole
    assert not [s for s in report.skipped if "name" in str(s)], report.skipped


PHP_PACK = """\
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
  comment: comment
  resolve:
  - full_if_prefixed: "\\\\"
  - bound_first_segment
  - prefix_with: namespace
"""

TAGS = r"(?m)\A(?=[\s\S]*@kind\s)[\s\S]*?@tags[ \t]+(?<tag>[^\n]*?)[ \t]*$"
USES = r"(?m)@uses[ \t]+(?<target>[^\n]*?)[ \t]*$"

PHP_RULES = rf"""
imports:
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {{alias: alias, use_kind: type}}
  bind:
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\"
    skip_when_field_set: use_kind
node_types:
- {{name: acme.fn, id_namespace: acme.fn}}
- {{name: acme.tag, id_namespace: acme.tag}}
- {{name: acme.used, id_namespace: acme.used}}
- {{name: acme.whole, id_namespace: acme.whole}}
edge_kinds:
- {{kind: tagged, cause: none, from: acme.tag, to: acme.fn}}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id: {{from: declared_name}}
  emits: [{{node: {{type: acme.fn}}}}]
  confidence: declared
- rule: tag
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{TAGS}', split: {{group: tag, on: '{SEP}'}}}}]
    template: '{{declared_name}}:{{tag}}'
  emits: [{{node: {{type: acme.tag}}}}, {{attribute: {{name: position, template: '{{index}}'}}}}]
  confidence: declared
- rule: tagged
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{TAGS}', split: {{group: tag, on: '{SEP}'}}}}]
    template: '{{declared_name}}:{{tag}}'
  emits: [{{edge: {{kind: tagged, from: this_node, to: {{declared: acme.fn}}}}}}]
  confidence: declared
- rule: used
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from:
    - declared_name
    - {{qualified: {{docblock: '{USES}', split: {{group: target, on: '{SEP}'}}}}}}
    template: '{{declared_name}}:{{target}}'
  emits: [{{node: {{type: acme.used}}}}]
  confidence: declared
- rule: whole
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{TAGS}'}}]
    template: '{{declared_name}}:{{tag}}'
  emits: [{{node: {{type: acme.whole}}}}]
  confidence: declared
"""

SOURCE = """\
<?php

namespace Inv;

use Inv\\Store\\Ledger;

/**
 * Totals, by ledger, journal and cash.
 *
 * @kind report
 * @tags ledger, , journal ,cash,
 * @uses Ledger, \\Other\\Journal
 */
function total() {}

/**
 * Not a report: a list, with commas, and no kind.
 *
 * @tags stray, other
 */
function plain() {}

function bare() {}
"""


def test_a_docblock_source_fires_once_per_item_at_the_declarations_line(tmp_path: Path) -> None:
    """Without each the fire sits at the line of the declared name, as the source does unsplit."""
    _, document = _map(tmp_path, PHP_PACK, PHP_RULES, "inv.php", SOURCE)
    assert _nodes(document, "acme.tag") == [
        ("acme.tag::total:cash", 14, "4"),
        ("acme.tag::total:journal", 14, "3"),
        ("acme.tag::total:ledger", 14, "1"),
    ]
    assert _edges(document, "tagged") == [
        ("acme.tag::total:cash", "acme.fn::total", 14),
        ("acme.tag::total:journal", "acme.fn::total", 14),
        ("acme.tag::total:ledger", "acme.fn::total", 14),
    ]


def test_each_item_of_a_qualified_docblock_source_resolves_on_its_own(tmp_path: Path) -> None:
    _, document = _map(tmp_path, PHP_PACK, PHP_RULES, "inv.php", SOURCE)
    assert _nodes(document, "acme.used") == [
        ("acme.used::total:Inv\\Store\\Ledger", 14, ""),
        ("acme.used::total:Other\\Journal", 14, ""),
    ]


def test_without_split_the_docblock_value_is_read_whole(tmp_path: Path) -> None:
    report, document = _map(tmp_path, PHP_PACK, PHP_RULES, "inv.php", SOURCE)
    assert _nodes(document, "acme.whole") == [
        ("acme.whole::total:ledger, , journal ,cash,", 14, "")
    ]
    assert report.skipped == (), report.skipped


def test_the_map_is_byte_identical_from_run_to_run(tmp_path: Path) -> None:
    _map(tmp_path, PHP_PACK, PHP_RULES, "inv.php", SOURCE)
    first = (tmp_path / "map.json").read_bytes()
    assert _run(tmp_path).problems == ()
    assert (tmp_path / "map.json").read_bytes() == first


@pytest.mark.parametrize("on", [r",|\b", ",|(?=b)"])
def test_a_separator_match_that_takes_no_character_does_not_split(tmp_path: Path, on: str) -> None:
    rules = TEXT_RULES.replace(f"on: '{SEP}'", f"on: '{on}'")
    _, document = _map(tmp_path, TEXT_PACK, rules, "inv.lst", "set mix: alpha,beta\n")
    assert _nodes(document, "acme.name") == [
        ("acme.name::alpha", 1, "1"),
        ("acme.name::beta", 1, "2"),
    ]


T = r"@tags\s+(?<tag>.+)"
S = {"group": "tag", "on": SEP}


def _declaration(source: object, template: str = "{declared_name}:{tag}") -> dict[str, Any]:
    return {
        "rule": "r",
        "reads": "file",
        "in": ["source"],
        "match": {"declaration": "function_definition", "name_child": "name", "filetype": "php"},
        "id": {"from": ["declared_name", source], "template": template},
        "emits": [{"node": {"type": "acme.t"}}],
        "confidence": "declared",
    }


def _text(split: object, text: str = r"set (?<owner>\w+): (?<names>.*)") -> dict[str, Any]:
    return {
        "rule": "r",
        "reads": "file",
        "in": ["src"],
        "match": {"file": "*", "filetype": "lst", "text": text, "split": split},
        "id": {"template": "{owner}:{index}:{names}"},
        "emits": [{"node": {"type": "acme.t"}}],
        "confidence": "declared",
    }


_SHAPE = (
    "a split is one mapping {group: <name>, on: <pattern>} with an optional item: <pattern>; a "
    "rule splits one group"
)
_EMPTY = "the on of a split matches empty text, so write one that takes at least one character"
_ZERO = (
    "the on of a split takes no character anywhere, so write one that takes at least one character"
)
_ONE = "a rule takes at most one of match.each, a docblock source with each: true, and a split"
_NO_INDEX = (
    "a template naming index needs match.each, a docblock source with each: true, or a split"
)


def _no_group(name: str) -> str:
    return f"the split names {name}, which is no named group of the pattern"


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        (_declaration({"docblock": T, "split": {"group": "other", "on": ","}}), _no_group("other")),
        (_text({"group": "other", "on": ","}), _no_group("other")),
        (_declaration({"docblock": T, "split": {"group": "tag", "on": r"\s*"}}), _EMPTY),
        (_text({"group": "names", "on": ",?"}), _EMPTY),
        (_text({"group": "names", "on": r"\b"}), _ZERO),
        (_declaration({"docblock": T, "split": {"group": "tag", "on": "(?=,)"}}), _ZERO),
        (_declaration({"docblock": T, "split": [S, S]}), _SHAPE),
        (_text([{"group": "names", "on": ","}, {"group": "owner", "on": ","}]), _SHAPE),
        (_declaration({"docblock": T, "split": {"group": "tag"}}), _SHAPE),
        (_text({"group": "names", "on": 3}), _SHAPE),
        (
            _declaration({"docblock": T, "split": S, "each": True}),
            _ONE,
        ),
        (
            _declaration({"qualified": "declared_name", "split": S}),
            "split belongs in a docblock source, as {docblock: <pattern>, split: {group, on}} or "
            "that wrapped in qualified",
        ),
        (
            _declaration(
                {"docblock": r"@tags\s+(?<index>.+)", "split": {"group": "index", "on": ","}},
                "{declared_name}:{index}",
            ),
            "with split, the docblock source gives index, so no other source of the id and no "
            "group of its pattern is named index",
        ),
        (
            _text({"group": "names", "on": ","}, r"set (?<index>\w+): (?<names>.*)"),
            "with split, the rule gives index, so no capture of match.text and no value is named "
            "index",
        ),
        (
            _declaration({"docblock": T}, "{declared_name}:{index}:{tag}"),
            _NO_INDEX,
        ),
    ],
)
def test_a_wrong_use_of_split_is_refused_at_load(item: dict[str, Any], reason: str) -> None:
    rule = packload._read_rule("p", item)
    assert not rule.supported
    assert rule.reason == reason, rule.reason


def test_a_template_naming_index_without_split_is_refused_on_a_text_rule(tmp_path: Path) -> None:
    rules = TEXT_RULES.replace(", split: {group: names, on: '" + SEP + "'}", "", 1)
    _plant(tmp_path, TEXT_PACK, rules, "inv.lst", TEXT)
    report = _run(tmp_path)
    assert any("index" in p.message for p in report.problems), report.problems


def _schema_errors(item: dict[str, Any]) -> list[str]:
    schema = json.loads(
        (resources.files("periplus.contract") / "schema" / "pack-file.schema.json").read_text()
    )
    validator = jsonschema.Draft202012Validator(schema)
    return [error.message for error in validator.iter_errors({"rules": [item]})]


@pytest.mark.parametrize(
    ("item", "accepted"),
    [
        (_declaration({"docblock": T, "split": S}), True),
        (_declaration({"qualified": {"docblock": T, "split": S}}), True),
        (_text({"group": "names", "on": ","}), True),
        (_declaration({"docblock": T, "split": {"group": "tag"}}), False),
        (_declaration({"docblock": T, "split": [S]}), False),
        (_text({"group": "names", "on": ",", "trim": True}), False),
    ],
)
def test_the_schema_accepts_the_shapes_the_loader_accepts(
    item: dict[str, Any], accepted: bool
) -> None:
    assert (_schema_errors(item) == []) is accepted, _schema_errors(item)
    assert packload._read_rule("p", item).supported is accepted
