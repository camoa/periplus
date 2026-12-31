"""Tests for the ends and conditions that read what encloses a match: ``enclosing_method`` and
``enclosing_class`` take a node of a type the edge allows, ``enclosing_method`` is a member of the
nearest holder, and the ``within`` and ``not_within`` conditions test the tree nodes between a
match and its nearest holder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import NO_HOLDER
from test_demo_b_support import clean_map, edge_set, map_site, plant, settings

from periplus.engine.packload import _field_impossible
from periplus.engine.tree import GrammarName

PACK = """\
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

# Sorts first: a node rule on the method that reads its return type as the name, of an internal
# type no edge below allows.
FIRST = """\
node_types:
- {name: probe.return, id_namespace: probe.return, internal: true}
rules:
- rule: return_type
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: return_type, filetype: php,
    where: [{has_child: named_type}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.return}}]
  confidence: declared
"""

MAIN = """\
node_types:
- {name: probe.class, id_namespace: probe.class}
- {name: probe.method, id_namespace: probe.method}
- {name: probe.variable, id_namespace: probe.variable}
edge_kinds:
- {kind: probe_held_by, from: probe.variable, to: probe.method}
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
  - edge: {kind: probe_held_by, from: this_node, to: enclosing_method}
  - edge: {kind: probe_in_class, from: this_node, to: enclosing_class}
  confidence: declared
"""

# Sorts last, so its holder rule is listed ahead of find_class on the same class.
SHELL = """\
node_types:
- {name: probe.shell, id_namespace: probe.shell, internal: true}
rules:
- rule: shell
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: probe.shell}}]
  confidence: declared
"""

THING = """\
<?php

namespace App;

class Thing
{
    public function run(Box $box): Reply
    {
    }
}
"""


def _probe(root: Path, rules: dict[str, str], source: str) -> None:
    folder = ".periplus/packs/probe@0.0.1"
    plant(
        root,
        {
            **settings("probe@0.0.1"),
            f"{folder}/pack.yaml": PACK,
            **{f"{folder}/rules/{name}": text for name, text in rules.items()},
            "Thing.php": source,
        },
    )


def _ids(document: Any, node_type: str) -> list[str]:
    return sorted(n["id"] for n in document["nodes"] if n["type"] == node_type)


def test_enclosing_method_takes_the_member_node_of_an_allowed_type(tmp_path: Path) -> None:
    """a_return.yaml sorts before b_main.yaml and fires first on run. The edge to
    enclosing_method still lands on the probe.method node, the type probe_held_by allows, and the
    variable's id reads run, the name the probe.method rule reads, not the internal rule's
    Reply."""
    _probe(tmp_path, {"a_return.yaml": FIRST, "b_main.yaml": MAIN}, THING)
    _, document = clean_map(tmp_path)
    assert _ids(document, "probe.variable") == ["probe.variable::App\\Thing::run::$box"]
    assert edge_set(document, "probe_held_by") == {
        (
            "probe_held_by",
            "probe.variable::App\\Thing::run::$box",
            "probe.method::App\\Thing::run",
        )
    }


def test_enclosing_class_takes_the_holder_node_of_an_allowed_type(tmp_path: Path) -> None:
    """c_shell.yaml loads last, so its holder rule is tried first on Thing. The edge to
    enclosing_class still lands on the probe.class node, the type probe_in_class allows."""
    _probe(tmp_path, {"b_main.yaml": MAIN, "c_shell.yaml": SHELL}, THING)
    _, document = clean_map(tmp_path)
    assert edge_set(document, "probe_in_class") == {
        (
            "probe_in_class",
            "probe.variable::App\\Thing::run::$box",
            "probe.class::App\\Thing",
        )
    }


SHAPES = """\
<?php

namespace App;

class Helper
{
    public function ping() {}
}

class Other
{
    public function ping() {}
}

class Shapes
{
    public function run(Helper $h)
    {
        $f = function (Other $h) {
            $h->ping();
        };
        $g = fn(Other $o) => $o?->ping();
        function nested_helper(Helper $n)
        {
            $n->ping();
            $k = function (Other $n) {
                $n->ping();
            };
        }
        $h->ping();
    }
}
"""


def _shapes(root: Path) -> Any:
    plant(root, {**settings("php_basic@0.5.2"), "src/Shapes.php": SHAPES})
    _, document = clean_map(root)
    return document


def test_a_named_function_inside_a_method_gets_no_method_rules(tmp_path: Path) -> None:
    """nested_helper sits in run. Its call $n->ping() is the function's call site, joined to the
    function, with the function's calls edge to Helper::ping; no rule mints a method
    nested_helper::run or its parameter."""
    document = _shapes(tmp_path)
    ids = {n["id"] for n in document["nodes"]}
    assert not [i for i in ids if "nested_helper::run" in i]
    assert "php.call_site::App\\nested_helper::$n->ping" in ids
    assert {
        (
            "call_site_in",
            "php.call_site::App\\nested_helper::$n->ping",
            "php.function::App\\nested_helper",
        ),
        ("calls", "php.function::App\\nested_helper", "php.method::App\\Helper::ping"),
    } <= edge_set(document)
    assert edge_set(document, "parameter_typed_as") >= {
        (
            "parameter_typed_as",
            "php.parameter::App\\nested_helper::$n",
            "php.parameter_type::App\\nested_helper::$n::App\\Helper",
        )
    }


def test_a_closure_parameter_does_not_join_the_method_parameter(tmp_path: Path) -> None:
    """The closure's Other $h and the arrow function's Other $o make no parameter, so run's $h is
    typed Helper alone and run calls Helper::ping only. Each call in a closure keeps a call site
    in run with no calls edge; so does the closure's call inside nested_helper."""
    document = _shapes(tmp_path)
    assert _ids(document, "php.parameter") == [
        "php.parameter::App\\Shapes::run::$h",
        "php.parameter::App\\nested_helper::$n",
    ]
    typed = {target for _, source, target in edge_set(document, "parameter_typed_as")}
    assert "php.parameter_type::App\\Shapes::$h::App\\Other" not in typed
    calls = {(source, target) for _, source, target in edge_set(document, "calls")}
    assert calls == {
        ("php.method::App\\Shapes::run", "php.method::App\\Helper::ping"),
        ("php.function::App\\nested_helper", "php.method::App\\Helper::ping"),
    }
    sites = {
        "php.call_site::App\\Shapes::run::closure()::$h->ping": "php.method::App\\Shapes::run",
        "php.call_site::App\\Shapes::run::closure()::$o?->ping": "php.method::App\\Shapes::run",
        "php.call_site::App\\nested_helper::closure()::$n->ping": (
            "php.function::App\\nested_helper"
        ),
    }
    assert {(s, o) for _, s, o in edge_set(document, "call_site_in") if s in sites} == set(
        sites.items()
    )


THIRD = """\
node_types:
- {name: own.unit, id_namespace: own.unit}
- {name: own.site, id_namespace: own.site}
rules:
- rule: unit_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.unit}}]
  confidence: declared
- rule: unit_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.unit}}]
  confidence: declared
- rule: plain_site
  reads: file
  in: [source]
  match: {declaration: function_call_expression, name_child: function, filetype: php,
    where: [{not_within: [anonymous_function, arrow_function]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.site}}]
  confidence: declared
- rule: closure_site
  reads: file
  in: [source]
  match: {declaration: function_call_expression, name_child: function, filetype: php,
    where: [{within: [anonymous_function, arrow_function]}]}
  id: {from: [enclosing_type, declared_name],
    template: '{enclosing_type}::closure::{declared_name}'}
  emits: [{node: {type: own.site}}]
  confidence: declared
- rule: in_function_only
  reads: file
  in: [source]
  match: {declaration: function_call_expression, name_child: function, filetype: php,
    where: [{within: [function_definition]}, {not_within: [anonymous_function]}]}
  id: {from: [enclosing_type, declared_name], template: 'fn:{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.site}}]
  confidence: declared
"""

THIRD_SOURCE = """\
<?php
class Box
{
    public function run()
    {
        direct();
        $f = function () {
            in_closure();
            function inner()
            {
                in_inner();
            }
        };
        $g = fn() => in_arrow();
    }
}
function outer()
{
    in_outer();
}
"""


def test_a_third_party_rutter_tests_what_lies_between_a_match_and_its_holder(
    tmp_path: Path,
) -> None:
    """within and not_within read the tree nodes from the match up to its nearest holder, that
    holder included. inner sits in a closure, but it is in_inner's nearest holder, so the closure
    above it is not read: in_inner is a plain site, and in_function_only takes it with in_outer."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": PACK.replace("pack: probe", "pack: own"),
            ".periplus/packs/own@0.0.1/rules/own.yaml": THIRD,
            "src/Box.php": THIRD_SOURCE,
        },
    )
    report, document = clean_map(tmp_path)
    assert _ids(document, "own.site") == [
        "own.site::Box::closure::in_arrow",
        "own.site::Box::closure::in_closure",
        "own.site::Box::direct",
        "own.site::fn:inner::in_inner",
        "own.site::fn:outer::in_outer",
        "own.site::inner::in_inner",
        "own.site::outer::in_outer",
    ]
    assert report.skipped == ()


REFERENCES = """\
node_types:
- {name: own.unit, id_namespace: own.unit}
- {name: own.box, id_namespace: own.box}
edge_kinds:
- {kind: own_makes, from: [own.unit], to: [own.box]}
- {kind: own_makes_late, from: [own.unit], to: [own.box]}
rules:
- rule: box_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.box}}]
  confidence: declared
- rule: unit_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.unit}}]
  confidence: declared
- rule: makes_outside_labels
  reads: file
  in: [source]
  match: {reference: object_creation_expression, name_child: [name], filetype: php,
    where: [{not_within: [attribute_list]}]}
  emits: [{edge: {kind: own_makes, from: enclosing_declaration,
    to: {types: [own.box], on_miss: unresolved}}}]
  confidence: declared
- rule: makes_in_closures
  reads: file
  in: [source]
  match: {reference: object_creation_expression, name_child: [name], filetype: php,
    where: [{within: [anonymous_function]}]}
  emits: [{edge: {kind: own_makes_late, from: enclosing_declaration,
    to: {types: [own.box], on_miss: unresolved}}}]
  confidence: declared
"""

REFERENCES_SOURCE = """\
<?php
#[Label(new Tag('crate'))]
class Crate
{
    public function run()
    {
        new Crate();
        $f = function () {
            new Lid();
        };
    }
}
"""


def test_a_reference_rule_passes_over_a_match_its_within_conditions_leave_out(
    tmp_path: Path,
) -> None:
    """within and not_within on a reference rule read the tree nodes from the match up to its
    nearest holder, as on a declaration rule. new Tag in the class's attribute has no method to
    start an edge, and not_within passes it over with no skipped row; within keeps the closure's
    new Lid alone."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": PACK.replace("pack: probe", "pack: own"),
            ".periplus/packs/own@0.0.1/rules/own.yaml": REFERENCES,
            "src/Crate.php": REFERENCES_SOURCE,
        },
    )
    report, document = clean_map(tmp_path)
    assert report.skipped == ()
    assert edge_set(document, "own_makes") == {
        ("own_makes", "own.unit::Crate::run", "own.box::Crate"),
        ("own_makes", "own.unit::Crate::run", "own.box::Lid"),
    }
    assert edge_set(document, "own_makes_late") == {
        ("own_makes_late", "own.unit::Crate::run", "own.box::Lid"),
    }


def test_without_the_condition_the_reference_outside_any_method_lists_its_row(
    tmp_path: Path,
) -> None:
    """The same rule with no where lists new Tag as a match it could not finish."""
    rules = REFERENCES.replace("\n    where: [{not_within: [attribute_list]}]}", "}")
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": PACK.replace("pack: probe", "pack: own"),
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules,
            "src/Crate.php": REFERENCES_SOURCE,
        },
    )
    report, _ = clean_map(tmp_path)
    assert report.skipped == (
        ("src/Crate.php", 2, "makes_outside_labels", NO_HOLDER),
    )


def test_a_tree_node_type_the_grammar_lacks_is_refused_before_a_file_is_read(
    tmp_path: Path,
) -> None:
    """within and not_within name tree node types the grammar of the rule's file type must
    define: a misspelt one is refused at load with the rule, the key and the name, and the rest
    of the rule set is unchanged."""
    rules = REFERENCES.replace("[attribute_list]", "[atribute_list, attribute_list]").replace(
        "[anonymous_function]", "[anonymus_function]"
    )
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": PACK.replace("pack: probe", "pack: own"),
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules,
            "src/Crate.php": REFERENCES_SOURCE,
        },
    )
    report, _ = map_site(tmp_path)
    assert [p.message for p in report.problems] == [
        "own/rules/own.yaml: the rule makes_in_closures cannot be executed: within names "
        "anonymus_function, no node type of the php grammar",
        "own/rules/own.yaml: the rule makes_outside_labels cannot be executed: not_within names "
        "atribute_list, no node type of the php grammar",
    ]


def test_the_map_is_the_same_bytes_from_two_folders(tmp_path: Path) -> None:
    """The fixtures of this file mapped in two folders give byte-identical maps."""
    first, second = tmp_path / "one", tmp_path / "two"
    for root in (first, second):
        _shapes(root)
        _probe(
            root / "probe",
            {"a_return.yaml": FIRST, "b_main.yaml": MAIN, "c_shell.yaml": SHELL},
            THING,
        )
        clean_map(root / "probe")
    assert (first / "map.json").read_bytes() == (second / "map.json").read_bytes()
    assert (first / "probe" / "map.json").read_bytes() == (
        second / "probe" / "map.json"
    ).read_bytes()


FIELDS = """\
node_types:
- {name: own.unit, id_namespace: own.unit}
- {name: own.key, id_namespace: own.key}
- {name: own.site, id_namespace: own.site}
edge_kinds:
- {kind: own_reads, from: [own.unit], to: [own.key]}
- {kind: own_reads_outside_left, from: [own.unit], to: [own.key]}
- {kind: own_writes, from: [own.unit], to: [own.key]}
rules:
- rule: box_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.unit}}]
  confidence: declared
- rule: unit_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.unit}}]
  confidence: declared
- rule: reads
  reads: file
  in: [source]
  match: {reference: member_access_expression, name_child: object, filetype: php,
    where: [&self {name_matches: '\\$this'},
      &key {name_matches: {child: name, pattern: '(?<k>\\w+)'}},
      {not_within: [{type: assignment_expression, field: left, direct: true}]}]}
  emits: [{edge: {kind: own_reads, from: enclosing_declaration,
    to: {template: '{k}', type: own.key}}}]
  confidence: declared
- rule: reads_outside_left
  reads: file
  in: [source]
  match: {reference: member_access_expression, name_child: object, filetype: php,
    where: [*self, *key, {not_within: [{type: assignment_expression, field: left}]}]}
  emits: [{edge: {kind: own_reads_outside_left, from: enclosing_declaration,
    to: {template: '{k}', type: own.key}}}]
  confidence: declared
- rule: writes
  reads: file
  in: [source]
  match: {reference: member_access_expression, name_child: object, filetype: php,
    where: [*self, *key, {within: [{type: assignment_expression, field: left, direct: true}]}]}
  emits: [{edge: {kind: own_writes, from: enclosing_declaration,
    to: {template: '{k}', type: own.key}}}]
  confidence: declared
- rule: left_site
  reads: file
  in: [source]
  match: {declaration: member_access_expression, name_child: name, filetype: php,
    where: [{within: [{type: assignment_expression, field: left}]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: own.site}}]
  confidence: declared
"""

FIELDS_SOURCE = """\
<?php
class Box
{
    public function run()
    {
        $this->written = 1;
        $a = $this->onRight;
        $this->parent->child = 2;
        $other[$this->inIndex] = 3;
        $this->chained = $this->alsoRight;
        $f = function () {
            return $this->inClosure;
        };
    }
}
"""


def _fields(root: Path, rules: str) -> tuple[Any, Any]:
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            ".periplus/packs/own@0.0.1/pack.yaml": PACK.replace("pack: probe", "pack: own"),
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules,
            "src/Box.php": FIELDS_SOURCE,
        },
    )
    return map_site(root)


def _keys(document: Any, kind: str) -> list[str]:
    return sorted(to.removeprefix("own.key::") for _, _, to in edge_set(document, kind))


def test_a_field_entry_names_the_field_of_a_node_the_match_fills(tmp_path: Path) -> None:
    """A within or not_within entry {type, field} holds when the climb from the match reaches a
    node of that type from its child in that field, the match itself or a node above it; with
    direct: true, only when the match is that child. A read on the right side, in a closure
    assigned on the right, below the left side or in its index stays a read under direct; the
    plain form passes over everything inside the left side."""
    report, document = _fields(tmp_path, FIELDS)
    assert report.problems == () and report.not_executed == (), report
    assert _keys(document, "own_reads") == [
        "alsoRight",
        "inClosure",
        "inIndex",
        "onRight",
        "parent",
    ]
    assert _keys(document, "own_reads_outside_left") == ["alsoRight", "inClosure", "onRight"]
    assert _keys(document, "own_writes") == ["chained", "written"]


def test_a_declaration_rule_tests_the_field_its_match_fills(tmp_path: Path) -> None:
    """A declaration rule's within takes the same entry: each member access inside a left side,
    $this->parent below $this->parent->child among them, is a site; none on a right side is."""
    _, document = _fields(tmp_path, FIELDS)
    assert _ids(document, "own.site") == [
        "own.site::Box::chained",
        "own.site::Box::child",
        "own.site::Box::inIndex",
        "own.site::Box::parent",
        "own.site::Box::written",
    ]


def test_a_field_entry_type_or_field_the_grammar_lacks_is_refused_before_a_file_is_read(
    tmp_path: Path,
) -> None:
    """The type of a field entry is checked as a node type, and its field as a field of the grammar;
    the exact check on the type has its own test."""
    rules = FIELDS.replace(
        "[{type: assignment_expression, field: left, direct: true}]}]}\n  emits: [{edge: {kind: "
        "own_reads,",
        "[{type: asignment_expression, field: left, direct: true}]}]}\n  emits: [{edge: {kind: "
        "own_reads,",
    ).replace(
        "{within: [{type: assignment_expression, field: left}]}",
        "{within: [{type: assignment_expression, field: lft}]}",
    )
    report, _ = _fields(tmp_path, rules)
    assert [p.message for p in report.problems] == [
        "own/rules/own.yaml: the rule left_site cannot be executed: within names lft, no field "
        "of the php grammar",
        "own/rules/own.yaml: the rule reads cannot be executed: not_within names "
        "asignment_expression, no node type of the php grammar",
    ]


def test_a_field_entry_without_its_field_is_refused(tmp_path: Path) -> None:
    """An entry written as a mapping names a type and a field; the type alone is refused at load,
    and the message says the field is missing."""
    rules = FIELDS.replace(
        "{type: assignment_expression, field: left}]}]}", "{type: assignment_expression}]}]}"
    )
    report, _ = _fields(tmp_path, rules)
    assert [p.message for p in report.problems] == [
        f'own/rules/own.yaml $.rules[{n}].match.where[{w}].{key}[0]: {{"type": '
        f'"assignment_expression"}} is not valid under any of the given schemas; '
        f"$.rules[{n}].match.where[{w}].{key}[0]: 'field' is a required property"
        for n, w, key in ((3, 2, "not_within"), (5, 0, "within"))
    ]


def test_a_type_and_a_field_entry_mix_in_one_list(tmp_path: Path) -> None:
    """A plain type beside a field entry still counts: the read in the closure is passed over by
    anonymous_function, the write by the field entry."""
    rules = FIELDS.replace(
        "{not_within: [{type: assignment_expression, field: left, direct: true}]}",
        "{not_within: [anonymous_function, {type: assignment_expression, field: left, "
        "direct: true}]}",
    )
    _, document = _fields(tmp_path, rules)
    assert _keys(document, "own_reads") == ["alsoRight", "inIndex", "onRight", "parent"]


def test_a_field_its_node_type_never_has_is_refused_before_a_file_is_read(
    tmp_path: Path,
) -> None:
    """A field the grammar defines, on a node type that never has it, is refused for a field
    entry and for a declaration rule's name_child, both read on a known node type."""
    rules = FIELDS.replace(
        "{type: assignment_expression, field: left, direct: true}]}]}\n  emits: [{edge: {kind: "
        "own_reads,",
        "{type: assignment_expression, field: body, direct: true}]}]}\n  emits: [{edge: {kind: "
        "own_reads,",
    ).replace(
        "{declaration: member_access_expression, name_child: name,",
        "{declaration: member_access_expression, name_child: left,",
    )
    report, _ = _fields(tmp_path, rules)
    assert [p.message for p in report.problems] == [
        "own/rules/own.yaml: the rule left_site cannot be executed: match.name_child names the "
        "field left, which member_access_expression does not have in the php grammar",
        "own/rules/own.yaml: the rule reads cannot be executed: not_within names the field body, "
        "which assignment_expression does not have in the php grammar",
    ]


def _grammar(language: str) -> GrammarName:
    """The name of an installed grammar whose names all follow from ``language``."""
    return GrammarName.of({"provider": "tree-sitter", "language": language})


def test_the_field_check_refuses_only_what_the_grammar_rules_out() -> None:
    """A field on some forms of a node type passes, as a single parameter and a parameter list of
    an arrow function do; a node type or field the grammar lacks is left to the grammar-wide
    check."""
    assert not _field_impossible(_grammar("javascript"), "arrow_function", "parameter")
    assert not _field_impossible(_grammar("javascript"), "arrow_function", "parameters")
    assert not _field_impossible(_grammar("php"), "binary_expression", "operator")
    assert _field_impossible(_grammar("php"), "assignment_expression", "body")
    assert not _field_impossible(_grammar("php"), "no_such_type", "left")
    assert not _field_impossible(_grammar("php"), "assignment_expression", "no_such_field")
