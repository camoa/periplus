"""The pack's manifest says how an annotation is written and whether a doc comment is a run of
comment lines, so a pack for a language whose comments differ reads annotations and docblock
sources with no engine change.

The packs here are invented ones on the Go grammar, with two annotation syntaxes of different
marks. Every name here is invented.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_annotation_each import _entries, _home  # noqa: F401
from test_demo_a_support import map_project, pin, plant, rutter

SLASH = """\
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

BRACKET = """\
  comment_run: '^///'
  annotation:
    line_prefix: '[ \\t]*///[ \\t]*'
    sigil: '['
    arguments: '()'
    groups: '[]'
    quote: "'"
    key_value: ':'
    entry_separator: ';'
    margin: " \\t\\r\\n/"
"""

MANIFEST = """\
pack: acme
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: go
  grammar_version: "0.25.0"
folders:
  source: ./src/**
files:
  types:
    go:
      endings: [go]
      reader: tree
      path_values:
        pkg:
          pattern: '^(?<file>.+)$'
          template: 'inv/{file}'
          normalize:
          - {replace: '/[^/]+$', with: ''}
identity:
  qualified_name: {parts: [namespace, declared_name], separator: "."}
  namespace: {path_value: pkg}
  written_names: [identifier]
  resolve: [prefix_bare_with: namespace]
  comment: comment
"""

TYPES = """\
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.route, id_namespace: acme.route}
- {name: acme.part, id_namespace: acme.part}
- {name: acme.ref, id_namespace: acme.ref}
- {name: acme.read, id_namespace: acme.read}
edge_kinds:
- {kind: serves, from: acme.fn, to: acme.route}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, body_child: block, filetype: go}
  id: {from: qualified_name}
  emits: [{node: {type: acme.fn}}]
  confidence: declared
"""

SHOP = """\
package shop

// @Route("/line", name = "by_line")
func ByLine() {}

// @Tags(alpha, beta)
// @Route(
//   "/list",
//   name = "listing",
//   parts = {
//     "edit" = "EditPart",
//     "view" = "ViewPart"
//   }
// )
// @Ref("first")
// @Ref("second")
func List() {}

// @Ref("cut")

// @Ref("kept")
func Gap() {}

var x = 1 // @Ref("trailing")
// @Ref("own")
func Trailing() {}

/* @Ref("block") */
// @Ref("after_block")
func Mixed() {}

// @Box(
//   inner = {
// @Ref("nested")
//   },
//   id = "box"
// )
func Boxed() {}
"""


def node_rule(name: str, annotation: str, id_block: str, kind: str, **match: str) -> str:
    more = "".join(f", {key}: {value}" for key, value in match.items())
    return f"""\
- rule: {name}
  reads: file
  in: [source]
  match:
    {{annotation: {annotation}, filetype: go, where: [{{applies_to: function_declaration}}]{more}}}
  id: {id_block}
  emits: [{{node: {{type: {kind}}}}}]
  confidence: declared
"""


ROUTE = node_rule("route", "Route", "{from: {annotation_key: name}}", "acme.route")
PART = node_rule("part", "Route", "{template: '{key}={value}'}", "acme.part", each="'parts.*'")
ANY = node_rule(
    "any", "'*'", "{from: {annotation_key: '0'}, template: '{annotation}:{value}'}", "acme.ref"
)
SERVES = """\
- rule: serves
  reads: file
  in: [source]
  match: {annotation: Route, filetype: go, where: [{applies_to: function_declaration}]}
  emits: [{edge: {kind: serves, from: enclosing_class, to: {from: {annotation_key: name}}}}]
  confidence: declared
"""
EACH = """\
- rule: each
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id:
    from: [declared_name, {docblock: '@Ref\\("(?<target>\\w+)"\\)', each: true}]
    template: '{declared_name}:{index}:{target}'
  emits: [{node: {type: acme.read}}]
  confidence: declared
"""
SPLIT = """\
- rule: split
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id:
    from: [declared_name, {docblock: '@Tags\\((?<tag>[^)]*)\\)', split: {group: tag, on: ',\\s*'}}]
    template: '{declared_name}:{tag}'
  emits: [{node: {type: acme.read}}]
  confidence: declared
"""


def project(
    root: Path, rules: str, syntax: str = SLASH, sources: dict[str, str] | None = None
) -> None:
    rutter(root, "acme", MANIFEST + syntax, {"types.yaml": TYPES + rules})
    pin(root, "acme@0.0.1")
    plant(root, sources or {"src/shop/shop.go": SHOP})


def _mapped(root: Path) -> tuple[dict[str, Any], list[tuple[str, int, str, str]]]:
    report, document = map_project(root)
    assert report.problems == () and report.not_executed == (), report
    return document, list(report.skipped)


def _refused(root: Path, rules: str, syntax: str = SLASH) -> list[str]:
    project(root, rules, syntax)
    report, document = map_project(root)
    assert document == {}
    return [problem.message for problem in report.problems]


def test_a_fixed_name_annotation_is_read_in_a_line_comment_and_in_a_run(tmp_path: Path) -> None:
    project(tmp_path, ROUTE)
    assert _entries(_mapped(tmp_path)[0], "route") == {
        "acme.route::by_line": 3,
        "acme.route::listing": 7,
    }


def test_each_entry_of_a_group_written_over_a_run_is_at_its_own_line(tmp_path: Path) -> None:
    project(tmp_path, PART)
    assert _entries(_mapped(tmp_path)[0], "part") == {
        "acme.part::edit=EditPart": 11,
        "acme.part::view=ViewPart": 12,
    }


def test_any_name_reads_each_top_level_annotation_of_the_run_and_a_run_has_bounds(
    tmp_path: Path,
) -> None:
    project(tmp_path, ANY)
    document, skipped = _mapped(tmp_path)
    # A blank line, a comment that ends a line of code and a comment the run's pattern does not
    # fit each end the run; a nested annotation is not a top-level one.
    assert _entries(document, "any") == {
        "acme.ref::Route:/line": 3,
        "acme.ref::Route:/list": 7,
        "acme.ref::Ref:first": 15,
        "acme.ref::Ref:second": 16,
        "acme.ref::Ref:kept": 21,
        "acme.ref::Ref:own": 25,
        "acme.ref::Ref:after_block": 29,
    }
    assert [row for row in skipped if row[2] == "any"] == []


def test_an_edge_runs_to_the_node_an_annotation_key_names(tmp_path: Path) -> None:
    project(tmp_path, SERVES)
    found = {
        (e["from"], e["to"]): [place["line"] for place in e["locations"]]
        for e in _mapped(tmp_path)[0]["edges"]
    }
    assert found == {
        ("acme.fn::inv/src/shop.ByLine", "acme.route::by_line"): [3],
        ("acme.fn::inv/src/shop.List", "acme.route::listing"): [7],
    }


def test_a_docblock_source_with_each_reads_the_run_at_each_matchs_line(tmp_path: Path) -> None:
    project(tmp_path, EACH)
    assert _entries(_mapped(tmp_path)[0], "each") == {
        "acme.read::List:1:first": 15,
        "acme.read::List:2:second": 16,
        "acme.read::Gap:1:kept": 21,
        "acme.read::Trailing:1:own": 25,
        "acme.read::Mixed:1:after_block": 29,
        "acme.read::Boxed:1:nested": 34,
    }


def test_a_docblock_source_with_split_reads_a_line_before_the_last(tmp_path: Path) -> None:
    project(tmp_path, SPLIT)
    assert _entries(_mapped(tmp_path)[0], "split") == {
        "acme.read::List:alpha": 17,
        "acme.read::List:beta": 17,
    }


def test_without_comment_run_the_docblock_is_the_one_comment_right_before(
    tmp_path: Path,
) -> None:
    project(tmp_path, ROUTE + EACH, SLASH.replace("  comment_run: '^//'\n", ""))
    document, _ = _mapped(tmp_path)
    assert _entries(document, "route") == {"acme.route::by_line": 3}
    assert _entries(document, "each")["acme.read::List:1:second"] == 16


ATTRIBUTE = """\
package shop

/// [Route(Path: '/x'; Name: 'by_attr'; Parts: [Edit: 'E'; View: 'V'])]
func Attr() {}

// not part of the run
/// [Route(
///   Path: '/multi';
///   Name: 'multi';
///   Parts: [
///     Edit: 'E2';
///     View: 'V2'
///   ]
/// )]
func Multi() {}
"""

BRACKET_RULES = node_rule("route", "Route", "{from: {annotation_key: Name}}", "acme.route")
BRACKET_RULES += node_rule(
    "part", "Route", "{template: '{key}={value}'}", "acme.part", each="'Parts.*'"
)
BRACKET_FOUND = {
    "route": {"acme.route::by_attr": 3, "acme.route::multi": 7},
    "part": {
        "acme.part::Edit=E": 3,
        "acme.part::View=V": 3,
        "acme.part::Edit=E2": 11,
        "acme.part::View=V2": 12,
    },
}


def _bracket(root: Path, syntax: str) -> dict[str, dict[str, int]]:
    project(root, BRACKET_RULES, syntax, {"src/shop/shop.go": ATTRIBUTE})
    document, _ = _mapped(root)
    return {rule: _entries(document, rule) for rule in ("route", "part")}


def test_a_second_syntax_with_other_marks_is_read_by_data_alone(tmp_path: Path) -> None:
    assert _bracket(tmp_path, BRACKET) == BRACKET_FOUND


@pytest.mark.parametrize(
    ("written", "changed"),
    [
        ("  comment_run: '^///'\n", ""),
        ("line_prefix: '[ \\t]*///[ \\t]*'", "line_prefix: '[ \\t]*//[ \\t]*'"),
        ("sigil: '['", "sigil: '@'"),
        ("arguments: '()'", "arguments: '<>'"),
        ("groups: '[]'", "groups: '{}'"),
        ('quote: "\'"', "quote: '\"'"),
        ("key_value: ':'", "key_value: '='"),
        ("entry_separator: ';'", "entry_separator: ','"),
        ('margin: " \\t\\r\\n/"', 'margin: " \\t\\r\\n"'),
    ],
)
def test_each_piece_of_the_syntax_is_read(tmp_path: Path, written: str, changed: str) -> None:
    assert written in BRACKET
    assert _bracket(tmp_path, BRACKET.replace(written, changed)) != BRACKET_FOUND


def test_a_fixed_name_reads_no_annotation_nested_in_another(tmp_path: Path) -> None:
    rule = node_rule("ref", "Ref", "{from: {annotation_key: '0'}}", "acme.ref")
    project(tmp_path, rule)
    assert "acme.ref::nested" not in _entries(_mapped(tmp_path)[0], "ref")


def test_an_any_name_edge_rule_lists_nothing_for_an_annotation_without_its_key(
    tmp_path: Path,
) -> None:
    project(tmp_path, SERVES.replace("annotation: Route", "annotation: '*'"))
    document, skipped = _mapped(tmp_path)
    assert {(e["from"], e["to"]) for e in document["edges"]} == {
        ("acme.fn::inv/src/shop.ByLine", "acme.route::by_line"),
        ("acme.fn::inv/src/shop.List", "acme.route::listing"),
    }
    assert [row for row in skipped if row[2] == "serves"] == []


def test_an_annotation_rule_needs_the_annotation_syntax(tmp_path: Path) -> None:
    messages = _refused(tmp_path, ROUTE, "")
    assert any("the grammar for go declares no identity.annotation block" in m for m in messages)


@pytest.mark.parametrize(
    ("written", "changed", "message"),
    [
        (
            "line_prefix: '[ \\t]*//[ \\t]*'",
            "line_prefix: '[ \\t]*(//'",
            "identity.annotation.line_prefix: the expression [ \\t]*(// does not compile",
        ),
        ("comment_run: '^//'", "comment_run: '^(//'", "identity.comment_run: the expression"),
    ],
)
def test_a_pattern_of_the_syntax_that_does_not_compile_is_refused(
    tmp_path: Path, written: str, changed: str, message: str
) -> None:
    assert written in SLASH
    messages = _refused(tmp_path, ROUTE, SLASH.replace(written, changed))
    assert any(message in m for m in messages), messages


def test_an_annotation_name_the_syntax_cannot_read_is_refused(tmp_path: Path) -> None:
    messages = _refused(tmp_path, ROUTE.replace("annotation: Route", "annotation: Ro-ute"))
    assert any("match.annotation Ro-ute" in m for m in messages), messages


@pytest.mark.parametrize("key", ["''", "'-1'", "'00'"])
def test_an_annotation_key_that_is_no_key_and_no_position_is_refused(
    tmp_path: Path, key: str
) -> None:
    rule = node_rule("ref", "Ref", f"{{from: {{annotation_key: {key}}}}}", "acme.ref")
    messages = _refused(tmp_path, rule)
    assert any("annotation_key" in m for m in messages), messages


SPACED = """\
package shop

// @Route ("/spaced", name = "by_space")
func BySpace() {}

// @Route
// (
//   "/below", name = "by_line_below"
// )
func ByLineBelow() {}

// @Plain
func Plain() {}

// @Route name (name = "prose")
func Prose() {}
"""


def test_the_name_and_its_arguments_may_have_the_margins_marks_between_them(
    tmp_path: Path,
) -> None:
    project(tmp_path, ROUTE, sources={"src/shop/shop.go": SPACED})
    assert _entries(_mapped(tmp_path)[0], "route") == {
        "acme.route::by_space": 3,
        "acme.route::by_line_below": 6,
    }
