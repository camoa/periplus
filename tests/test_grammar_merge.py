"""The ``grammar`` and ``identity`` blocks of every loaded pack that declares a file type read as a
tree combine into the one grammar of that file type, in load order. A key one pack leaves out is
taken from another; a list key is the union, the first pack's entries first; a key two packs set
to one value is that value; and a key two packs set to different values is refused, naming both
manifests, the key and the two values. A rule that reads a docblock or an annotation is not
executed when the combined grammar declares no comment type.

The packs are invented ones on the Go grammar: an owner, a rutter that depends on it, and a pack
that depends on neither.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_b_support import fires, map_site, plant

PIN = """\
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: go
  grammar_version: "0.25.0"
"""

OWNER = f"""\
pack: acme_go
version: 0.0.1
depends: []
{PIN}folders:
  source: ./src/**
files:
  types:
    go:
      endings: [go]
      reader: tree
      path_values:
        pkg:
          pattern: '^(?<file>.+)$'
          template: 'acme/{{file}}'
          normalize:
          - {{replace: '/[^/]+$', with: ''}}
identity:
  qualified_name: {{parts: [namespace, declared_name], separator: "."}}
  namespace: {{path_value: pkg}}
  written_names: [identifier]
  resolve:
  - prefix_bare_with: namespace
"""

OWNER_RULES = """\
node_types:
- {name: acme.struct, id_namespace: acme.struct}
- {name: acme.func, id_namespace: acme.func}
edge_kinds:
- {kind: acme_calls, from: acme.func, to: acme.func}
rules:
- rule: struct
  reads: file
  in: [source]
  match: {declaration: type_spec, name_child: name, filetype: go, where: [{has_child: struct_type}]}
  id: {from: qualified_name}
  emits: [{node: {type: acme.struct}}]
  confidence: declared
- rule: func
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id: {from: qualified_name}
  emits: [{node: {type: acme.func}}]
  confidence: declared
- rule: calls
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: go}
  emits: [{edge: {kind: acme_calls, from: enclosing_declaration, to: {types: [acme.func]}}}]
  confidence: declared
"""

MORE_IDENTITY = """\
identity:
  comment: comment
  written_names: [identifier, type_identifier]
"""

MORE = f"""\
pack: acme_more
version: 0.0.1
depends: [acme_go]
{PIN}files:
  extends: acme_go
  types:
    go: {{endings: [go], reader: tree}}
{MORE_IDENTITY}"""

MORE_RULES = """\
node_types:
- {name: inv.ref, id_namespace: inv.ref}
edge_kinds:
- {kind: inv_embeds, from: acme.struct, to: acme.struct}
rules:
- rule: ref
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id:
    from: [declared_name, {docblock: '@ref\\s+(?<target>\\w+)', each: true}]
    template: '{declared_name}:{index}:{target}'
  emits: [{node: {type: inv.ref}}]
  confidence: declared
- rule: embeds
  reads: file
  in: [source]
  match: {reference: field_declaration, name_child: type, filetype: go, whole_written: true}
  emits: [{edge: {kind: inv_embeds, from: enclosing_declaration, to: {types: [acme.struct]}}}]
  confidence: declared
"""

SIDE = f"""\
pack: acme_side
version: 0.0.1
depends: []
{PIN}files:
  types:
    go: {{endings: [go], reader: tree}}
identity:
  comment: comment
"""

SOURCE = """\
package shop

type Base struct{}

type Leaf struct {
\tBase
}

/* @ref ledger
   @ref journal */
func Total() {
\thelper()
}

func helper() {}
"""


def _plant(
    root: Path,
    more: str = MORE,
    rules: str = MORE_RULES,
    pins: tuple[str, ...] = ("acme_go@0.0.1", "acme_more@0.0.1"),
    side: str = SIDE,
    extra: dict[str, str] | None = None,
) -> None:
    listed = "".join(f"  - {pin}\n" for pin in pins)
    plant(
        root,
        {
            ".periplus/settings.yml": f"periplus_version: 0\npacks:\n{listed}",
            ".periplus/packs/acme_go@0.0.1/pack.yaml": OWNER,
            ".periplus/packs/acme_go@0.0.1/rules/go.yaml": OWNER_RULES,
            ".periplus/packs/acme_more@0.0.1/pack.yaml": more,
            ".periplus/packs/acme_more@0.0.1/rules/more.yaml": rules,
            ".periplus/packs/acme_side@0.0.1/pack.yaml": side,
            "src/shop/shop.go": SOURCE,
            **(extra or {}),
        },
    )


def _messages(root: Path) -> list[str]:
    report, _ = map_site(root)
    return sorted(problem.message for problem in report.problems)


def test_a_dependent_adds_the_comment_and_a_written_name_type(tmp_path: Path) -> None:
    """The dependent's comment type and its written-name type are read; the owner's are kept."""
    _plant(tmp_path)
    report, document = map_site(tmp_path)
    assert [p.message for p in report.problems] == []
    assert report.not_executed == ()
    ids = {node["id"] for node in document["nodes"]}
    assert {"inv.ref::Total:1:ledger", "inv.ref::Total:2:journal"} <= ids, ids
    edges = {(e["kind"], e["from"], e["to"]) for e in document["edges"]}
    shop = "acme/src/shop"
    assert ("inv_embeds", f"acme.struct::{shop}.Leaf", f"acme.struct::{shop}.Base") in edges
    assert ("acme_calls", f"acme.func::{shop}.Total", f"acme.func::{shop}.helper") in edges
    assert fires(report)[("acme_more", "ref")] == 2


def test_lists_unite_in_load_order_and_a_key_left_out_is_taken() -> None:
    """The first block's entries come first, then each later block's new ones; a mapping merges
    key by key."""
    from periplus.engine.packload import _merged

    clashes: list[tuple[str, str, object, str, object]] = []
    merged = _merged(
        [
            ("first", {"written": ["b", "a"], "steps": [{"x": "1"}], "inner": {"one": "1"}}),
            ("second", {"written": ["c", "a", "b"], "steps": [{"y": "2"}, {"x": "1"}]}),
            ("third", {"written": ["d"], "inner": {"two": ["t"]}, "single": "s"}),
        ],
        "identity",
        clashes,
    )
    assert merged == {
        "written": ["b", "a", "c", "d"],
        "steps": [{"x": "1"}, {"y": "2"}],
        "inner": {"one": "1", "two": ["t"]},
        "single": "s",
    }
    assert clashes == []


def test_one_value_set_twice_alike_is_kept_and_unlike_is_a_clash() -> None:
    from periplus.engine.packload import _merged

    clashes: list[tuple[str, str, object, str, object]] = []
    merged = _merged(
        [
            ("first", {"comment": "comment", "qualified_name": {"parts": ["a", "b"]}}),
            ("second", {"comment": "comment", "qualified_name": {"parts": ["a", "b", "c"]}}),
            ("third", {"comment": "note"}),
        ],
        "identity",
        clashes,
    )
    assert merged == {"comment": "comment", "qualified_name": {"parts": ["a", "b"]}}
    assert clashes == [
        ("identity.qualified_name.parts", "first", ["a", "b"], "second", ["a", "b", "c"]),
        ("identity.comment", "first", "comment", "third", "note"),
    ]


def test_a_dependent_that_sets_the_same_value_is_no_problem(tmp_path: Path) -> None:
    same = MORE.replace(
        "  comment: comment\n", "  comment: comment\n  resolve:\n  - prefix_bare_with: namespace\n"
    )
    _plant(tmp_path, more=same)
    assert _messages(tmp_path) == []


@pytest.mark.parametrize(
    ("added", "key", "before", "after"),
    [
        (
            "  qualified_name: {parts: [declared_name], separator: '.'}\n",
            "identity.qualified_name.parts",
            "namespace, declared_name",
            "declared_name",
        ),
        ("  namespace: {path_value: other}\n", "identity.namespace.path_value", "pkg", "other"),
    ],
)
def test_a_dependent_that_changes_a_value_is_refused(
    tmp_path: Path, added: str, key: str, before: str, after: str
) -> None:
    _plant(tmp_path, more=MORE + added)
    assert _messages(tmp_path) == [
        f"acme_more/pack.yaml: {key} is {after}, and acme_go/pack.yaml, which also declares "
        f"the grammar for go, sets it to {before}; a rutter may add a grammar key or a list "
        "entry to the rutters it shares a file type with, not change a value one of them sets"
    ]


def test_two_unrelated_packs_combine_by_the_same_rule(tmp_path: Path) -> None:
    """A pack that depends on neither adds the same way, and is refused the same way."""
    _plant(tmp_path, pins=("acme_go@0.0.1", "acme_more@0.0.1", "acme_side@0.0.1"))
    assert _messages(tmp_path) == []
    _plant(
        tmp_path,
        pins=("acme_go@0.0.1", "acme_more@0.0.1", "acme_side@0.0.1"),
        side=SIDE.replace("comment: comment", "comment: raw_string_literal"),
    )
    assert _messages(tmp_path) == [
        "acme_side/pack.yaml: identity.comment is raw_string_literal, and acme_more/pack.yaml, "
        "which also declares the grammar for go, sets it to comment; a rutter may add a grammar "
        "key or a list entry to the rutters it shares a file type with, not change a value one of "
        "them sets"
    ]


def test_the_map_is_the_same_whatever_the_pin_order(tmp_path: Path) -> None:
    pins = ("acme_side@0.0.1", "acme_more@0.0.1", "acme_go@0.0.1")
    written = []
    for order in (pins, tuple(reversed(pins))):
        root = tmp_path / "-".join(pin.split("@")[0] for pin in order)
        _plant(root, pins=order)
        report, _ = map_site(root)
        assert [p.message for p in report.problems] == []
        written.append((root / "map.json").read_bytes())
    assert written[0] == written[1]


def test_a_dependent_key_is_checked_against_the_grammar(tmp_path: Path) -> None:
    _plant(tmp_path, more=MORE.replace("comment: comment", "comment: commentary"))
    messages = _messages(tmp_path)
    assert (
        "acme_more/pack.yaml: identity.comment names commentary, no node type of the go grammar"
        in messages
    ), messages


def test_a_dependent_field_is_checked_on_the_owner_node_type(tmp_path: Path) -> None:
    """The field a dependent names is read on the node type the owner names."""
    owner = OWNER.replace(
        "  written_names:", "  attribute: {node: interpreted_string_literal}\n  written_names:"
    )
    _plant(tmp_path, more=MORE + "  attribute: {arguments: name}\n")
    (tmp_path / ".periplus/packs/acme_go@0.0.1/pack.yaml").write_text(owner)
    assert _messages(tmp_path) == [
        "acme_more/pack.yaml: identity.attribute.arguments names the field name, which "
        "interpreted_string_literal does not have in the go grammar"
    ]


ACROSS = ", docblock_across: [{type: comment, pattern: '^//'}]"
NO_COMMENT = (
    "the grammar for go declares no identity.comment; a rutter that depends on a rutter "
    "that declares the grammar may declare it in its own identity block"
)


@pytest.mark.parametrize(
    ("source", "across"),
    [
        ("{docblock: '@ref\\s+(?<target>\\w+)'}", ""),
        ("{docblock: '@ref\\s+(?<target>\\w+)', each: true}", ""),
        ("{docblock: '@ref\\s+(?<target>[\\w,]+)', split: {group: target, on: ','}}", ""),
        ("{docblock: '@ref\\s+(?<target>\\w+)'}", ACROSS),
    ],
)
def test_a_docblock_source_without_a_comment_type_is_not_executed(
    tmp_path: Path, source: str, across: str
) -> None:
    rule = f"""\
node_types:
- {{name: inv.ref, id_namespace: inv.ref}}
rules:
- rule: ref
  reads: file
  in: [source]
  match: {{declaration: function_declaration, name_child: name, filetype: go{across}}}
  id:
    from: [declared_name, {source}]
    template: '{{declared_name}}:{{index}}:{{target}}'
  emits: [{{node: {{type: inv.ref}}}}]
  confidence: declared
"""
    if "each" not in source and "split" not in source:
        rule = rule.replace("{declared_name}:{index}:{target}", "{declared_name}:{target}")
    _plant(tmp_path, more=MORE.replace("  comment: comment\n", ""), rules=rule)
    assert _messages(tmp_path) == [
        f"acme_more/rules/more.yaml: the rule ref cannot be executed: {NO_COMMENT}"
    ]


def test_an_annotation_rule_without_a_comment_type_is_not_executed(tmp_path: Path) -> None:
    rule = """\
node_types:
- {name: inv.ann, id_namespace: inv.ann}
rules:
- rule: ann
  reads: file
  in: [source]
  match: {annotation: '*', filetype: go, where: [{applies_to: function_declaration}]}
  id: {from: {annotation_key: '0'}, template: '{annotation}|{value}'}
  emits: [{node: {type: inv.ann}}]
  confidence: declared
"""
    _plant(tmp_path, more=MORE.replace("  comment: comment\n", ""), rules=rule)
    assert _messages(tmp_path) == [
        f"acme_more/rules/more.yaml: the rule ann cannot be executed: {NO_COMMENT}"
    ]


UNREAD = "is accepted and not executed: acme_more"


@pytest.mark.parametrize(
    ("more", "message"),
    [
        (
            "pack: acme_more\nversion: 0.0.1\ndepends: [acme_go]\n" + MORE_IDENTITY,
            f"acme_more/pack.yaml: the key identity {UNREAD} pins no grammar, so no file type's "
            "grammar reads its keys; pin the grammar and declare the file type read as a tree",
        ),
        (
            f"pack: acme_more\nversion: 0.0.1\ndepends: [acme_go]\n{PIN}{MORE_IDENTITY}",
            f"acme_more/pack.yaml: the key identity {UNREAD} declares no file type read as a tree, "
            "so no file type's grammar reads its keys; declare the file type, as files.types with "
            "reader: tree",
        ),
        (
            f"pack: acme_more\nversion: 0.0.1\ndepends: [acme_go]\n{PIN}"
            "  constant_access: {node: selector_expression, scope: [identifier], name: "
            "[field_identifier]}\n"
            "  constant_declaration: {node: const_spec, name: [identifier], value: "
            "[interpreted_string_literal]}\n",
            f"acme_more/pack.yaml: the key grammar.constant_access {UNREAD} declares no file type "
            "read as a tree, so no file type's grammar reads its keys; declare the file type, as "
            "files.types with reader: tree",
        ),
    ],
)
def test_grammar_keys_no_file_type_reads_are_refused(
    tmp_path: Path, more: str, message: str
) -> None:
    _plant(tmp_path, more=more, rules="node_types: []\n")
    messages = _messages(tmp_path)
    assert message in messages, messages
    if "constant_access" in message:
        declaration = message.replace("constant_access", "constant_declaration")
        assert declaration in messages, messages


IMPORT = """\
imports:
- ast: import_spec
  clause: interpreted_string_literal
  facts: {alias: name}
  bind: {name: [alias]}
"""

CALLER = """\
package shop

import u "acme/src/util"

func Total() {
\tu.Help()
}
"""

READS_IMPORTS = OWNER.replace(
    "  - prefix_bare_with: namespace\n",
    "  - prefix_bare_with: namespace\n  - bound_first_segment\n",
)
NAMES = "  written_names: [identifier, selector_expression, interpreted_string_literal_content]\n"


def _imports(root: Path, owner_imports: str, more_imports: str, written: str = NAMES) -> None:
    more = MORE.replace("  written_names: [identifier, type_identifier]\n", written)
    _plant(
        root,
        more=more,
        extra={
            "src/shop/shop.go": CALLER,
            "src/util/util.go": "package util\n\nfunc Help() {}\n",
            ".periplus/packs/acme_go@0.0.1/rules/imports.yaml": owner_imports,
            ".periplus/packs/acme_more@0.0.1/rules/imports.yaml": more_imports,
        },
    )
    (root / ".periplus/packs/acme_go@0.0.1/pack.yaml").write_text(READS_IMPORTS)


def test_a_dependent_adds_an_imports_entry_for_a_statement_the_owner_does_not_read(
    tmp_path: Path,
) -> None:
    _imports(tmp_path, "imports: []\n", IMPORT)
    report, document = map_site(tmp_path)
    assert [p.message for p in report.problems] == []
    edges = {(e["kind"], e["from"], e["to"]) for e in document["edges"]}
    assert (
        "acme_calls",
        "acme.func::acme/src/shop.Total",
        "acme.func::acme/src/util.Help",
    ) in edges, edges


def test_the_same_imports_entry_twice_is_one_and_another_for_one_statement_is_refused(
    tmp_path: Path,
) -> None:
    _imports(tmp_path, IMPORT, IMPORT)
    assert _messages(tmp_path) == []
    other = IMPORT.replace("bind: {name: [alias]}", "bind: {name: [alias, path]}")
    _imports(tmp_path, IMPORT, other)
    assert _messages(tmp_path) == [
        "acme_more/rules/imports.yaml: imports entry for import_spec is "
        '{"ast": "import_spec", "bind": {"name": ["alias", "path"]}, "clause": '
        '"interpreted_string_literal", "facts": {"alias": "name"}}, and '
        "acme_go/rules/imports.yaml, which also declares the grammar for go, sets it to "
        '{"ast": "import_spec", "bind": {"name": ["alias"]}, "clause": '
        '"interpreted_string_literal", "facts": {"alias": "name"}}; a rutter may add a grammar '
        "key or a list entry to the rutters it shares a file type with, not change a value one "
        "of them sets"
    ]


def test_the_other_form_of_an_either_or_key_is_refused(tmp_path: Path) -> None:
    """The owner gives the namespace by a path value; a dependent that gives it by a declaration
    changes how the owner's rules read it."""
    _plant(tmp_path, more=MORE + "  namespace: {declaration: package_clause}\n")
    assert _messages(tmp_path) == [
        "acme_more/pack.yaml: identity.namespace is the form declaration, name_child, and "
        "acme_go/pack.yaml, which also declares the grammar for go, sets it to the form "
        "path_value; a rutter may add a grammar key or a list entry to the rutters it shares a "
        "file type with, not change a value one of them sets"
    ]


@pytest.mark.parametrize(
    ("added", "key", "default"),
    [
        ("  call_argument: interpreted_string_literal\n", "identity.call_argument", "none"),
    ],
)
def test_a_value_other_than_the_default_the_owner_keeps_is_refused(
    tmp_path: Path, added: str, key: str, default: str
) -> None:
    value = added.split(": ")[1].strip()
    _plant(tmp_path, more=MORE + added)
    assert _messages(tmp_path) == [
        f"acme_more/pack.yaml: {key} is {value}, and the default of acme_go/pack.yaml, which "
        f"also declares the grammar for go, sets it to {default}; a rutter may add a grammar key "
        "or a list entry to the rutters it shares a file type with, not change a value one of "
        "them sets"
    ]


def test_the_default_value_set_again_is_no_problem(tmp_path: Path) -> None:
    _plant(tmp_path, more=MORE + '  call_argument: ""\n')
    assert _messages(tmp_path) == []


def test_a_dependent_may_add_call_arguments_the_owner_leaves_out(tmp_path: Path) -> None:
    """The engine has no default for call_arguments, so the key is one a dependent may add."""
    _plant(tmp_path, more=MORE + "  call_arguments: argument_list\n")
    assert _messages(tmp_path) == []


ANNOTATION = """\
  comment_run: '^//'
  annotation:
    line_prefix: '[ \\t]*//[ \\t]*'
    sigil: '@'
    arguments: '()'
    groups: '{}'
    quote: '"'
    key_value: '='
    entry_separator: ','
    margin: " \\t\\r\\n/"
"""

ANNOTATED = """\
package shop

// @Ref("ledger")
// @Ref("journal")
func Audit() {}
"""

REF_RULE = """\
node_types:
- {name: inv.ann, id_namespace: inv.ann}
rules:
- rule: ann
  reads: file
  in: [source]
  match: {annotation: Ref, filetype: go, where: [{applies_to: function_declaration}]}
  id: {from: {annotation_key: '0'}}
  emits: [{node: {type: inv.ann}}]
  confidence: declared
"""


def test_a_dependent_adds_the_annotation_syntax_and_the_comment_run(tmp_path: Path) -> None:
    """The owner declares no comment, annotation or comment run; the dependent's are read, and the
    run makes both comment lines one docblock."""
    _plant(tmp_path, more=MORE + ANNOTATION, rules=REF_RULE, extra={"src/shop/shop.go": ANNOTATED})
    report, document = map_site(tmp_path)
    assert [p.message for p in report.problems] == []
    assert report.not_executed == ()
    ids = {node["id"] for node in document["nodes"]}
    assert {"inv.ann::ledger", "inv.ann::journal"} <= ids, ids


def test_a_dependent_that_changes_the_owner_annotation_mark_is_refused(tmp_path: Path) -> None:
    owner = OWNER + "  comment: comment\n" + ANNOTATION
    more = MORE + ANNOTATION.replace("sigil: '@'", "sigil: '#'")
    _plant(tmp_path, more=more, rules=REF_RULE, extra={"src/shop/shop.go": ANNOTATED})
    (tmp_path / ".periplus/packs/acme_go@0.0.1/pack.yaml").write_text(owner)
    assert _messages(tmp_path) == [
        "acme_more/pack.yaml: identity.annotation.sigil is #, and acme_go/pack.yaml, which also "
        "declares the grammar for go, sets it to @; a rutter may add a grammar key or a list "
        "entry to the rutters it shares a file type with, not change a value one of them sets"
    ]
