"""A call on a variable is typed by what the code writes for the variable at the line of the call:
the instanceof test that holds there, else the one value it may hold there."""

from __future__ import annotations

from pathlib import Path

import pytest
from _own_pack import MANIFEST
from _own_pack import plant as plant_own
from test_demo_a_support import map_project, mapped, pin, plant

HEAD = """<?php
namespace App;
class A { function m() {} }
class B { function m() {} }
class C extends A { function own() {} }
"""


def called(tmp_path: Path, body: str) -> dict[int, set[str]]:
    """The methods each line of ``body``, a class body, calls, by its line counted from 1."""
    pin(tmp_path, "php_basic@0.5.2")
    plant(tmp_path, {"src/Shop.php": f"{HEAD}class Shop {{\n{body}\n}}\n"})
    base = HEAD.count("\n") + 1
    found: dict[int, set[str]] = {}
    for edge in mapped(tmp_path)["edges"]:
        if edge["kind"] == "calls":
            for at in edge["locations"]:
                target = edge["to"].removeprefix("php.method::").removeprefix("App\\")
                found.setdefault(at["line"] - base, set()).add(target)
    return found


@pytest.mark.parametrize(
    ("body", "want"),
    [
        # A guard on the left of an and, a ternary, and one in a condition.
        ("function f(A $x) {\n if ($x instanceof B && $x->m()) {}\n $x->m();\n}", {2: "B", 3: "A"}),
        ("function f(A $x) {\n return $x instanceof B ? $x->m() : $x->m();\n}", {2: "AB"}),
        ("function f(A $x) {\n return !$x instanceof B || $x->m();\n}", {2: "B"}),
        ("function f(A $x) {\n if ($x instanceof B or $x->m()) {}\n}", {2: "A"}),
        ("function f($all, A $x) {\n while ($x instanceof B) {\n  $x->m();\n }\n}", {3: "B"}),
        # A branch that leaves, a continue among them, and an assert.
        (
            "function f(A $x) {\n foreach ([1] as $i) {\n  if (!$x instanceof B) { continue; }\n"
            "  $x->m();\n }\n $x->m();\n}",
            {4: "B", 6: "A"},
        ),
        ("function f(A $x) {\n assert($x instanceof B);\n $x->m();\n}", {3: "B"}),
        ("function f(A $x) {\n if ($x instanceof B) { return; }\n $x->m();\n}", {3: "A"}),
        ("function f(A $x) {\n if (!$x instanceof B) { return; } else { $x->m(); }\n}", {2: "B"}),
        # An else of a test says nothing of the class; two classes in one test give none.
        ("function f(A $x) {\n if ($x instanceof B) {} else { $x->m(); }\n}", {2: "A"}),
        ("function f($x) {\n if ($x instanceof A && $x instanceof B) { $x->m(); }\n}", {}),
        ("function f($x) {\n if ($x instanceof A || $x instanceof B) { $x->m(); }\n}", {}),
        # An assignment after the test takes it back.
        (
            "function f(A $x) {\n if ($x instanceof B) {\n  $x = new A();\n  $x->m();\n }\n}",
            {4: "A"},
        ),
        # The nearest assignment before the call in the same run of statements.
        (
            "function f() {\n $x = new A();\n $x->m();\n $x = new B();\n $x->m();\n}",
            {3: "A", 5: "B"},
        ),
        ("function f(A $x) {\n $x->m();\n $x = new B();\n $x->m();\n}", {2: "A", 4: "B"}),
        # One in a branch may or may not have run; both assignments of an if and else may hold.
        ("function f($i) {\n $x = new A();\n if ($i) { $x = new B(); }\n $x->m();\n}", {}),
        ("function f($i) {\n if ($i) { $x = new A(); } else { $x = new B(); }\n $x->m();\n}", {}),
        # A later one in a loop may have run too.
        (
            "function f($i) {\n $x = new A();\n while ($i) {\n  $x->m();\n  $x = new B();\n }\n}",
            {},
        ),
        # A foreach, a list and a reference give the variable another value.
        ("function f($all) {\n $x = new A();\n foreach ($all as $x) { $x->m(); }\n}", {}),
        ("function f($all) {\n $x = new A();\n [$x] = $all;\n $x->m();\n}", {}),
        # The catch variable in its own body, whatever the method assigns elsewhere.
        (
            "function f(A $x) {\n try { $x->m(); }\n catch (B $x) { $x->m(); }\n}",
            {2: "A", 3: "B"},
        ),
        # A closure that takes it by reference may assign it.
        (
            "function f() {\n $x = new A();\n $g = function () use (&$x) { $x = new B(); };\n"
            " $g();\n $x->m();\n}",
            {},
        ),
    ],
)
def test_a_variable_has_the_type_written_for_it_at_the_call(
    tmp_path: Path, body: str, want: dict[int, str]
) -> None:
    found = {
        line: {name for name in names if name.endswith("::m")}
        for line, names in called(tmp_path, body).items()
    }
    found = {line: names for line, names in found.items() if names}
    assert found == {line: {f"{each}::m" for each in types} for line, types in want.items()}


def test_a_property_has_its_declared_type(tmp_path: Path) -> None:
    """An assignment types a property only when no declaration does and it is the only one."""
    found = called(
        tmp_path,
        "private A $p;\nprivate $q;\nprivate $r;\n/** @var A */\nprivate $s;\n"
        "function f($old) {\n $this->p = new B();\n $this->p->m();\n $this->q = new B();\n"
        " $this->q->m();\n $this->r = new B();\n $this->r->m();\n $this->r = $old;\n"
        " $this->s = new B();\n $this->s->m();\n $this->gone = new B();\n $this->gone->m();\n"
        " $this->gone = $old;\n if ($this->p instanceof B) { $this->p->m(); }\n}",
    )
    assert found[8] == {"A::m"}
    assert found[10] == {"B::m"}
    assert found[15] == {"A::m"}
    assert found[19] == {"B::m"}
    assert not {12, 17} & set(found)


def test_a_test_of_a_class_without_the_method_leaves_the_declared_one(tmp_path: Path) -> None:
    found = called(tmp_path, "function f(C $x) {\n if ($x instanceof \\Out) { $x->own(); }\n}")
    assert found[2] == {"C::own"}


RULE = """\
node_types:
- {name: own.thing, id_namespace: own.thing}
edge_kinds:
- {kind: asks, from: own.thing, to: own.thing}
rules:
- rule: find_thing
  reads: file
  in: [source]
  match:
    declaration: class_declaration
    name_child: name
    body_child: declaration_list
    filetype: php
  id: {from: qualified_name}
  emits: [{node: {type: own.thing}}]
  confidence: declared
- rule: asks
  reads: file
  in: [source]
  match:
    reference: member_call_expression
    name_child: name
    filetype: php
    where: [%s]
  emits:
  - edge:
      kind: asks
      from: enclosing_declaration
      to: {template: '{said}', type: own.thing, on_miss: unresolved}
  confidence: declared
"""


@pytest.mark.parametrize(
    ("condition", "flow", "says"),
    [
        ("{tested: {child: object, as: said}}", "", "declares no grammar.flow"),
        (
            "{tested: {child: object, as: said}}",
            "  flow: {scopes: [no_such_node]}\n",
            "no_such_node",
        ),
        (
            "{bound_by: {child: object, types: [no_such_node], as: said}}",
            "  flow: {scopes: [method_declaration]}\n",
            "no_such_node",
        ),
        (
            "{tested: {child: object, as: line}}",
            "  flow: {scopes: [method_declaration]}\n",
            "gives the capture line",
        ),
        (
            "{tested: {child: object, as: said}}",
            "  flow: {scopes: [method_declaration], not: [{type: unary_op_expression, of: argument"
            ", with: {field: operator, text: '('}}]}\n",
            "does not compile",
        ),
    ],
)
def test_a_misused_condition_is_refused_at_load(
    tmp_path: Path, condition: str, flow: str, says: str
) -> None:
    plant_own(tmp_path, RULE % condition)
    manifest = MANIFEST.replace("files:\n", f"{flow}files:\n", 1)
    plant(tmp_path, {".periplus/packs/own@0.0.1/pack.yaml": manifest})
    report, _ = map_project(tmp_path)
    assert says in str(report.problems), report.problems
