"""Tests for named import tables: an ``imports`` entry's ``bind.table`` binds into a table of that
name, and a reference end's ``imports_table`` resolves its written name through that table alone.
An entry or an end that names no table uses the default table, as before."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from periplus.errors import ExitCode
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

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
  resolve:
  - full_if_prefixed: "\\\\"
  - bound_first_segment
  - prefix_with: namespace
"""

# The default entry binds type names only; the second entry binds every clause, a use function
# among them, into the table its bind names.
TYPES_ENTRY = """\
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {alias: alias, use_kind: type}
  bind:
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\\\"
    skip_when_field_set: use_kind
"""

ALL_ENTRY = """\
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {alias: alias}
  bind:
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\\\"
"""

RULES = """\
node_types:
- {name: probe.class, id_namespace: probe.class}
- {name: probe.fn, id_namespace: probe.fn}
edge_kinds:
- {kind: makes, from: probe.class, to: probe.class}
- {kind: calls, from: probe.class, to: probe.fn}
rules:
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: probe.class}}]
  confidence: declared
- rule: make
  reads: file
  in: [source]
  match: {reference: object_creation_expression, name_child: [name], filetype: php}
  emits: [{edge: {kind: makes, from: enclosing_declaration,
    to: {types: [probe.class], on_miss: unresolved}}}]
  confidence: declared
- rule: call
  reads: file
  in: [source]
  match: {reference: function_call_expression, name_child: function, filetype: php}
  emits: [{edge: {kind: calls, from: enclosing_declaration,
    to: {types: [probe.fn], on_miss: unresolved}}}]
  confidence: declared
"""

# A class import and a function import of the same short name, as PHP allows.
BOTH = """\
<?php

namespace App;

use Lib\\Str\\Foo;
use function Lib\\Fn\\Foo;

class K
{
    public function run()
    {
        new Foo();
        Foo();
    }
}
"""

# Only a function import: the default table holds nothing for helper or Foo.
FUNCTION_ONLY = """\
<?php

namespace App;

use function Lib\\Fn\\helper;
use function Lib\\Fn\\Foo;

class K
{
    public function run()
    {
        new Foo();
        helper();
    }
}
"""

CALL_END = "to: {types: [probe.fn], on_miss: unresolved}"


def _tabled(entry: str, table: str) -> str:
    """The entry with ``table`` under its ``bind``."""
    return entry.replace("  bind:\n", f"  bind:\n    table: {table}\n")


def _call_reads(rules: str, table: str) -> str:
    """The rules with the call rule's end resolving through ``table``."""
    return rules.replace(
        CALL_END, f"to: {{types: [probe.fn], on_miss: unresolved, imports_table: {table}}}"
    )


def _map(root: Path, imports: str, rules: str, source: str) -> tuple[MapReport, Any]:
    pack = root / ".periplus" / "packs" / "probe@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [probe@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "probe.yaml").write_text(f"imports:\n{imports}{rules}")
    (root / "K.php").write_text(source)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    written = root / "map.json"
    return report, json.loads(written.read_text()) if written.exists() else None


def _edges(document: Any) -> list[tuple[str, str, str]]:
    return sorted((e["kind"], e["from"], e["to"]) for e in document["edges"])


def test_one_short_name_in_two_tables_resolves_by_the_table_each_end_names(
    tmp_path: Path,
) -> None:
    """Two entries for one declaration type: the class import of Foo stays in the default table,
    the function import of Foo goes to the table function. new Foo() reads the default table and
    Foo() reads the table function, so each lands on its own import."""
    imports = TYPES_ENTRY + _tabled(ALL_ENTRY, "function")
    report, document = _map(tmp_path, imports, _call_reads(RULES, "function"), BOTH)
    assert report.problems == (), report.problems
    assert report.not_executed == (), report.not_executed
    assert _edges(document) == [
        ("calls", "probe.class::App\\K", "probe.fn::Lib\\Fn\\Foo"),
        ("makes", "probe.class::App\\K", "probe.class::Lib\\Str\\Foo"),
    ]


def test_an_end_naming_no_table_reads_only_the_default_table(tmp_path: Path) -> None:
    """The function imports bind into the table function alone. Neither end names a table, so
    neither sees them: helper() and new Foo() take the file's namespace."""
    imports = TYPES_ENTRY + _tabled(ALL_ENTRY, "function")
    report, document = _map(tmp_path, imports, RULES, FUNCTION_ONLY)
    assert report.problems == (), report.problems
    assert report.not_executed == (), report.not_executed
    assert _edges(document) == [
        ("calls", "probe.class::App\\K", "probe.fn::App\\helper"),
        ("makes", "probe.class::App\\K", "probe.class::App\\Foo"),
    ]


def test_an_end_naming_a_table_no_entry_binds_into_is_refused_at_load(tmp_path: Path) -> None:
    """The call's end names the table nowhere, and no imports entry binds into it: the rule is
    refused before any file is read, with exit 26 and a message naming the table."""
    imports = TYPES_ENTRY + _tabled(ALL_ENTRY, "function")
    report, document = _map(tmp_path, imports, _call_reads(RULES, "nowhere"), BOTH)
    assert document is None
    assert [p.code for p in report.problems] == [ExitCode.RULE_NOT_EXECUTABLE], report.problems
    message = report.problems[0].message
    assert message.startswith("probe/rules/probe.yaml: the rule call cannot be executed: "), message
    assert "imports_table" in message and "nowhere" in message, message


def test_entries_naming_no_table_share_the_default_table_as_before(tmp_path: Path) -> None:
    """Without any table key both entries bind into the one default table, the last import of a
    name winning: new Foo() and Foo() both land on the function import, as before named tables."""
    report, document = _map(tmp_path, TYPES_ENTRY + ALL_ENTRY, RULES, BOTH)
    assert report.problems == (), report.problems
    assert report.not_executed == (), report.not_executed
    assert _edges(document) == [
        ("calls", "probe.class::App\\K", "probe.fn::Lib\\Fn\\Foo"),
        ("makes", "probe.class::App\\K", "probe.class::Lib\\Fn\\Foo"),
    ]


def test_the_default_entry_alone_maps_as_before(tmp_path: Path) -> None:
    """The type-only entry alone binds the class import; the function import binds nothing, so
    Foo() resolves through the class import's binding, as before named tables."""
    report, document = _map(tmp_path, TYPES_ENTRY, RULES, BOTH)
    assert report.problems == (), report.problems
    assert report.not_executed == (), report.not_executed
    assert _edges(document) == [
        ("calls", "probe.class::App\\K", "probe.fn::Lib\\Str\\Foo"),
        ("makes", "probe.class::App\\K", "probe.class::Lib\\Str\\Foo"),
    ]


CALL_MATCH = "match: {reference: function_call_expression, name_child: function, filetype: php}"


def _template_call(end: str) -> str:
    """The rules with the call rule's end a template of the called name, its other keys ``end``."""
    where = "where: [{name_matches: {child: function, pattern: '(?<n>\\w+)'}}]"
    return RULES.replace(CALL_MATCH, CALL_MATCH[:-1] + f", {where}}}").replace(
        CALL_END, f"to: {{template: '{{n}}', types: [probe.fn], on_miss: unresolved, {end}}}"
    )


def test_an_ends_own_resolve_reads_the_table_it_names(tmp_path: Path) -> None:
    """The call end is a template, so only its own resolve reads a table. bound_first_segment
    finds helper in the table function and lands on the import, not on App\\helper."""
    imports = TYPES_ENTRY + _tabled(ALL_ENTRY, "function")
    end = "imports_table: function, resolve: [bound_first_segment, {prefix_with: namespace}]"
    report, document = _map(tmp_path, imports, _template_call(end), FUNCTION_ONLY)
    assert report.problems == (), report.problems
    assert report.not_executed == (), report.not_executed
    assert ("calls", "probe.class::App\\K", "probe.fn::Lib\\Fn\\helper") in _edges(document)


def test_a_template_end_with_a_table_and_no_steps_is_refused(tmp_path: Path) -> None:
    """A template end reads no import table but in its own resolve and fallback; without them the
    key would do nothing, so the rule is refused at load with exit 26."""
    imports = TYPES_ENTRY + _tabled(ALL_ENTRY, "function")
    report, document = _map(tmp_path, imports, _template_call("imports_table: function"), BOTH)
    assert document is None
    assert [p.code for p in report.problems] == [ExitCode.RULE_NOT_EXECUTABLE], report.problems
    message = report.problems[0].message
    assert message.startswith("probe/rules/probe.yaml: the rule call cannot be executed: "), message
    assert "imports_table" in message, message


def _kept(pattern: str = "(?i)function") -> str:
    """The function table's entry, binding only a clause whose use_kind fits ``pattern``."""
    return (
        _tabled(ALL_ENTRY, "function").replace("{alias: alias}", "{alias: alias, use_kind: type}")
        + f"    keep_when_field_matches: {{fact: use_kind, pattern: '{pattern}'}}\n"
        + "    from_first_clause: [use_kind]\n"
    )


def _source(uses: str, body: str) -> str:
    body = f"class K\n{{\n    function run() {{ {body} }}\n}}\n"
    return f"<?php\n\nnamespace App;\n\n{uses}\n\n{body}"


def _refusal(tmp_path: Path, entry: str) -> str:
    report, document = _map(tmp_path, TYPES_ENTRY + entry, _call_reads(RULES, "function"), BOTH)
    assert document is None
    assert {p.code for p in report.problems} == {ExitCode.RULE_NOT_EXECUTABLE}, report.problems
    return report.problems[0].message


def test_an_entry_binds_only_the_clauses_whose_field_matches(tmp_path: Path) -> None:
    """The function table takes a function import, whole, in a group and on a member of a mixed
    group, and neither a class import nor a constant's: those names take the namespace."""
    uses = (
        "use Lib\\A; use const Lib\\B; use FUNCTION Lib\\c; use function Lib\\{d, e as f};\n"
        "use Lib\\{function g, const H, I};"
    )
    source = _source(uses, "A(); B(); c(); d(); f(); g(); H(); I();")
    report, document = _map(
        tmp_path, TYPES_ENTRY + _kept(), _call_reads(RULES, "function"), source
    )
    assert report.problems == (), report.problems
    assert [to for _, _, to in _edges(document)] == [
        *(f"probe.fn::App\\{n}" for n in "ABHI"),
        *(f"probe.fn::Lib\\{n}" for n in "cdeg"),
    ]


def test_a_fact_the_first_clause_states_holds_for_the_later_clauses(tmp_path: Path) -> None:
    """use function Lib\\a, Lib\\b; writes its kind once, on the first clause: both names bind as
    functions and neither as a class. A group's member states its own kind alone."""
    types = TYPES_ENTRY + "    from_first_clause: [use_kind]\n"
    source = _source(
        "use function Lib\\a, Lib\\b; use Lib\\{function g, I};", "b(); I(); new b(); new I();"
    )
    report, document = _map(tmp_path, types + _kept(), _call_reads(RULES, "function"), source)
    assert report.problems == (), report.problems
    assert [to for _, _, to in _edges(document)] == [
        *("probe.fn::App\\I", "probe.fn::Lib\\b"),
        *("probe.class::App\\b", "probe.class::Lib\\I"),
    ]


def test_a_kept_field_of_no_declared_fact_is_refused_at_load(tmp_path: Path) -> None:
    message = _refusal(tmp_path, _kept().replace("fact: use_kind", "fact: kind"))
    assert message.endswith(
        "the bind of the imports entry for namespace_use_declaration in probe/rules/probe.yaml "
        "names the fact kind under keep_when_field_matches, which its facts do not declare"
    ), message


def test_a_kept_fields_pattern_that_does_not_compile_is_refused_at_load(tmp_path: Path) -> None:
    message = _refusal(tmp_path, _kept("("))
    assert "keep_when_field_matches: the expression ( does not compile" in message, message


def test_a_first_clause_fact_no_condition_reads_is_refused_at_load(tmp_path: Path) -> None:
    message = _refusal(tmp_path, _kept().replace("[use_kind]", "[alias]"))
    assert message.endswith(
        "names the fact alias under from_first_clause, which neither skip_when_field_set nor "
        "keep_when_field_matches reads"
    ), message
