"""A rutter's ``grammar`` block may name the grammar in full: the ``distribution`` the engine checks
the pinned version of, the ``module`` it imports and the ``function`` of it that gives the
language. Each defaults to the pattern built from ``language``: ``<provider>-<language>``,
``tree_sitter_<language>``, and ``language_<language>`` then ``language``. The three are part of
the pin, so two packs that combine a grammar block must agree on them once the defaults are
applied.

The packs are invented ones on the installed PHP and Go grammars, under a made-up language name.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_b_support import clean_map, map_site, plant

from periplus.errors import ExitCode

NAMED = """\
  distribution: tree-sitter-php
  module: tree_sitter_php
  function: language_php
"""


def _pin(language: str = "acme_script", names: str = NAMED, version: str = "0.24.1") -> str:
    return f"""\
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: {language}
  grammar_version: "{version}"
{names}"""


def _owner(pin: str) -> str:
    return f"""\
pack: acme_script
version: 0.0.1
depends: []
{pin}folders:
  source: ./src/**
files:
  types:
    acme: {{endings: [php], reader: tree}}
identity:
  qualified_name: {{parts: [namespace, declared_name], separator: "\\\\"}}
  namespace: {{declaration: namespace_definition, name_child: name}}
  written_names: [name, qualified_name, namespace_name]
"""


OWNER_RULES = """\
node_types:
- {name: acme.class, id_namespace: acme.class}
rules:
- rule: class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, filetype: acme}
  id: {from: qualified_name}
  emits: [{node: {type: acme.class}}]
  confidence: declared
"""

SOURCE = "<?php\nnamespace Shop;\n\nclass Cart {}\n"


def _more(pin: str) -> str:
    return f"""\
pack: acme_more
version: 0.0.1
depends: [acme_script]
{pin}files:
  extends: acme_script
  types:
    acme: {{endings: [php], reader: tree}}
identity:
  comment: comment
"""


def _plant(root: Path, owner: str, more: str | None = None) -> None:
    pins = "  - acme_script@0.0.1\n" + ("  - acme_more@0.0.1\n" if more else "")
    files = {
        ".periplus/settings.yml": f"periplus_version: 0\npacks:\n{pins}",
        ".periplus/packs/acme_script@0.0.1/pack.yaml": owner,
        ".periplus/packs/acme_script@0.0.1/rules/classes.yaml": OWNER_RULES,
        "src/shop/Cart.php": SOURCE,
    }
    if more:
        files[".periplus/packs/acme_more@0.0.1/pack.yaml"] = more
    plant(root, files)


def _messages(root: Path) -> list[str]:
    report, _ = map_site(root)
    return sorted(problem.message for problem in report.problems)


def test_a_grammar_named_in_full_parses_under_another_language_name(tmp_path: Path) -> None:
    """The made-up language has no distribution or module of its own name; the named ones parse."""
    _plant(tmp_path, _owner(_pin()))
    _, document = clean_map(tmp_path)
    assert "acme.class::Shop\\Cart" in {node["id"] for node in document["nodes"]}


def test_a_module_that_cannot_be_imported_is_a_grammar_mismatch_naming_it(
    tmp_path: Path,
) -> None:
    names = NAMED.replace("module: tree_sitter_php", "module: tree_sitter_acme_nonesuch")
    _plant(tmp_path, _owner(_pin(names=names)))
    report, _ = map_site(tmp_path)
    mismatches = [p for p in report.problems if p.code == ExitCode.GRAMMAR_MISMATCH]
    assert int(ExitCode.GRAMMAR_MISMATCH) == 28
    assert mismatches, report.problems
    assert any("tree_sitter_acme_nonesuch" in p.message for p in mismatches), mismatches


def test_the_distribution_named_is_the_one_whose_version_is_checked(tmp_path: Path) -> None:
    """The Go grammar is installed at 0.25.0, not at the 0.24.1 the pin names."""
    names = NAMED.replace("tree-sitter-php", "tree-sitter-go")
    _plant(tmp_path, _owner(_pin(names=names)))
    report, _ = map_site(tmp_path)
    assert [
        (p.code, p.detail.get("distribution"), p.detail.get("found"))
        for p in report.problems
        if p.code == ExitCode.GRAMMAR_MISMATCH
    ] == [(ExitCode.GRAMMAR_MISMATCH, "tree-sitter-go", "0.25.0")]


@pytest.mark.parametrize(
    ("key", "before", "after"),
    [
        ("distribution", "tree-sitter-php", "tree-sitter-go"),
        ("module", "tree_sitter_php", "tree_sitter_go"),
        ("function", "language_php", "language_php_only"),
    ],
)
def test_two_packs_that_name_the_grammar_differently_clash(
    tmp_path: Path, key: str, before: str, after: str
) -> None:
    changed = NAMED.replace(f"{key}: {before}", f"{key}: {after}")
    _plant(tmp_path, _owner(_pin()), _more(_pin(names=changed)))
    messages = _messages(tmp_path)
    assert (
        f"acme_more/pack.yaml: grammar.{key} is {after}, and acme_script/pack.yaml, which also "
        f"declares the grammar for acme, sets it to {before}; a rutter may add a grammar key or a "
        "list entry to the rutters it shares a file type with, not change a value one of them sets"
    ) in messages, messages


def test_a_name_left_out_is_compared_as_its_default(tmp_path: Path) -> None:
    """The owner leaves the names out, so its distribution is tree-sitter-php by default; a
    dependent naming another one clashes with it."""
    changed = NAMED.replace("tree-sitter-php", "tree-sitter-go")
    _plant(tmp_path, _owner(_pin("php", names="")), _more(_pin("php", names=changed)))
    messages = _messages(tmp_path)
    clashes = [m for m in messages if m.startswith("acme_more/pack.yaml: grammar.distribution is")]
    assert len(clashes) == 1, messages
    assert "tree-sitter-go" in clashes[0] and "acme_script" in clashes[0], clashes


@pytest.mark.parametrize(("owner_names", "more_names"), [("", NAMED), (NAMED, "")])
def test_a_pack_that_writes_the_defaults_agrees_with_one_that_leaves_them_out(
    tmp_path: Path, owner_names: str, more_names: str
) -> None:
    _plant(tmp_path, _owner(_pin("php", owner_names)), _more(_pin("php", more_names)))
    assert _messages(tmp_path) == []


def test_the_defaults_written_out_give_the_same_map_as_today(tmp_path: Path) -> None:
    written = []
    for names in ("", NAMED):
        root = tmp_path / ("named" if names else "default")
        _plant(root, _owner(_pin("php", names)))
        clean_map(root)
        written.append((root / "map.json").read_bytes())
    assert written[0] == written[1]


GO_OWNER = """\
pack: acme_script
version: 0.0.1
depends: []
{pin}folders:
  source: ./src/**
files:
  types:
    acme:
      endings: [go]
      reader: tree
      path_values:
        pkg: {{pattern: '^(?<file>.+)$', template: 'acme/{{file}}'}}
identity:
  qualified_name: {{parts: [namespace, declared_name], separator: "."}}
  namespace: {{path_value: pkg}}
  written_names: [identifier]
"""

GO_RULES = """\
node_types:
- {name: acme.func, id_namespace: acme.func}
rules:
- rule: func
  reads: file
  in: [source]
  match: {declaration: function_declaration, name_child: name, filetype: acme}
  id: {from: declared_name}
  emits: [{node: {type: acme.func}}]
  confidence: declared
"""


def test_one_language_name_on_two_grammars_gets_each_its_own_parser(tmp_path: Path) -> None:
    """A parser is kept per module and function: a second project that gives the same language
    name to the Go grammar parses Go, not with the PHP parser the first one loaded."""
    _plant(tmp_path / "php", _owner(_pin()))
    _, document = clean_map(tmp_path / "php")
    assert "acme.class::Shop\\Cart" in {node["id"] for node in document["nodes"]}
    go = "  distribution: tree-sitter-go\n  module: tree_sitter_go\n  function: language\n"
    plant(
        tmp_path / "go",
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks:\n  - acme_script@0.0.1\n",
            ".periplus/packs/acme_script@0.0.1/pack.yaml": GO_OWNER.format(
                pin=_pin(names=go, version="0.25.0")
            ),
            ".periplus/packs/acme_script@0.0.1/rules/funcs.yaml": GO_RULES,
            "src/shop/shop.go": "package shop\n\nfunc Total() {}\n",
        },
    )
    _, document = clean_map(tmp_path / "go")
    assert "acme.func::Total" in {node["id"] for node in document["nodes"]}


def test_a_grammar_named_in_full_without_a_tree_file_type_raises_nothing_of_its_names(
    tmp_path: Path,
) -> None:
    """The three names are pin keys, so a pack that pins the grammar and reads no file as a tree
    is not told they are accepted and not executed."""
    side = f"pack: acme_side\nversion: 0.0.1\ndepends: []\n{_pin()}"
    _plant(tmp_path, _owner(_pin()))
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks:\n"
            "  - acme_script@0.0.1\n  - acme_side@0.0.1\n",
            ".periplus/packs/acme_side@0.0.1/pack.yaml": side,
        },
    )
    assert _messages(tmp_path) == []
