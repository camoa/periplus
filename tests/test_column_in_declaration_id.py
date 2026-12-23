"""Tests for ``{column}`` in a declaration rule's id template: the engine fills it, beside
``{line}``, with the 1-based column of the same place, read from the tree position, so two
nameless things on one line at one nesting level get one id each.

A tab counts as one column, never expanded. A map rule gives no column, and an id source named
``column`` is refused, as ``line`` is. The packs are invented, so they are also the proof that a
third-party pack reaches the column with no engine change. Every name here is invented.
"""

from __future__ import annotations

from pathlib import Path

from test_line_in_template import (
    ROWS,
    SOURCE,
    TEXT_PACK,
    TEXT_RULES,
    TREE_PACK,
    TREE_RULES,
    _map,
    _nodes,
    _problems,
)

CLOSURE_RULES = """
node_types:
- {name: acme.type, id_namespace: acme.type}
- {name: acme.closure, id_namespace: acme.closure}
rules:
- rule: cls
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: acme.type}}]
  confidence: declared
- rule: meth
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: acme.type}}]
  confidence: declared
- rule: closure
  reads: file
  in: [source]
  match: {declaration: arrow_function, filetype: php}
  id: {from: enclosing_type, template: 'TEMPLATE'}
  emits: [{node: {type: acme.closure}}]
  confidence: declared
"""

# Line 6 starts with a tab: the first closure starts at byte 7, the second at byte 18.
CLOSURES = """\
<?php
namespace Acme;

class Box {
  public function run() {
\t$a = [fn() => 1, fn() => 2];
  }
}
"""


def _closures(root: Path, template: str) -> list[tuple[str, int]]:
    rules = CLOSURE_RULES.replace("TEMPLATE", template)
    return _nodes(_map(root, TREE_PACK, rules, {"a.php": CLOSURES}), "acme.closure")


def test_two_closures_on_one_line_get_one_id_each_at_their_column(tmp_path: Path) -> None:
    assert _closures(tmp_path, "{enclosing_type}::closure@{line}:{column}") == [
        ("acme.closure::Acme\\Box::run::closure@6:19", 6),
        ("acme.closure::Acme\\Box::run::closure@6:8", 6),
    ]


def test_a_template_naming_column_without_line_is_allowed(tmp_path: Path) -> None:
    assert _closures(tmp_path, "{enclosing_type}::closure#{column}") == [
        ("acme.closure::Acme\\Box::run::closure#19", 6),
        ("acme.closure::Acme\\Box::run::closure#8", 6),
    ]


def test_an_id_from_a_list_names_the_column_of_its_name_child(tmp_path: Path) -> None:
    """With a name child the column is the name child's, the place ``{line}`` reads."""
    rules = CLOSURE_RULES.replace("TEMPLATE", "{enclosing_type}::closure@{line}").replace(
        "template: '{enclosing_type}::{declared_name}'",
        "template: '{enclosing_type}::{declared_name}@{line}:{column}'",
    )
    document = _map(tmp_path, TREE_PACK, rules, {"a.php": CLOSURES})
    assert _nodes(document, "acme.type") == [
        ("acme.type::Acme\\Box", 4),
        ("acme.type::Acme\\Box::run@5:19", 5),
    ]


def test_a_template_naming_only_line_still_merges_them_into_one_id(tmp_path: Path) -> None:
    assert _closures(tmp_path, "{enclosing_type}::closure@{line}") == [
        ("acme.closure::Acme\\Box::run::closure@6", 6)
    ]


def test_an_id_source_named_column_is_refused(tmp_path: Path) -> None:
    rules = TREE_RULES.replace(
        "id: {from: declared_name, template: '{declared_name}:{line}'}",
        "id: {from: [declared_name, column], template: '{declared_name}:{column}'}",
    )
    assert _problems(tmp_path, TREE_PACK, rules, {"a.php": SOURCE}) == [
        "acme/rules/r.yaml: the rule fn cannot be executed: a group of the docblock source or a "
        "source of the id is named column, which the engine gives"
    ]


def test_a_map_rule_naming_column_is_refused_as_it_gives_no_column(tmp_path: Path) -> None:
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
  - edge: {kind: placed, from: matched_node, to: {template: 'acme.size::{kit}{column}'}}
  confidence: inferred
"""
    [problem] = _problems(tmp_path, TEXT_PACK, rules, {"rows.tab": ROWS})
    assert problem.startswith(
        "acme/rules/r.yaml: the rule placed cannot be executed: a template names column, which a "
        "map rule does not give"
    ), problem


def test_a_docblock_source_with_each_refuses_column(tmp_path: Path) -> None:
    """With ``each`` the line is the match's line inside the comment, where no column is given."""
    rules = TREE_RULES.replace(
        "template: '{declared_name}.{target}:{line}'",
        "template: '{declared_name}.{target}:{line}:{column}'",
    )
    assert _problems(tmp_path, TREE_PACK, rules, {"a.php": SOURCE}) == [
        "acme/rules/r.yaml: the rule ref cannot be executed: with a docblock source's each, the "
        "line is the match's line in the comment, so the id template names no column"
    ]


EACH_RULES = """
node_types:
- {name: acme.slot, id_namespace: acme.slot}
rules:
- rule: slot
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: stock}}]
    each: {child: arguments, of: [argument], pattern: '''(?<item>\\w+)'''}
  id: {from: declared_name, template: '{declared_name}:{item}@{line}:{column}'}
  emits: [{node: {type: acme.slot}}]
  confidence: declared
"""

# Two equal arguments on one line: the first starts at column 11, the second at column 16.
EACH_SOURCE = """\
<?php

function fill()
{
    stock('x', 'x');
}
"""


def test_each_child_of_match_each_names_its_own_column(tmp_path: Path) -> None:
    """Each child takes its own column, not the matched node's, so equal children on one line
    keep one id each."""
    document = _map(tmp_path, TREE_PACK, EACH_RULES, {"a.php": EACH_SOURCE})
    assert _nodes(document, "acme.slot") == [
        ("acme.slot::stock:x@5:11", 5),
        ("acme.slot::stock:x@5:16", 5),
    ]
