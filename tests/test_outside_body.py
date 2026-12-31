"""Tests for ``match.outside_body``: the parts of a holder that are written where it stands, as the
arguments of ``new class(...)``, belong to the holder around it. The pack is invented, so it is
also the proof that a third-party pack reaches it with no engine change."""

from __future__ import annotations

from pathlib import Path

from test_column_in_declaration_id import CLOSURE_RULES
from test_line_in_template import TREE_PACK, _map, _nodes, _problems

RULES = (
    CLOSURE_RULES.replace("TEMPLATE", "{enclosing_type}|{line}")
    + """\
- rule: nameless
  reads: file
  in: [source]
  match: {declaration: anonymous_class, name_child: body, body_child: declaration_list,
    outside_body: [arguments], filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}@{line}'}
  emits: [{node: {type: acme.type}}]
  confidence: declared
"""
)

SOURCE = """\
<?php
namespace Acme;
class Box {
  public function run() {
    return new class(fn() => 1) {
      public $of;
      public function in() { return fn() => 2; }
    };
  }
}
"""


def test_a_child_outside_the_body_belongs_to_the_holder_around(tmp_path: Path) -> None:
    found = _nodes(_map(tmp_path, TREE_PACK, RULES, {"a.php": SOURCE}), "acme.closure")
    assert found == [
        ("acme.closure::Acme\\Box::run@5::in|7", 7),
        ("acme.closure::Acme\\Box::run|5", 5),
    ]


def test_without_it_the_child_belongs_to_the_nearest_holder(tmp_path: Path) -> None:
    rules = RULES.replace("    outside_body: [arguments], filetype", "    filetype")
    found = _nodes(_map(tmp_path, TREE_PACK, rules, {"a.php": SOURCE}), "acme.closure")
    assert ("acme.closure::Acme\\Box::run|5", 5) not in found


def test_a_type_the_grammar_lacks_and_a_rule_without_a_body_are_refused(tmp_path: Path) -> None:
    misspelt = RULES.replace("[arguments]", "[argumentz]")
    assert "outside_body names argumentz" in str(
        _problems(tmp_path / "a", TREE_PACK, misspelt, {"a.php": SOURCE})
    )
    bodiless = RULES.replace(
        "body_child: declaration_list,\n    outside_body", "outside_body"
    )
    assert "outside_body without match.body_child" in str(
        _problems(tmp_path / "b", TREE_PACK, bodiless, {"a.php": SOURCE})
    )


def test_an_edge_from_the_declaration_around_skips_the_holder_too(tmp_path: Path) -> None:
    rules = RULES.replace(
        "rules:\n",
        "edge_kinds:\n- {kind: names, cause: none, from: acme.type, to: acme.type}\nrules:\n",
        1,
    ) + (
        """\
- rule: names
  reads: file
  in: [source]
  match: {reference: scoped_call_expression, name_child: scope, filetype: php}
  emits: [{edge: {kind: names, from: enclosing_declaration, to: {types: [acme.type]}}}]
  confidence: declared
"""
    )
    source = SOURCE.replace("fn() => 1", "Box::a()").replace("fn() => 2", "Box::b()")
    edges = _map(tmp_path, TREE_PACK, rules, {"a.php": source})["edges"]
    assert sorted((e["from"], e["locations"][0]["line"]) for e in edges) == [
        ("acme.type::Acme\\Box::run", 5),
        ("acme.type::Acme\\Box::run@5::in", 7),
    ]
