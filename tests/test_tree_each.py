"""Tests for ``match.each`` on a tree declaration or reference rule: the rule matches its node as
before, then fires once per child of the node ``child`` reaches whose type is in ``of`` and whose
whole text fits ``pattern``, at the child's line, the pattern's group and ``index`` bound.

The pack is an invented one on the PHP grammar, so it is also the proof that a third-party pack
reads each child with no engine change. Every name here is invented.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from test_demo_a_support import NO_HOLDER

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

# A quoted word is an item; any other argument counts and makes nothing.
EACH = "{child: CHILD, of: [argument], pattern: '''(?<item>\\w+)'''}"

RULES = """\
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.slot, id_namespace: acme.slot}
- {name: acme.item, id_namespace: acme.item}
edge_kinds:
- {kind: uses, cause: none, from: acme.fn, to: acme.item}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: declared_name}
  emits: [{node: {type: acme.fn}}]
  confidence: declared
- rule: item
  reads: file
  in: [source]
  match:
    declaration: function_definition
    name_child: name
    filetype: php
    where: [{name_matches: {child: name, pattern: '(?<item>ledger|journal)'}}]
  id: {from: declared_name}
  emits: [{node: {type: acme.item}}]
  confidence: declared
- rule: slot
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: stock}}]
    each: EACH
  id: {from: declared_name, template: '{declared_name}:{index}:{item}'}
  emits: [{node: {type: acme.slot}}, {attribute: {name: position, template: '{index}'}}]
  confidence: declared
- rule: uses
  reads: file
  in: [source]
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: stock}}]
    each: EACH
  emits:
  - edge:
      kind: uses
      from: enclosing_declaration
      to: {template: '{item}', type: acme.item}
      attributes: {position: {template: '{index}'}}
  confidence: declared
"""

SOURCE = """\
<?php

function total() {
  stock('ledger', $x, /* a comment does not count */
    'journal', 'tail' . $z, ...$rest);
  stock();
  other('ledger');
}

function ledger() {}
function journal() {}
"""


def _map(
    root: Path, child: str = "arguments", of: str = "argument", rules: str = RULES
) -> tuple[MapReport, Any]:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "each.yaml").write_text(
        rules.replace("EACH", EACH).replace("CHILD", child).replace("[argument]", f"[{of}]")
    )
    (root / "inv.php").write_text(SOURCE)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    return report, json.loads((root / "map.json").read_text())


def _nodes(document: Any, kind: str) -> list[tuple[str, int, Any]]:
    return sorted(
        (n["id"], n["locations"][0]["line"], n.get("attributes", {}).get("position"))
        for n in document["nodes"]
        if n["type"] == kind
    )


def _edges(document: Any) -> list[tuple[str, str, int, Any]]:
    return sorted(
        (e["from"], e["to"], e["locations"][0]["line"], e.get("attributes", {}).get("position"))
        for e in document["edges"]
        if e["kind"] == "uses"
    )


@pytest.mark.parametrize("child", ["arguments", "[arguments]"])
def test_a_declaration_rule_fires_once_per_child_at_its_line_and_index_counts_every_child(
    tmp_path: Path, child: str
) -> None:
    """$x, 'tail' . $z, which the pattern fits only in part, and ...$rest are arguments the
    pattern does not fit whole: each makes nothing and still counts; the comment is no child. A
    field and a path of one step read the same child."""
    _, document = _map(tmp_path, child)
    assert _nodes(document, "acme.slot") == [
        ("acme.slot::stock:1:ledger", 4, "1"),
        ("acme.slot::stock:3:journal", 5, "3"),
    ], _nodes(document, "acme.slot")


def test_a_reference_rule_fires_once_per_child_at_its_line(tmp_path: Path) -> None:
    _, document = _map(tmp_path)
    assert _edges(document) == [
        ("acme.fn::total", "acme.item::journal", 5, "3"),
        ("acme.fn::total", "acme.item::ledger", 4, "1"),
    ], _edges(document)


def test_a_child_of_a_type_not_in_of_makes_nothing(tmp_path: Path) -> None:
    """Each argument's text fits the pattern, but no argument is a string node itself."""
    _, document = _map(tmp_path, of="string")
    assert _nodes(document, "acme.slot") == [] and _edges(document) == []


def test_no_child_and_a_failed_condition_make_nothing_and_no_skipped_row(tmp_path: Path) -> None:
    """stock() has no argument; other('ledger') fails the rule's own condition."""
    report, document = _map(tmp_path)
    assert report.skipped == (), report.skipped
    assert len(_nodes(document, "acme.slot")) == 2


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


def test_a_name_the_grammar_lacks_is_refused_before_a_file_is_read(tmp_path: Path) -> None:
    """An of type and a child field the grammar does not define, and a field the matched node
    type never has."""
    pack = tmp_path / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [acme@0.0.1]\n"
    )
    (pack / "pack.yaml").write_text(PACK)
    wrong = EACH.replace("[argument]", "[argumnet]").replace("CHILD", "arguments")
    rules = RULES.replace("EACH", wrong, 1).replace("EACH", EACH.replace("CHILD", "body"))
    (pack / "rules" / "each.yaml").write_text(rules)
    (tmp_path / "inv.php").write_text(SOURCE)
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    messages = " | ".join(p.message for p in report.problems)
    assert "match.each.of names argumnet, no node type of the php grammar" in messages, messages
    assert (
        "match.each.child names the field body, which function_call_expression does not have in "
        "the php grammar" in messages
    ), messages


def _item(each: object, shape: str = "declaration", **extra: Any) -> dict[str, Any]:
    match: dict[str, Any] = {shape: "function_call_expression", "name_child": "function"}
    match |= {"filetype": "php", "each": each, **extra.pop("match", {})}
    item: dict[str, Any] = {"rule": "r", "reads": "file", "in": ["source"], "match": match}
    if shape == "declaration":
        item["id"] = {"from": "declared_name", "template": "{declared_name}:{index}:{item}"}
        item["emits"] = [{"node": {"type": "acme.t"}}]
    else:
        to = {"template": "{item}:{index}", "type": "acme.t"}
        item["emits"] = [{"edge": {"kind": "k", "from": "enclosing_declaration", "to": to}}]
    return {**item, "confidence": "declared", **extra}


GOOD = {"child": "arguments", "of": ["argument"], "pattern": "'(?<item>\\w+)'"}
_SHAPE = (
    "match.each of a declaration or reference rule is {child: <field or path>, of: [<node "
    "types>], pattern: <pattern>}, and maybe through: [<node types>]"
)
_GROUPS = "the pattern of match.each has not exactly one named group"
_BOTH = "a rule takes at most one of match.each, a docblock source with each: true, and a split"


def _taken(name: str) -> str:
    return (
        f"the group of match.each's pattern is named {name}, which the engine or another source "
        "of the rule gives"
    )


@pytest.mark.parametrize("shape", ["declaration", "reference"])
def test_the_good_shape_is_read(shape: str) -> None:
    rule = packload._read_rule("p", _item(GOOD, shape))
    assert rule.supported, rule.reason


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        (_item("arguments.*"), _SHAPE),
        (_item("arguments.*", "reference"), _SHAPE),
        (_item({k: v for k, v in GOOD.items() if k != "of"}), _SHAPE),
        (_item({k: v for k, v in GOOD.items() if k != "pattern"}), _SHAPE),
        (_item({k: v for k, v in GOOD.items() if k != "child"}), _SHAPE),
        (_item({**GOOD, "of": []}), _SHAPE),
        (_item({**GOOD, "of": "argument"}), _SHAPE),
        (_item({**GOOD, "child": ""}), _SHAPE),
        (_item({**GOOD, "child": []}), _SHAPE),
        (_item({**GOOD, "child": ["arguments", ""]}), _SHAPE),
        (_item({**GOOD, "nth": 2}), _SHAPE),
        (_item({**GOOD, "pattern": "'\\w+'"}), _GROUPS),
        (_item({**GOOD, "pattern": "(?<a>\\w)(?<b>\\w)"}, "reference"), _GROUPS),
        (_item({**GOOD, "pattern": "(?<index>\\w+)"}), _taken("index")),
        (_item({**GOOD, "pattern": "(?<line>\\w+)"}), _taken("line")),
        (_item({**GOOD, "pattern": "(?<declared_name>\\w+)"}), _taken("declared_name")),
        (_item({**GOOD, "pattern": "(?<index>\\w+)"}, "reference"), _taken("index")),
        (
            _item({**GOOD, "pattern": "(?<enclosing_type>\\w+)"}, "reference"),
            _taken("enclosing_type"),
        ),
        (
            _item(
                {**GOOD, "pattern": "(?<fn>\\w+)"},
                "reference",
                match={
                    "where": [{"name_matches": {"child": "function", "pattern": "(?<fn>\\w+)"}}]
                },
            ),
            _taken("fn"),
        ),
        (
            _item(
                GOOD,
                id={"from": ["declared_name", "item"], "template": "{declared_name}:{item}"},
            ),
            _taken("item"),
        ),
        (
            _item(
                GOOD,
                id={
                    "from": [
                        "declared_name",
                        {"docblock": "@ref\\s+(?<target>\\w+)", "each": True},
                    ],
                    "template": "{declared_name}:{index}:{target}:{item}",
                },
            ),
            _BOTH,
        ),
        (
            _item(
                GOOD,
                id={
                    "from": [
                        "declared_name",
                        {
                            "docblock": "@ref\\s+(?<target>.+)",
                            "split": {"group": "target", "on": ","},
                        },
                    ],
                    "template": "{declared_name}:{index}:{target}:{item}",
                },
            ),
            _BOTH,
        ),
    ],
)
def test_a_wrong_use_of_each_is_refused_at_load(item: dict[str, Any], reason: str) -> None:
    rule = packload._read_rule("p", item)
    assert not rule.supported
    assert rule.reason == reason, rule.reason


def test_index_without_an_each_is_refused_at_load() -> None:
    """A declaration rule names the missing each; a reference rule's template may name only its
    own values."""
    item = _item(GOOD)
    del item["match"]["each"]
    item["id"] = {"from": ["declared_name"], "template": "{declared_name}:{index}"}
    reason = packload._read_rule("p", item).reason
    assert reason == (
        "a template naming index needs match.each, a docblock source with each: true, or a split"
    )
    item = _item(GOOD, "reference")
    del item["match"]["each"]
    assert packload._read_rule("p", item).reason == "a template naming index needs match.each"


def _schema_errors(each: object, shape: str) -> list[str]:
    schema = json.loads(
        (resources.files("periplus.contract") / "schema" / "pack-file.schema.json").read_text()
    )
    validator = jsonschema.Draft202012Validator(schema)
    return [e.message for e in validator.iter_errors({"rules": [_item(each, shape)]})]


@pytest.mark.parametrize("shape", ["declaration", "reference"])
@pytest.mark.parametrize(
    ("each", "accepted"),
    [
        (GOOD, True),
        ({**GOOD, "child": ["arguments", "argument"]}, True),
        ("arguments.*", False),
        ({k: v for k, v in GOOD.items() if k != "of"}, False),
        ({**GOOD, "of": []}, False),
        ({**GOOD, "child": ""}, False),
        ({**GOOD, "child": []}, False),
        ({**GOOD, "nth": 2}, False),
    ],
)
def test_the_schema_accepts_the_shapes_the_loader_accepts(
    each: object, accepted: bool, shape: str
) -> None:
    assert (_schema_errors(each, shape) == []) is accepted, _schema_errors(each, shape)
    assert packload._read_rule("p", _item(each, shape)).supported is accepted


@pytest.mark.parametrize(("each", "refused"), [(GOOD, True), ("parts.inner.*", False)])
def test_any_other_rule_keeps_the_string_each(each: object, refused: bool) -> None:
    """An annotation rule's match.each stays a path; the mapping is refused there."""
    schema = json.loads(
        (resources.files("periplus.contract") / "schema" / "pack-file.schema.json").read_text()
    )
    match = {"annotation": "Acme", "filetype": "php", "each": each}
    rule = {"rule": "r", "reads": "file", "in": ["s"], "match": match, "confidence": "declared"}
    rule["id"] = {"template": "{key}"}
    rule["emits"] = [{"node": {"type": "acme.t"}}]
    validator = jsonschema.Draft202012Validator(schema)
    errors = [e.message for e in validator.iter_errors({"rules": [rule]})]
    assert any("is not of type 'string'" in e for e in errors) is refused, errors


JS_PACK = """\
pack: acme
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: javascript
  grammar_version: "0.25.0"
folders:
  source: ./**
files:
  types:
    javascript:
      endings: [js]
      reader: tree
      path_values:
        script: {pattern: '^(?<file>.+)$', template: '{file}'}
identity:
  qualified_name: {parts: [namespace, declared_name], separator: ":"}
  namespace: {path_value: script}
  written_names: [identifier]
  comment: comment
"""

JS_RULES = """\
node_types:
- {name: acme.mark, id_namespace: acme.mark}
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.key, id_namespace: acme.key}
edge_kinds:
- {kind: reads_key, cause: none, from: acme.fn, to: acme.key}
rules:
- rule: mark
  reads: file
  in: [source]
  match:
    declaration: class_declaration
    name_child: name
    filetype: javascript
    each: {child: CHILD, of: [decorator], pattern: '@(?<mark>[\\w.]+)(?:\\(.*\\))?'}
  id: {from: declared_name, template: '{declared_name}:{index}:{mark}'}
  emits: [{node: {type: acme.mark}}]
  confidence: declared
- rule: key
  reads: file
  in: [source]
  match:
    reference: call_expression
    name_child: function
    filetype: javascript
    where: [{name_matches: {child: function, pattern: keys}}]
    each: {child: arguments, of: [identifier], pattern: '(?<key>\\w+)'}
  emits:
  - edge: {kind: reads_key, from: enclosing_declaration, to: {template: '{key}', type: acme.key}}
  confidence: declared
"""

JS_SOURCE = """\
@a
@b(1)
@c.d
class C {}

@solo
class D {}

keys(x, y);
"""


def _map_js(root: Path, rules: str) -> MapReport:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(JS_PACK)
    (pack / "rules" / "each.yaml").write_text(rules)
    (root / "inv.js").write_text(JS_SOURCE)
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


@pytest.mark.parametrize("child", ["decorator", "[decorator]"])
def test_a_field_that_repeats_fires_on_each_of_its_members(tmp_path: Path, child: str) -> None:
    """Each decorator is a member of the class's field decorator, of a type in of: each one is a
    child. A lone decorator is one member, not a node whose own children are read."""
    report = _map_js(tmp_path, JS_RULES.replace("CHILD", child))
    assert report.problems == () and report.not_executed == (), report
    document = json.loads((tmp_path / "map.json").read_text())
    assert _nodes(document, "acme.mark") == [
        ("acme.mark::C:1:a", 1, None),
        ("acme.mark::C:2:b", 2, None),
        ("acme.mark::C:3:c.d", 3, None),
        ("acme.mark::D:1:solo", 6, None),
    ], _nodes(document, "acme.mark")


def test_a_cause_of_the_matched_node_is_listed_once_not_once_per_child(tmp_path: Path) -> None:
    """keys(x, y) has no enclosing declaration: one row at the call's line."""
    report = _map_js(tmp_path, JS_RULES.replace("CHILD", "decorator"))
    assert [row for row in report.skipped if row[2] == "key"] == [
        ("inv.js", 9, "key", NO_HOLDER)
    ], report.skipped


@pytest.mark.parametrize(
    ("rule", "reason"),
    [
        (
            "each: {child: decorator, of: [decorator], pattern: '@(?<script>\\\\w+)'}",
            "the group of match.each's pattern is named script, which the engine or another "
            "source of the rule gives",
        ),
        (
            "id: {from: [declared_name, {docblock: '@ref\\\\s+(?<script>\\\\w+)'}], "
            "template: '{declared_name}:{script}'}",
            "a group of the docblock source is named script, which a path value or settings "
            "value gives",
        ),
    ],
)
def test_a_group_named_as_a_path_value_is_refused(tmp_path: Path, rule: str, reason: str) -> None:
    """The group would hide the path value script, which the id would then read as the group."""
    match = "{declaration: class_declaration, name_child: name, filetype: javascript"
    ID = "{declared_name}:{script}"
    if rule.startswith("each"):
        body = f"  match: {match}, {rule}}}\n  id: {{from: declared_name, template: '{ID}'}}"
    else:
        body = f"  match: {match}}}\n  {rule}"
    rules = (
        "node_types:\n- {name: acme.mark, id_namespace: acme.mark}\nrules:\n- rule: shadow\n"
        f"  reads: file\n  in: [source]\n{body}\n  emits: [{{node: {{type: acme.mark}}}}]\n"
        "  confidence: declared\n"
    )
    report = _map_js(tmp_path, rules)
    messages = [p.message for p in report.problems]
    assert len(messages) == 1 and messages[0].endswith(f"shadow cannot be executed: {reason}"), (
        messages
    )


def test_child_itself_fires_once_per_child_of_the_matched_node(tmp_path: Path) -> None:
    """The arguments of a call are the matched node here, so no child holds them; the climb to
    ``within`` starts at that node."""
    call = """\
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: stock}}]
    each: EACH
"""
    listed = """\
  match:
    reference: arguments
    name_child: argument
    filetype: php
    where: [{within: [{type: function_call_expression, field: arguments, direct: true,
      with: {field: function, text: stock}}]}]
    each: EACH
"""
    assert RULES.count(call) == 1
    _, document = _map(tmp_path, "itself", rules=RULES.replace(call, listed))
    assert _edges(document) == [
        ("acme.fn::total", "acme.item::journal", 5, "3"),
        ("acme.fn::total", "acme.item::ledger", 4, "1"),
    ]
