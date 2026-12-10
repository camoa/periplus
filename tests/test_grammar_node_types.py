"""Every key of a rule file or a pack manifest that names a tree node type or a field of a grammar
is checked against that grammar before any file is read: a name the grammar does not define, or a
supertype where a node type is read, refuses the rule, or the manifest, naming the key, the name
and the grammar.

The pack is an invented one on the PHP grammar. Every case swaps one real name for a misspelt one
beside the real names the fixture keeps, so a check that refuses every name also fails here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML
from test_demo_b_support import map_site, plant

MANIFEST = """\
pack: acme
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
  constant_access:
    node: class_constant_access_expression
    scope: [name, relative_scope]
    name: [name]
    enclosing: [self]
  constant_declaration:
    node: const_element
    name: [name]
    value: [string, encapsed_string]
folders:
  source: ./src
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
  attribute:
    node: attribute
    list: attribute_list
    arguments: parameters
    argument: argument
    argument_name: name
    literals: [string, encapsed_string]
    literal_content: string_content
  call_arguments: arguments
  call_argument: argument
  call_argument_name: name
  call_literals: [string, encapsed_string]
  call_literal_content: [string_content]
  call_literal_delimiters: [comment, text_interpolation]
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

IMPORTS = """\
imports:
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {alias: alias}
  bind: {name: [alias, last_segment], prefix_from_group: true}
"""

RULES = """\
node_types:
- {name: acme.class, id_namespace: acme.class}
- {name: acme.method, id_namespace: acme.method}
- {name: acme.mark, id_namespace: acme.mark}
edge_kinds:
- {kind: acme_makes, from: [acme.method], to: [acme.class]}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: acme.class}}]
  confidence: declared
- rule: find_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: acme.method}}]
  confidence: declared
- rule: find_method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: [name], holder: class_declaration,
    filetype: php, where: [{has_child: compound_statement}, {has_child: formal_parameters},
    {name_matches: {child: parameters, pattern: '.*'}},
    {name_matches: {child: visibility_modifier, nth: 1, pattern: '.*'}},
    {not_within: [anonymous_function, arrow_function]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: acme.method}}]
  confidence: declared
- rule: makes
  reads: file
  in: [source]
  match: {reference: object_creation_expression, name_child: [name], filetype: php,
    where: [{within: [method_declaration, function_definition]}]}
  emits: [{edge: {kind: acme_makes, from: enclosing_declaration,
    to: {types: [acme.class], on_miss: unresolved}}}]
  confidence: declared
- rule: marked_class
  reads: file
  in: [source]
  match: {attribute: 'Acme\\\\Mark', filetype: php, where: [{applies_to: class_declaration}]}
  id: {from: {attribute_argument: id}}
  emits: [{node: {type: acme.mark}}]
  confidence: declared
- rule: noted_method
  reads: file
  in: [source]
  match: {annotation: Note, filetype: php, where: [{applies_to: method_declaration}]}
  id: {from: {annotation_key: id}}
  emits: [{node: {type: acme.mark}}]
  confidence: declared
"""

SOURCE = """\
<?php
namespace App;

use Lib\\Box;

#[Mark(id: 'one')]
class Crate
{
    /**
     * @Note(id = "two")
     */
    public function run()
    {
        new Box();
    }
}
"""

RULE = "acme/rules/acme.yaml: the rule {rule} cannot be executed: {key} names {name}, no {what} "
RULE += "of the php grammar"
MANIFEST_KEY = "acme/{file}: {key} names {name}, no {what} of the php grammar"
TYPE, EITHER, FIELD = "node type", "field or node type", "field"


def _rule(rule: str, key: str, name: str, what: str = TYPE) -> str:
    return RULE.format(rule=rule, key=key, name=name, what=what)


def _manifest(key: str, name: str, file: str = "pack.yaml", what: str = TYPE) -> str:
    return MANIFEST_KEY.format(file=file, key=key, name=name, what=what)


def _super(message: str) -> str:
    """A supertype, such as expression, is the type of no node, so a condition on it never holds."""
    return f"{message}: a supertype, the type of no node"


CASES = [
    # Rule keys.
    (
        "rules",
        "declaration: method_declaration",
        "declaration: method_declaraton",
        _rule("find_method", "match.declaration", "method_declaraton"),
    ),
    (
        "rules",
        "reference: object_creation_expression",
        "reference: object_creaton_expression",
        _rule("makes", "match.reference", "object_creaton_expression"),
    ),
    # body_child is a field else a node type: find_function keeps body, a field only.
    (
        "rules",
        "body_child: declaration_list",
        "body_child: declaraton_list",
        _rule("find_class", "match.body_child", "declaraton_list", EITHER),
    ),
    (
        "rules",
        "holder: class_declaration",
        "holder: clas_declaration",
        _rule("find_method", "match.holder", "clas_declaration"),
    ),
    (
        "rules",
        "{has_child: compound_statement}",
        "{has_child: compund_statement}",
        _rule("find_method", "has_child", "compund_statement"),
    ),
    (
        "rules",
        "[{applies_to: class_declaration}]",
        "[{applies_to: clas_declaration}]",
        _rule("marked_class", "applies_to", "clas_declaration"),
    ),
    (
        "rules",
        "[{applies_to: method_declaration}]",
        "[{applies_to: method_declaraton}]",
        _rule("noted_method", "applies_to", "method_declaraton"),
    ),
    (
        "rules",
        "name_child: [name], holder",
        "name_child: [nme], holder",
        _rule("find_method", "match.name_child", "nme", EITHER),
    ),
    (
        "rules",
        "name_child: [name], filetype: php,\n    where: [{within",
        "name_child: [nme], filetype: php,\n    where: [{within",
        _rule("makes", "match.name_child", "nme", EITHER),
    ),
    # A string name_child of a declaration rule is read as a field only: a node type is refused.
    (
        "rules",
        "name_child: name, body_child: declaration_list",
        "name_child: nme, body_child: declaration_list",
        _rule("find_class", "match.name_child", "nme", FIELD),
    ),
    (
        "rules",
        "name_child: name, body_child: declaration_list",
        "name_child: qualified_name, body_child: declaration_list",
        _rule("find_class", "match.name_child", "qualified_name", FIELD),
    ),
    # Supertypes: a key compared with a node's own type refuses one.
    (
        "rules",
        "{has_child: compound_statement}",
        "{has_child: statement}",
        _super(_rule("find_method", "has_child", "statement")),
    ),
    (
        "rules",
        "{child: parameters, pattern",
        "{child: expression, pattern",
        _super(_rule("find_method", "name_matches", "expression", EITHER)),
    ),
    # Without nth the child is read by field, else by node type: parameters is a field only.
    (
        "rules",
        "{child: parameters, pattern",
        "{child: paramters, pattern",
        _rule("find_method", "name_matches", "paramters", EITHER),
    ),
    # With nth the child is read by node type only, so a field name is refused.
    (
        "rules",
        "{child: visibility_modifier, nth: 1",
        "{child: body, nth: 1",
        _rule("find_method", "name_matches", "body"),
    ),
    (
        "rules",
        "[anonymous_function, arrow_function]",
        "[anonymous_function, arow_function]",
        _rule("find_method", "not_within", "arow_function"),
    ),
    (
        "rules",
        "[method_declaration, function_definition]",
        "[method_declaration, function_defintion]",
        _rule("makes", "within", "function_defintion"),
    ),
    # Manifest keys.
    (
        "manifest",
        "node: class_constant_access_expression",
        "node: class_constant_acces",
        _manifest("grammar.constant_access.node", "class_constant_acces"),
    ),
    (
        "manifest",
        "scope: [name, relative_scope]",
        "scope: [name, relative_scop]",
        _manifest("grammar.constant_access.scope", "relative_scop"),
    ),
    (
        "manifest",
        "    name: [name]\n    enclosing",
        "    name: [nam]\n    enclosing",
        _manifest("grammar.constant_access.name", "nam"),
    ),
    (
        "manifest",
        "node: const_element",
        "node: const_elment",
        _manifest("grammar.constant_declaration.node", "const_elment"),
    ),
    (
        "manifest",
        "    name: [name]\n    value",
        "    name: [nam]\n    value",
        _manifest("grammar.constant_declaration.name", "nam"),
    ),
    (
        "manifest",
        "value: [string, encapsed_string]",
        "value: [string, encapsd_string]",
        _manifest("grammar.constant_declaration.value", "encapsd_string"),
    ),
    (
        "manifest",
        "declaration: namespace_definition",
        "declaration: namespace_defintion",
        _manifest("identity.namespace.declaration", "namespace_defintion"),
    ),
    (
        "manifest",
        "[name, qualified_name, namespace_name]",
        "[name, qualifed_name, namespace_name]",
        _manifest("identity.written_names", "qualifed_name"),
    ),
    (
        "manifest",
        "node: attribute\n",
        "node: atribute\n",
        _manifest("identity.attribute.node", "atribute"),
    ),
    (
        "manifest",
        "list: attribute_list",
        "list: atribute_list",
        _manifest("identity.attribute.list", "atribute_list"),
    ),
    (
        "manifest",
        "    argument: argument",
        "    argument: argumnt",
        _manifest("identity.attribute.argument", "argumnt"),
    ),
    (
        "manifest",
        "    literals: [string, encapsed_string]",
        "    literals: [string, encapsd]",
        _manifest("identity.attribute.literals", "encapsd"),
    ),
    (
        "manifest",
        "literal_content: string_content",
        "literal_content: string_contnt",
        _manifest("identity.attribute.literal_content", "string_contnt"),
    ),
    (
        "manifest",
        "call_arguments: arguments",
        "call_arguments: argumnts",
        _manifest("identity.call_arguments", "argumnts", what=EITHER),
    ),
    (
        "manifest",
        "call_argument: argument",
        "call_argument: argumnt",
        _manifest("identity.call_argument", "argumnt"),
    ),
    (
        "manifest",
        "call_literals: [string, encapsed_string]",
        "call_literals: [string, encapsd]",
        _manifest("identity.call_literals", "encapsd"),
    ),
    (
        "manifest",
        "call_literal_content: [string_content]",
        "call_literal_content: [string_contnt]",
        _manifest("identity.call_literal_content", "string_contnt"),
    ),
    (
        "manifest",
        "[comment, text_interpolation]",
        "[comment, text_interpolaton]",
        _manifest("identity.call_literal_delimiters", "text_interpolaton"),
    ),
    ("manifest", "comment: comment", "comment: coment", _manifest("identity.comment", "coment")),
    (
        "manifest",
        "call_literals: [string, encapsed_string]",
        "call_literals: [string, literal]",
        _super(_manifest("identity.call_literals", "literal")),
    ),
    # Keys read as a field only.
    (
        "manifest",
        "name_child: name}",
        "name_child: nme}",
        _manifest("identity.namespace.name_child", "nme", what=FIELD),
    ),
    (
        "manifest",
        "arguments: parameters",
        "arguments: paramters",
        _manifest("identity.attribute.arguments", "paramters", what=FIELD),
    ),
    (
        "manifest",
        "argument_name: name\n    literals",
        "argument_name: nme\n    literals",
        _manifest("identity.attribute.argument_name", "nme", what=FIELD),
    ),
    (
        "manifest",
        "call_argument_name: name",
        "call_argument_name: qualified_name",
        _manifest("identity.call_argument_name", "qualified_name", what=FIELD),
    ),
    (
        "imports",
        "facts: {alias: alias}",
        "facts: {alias: alais}",
        _manifest("imports.facts", "alais", file="imports/imports.yaml", what=FIELD),
    ),
    (
        "imports",
        "ast: namespace_use_declaration",
        "ast: namespace_use_declaraton",
        _manifest("imports.ast", "namespace_use_declaraton", file="imports/imports.yaml"),
    ),
    (
        "imports",
        "group_ast: namespace_use_group",
        "group_ast: namespace_use_grop",
        _manifest("imports.group_ast", "namespace_use_grop", file="imports/imports.yaml"),
    ),
    (
        "imports",
        "clause: namespace_use_clause",
        "clause: namespace_use_clase",
        _manifest("imports.clause", "namespace_use_clase", file="imports/imports.yaml"),
    ),
]


def _plant(root: Path, swap: tuple[str, str, str] | None = None) -> None:
    texts = {"manifest": MANIFEST, "imports": IMPORTS, "rules": RULES}
    if swap is not None:
        where, real, typo = swap
        assert real in texts[where], real
        texts[where] = texts[where].replace(real, typo, 1)
    folder = ".periplus/packs/acme@0.0.1"
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            f"{folder}/pack.yaml": texts["manifest"],
            f"{folder}/imports/imports.yaml": texts["imports"],
            f"{folder}/rules/acme.yaml": texts["rules"],
            "src/Crate.php": SOURCE,
        },
    )


def test_the_real_names_raise_no_problem(tmp_path: Path) -> None:
    """With every name one the grammar defines, the pack maps with no problem."""
    _plant(tmp_path)
    report, document = map_site(tmp_path)
    assert [p.message for p in report.problems] == []
    assert document is not None


@pytest.mark.parametrize(("where", "real", "typo", "message"), CASES)
def test_a_node_type_the_grammar_lacks_is_refused_before_a_file_is_read(
    tmp_path: Path, where: str, real: str, typo: str, message: str
) -> None:
    """One misspelt name is the one problem, naming the rule or the file, the key, the name and
    the grammar."""
    _plant(tmp_path, (where, real, typo))
    report, _ = map_site(tmp_path)
    assert [p.message for p in report.problems] == [message]


@pytest.mark.parametrize(
    ("real", "kept"),
    [
        ("[anonymous_function, arrow_function]", "[anonymous_function, arrow_function, ERROR]"),
        ("{has_child: formal_parameters}", "{has_child: function}"),
        ("{has_child: formal_parameters}", "{has_child: '('}"),
    ],
)
def test_an_anonymous_kind_and_error_are_node_types(tmp_path: Path, real: str, kept: str) -> None:
    """A keyword, a punctuation mark and ERROR are node types of every grammar: no problem."""
    _plant(tmp_path, ("rules", real, kept))
    report, document = map_site(tmp_path)
    assert [p.message for p in report.problems] == []
    assert document is not None


IDENTITY_ATTRIBUTE = MANIFEST[MANIFEST.index("  attribute:\n") : MANIFEST.index("  call_arguments")]


@pytest.mark.parametrize(
    ("real", "odd", "messages"),
    [
        (
            "written_names: [name, qualified_name, namespace_name]",
            "written_names: [name, null, {a: 1}]",
            [
                "acme/pack.yaml $.identity.written_names[1]: null is not of type 'string'",
                'acme/pack.yaml $.identity.written_names[2]: {"a": 1} is not of type \'string\'',
            ],
        ),
        (
            "  comment: comment\n",
            "  comment: 5\n",
            ["acme/pack.yaml $.identity.comment: 5 is not of type 'string'"],
        ),
        (
            IDENTITY_ATTRIBUTE,
            "  attribute: Acme\n",
            ["acme/pack.yaml $.identity.attribute: 'Acme' is not of type 'object'"],
        ),
    ],
)
def test_an_identity_value_of_the_wrong_shape_is_a_schema_error(
    tmp_path: Path, real: str, odd: str, messages: list[str]
) -> None:
    """A value of the wrong shape is refused by the manifest schema, as any schema error is, and
    is never read as text or crashes the load."""
    _plant(tmp_path, ("manifest", real, odd))
    report, _ = map_site(tmp_path)
    assert [p.message for p in report.problems] == messages


LIST, TEXT, BLOCK = ("x", 5, None, {"a": "b"}), (["x"], 5, None, {"a": "b"}), ("x", ["x"], 5, None)
SHAPES = {
    "written_names": LIST,
    "comment": TEXT,
    "resolve": ("x", 5, None, {"a": "b"}, [5], [{"prefix_with": 5}]),
    "qualified_name": BLOCK,
    "qualified_name.parts": LIST,
    "qualified_name.separator": TEXT,
    "namespace": BLOCK,
    "namespace.declaration": TEXT,
    "namespace.name_child": TEXT,
    "namespace.path_value": TEXT,
    "attribute": BLOCK,
    **{f"attribute.{k}": TEXT for k in ("node", "list", "arguments", "argument", "argument_name")},
    "attribute.literals": LIST,
    "attribute.literal_content": TEXT,
    **{k: TEXT for k in ("call_arguments", "call_argument", "call_argument_name")},
    **{f"call_literal{k}": LIST for k in ("s", "_content", "_delimiters")},
}


@pytest.mark.parametrize(
    ("key", "value"), [(key, value) for key, values in SHAPES.items() for value in values]
)
def test_each_identity_key_of_the_wrong_shape_is_a_schema_error(
    tmp_path: Path, key: str, value: Any
) -> None:
    """A string for a list, a list for a string, a number, a null or a mapping in any identity key
    the engine reads is refused by the manifest schema at that key, never read as something else."""
    _plant(tmp_path)
    manifest = tmp_path / ".periplus/packs/acme@0.0.1/pack.yaml"
    document = YAML(typ="safe").load(manifest.read_text())
    *path, last = ["identity", *key.split(".")]
    block = document
    for part in path:
        block = block[part]
    block[last] = value
    manifest.write_text(json.dumps(document))
    report, _ = map_site(tmp_path)
    messages = [p.message for p in report.problems]
    at = f"acme/pack.yaml $.identity.{key}"
    assert any(m.startswith(at) and m[len(at)] in ":[" for m in messages), messages


@pytest.mark.parametrize("block", ["identity", "identity.qualified_name", "identity.namespace"])
def test_a_key_the_identity_block_does_not_read_is_a_schema_error(
    tmp_path: Path, block: str
) -> None:
    """A key no loader reads, such as a misspelt one, is refused, not passed over in silence."""
    _plant(tmp_path)
    manifest = tmp_path / ".periplus/packs/acme@0.0.1/pack.yaml"
    document = YAML(typ="safe").load(manifest.read_text())
    holder = document
    for part in block.split("."):
        holder = holder[part]
    holder["comentt"] = "comment"
    manifest.write_text(json.dumps(document))
    report, _ = map_site(tmp_path)
    messages = [p.message for p in report.problems]
    assert any(m.startswith(f"acme/pack.yaml $.{block}:") and "comentt" in m for m in messages)


def _wrong_type(key: str, kind: str) -> str:
    return (
        f"acme/pack.yaml: {key} names the field left, which {kind} does not have in the php grammar"
    )


@pytest.mark.parametrize(
    ("where", "real", "wrong", "message"),
    [
        (
            "manifest",
            "name_child: name}",
            "name_child: left}",
            _wrong_type("identity.namespace.name_child", "namespace_definition"),
        ),
        (
            "manifest",
            "arguments: parameters",
            "arguments: left",
            _wrong_type("identity.attribute.arguments", "attribute"),
        ),
        (
            "manifest",
            "argument_name: name\n    literals",
            "argument_name: left\n    literals",
            _wrong_type("identity.attribute.argument_name", "argument"),
        ),
        (
            "manifest",
            "call_argument_name: name",
            "call_argument_name: left",
            _wrong_type("identity.call_argument_name", "argument"),
        ),
        (
            "rules",
            "id: {from: [enclosing_type, declared_name], "
            "template: '{enclosing_type}::{declared_name}'}"
            "\n  emits: [{node: {type: acme.method}}]\n  confidence: declared\n- rule: makes",
            "id: {from: [enclosing_type, left], template: '{enclosing_type}::{left}'}"
            "\n  emits: [{node: {type: acme.method}}]\n  confidence: declared\n- rule: makes",
            "acme/rules/acme.yaml: the rule find_method has the id template "
            "{enclosing_type}::{left}, which names left, a field method_declaration does not "
            "have in the php grammar",
        ),
    ],
)
def test_a_field_the_node_type_it_is_read_on_never_has_is_refused(
    tmp_path: Path, where: str, real: str, wrong: str, message: str
) -> None:
    """A field the grammar defines, read on a node type that never has it, is the one problem,
    naming the key, the field and the node type."""
    _plant(tmp_path, (where, real, wrong))
    report, _ = map_site(tmp_path)
    assert [p.message for p in report.problems] == [message]
