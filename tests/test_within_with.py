"""Tests for ``with`` on a ``within`` or ``not_within`` entry {type, field}: the node of that type
the climb reaches must also have a child in another field of a given node kind, or whose whole
text matches a pattern."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_b_support import edge_set, map_site, plant

from periplus.engine.packload import _within_entry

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
"""

DELETE = (
    "{type: unary_expression, field: argument, direct: true, with: {field: operator, kind: delete}}"
)

JS_RULES = f"""\
node_types:
- {{name: acme.fn, id_namespace: acme.fn}}
- {{name: acme.key, id_namespace: acme.key}}
- {{name: acme.site, id_namespace: acme.site}}
edge_kinds:
- {{kind: reads_key, from: acme.fn, to: acme.key}}
- {{kind: removes_key, from: acme.fn, to: acme.key}}
- {{kind: bumps_key, from: acme.fn, to: acme.key}}
- {{kind: passes_key, from: acme.fn, to: acme.key}}
- {{kind: names_key, from: acme.fn, to: acme.key}}
- {{kind: stores_key, from: acme.fn, to: acme.key}}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {{declaration: function_declaration, name_child: name, filetype: javascript}}
  id: {{from: qualified_name}}
  emits: [{{node: {{type: acme.fn}}}}]
  confidence: declared
- rule: reads
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [&conf {{name_matches: conf}},
      &key {{name_matches: {{child: property, pattern: '(?<k>\\w+)'}}}},
      {{not_within: [{DELETE}]}}]}}
  emits: [{{edge: {{kind: reads_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: removes
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [*conf, *key, {{within: [{DELETE}]}}]}}
  emits: [{{edge: {{kind: removes_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: bumps
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [*conf, *key, {{within: [{{type: update_expression, field: argument,
      with: {{field: operator, kind: '++'}}}}]}}]}}
  emits: [{{edge: {{kind: bumps_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: passes
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [*conf, *key, {{within: [{{type: call_expression, field: arguments,
      with: {{field: function, text: 'ke+p'}}}}]}}]}}
  emits: [{{edge: {{kind: passes_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: names
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [*conf, *key, {{within: [{{type: pair, field: value, direct: true,
      with: {{field: key, kind: property_identifier, text: take}}}}]}}]}}
  emits: [{{edge: {{kind: names_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: stores
  reads: file
  in: [source]
  match: {{reference: member_expression, name_child: object, filetype: javascript,
    where: [*conf, *key, {{within: [{{type: assignment_expression, field: right,
      with: {{field: left, kind: member_expression}}}}]}}]}}
  emits: [{{edge: {{kind: stores_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: site
  reads: file
  in: [source]
  match: {{declaration: member_expression, name_child: property, filetype: javascript,
    where: [{{within: [{{type: unary_expression, field: argument,
      with: {{field: operator, kind: delete}}}}]}}]}}
  id: {{from: declared_name}}
  emits: [{{node: {{type: acme.site}}}}]
  confidence: declared
"""

JS_SOURCE = """\
function run() {
  delete conf.gone;
  delete conf["bracket"];
  delete conf.outer.inner;
  typeof conf.typed;
  !conf.negated;
  void conf.voided;
  conf.bumped++;
  conf.lowered--;
  keep(conf.kept);
  keeper(conf.longer);
  drop(conf.dropped);
  ({ skip: conf.skipped, take: conf.taken, "take": conf.quoted });
  out.v = conf.stored;
  x = conf.local;
}
"""


def _map_js(root: Path, rules: str = JS_RULES) -> tuple[Any, Any]:
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": JS_PACK,
            ".periplus/packs/acme@0.0.1/rules/acme.yaml": rules,
            "inv.js": JS_SOURCE,
        },
    )
    return map_site(root)


def _keys(document: Any, kind: str) -> list[str]:
    return sorted(to.removeprefix("acme.key::") for _, _, to in edge_set(document, kind))


def test_a_kind_test_tells_one_operator_from_another_of_the_same_node_type(
    tmp_path: Path,
) -> None:
    """delete, typeof, ! and void make one node type with the operand in one field; only the
    operator child's kind tells the removal from the reads. outer.inner is passed over by direct:
    the match conf.outer is inside the operand, not the operand."""
    report, document = _map_js(tmp_path)
    assert report.problems == () and report.not_executed == (), report
    assert _keys(document, "reads_key") == [
        "bumped",
        "dropped",
        "kept",
        "local",
        "longer",
        "lowered",
        "negated",
        "outer",
        "quoted",
        "skipped",
        "stored",
        "taken",
        "typed",
        "voided",
    ]
    assert _keys(document, "removes_key") == ["gone"]


def test_a_kind_test_holds_on_the_plain_form_too(tmp_path: Path) -> None:
    """Without direct, an entry with a kind test is met anywhere inside the field: ++ and not --."""
    _, document = _map_js(tmp_path)
    assert _keys(document, "bumps_key") == ["bumped"]


def test_a_text_test_reads_the_whole_text_of_the_child(tmp_path: Path) -> None:
    """The function child's whole text must match: keep, not drop, and not keeper, which holds
    keep."""
    _, document = _map_js(tmp_path)
    assert _keys(document, "passes_key") == ["kept"]


def test_a_kind_and_a_text_test_must_both_hold(tmp_path: Path) -> None:
    """A key written take, of kind property_identifier: the quoted "take" is a string and fails the
    kind, skip fails the text."""
    _, document = _map_js(tmp_path)
    assert _keys(document, "names_key") == ["taken"]


def test_a_declaration_rule_takes_the_same_test(tmp_path: Path) -> None:
    """Each member written inside the operand of a delete is a site; inner and outer sit inside
    delete conf.outer.inner."""
    _, document = _map_js(tmp_path)
    assert sorted(n["id"] for n in document["nodes"] if n["type"] == "acme.site") == [
        "acme.site::gone",
        "acme.site::inner",
        "acme.site::outer",
    ]


def test_the_tested_child_is_the_one_in_the_field_named(tmp_path: Path) -> None:
    """In x = conf.local the right side is a member, the left side is not: only out.v = conf.stored
    has a member in the left field."""
    _, document = _map_js(tmp_path)
    assert _keys(document, "stores_key") == ["stored"]


def _refusals(root: Path, old: str, new: str) -> list[str]:
    assert old in JS_RULES
    report, _ = _map_js(root, JS_RULES.replace(old, new))
    return [p.message for p in report.problems]


def test_a_kind_the_grammar_lacks_is_refused_before_a_file_is_read(tmp_path: Path) -> None:
    assert _refusals(tmp_path, "kind: '++'", "kind: '+++'") == [
        "acme/rules/acme.yaml: the rule bumps cannot be executed: within names +++, no node type "
        "of the javascript grammar"
    ]


def test_a_kind_the_field_can_never_hold_is_refused(tmp_path: Path) -> None:
    """The grammar puts only ++ and -- in an update_expression's operator: a named kind and an
    anonymous one it has elsewhere are both refused, as the rule would never be met."""
    for n, kind in enumerate(["identifier", "delete"]):
        assert _refusals(tmp_path / str(n), "kind: '++'", f"kind: {kind}") == [
            f"acme/rules/acme.yaml: the rule bumps cannot be executed: within names the kind "
            f"{kind}, which the field operator of update_expression cannot hold in the javascript "
            "grammar"
        ]


def test_a_tested_field_the_grammar_lacks_is_refused(tmp_path: Path) -> None:
    assert _refusals(tmp_path, "field: function, text", "field: functon, text") == [
        "acme/rules/acme.yaml: the rule passes cannot be executed: within names functon, no field "
        "of the javascript grammar"
    ]


def test_a_tested_field_the_node_type_never_has_is_refused(tmp_path: Path) -> None:
    assert _refusals(tmp_path, "field: function, text", "field: body, text") == [
        "acme/rules/acme.yaml: the rule passes cannot be executed: within names the field body, "
        "which call_expression does not have in the javascript grammar"
    ]


def test_a_text_that_does_not_compile_is_refused(tmp_path: Path) -> None:
    messages = _refusals(tmp_path, "text: 'ke+p'", "text: 'ke(p'")
    assert len(messages) == 1
    assert messages[0].startswith(
        "acme/rules/acme.yaml: the rule passes cannot be executed: the expression ke(p does not "
        "compile"
    ), messages


def test_an_empty_text_is_refused(tmp_path: Path) -> None:
    messages = _refusals(tmp_path, "text: 'ke+p'", "text: ''")
    assert len(messages) == 1, messages
    assert messages[0].startswith("acme/rules/acme.yaml $.rules[4].match.where[2].within[0]: "), (
        messages
    )


def test_the_loader_reads_no_entry_from_an_empty_text() -> None:
    """The loader refuses an empty text as it refuses an empty field or kind, apart from the
    schema."""
    entry = {"type": "call_expression", "field": "arguments"}
    for empty in ("field", "kind", "text"):
        test = {"field": "function", "kind": "identifier", empty: ""}
        assert _within_entry({**entry, "with": test}) is None
    assert _within_entry({**entry, "with": {"field": "function", "text": "keep"}}) is not None


def test_a_with_without_a_test_or_with_another_key_is_refused(tmp_path: Path) -> None:
    """A with names a field and a kind, a text or both; the schema refuses anything else, and a
    with on an entry without a field."""
    for n, (old, new) in enumerate(
        [
            (", kind: '++'}", "}"),
            (", kind: '++'}", ", kind: '++', nth: 1}"),
            ("{type: update_expression, field: argument,", "{type: update_expression,"),
        ]
    ):
        messages = _refusals(tmp_path / str(n), old, new)
        assert len(messages) == 1, messages
        assert messages[0].startswith(
            "acme/rules/acme.yaml $.rules[3].match.where[2].within[0]: "
        ), messages


GO_PACK = JS_PACK.replace("language: javascript", "language: go").replace(
    "javascript:\n      endings: [js]", "go:\n      endings: [go]"
)

ADDRESS = (
    "{type: unary_expression, field: operand, direct: true, with: {field: operator, kind: '&'}}"
)

GO_RULES = f"""\
node_types:
- {{name: acme.fn, id_namespace: acme.fn}}
- {{name: acme.key, id_namespace: acme.key}}
edge_kinds:
- {{kind: reads_key, from: acme.fn, to: acme.key}}
- {{kind: shares_key, from: acme.fn, to: acme.key}}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {{declaration: function_declaration, name_child: name, filetype: go}}
  id: {{from: qualified_name}}
  emits: [{{node: {{type: acme.fn}}}}]
  confidence: declared
- rule: reads
  reads: file
  in: [source]
  match: {{reference: selector_expression, name_child: operand, filetype: go,
    where: [&conf {{name_matches: conf}},
      &key {{name_matches: {{child: field, pattern: '(?<k>\\w+)'}}}},
      {{not_within: [{ADDRESS}]}}]}}
  emits: [{{edge: {{kind: reads_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
- rule: shares
  reads: file
  in: [source]
  match: {{reference: selector_expression, name_child: operand, filetype: go,
    where: [*conf, *key, {{within: [{ADDRESS}]}}]}}
  emits: [{{edge: {{kind: shares_key, from: enclosing_declaration,
    to: {{template: '{{k}}', type: acme.key}}}}}}]
  confidence: declared
"""

GO_SOURCE = """\
package inv

func run() {
	a := &conf.Shared
	b := -conf.Negated
	c := *conf.Pointed
	use(conf.Plain, a, b, c)
}
"""


def test_the_test_holds_for_any_grammar(tmp_path: Path) -> None:
    """In a second grammar, &, - and * make one node type with the operand in one field; only the
    operator child's kind tells taking an address from the reads."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": GO_PACK,
            ".periplus/packs/acme@0.0.1/rules/acme.yaml": GO_RULES,
            "inv.go": GO_SOURCE,
        },
    )
    report, document = map_site(tmp_path)
    assert report.problems == () and report.not_executed == (), report
    assert _keys(document, "reads_key") == ["Negated", "Plain", "Pointed"]
    assert _keys(document, "shares_key") == ["Shared"]


SHADOW_RULES = """\
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.key, id_namespace: acme.key}
edge_kinds:
- {kind: calls_key, from: acme.fn, to: acme.key}
- {kind: pairs_key, from: acme.fn, to: acme.key}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: javascript}
  id: {from: qualified_name}
  emits: [{node: {type: acme.fn}}]
  confidence: declared
- rule: calls
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: javascript,
    where: [{name_matches: '(?<n>[A-Za-z_$][\\w$]*)'},
      {not_within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '(?s).*(?<![\\w$]){n}(?![\\w$]).*'}}]}]}
  emits: [{edge: {kind: calls_key, from: enclosing_declaration,
    to: {template: '{n}', type: acme.key}}}]
  confidence: declared
- rule: pairs
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: javascript,
    where: [{name_matches: '(?<n>q)'},
      {within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '\\(x{2}\\)'}}]}]}
  emits: [{edge: {kind: pairs_key, from: enclosing_declaration,
    to: {template: '{n}', type: acme.key}}}]
  confidence: declared
"""

SHADOW_SOURCE = """\
function takes(cb) { cb(); other(); }
function uses() { cb(); }
function dollar(a$) { a$(); a(); }
function longer(cbx) { cb(); }
function two(xx) { q(); }
function one(x) { q(); }
"""


def _map_shadow(root: Path, rules: str = SHADOW_RULES) -> tuple[Any, Any]:
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": JS_PACK,
            ".periplus/packs/acme@0.0.1/rules/acme.yaml": rules,
            "inv.js": SHADOW_SOURCE,
        },
    )
    return map_site(root)


def test_a_text_names_the_rules_own_capture_filled_per_match(tmp_path: Path) -> None:
    """{n} is the name each call matched, so a call of a parameter is passed over and a call of
    another name, or of a name that only starts like a parameter, is not."""
    report, document = _map_shadow(tmp_path)
    assert report.problems == () and report.not_executed == (), report
    assert sorted(
        (frm.removeprefix("acme.fn::inv.js:"), to.removeprefix("acme.key::"))
        for _, frm, to in edge_set(document, "calls_key")
    ) == [
        ("dollar", "a"),
        ("longer", "cb"),
        ("one", "q"),
        ("takes", "other"),
        ("two", "q"),
        ("uses", "cb"),
    ]


def test_a_filled_value_is_escaped(tmp_path: Path) -> None:
    """a$ is filled as the literal text a$; unescaped, $ would mean the end, and a$() would stay."""
    _, document = _map_shadow(tmp_path)
    assert ("acme.fn::inv.js:dollar", "acme.key::a$") not in {
        (frm, to) for _, frm, to in edge_set(document, "calls_key")
    }


def test_a_brace_of_digits_stays_a_quantifier(tmp_path: Path) -> None:
    """{2} names no capture: it repeats x twice, so (xx) is met and (x) is not."""
    _, document = _map_shadow(tmp_path)
    assert [frm for _, frm, _ in edge_set(document, "pairs_key")] == ["acme.fn::inv.js:two"]


def test_a_placeholder_naming_no_capture_is_refused(tmp_path: Path) -> None:
    assert SHADOW_RULES.count("$]){n}(") == 1
    report, _ = _map_shadow(tmp_path, SHADOW_RULES.replace("$]){n}(", "$]){m}("))
    assert [p.message for p in report.problems] == [
        "acme/rules/acme.yaml: the rule calls cannot be executed: not_within names {m} in a with "
        "text, which no name_matches pattern of the rule captures"
    ]


GO_SHADOW_RULES = """\
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.key, id_namespace: acme.key}
edge_kinds:
- {kind: calls_key, from: acme.fn, to: acme.key}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id: {from: qualified_name}
  emits: [{node: {type: acme.fn}}]
  confidence: declared
- rule: calls
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: go,
    where: [{name_matches: '(?<n>\\w+)'},
      {not_within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '(?s).*\\b{n}\\b.*'}}]}]}
  emits: [{edge: {kind: calls_key, from: enclosing_declaration,
    to: {template: '{n}', type: acme.key}}}]
  confidence: declared
"""


def test_a_filled_text_holds_for_another_grammar(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": GO_PACK,
            ".periplus/packs/acme@0.0.1/rules/acme.yaml": GO_SHADOW_RULES,
            "inv.go": "package inv\n\nfunc run(done func()) {\n\tdone()\n\tother()\n}\n",
        },
    )
    report, document = map_site(tmp_path)
    assert report.problems == () and report.not_executed == (), report
    assert sorted(to for _, _, to in edge_set(document, "calls_key")) == ["acme.key::other"]


FILL_RULES = """\
node_types:
- {name: acme.fn, id_namespace: acme.fn}
- {name: acme.key, id_namespace: acme.key}
edge_kinds:
- {kind: group_key, from: acme.fn, to: acme.key}
- {kind: empty_key, from: acme.fn, to: acme.key}
- {kind: twice_key, from: acme.fn, to: acme.key}
rules:
- rule: fn
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: javascript}
  id: {from: qualified_name}
  emits: [{node: {type: acme.fn}}]
  confidence: declared
- rule: group
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: javascript,
    where: [{name_matches: '(?<n>[a-z]+)Cb'},
      {not_within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '\\(\\s*{n}\\s*\\)'}}]}]}
  emits: [{edge: {kind: group_key, from: enclosing_declaration,
    to: {template: '{n}', type: acme.key}}}]
  confidence: declared
- rule: empty
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: javascript,
    where: [{name_matches: '(?<pre>[a-z]*)(?<rest>[A-Z]\\w*)'},
      {not_within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '\\(\\s*{pre}\\s*\\)'}}]}]}
  emits: [{edge: {kind: empty_key, from: enclosing_declaration,
    to: {template: '{rest}', type: acme.key}}}]
  confidence: declared
- rule: twice
  reads: file
  in: [source]
  match: {reference: call_expression, name_child: function, filetype: javascript,
    where: [{name_matches: '(?<n>t\\w*)'},
      {not_within: [{type: function_declaration, field: body,
        with: {field: parameters, text: '\\(\\s*{n}{2}\\s*\\)'}}]}]}
  emits: [{edge: {kind: twice_key, from: enclosing_declaration,
    to: {template: '{n}', type: acme.key}}}]
  confidence: declared
"""

FILL_SOURCE = """\
function given(done) { doneCb(); }
function other(x) { doneCb(); }
function bare() { Foo(); }
function lower(a) { aFoo(); }
function doubled(tata) { ta(); }
function repeated(taa) { ta(); }
"""


def _map_fill(root: Path) -> Any:
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": JS_PACK,
            ".periplus/packs/acme@0.0.1/rules/acme.yaml": FILL_RULES,
            "inv.js": FILL_SOURCE,
        },
    )
    report, document = map_site(root)
    assert report.problems == () and report.not_executed == (), report
    return document


def _froms(document: Any, kind: str) -> list[str]:
    return sorted(frm.removeprefix("acme.fn::inv.js:") for _, frm, _ in edge_set(document, kind))


def test_the_fill_is_the_named_capture_not_the_whole_name(tmp_path: Path) -> None:
    """doneCb() fills {n} with done, the group, so given(done) passes it over; filled with the
    whole name doneCb it would stay."""
    assert _froms(_map_fill(tmp_path), "group_key") == ["other"]


def test_a_capture_that_took_no_text_leaves_the_entry_unmet(tmp_path: Path) -> None:
    """Foo() captures pre as empty text: the entry is unmet, so bare() keeps the call, though its
    empty parameter list would match the text filled with nothing. aFoo() in lower(a) fills a and
    is passed over; doneCb() in other(x) fills done and stays."""
    assert _froms(_map_fill(tmp_path), "empty_key") == ["bare", "other"]


def test_a_quantifier_after_a_filled_name_repeats_the_whole_name(tmp_path: Path) -> None:
    """{n}{2} with n = ta is (ta){2}, tata: doubled passes the call over; taa, the last letter
    twice, does not."""
    assert _froms(_map_fill(tmp_path), "twice_key") == ["repeated"]
