"""``match.each`` with ``through``: the rule fires on every node of an ``of`` type under the node
``child`` reaches, to any depth, by way of the listed types only, in document order. The pack is an
invented one on the PHP grammar, and its nested arrays stand for any nested form."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import map_project, mapped, pin, plant, rutter
from test_tree_each import PACK

from periplus.errors import ExitCode

RULES = """\
node_types:
- {name: acme.word, id_namespace: acme.word}
rules:
- rule: word
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    each: {child: arguments, through: THROUGH, of: [OF], pattern: '(?s)[''[]?(?<item>\\w+).*'}
  id: {from: declared_name, template: '{declared_name}:{index}:{item}'}
  emits: [{node: {type: acme.word}}]
  confidence: declared
"""
THROUGH = "[arguments, argument, array_creation_expression, array_element_initializer]"
SOURCE = """\
<?php
stock(['a', [['b'], other('no'), ['c', [[[[['d']]]]]]],
  'e'], /* 'no' */ 'f', $x['no']);
"""


def _project(root: Path, through: str = THROUGH, of: str = "string", source: str = SOURCE) -> None:
    rules = RULES.replace("THROUGH", through).replace("OF", of)
    rutter(root, "acme", PACK, {"acme.yaml": rules})
    pin(root, "acme@0.0.1")
    plant(root, {"shop.php": source})


def _words(root: Path) -> list[tuple[str, int]]:
    nodes = mapped(root)["nodes"]
    found = [
        (node["id"].partition("stock:")[2], place["line"])
        for node in nodes
        for place in node["locations"]
        if "stock:" in node["id"]
    ]
    return sorted(found)


def test_each_node_is_reached_at_any_depth_through_the_listed_types_alone(tmp_path: Path) -> None:
    _project(tmp_path)
    assert _words(tmp_path) == [
        ("1:a", 2),
        ("2:b", 2),
        ("3:c", 2),
        ("4:d", 2),
        ("5:e", 3),
        ("6:f", 3),
    ]


def test_a_type_not_listed_ends_the_walk(tmp_path: Path) -> None:
    _project(tmp_path, "[arguments, argument]")
    assert _words(tmp_path) == [("1:f", 3)]


def test_a_node_of_a_type_in_both_lists_fires_and_is_entered(tmp_path: Path) -> None:
    source = "<?php\nstock([a, [b, [c]]]);\n"
    _project(tmp_path, of="array_creation_expression", source=source)
    assert _words(tmp_path) == [("1:a", 2), ("2:b", 2), ("3:c", 2)]


def test_a_nesting_deeper_than_the_interpreters_stack_is_read(tmp_path: Path) -> None:
    source = f"<?php\nstock({'[' * 3000}'z'{']' * 3000});\n"
    _project(tmp_path, source=source)
    assert _words(tmp_path) == [("1:z", 2)]


def test_a_type_the_grammar_lacks_is_refused(tmp_path: Path) -> None:
    _project(tmp_path, "[arguments, basket]")
    report, document = map_project(tmp_path)
    assert document == {}
    [problem] = report.problems
    assert problem.code == ExitCode.RULE_NOT_EXECUTABLE
    assert problem.message == (
        "acme/rules/acme.yaml: the rule word cannot be executed: match.each.through names basket, "
        "no node type of the php grammar"
    )


@pytest.mark.parametrize("through", ["[]", "arguments"])
def test_through_is_a_list_of_types(tmp_path: Path, through: str) -> None:
    _project(tmp_path, through)
    report, _ = map_project(tmp_path)
    assert [p.code for p in report.problems] == [ExitCode.SCHEMA_INVALID]
