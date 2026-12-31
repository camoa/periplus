"""Tests for the holder a nested declaration reads: a holder whose id is not its qualified name, a
method or a nameless class, hands on the id its rule minted, so ``enclosing_type``,
``enclosing_method`` and the edge to ``enclosing_class`` reach the node that rule made; a fire
that lacks an enclosing value its id needs lists a skipped row."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_b_support import clean_map, edge_set, line_of, plant

PHP_PACK = """\
pack: own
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

# A method is a holder, its id {enclosing_type}::{declared_name}; an anonymous class is a holder
# whose id comes from a template with {line}. A parameter's nearest holder is its method, so its
# enclosing_type is the method's id.
PHP_RULES = """\
node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.method, id_namespace: own.method}
- {name: own.function, id_namespace: own.function}
- {name: own.parameter, id_namespace: own.parameter}
edge_kinds:
- {kind: own_method_in, from: own.method, to: own.class}
- {kind: own_function_in, from: own.function, to: own.method}
- {kind: own_parameter_of, from: own.parameter, to: own.method}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_anonymous_class
  reads: file
  in: [source]
  match: {declaration: anonymous_class, name_child: body, body_child: declaration_list,
    filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}@{line}'}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.method}}]
  confidence: declared
- rule: tie_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{edge: {kind: own_method_in, from: this_node, to: enclosing_class}}]
  confidence: declared
- rule: find_top_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php,
    where: [{not_within: [method_declaration, function_definition]}]}
  id: {from: qualified_name}
  emits: [{node: {type: own.function}}]
  confidence: declared
- rule: find_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php,
    where: [{within: [method_declaration, function_definition]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.function}}]
  confidence: declared
- rule: tie_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php,
    where: [{within: [method_declaration, function_definition]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{edge: {kind: own_function_in, from: this_node, to: enclosing_class}}]
  confidence: declared
- rule: find_parameter
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits:
  - node: {type: own.parameter}
  confidence: declared
- rule: tie_parameter
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{edge: {kind: own_parameter_of, from: this_node, to: enclosing_class}}]
  confidence: declared
"""

PHP_SOURCE = """\
<?php

namespace App;

class Box
{
    public function run()
    {
        function helper()
        {
        }
        $o = new class {
            public function go($x)
            {
            }
        };
    }
}

function outer()
{
    function inner()
    {
    }
}
"""

JS_PACK = """\
pack: own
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
"""

# The inner class's id is {enclosing_type}.{declared_name}, not its qualified name.
JS_RULES = """\
node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.method, id_namespace: own.method}
edge_kinds:
- {kind: own_method_in, from: own.method, to: own.class}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: body, filetype: javascript}
  id: {from: qualified_name}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_inner_class
  reads: file
  in: [source]
  match: {declaration: class, name_child: name, body_child: body, filetype: javascript}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}.{declared_name}'}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_definition, name_child: name, filetype: javascript}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}.{declared_name}'}
  emits: [{node: {type: own.method}}]
  confidence: declared
- rule: tie_method
  reads: file
  in: [source]
  match: {declaration: method_definition, name_child: name, filetype: javascript}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}.{declared_name}'}
  emits: [{edge: {kind: own_method_in, from: this_node, to: enclosing_class}}]
  confidence: declared
"""

JS_SOURCE = """\
class Outer {
  static Inner = class Inner {
    go() {}
  };
  run() {}
}
"""

# A top-level anonymous class mints no id, its template naming an enclosing_type it lacks, so its
# method and that method's parameter get nothing from the holder walk.
LACKING_RULES = """\
node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.method, id_namespace: own.method}
- {name: own.parameter, id_namespace: own.parameter}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_anonymous_class
  reads: file
  in: [source]
  match: {declaration: anonymous_class, name_child: body, body_child: declaration_list,
    filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}@{line}'}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: orphan
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.method}}]
  confidence: declared
- rule: param
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id: {from: [enclosing_method, declared_name], template: '{enclosing_method}::{declared_name}'}
  emits: [{node: {type: own.parameter}}]
  confidence: declared
"""

LACKING_SOURCE = """\
<?php

namespace App;

class Box
{
    public function run()
    {
    }
}

function lonely($x)
{
}

$o = new class {
    public function go($y)
    {
    }
};
"""


def _site(root: Path, pack: str, rules: str, name: str, source: str) -> tuple[Any, Any]:
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": pack,
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules,
            name: source,
        },
    )
    return clean_map(root)


def _ids(document: Any, node_type: str) -> list[str]:
    return sorted(n["id"] for n in document["nodes"] if n["type"] == node_type)


def test_a_def_nested_in_a_method_maps_under_the_method(tmp_path: Path) -> None:
    """helper sits in the method run, whose id is App\\Box::run, not its qualified name. helper's
    enclosing_type is that id, and its edge to enclosing_class reaches the method node."""
    _, document = _site(tmp_path, PHP_PACK, PHP_RULES, "src/Box.php", PHP_SOURCE)
    assert "own.function::App\\Box::run::helper" in _ids(document, "own.function")
    assert (
        "own_function_in",
        "own.function::App\\Box::run::helper",
        "own.method::App\\Box::run",
    ) in edge_set(document, "own_function_in")


def test_a_class_nested_in_a_class_holds_its_members_under_its_own_id(tmp_path: Path) -> None:
    """Inner's id is src/a.js:Outer.Inner, under the outer class's id. Its method go maps under
    that id, not under Inner's qualified name src/a.js:Inner, and its edge to enclosing_class
    reaches the Inner node."""
    _, document = _site(tmp_path, JS_PACK, JS_RULES, "src/a.js", JS_SOURCE)
    assert _ids(document, "own.class") == [
        "own.class::src/a.js:Outer",
        "own.class::src/a.js:Outer.Inner",
    ]
    assert _ids(document, "own.method") == [
        "own.method::src/a.js:Outer.Inner.go",
        "own.method::src/a.js:Outer.run",
    ]
    assert edge_set(document, "own_method_in") == {
        ("own_method_in", "own.method::src/a.js:Outer.Inner.go", "own.class::src/a.js:Outer.Inner"),
        ("own_method_in", "own.method::src/a.js:Outer.run", "own.class::src/a.js:Outer"),
    }


def test_a_member_of_a_nameless_holder_maps_under_the_holder_id(tmp_path: Path) -> None:
    """The anonymous class at line 12 has no qualified name; its id is App\\Box::run@12, under the
    method that holds it. Its method go, go's parameter and their edges to enclosing_class reach
    the nodes those rules made."""
    report, document = _site(tmp_path, PHP_PACK, PHP_RULES, "src/Box.php", PHP_SOURCE)
    anonymous = "own.class::App\\Box::run@12"
    assert anonymous in _ids(document, "own.class")
    assert "own.method::App\\Box::run@12::go" in _ids(document, "own.method")
    assert ("own_method_in", "own.method::App\\Box::run@12::go", anonymous) in edge_set(
        document, "own_method_in"
    )
    assert _ids(document, "own.parameter") == ["own.parameter::App\\Box::run@12::go::$x"]
    assert edge_set(document, "own_parameter_of") == {
        (
            "own_parameter_of",
            "own.parameter::App\\Box::run@12::go::$x",
            "own.method::App\\Box::run@12::go",
        )
    }
    assert not [row for row in report.skipped if row[2] == "find_anonymous_class"]


def test_a_fire_without_the_enclosing_value_its_id_needs_lists_a_skipped_row(
    tmp_path: Path,
) -> None:
    """go sits in a top-level anonymous class, a holder that mints no id: orphan gets no
    enclosing_type, nor param an enclosing_method. Each lists a row naming the rule and the value
    it lacks, at go's line. lonely's $x has no holder at all, which is not a gap, so it lists no
    row; run, in a named class, still maps."""
    report, document = _site(tmp_path, PHP_PACK, LACKING_RULES, "src/Box.php", LACKING_SOURCE)
    line = line_of(tmp_path / "src/Box.php", "public function go($y)")
    orphan = [row for row in report.skipped if row[2] == "orphan"]
    param = [row for row in report.skipped if row[2] == "param"]
    assert [(f, n) for f, n, _, _ in orphan] == [("src/Box.php", line)], report.skipped
    assert "enclosing type" in orphan[0][3], orphan
    assert [(f, n) for f, n, _, _ in param] == [("src/Box.php", line)], report.skipped
    assert "enclosing method" in param[0][3], param
    assert _ids(document, "own.parameter") == []
    assert _ids(document, "own.method") == ["own.method::App\\Box::run"]


def test_a_holder_whose_id_is_its_qualified_name_is_unchanged(tmp_path: Path) -> None:
    """outer's id is its qualified name, so inner keeps App\\outer::inner; the class and its
    method keep their ids and edge; inner's edge to a method still lists its row, outer being a
    function."""
    report, document = _site(tmp_path, PHP_PACK, PHP_RULES, "src/Box.php", PHP_SOURCE)
    functions = _ids(document, "own.function")
    assert {"own.function::App\\outer", "own.function::App\\outer::inner"} <= set(functions)
    assert "own.class::App\\Box" in _ids(document, "own.class")
    assert "own.method::App\\Box::run" in _ids(document, "own.method")
    assert ("own_method_in", "own.method::App\\Box::run", "own.class::App\\Box") in edge_set(
        document, "own_method_in"
    )
    line = line_of(tmp_path / "src/Box.php", "function inner()")
    assert (
        "src/Box.php",
        line,
        "tie_function",
        "no own_function_in edge: the code is in no class, function or method the map holds",
    ) in report.skipped


# Methods are no holders; a function in a method is, its id naming enclosing_method.
BY_METHOD_RULES = """\
node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.method, id_namespace: own.method}
- {name: own.function, id_namespace: own.function}
- {name: own.parameter, id_namespace: own.parameter}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.method}}]
  confidence: declared
- rule: find_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php,
    where: [{within: [method_declaration]}]}
  id: {from: [enclosing_type, enclosing_method, declared_name],
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'}
  emits: [{node: {type: own.function}}]
  confidence: declared
- rule: find_parameter
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php,
    where: [{within: [function_definition]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.parameter}}]
  confidence: declared
"""

BY_METHOD_SOURCE = """\
<?php

namespace App;

class Box
{
    public function other()
    {
        function inner($p)
        {
        }
    }
}
"""


def test_a_holder_whose_id_names_enclosing_method_hands_on_that_id(tmp_path: Path) -> None:
    """inner's id is App\\Box::other::inner, its enclosing_method other. Its parameter $p reads
    that id as its enclosing_type, and no row says the holder minted none."""
    report, document = _site(tmp_path, PHP_PACK, BY_METHOD_RULES, "src/Box.php", BY_METHOD_SOURCE)
    assert _ids(document, "own.function") == ["own.function::App\\Box::other::inner"]
    assert _ids(document, "own.parameter") == ["own.parameter::App\\Box::other::inner::$p"]
    assert not [row for row in report.skipped if row[2] == "find_parameter"], report.skipped


# Methods are holders, so a def in a method sits in no member of its holder: the method itself.
IN_HOLDER_RULES = """\
node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.method, id_namespace: own.method}
- {name: own.function, id_namespace: own.function}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.method}}]
  confidence: declared
- rule: nested
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php,
    where: [{within: [method_declaration]}]}
  id: {from: [enclosing_type, enclosing_method, declared_name],
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'}
  emits: [{node: {type: own.function}}]
  confidence: declared
"""


def test_a_fire_in_no_member_of_its_holder_lists_the_absent_enclosing_method(
    tmp_path: Path,
) -> None:
    """helper's nearest holder is the method run, and no member of run holds helper, so nested
    gets no enclosing_method. It lists one row at helper's line naming that value."""
    report, document = _site(tmp_path, PHP_PACK, IN_HOLDER_RULES, "src/Box.php", PHP_SOURCE)
    line = line_of(tmp_path / "src/Box.php", "function helper()")
    nested = [row for row in report.skipped if row[2] == "nested"]
    assert [(f, n) for f, n, _, _ in nested] == [("src/Box.php", line)], report.skipped
    assert "enclosing_method" in nested[0][3], nested
    assert _ids(document, "own.function") == []
