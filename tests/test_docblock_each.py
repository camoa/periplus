"""Tests for ``each: true`` on a tree declaration rule's docblock source: one fire per match of the
pattern in the comment, in order, each at the line where its match starts, with ``index`` the
match's number.

The pack is an invented one on the PHP grammar, so it is also the proof that a third-party pack
reads every match with no engine change. Every name here is invented.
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

PACK = """\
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

# A number after the tag is a match whose group takes no part.
REF = r"@ref\s+(?:(?<target>\\?[A-Za-z_][\w\\]*)|\d+)"

RULES = rf"""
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
- {{name: acme.first, id_namespace: acme.first}}
- {{name: acme.every, id_namespace: acme.every}}
- {{name: acme.resolved, id_namespace: acme.resolved}}
edge_kinds:
- {{kind: refers, cause: none, from: acme.fn, to: acme.every}}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id: {{from: declared_name}}
  emits: [{{node: {{type: acme.fn}}}}]
  confidence: declared
- rule: first
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{REF}'}}]
    template: '{{declared_name}}:{{target}}'
  emits: [{{node: {{type: acme.first}}}}]
  confidence: declared
- rule: every
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{REF}', each: true}}]
    template: '{{declared_name}}:{{index}}:{{target}}'
  emits: [{{node: {{type: acme.every}}}}, {{attribute: {{name: position, template: '{{index}}'}}}}]
  confidence: declared
- rule: refers
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{docblock: '{REF}', each: true}}]
    template: '{{declared_name}}:{{index}}:{{target}}'
  emits: [{{edge: {{kind: refers, from: {{declared: acme.fn}}, to: this_node}}}}]
  confidence: declared
- rule: resolved
  reads: file
  in: [source]
  match: {{declaration: function_definition, name_child: name, filetype: php}}
  id:
    from: [declared_name, {{qualified: {{docblock: '{REF}', each: true}}}}]
    template: '{{declared_name}}:{{index}}:{{target}}'
  emits: [{{node: {{type: acme.resolved}}}}]
  confidence: declared
"""

SOURCE = """\
<?php

namespace Inv;

use Inv\\Store\\Ledger;

/**
 * Totals.
 *
 * @ref Ledger
 * @ref 42
 * @ref \\Other\\Journal
 */
function total() {}

/**
 * No reference here.
 */
function plain() {}

function bare() {}
"""


def _map(root: Path) -> tuple[MapReport, Any]:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "refs.yaml").write_text(RULES)
    (root / "inv.php").write_text(SOURCE)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    return report, json.loads((root / "map.json").read_text())


def _nodes(document: Any, kind: str) -> list[tuple[str, int]]:
    return sorted(
        (n["id"], n["locations"][0]["line"]) for n in document["nodes"] if n["type"] == kind
    )


def test_without_each_only_the_first_match_is_read_at_the_declarations_line(
    tmp_path: Path,
) -> None:
    _, document = _map(tmp_path)
    assert _nodes(document, "acme.first") == [("acme.first::total:Ledger", 14)]


def test_with_each_every_match_fires_at_its_own_line_and_index_counts_a_skipped_one(
    tmp_path: Path,
) -> None:
    """@ref 42 matches with its group out, so it makes nothing and still is match 2."""
    _, document = _map(tmp_path)
    assert _nodes(document, "acme.every") == [
        ("acme.every::total:1:Ledger", 10),
        ("acme.every::total:3:\\Other\\Journal", 12),
    ]
    positions = {
        n["id"]: n["attributes"]["position"] for n in document["nodes"] if n["type"] == "acme.every"
    }
    assert positions == {
        "acme.every::total:1:Ledger": "1",
        "acme.every::total:3:\\Other\\Journal": "3",
    }, positions


def test_each_edge_sits_at_its_matchs_line(tmp_path: Path) -> None:
    _, document = _map(tmp_path)
    edges = sorted(
        (e["from"], e["to"], e["locations"][0]["line"])
        for e in document["edges"]
        if e["kind"] == "refers"
    )
    assert edges == [
        ("acme.fn::total", "acme.every::total:1:Ledger", 10),
        ("acme.fn::total", "acme.every::total:3:\\Other\\Journal", 12),
    ], edges


def test_each_match_of_a_qualified_source_resolves_on_its_own(tmp_path: Path) -> None:
    _, document = _map(tmp_path)
    assert _nodes(document, "acme.resolved") == [
        ("acme.resolved::total:1:Inv\\Store\\Ledger", 10),
        ("acme.resolved::total:3:Other\\Journal", 12),
    ]


def test_no_match_or_no_comment_makes_nothing_and_no_skipped_row(tmp_path: Path) -> None:
    report, document = _map(tmp_path)
    assert report.skipped == (), report.skipped
    read = [n["id"].split("::")[1] for n in document["nodes"] if n["type"] != "acme.fn"]
    assert {name.split(":")[0] for name in read} == {"total"}, read


def test_the_map_is_byte_identical_from_run_to_run(tmp_path: Path) -> None:
    _map(tmp_path)
    first = (tmp_path / "map.json").read_bytes()
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == ()
    assert (tmp_path / "map.json").read_bytes() == first


def _item(sources: list[Any], template: str = "{declared_name}:{target}") -> dict[str, Any]:
    return {
        "rule": "r",
        "reads": "file",
        "in": ["source"],
        "match": {"declaration": "function_definition", "name_child": "name", "filetype": "php"},
        "id": {"from": sources, "template": template},
        "emits": [{"node": {"type": "acme.t"}}],
        "confidence": "declared",
    }


_NOT_A_SOURCE = (
    "each belongs in a docblock source, as {docblock: <pattern>, each: true} or that wrapped in "
    "qualified"
)
_CLASH = (
    "with each, the docblock source gives index, so no other source of the id and no group of its "
    "pattern is named index"
)
_NO_EACH = (
    "a template naming index needs match.each, a docblock source with each: true, or a split"
)


def _given(names: str) -> str:
    return (
        f"a group of the docblock source or a source of the id is named {names}, which the "
        "engine gives"
    )


T = r"@ref\s+(?<target>\w+)"


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        (
            _item(["declared_name", {"docblock": T, "each": "yes"}]),
            "the each of a docblock source is true or false",
        ),
        (_item(["declared_name", {"qualified": "declared_name", "each": True}]), _NOT_A_SOURCE),
        (_item(["declared_name", {"qualified": {"docblock": T}, "each": True}]), _NOT_A_SOURCE),
        (
            _item(
                ["declared_name", {"docblock": r"@ref\s+(?<index>\w+)", "each": True}],
                "{declared_name}:{index}",
            ),
            _CLASH,
        ),
        (
            _item(["index", {"docblock": T, "each": True}], "{index}:{target}"),
            _CLASH,
        ),
        (_item(["declared_name", {"docblock": T}], "{declared_name}:{index}:{target}"), _NO_EACH),
        (
            _item([{"qualified": "index"}, {"docblock": T, "each": True}], "{index}:{target}"),
            _CLASH,
        ),
        (_item(["declared_name", {"docblock": r"@ref\s+(?<line>\w+)"}], "{line}"), _given("line")),
        (
            _item(["declared_name", {"docblock": r"@ref\s+(?<line>\w+)", "each": True}], "{line}"),
            _given("line"),
        ),
        (
            _item(["line", {"docblock": T}], "{line}:{target}"),
            _given("line"),
        ),
        (
            _item(
                [{"docblock": r"@ref\s+(?<declared_name>\w+)"}, "namespace"],
                "{declared_name}:{namespace}",
            ),
            _given("declared_name"),
        ),
        (
            {
                **_item(["declared_name", {"docblock": T}]),
                "emits": [
                    {"node": {"type": "acme.t"}},
                    {"attribute": {"name": "position", "template": "{index}"}},
                ],
            },
            _NO_EACH,
        ),
    ],
)
def test_a_wrong_use_of_each_is_refused_at_load(item: dict[str, Any], reason: str) -> None:
    rule = packload._read_rule("p", item)
    assert not rule.supported
    assert rule.reason == reason, rule.reason


def _schema_errors(source: object) -> list[str]:
    schema = json.loads(
        (resources.files("periplus.contract") / "schema" / "pack-file.schema.json").read_text()
    )
    document = {"rules": [_item(["declared_name", source])]}
    validator = jsonschema.Draft202012Validator(schema)
    return [error.message for error in validator.iter_errors(document)]


@pytest.mark.parametrize(
    ("source", "accepted"),
    [
        ({"docblock": T, "each": True}, True),
        ({"docblock": T, "each": False}, True),
        ({"qualified": {"docblock": T, "each": True}}, True),
        ({"docblock": T, "each": "yes"}, False),
        ({"qualified": "declared_name", "each": True}, False),
        ({"qualified": {"docblock": T}, "each": True}, False),
    ],
)
def test_the_schema_accepts_the_shapes_the_loader_accepts(source: object, accepted: bool) -> None:
    assert (_schema_errors(source) == []) is accepted
    assert packload._read_rule("p", _item(["declared_name", source])).supported is accepted


def test_a_group_named_line_stops_the_map_with_a_problem_and_no_crash(tmp_path: Path) -> None:
    """A group that took the fire's line slot once put text where the line of a skipped row goes,
    and sorting the rows failed beside any row with a number there."""
    pack = tmp_path / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [acme@0.0.1]\n"
    )
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "refs.yaml").write_text(
        RULES.replace("(?<target>", "(?<line>").replace("{target}", "{line}")
    )
    (tmp_path / "inv.php").write_text(SOURCE)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems and all(_given("line") in p.message for p in report.problems), report
