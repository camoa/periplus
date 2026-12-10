"""An annotation rule whose ``match.annotation`` is ``'*'`` fires once for each annotation at the
top level of the docblock, whatever its name, at the annotation's own line, and its templates name
that name as written, ``annotation``. An annotation rule's id may wrap the value its key reads in a
template, which names that value ``value``. ``annotation_key`` may name a position, a whole
number, as ``attribute_argument`` does: the top-level entry there, written without a key.

The pack is an invented one on the PHP grammar, so it is also the proof that a third-party pack
reads every annotation of a docblock with no engine change. Every name here is invented.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_annotation_each import MANIFEST, TYPES, _entries, _home, _refused  # noqa: F401
from test_demo_a_support import map_project, pin, plant, rutter


def any_rule(
    name: str,
    key: str = "id",
    template: str = "{enclosing_type}|{annotation}|{value}",
    annotation: str = "'*'",
) -> str:
    """A node rule over each top-level annotation, its id the template around the key's value."""
    return f"""\
- rule: {name}
  reads: file
  in: [source]
  match: {{annotation: {annotation}, filetype: php, where: [{{applies_to: class_declaration}}]}}
  id: {{from: {{annotation_key: '{key}'}}, template: '{template}'}}
  emits: [{{node: {{type: acme.entry}}}}]
  confidence: declared
"""


CRATE = """\
<?php

namespace Acme;

/**
 * Some words, and "@Quoted(id = "q")" in them.
 *
 * @Other(id = "a", label = @Label("x"))
 * @Box(
 *   deep = {"a" = {"b" = {"c" = {"d" = {"e" = {"f" = {"g" = "h"}}}}}}},
 *   inner = {
 * @Nested(id = "n")
 *   },
 *   id = "crate"
 * )
 * @Plain("bare", id = "keyed")
 * @Empty()
 *   @Indented(id = "i")
 * @\\Acme\\Full(id = "full")
 * @Tag("t1")
 */
class Crate {}

/**
 * @Box(id = "loose")
 */
function loose() {}
"""


def project(root: Path, rules: str, sources: dict[str, str] | None = None) -> None:
    rutter(root, "acme", MANIFEST, {"types.yaml": TYPES, "each.yaml": f"rules:\n{rules}"})
    pin(root, "acme@0.0.1")
    plant(root, sources or {"src/Crate.php": CRATE})


def _mapped(root: Path) -> tuple[Any, dict[str, Any]]:
    report, document = map_project(root)
    assert report.problems == () and report.not_executed == (), report
    return report, document


def test_each_top_level_annotation_whatever_its_name_fires_at_its_own_line(
    tmp_path: Path,
) -> None:
    project(tmp_path, any_rule("site"))
    report, document = _mapped(tmp_path)
    # Not one nested in a body at any depth, not one in quoted text, not one on a function.
    assert _entries(document, "site") == {
        "acme.entry::Acme\\Crate|Other|a": 8,
        "acme.entry::Acme\\Crate|Box|crate": 9,
        "acme.entry::Acme\\Crate|Plain|keyed": 16,
        "acme.entry::Acme\\Crate|Indented|i": 18,
        "acme.entry::Acme\\Crate|\\Acme\\Full|full": 19,
    }
    # An annotation that holds no id key is not this rule's: no row.
    assert [row for row in report.skipped if row[2] == "site"] == []


def test_a_position_reads_the_entry_written_there_without_a_key(tmp_path: Path) -> None:
    project(tmp_path, any_rule("first", "0"))
    report, document = _mapped(tmp_path)
    assert _entries(document, "first") == {
        "acme.entry::Acme\\Crate|Plain|bare": 16,
        "acme.entry::Acme\\Crate|Tag|t1": 20,
    }
    assert [row for row in report.skipped if row[2] == "first"] == []


UNREAD = """\
<?php

namespace Acme;

/**
 * @Box(id = SOME_CONSTANT)
 * @Tag(id = "t")
 * @todo(later)
 */
class Unread {}
"""


def test_a_value_not_read_makes_nothing_and_lists_nothing_and_the_next_still_fires(
    tmp_path: Path,
) -> None:
    project(tmp_path, any_rule("site") + any_rule("first", "0"), {"src/Unread.php": UNREAD})
    report, document = _mapped(tmp_path)
    assert _entries(document, "site") == {"acme.entry::Acme\\Unread|Tag|t": 7}
    assert _entries(document, "first") == {}
    assert [row for row in report.skipped if row[2] in ("site", "first")] == []


def test_a_fixed_name_keeps_its_reading_and_takes_a_template_and_a_position(
    tmp_path: Path,
) -> None:
    rules = any_rule("named", template="{enclosing_type}|{value}", annotation="Plain")
    rules += any_rule("named_first", "0", "{value}", annotation="Tag")
    rules += any_rule("missing", "1", "{value}", annotation="Tag")
    project(tmp_path, rules)
    report, document = _mapped(tmp_path)
    assert _entries(document, "named") == {"acme.entry::Acme\\Crate|keyed": 16}
    assert _entries(document, "named_first") == {"acme.entry::t1": 20}
    # A rule of one name still lists the key its annotation lacks.
    assert [row for row in report.skipped if row[2] == "missing"] == [
        ("src/Crate.php", 20, "missing", "key 1 is missing")
    ]


def test_each_with_any_name_fills_the_name_beside_the_entry(tmp_path: Path) -> None:
    rule = """\
- rule: deep
  reads: file
  in: [source]
  match:
    annotation: '*'
    each: 'deep.*'
    filetype: php
    where: [{applies_to: class_declaration}]
  id: {template: '{annotation}|{key}'}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
"""
    source = '<?php\nnamespace Acme;\n/**\n * @Box(deep = {"k" = "v"})\n */\nclass B {}\n'
    project(tmp_path, rule, {"src/B.php": source})
    _, document = _mapped(tmp_path)
    assert _entries(document, "deep") == {"acme.entry::Box|k": 4}


def test_the_map_is_byte_identical_from_run_to_run(tmp_path: Path) -> None:
    project(tmp_path, any_rule("site") + any_rule("first", "0"))
    map_project(tmp_path)
    first = (tmp_path / "map.json").read_bytes()
    map_project(tmp_path)
    assert (tmp_path / "map.json").read_bytes() == first


_NAMES = (
    "a template or normalize step of an annotation rule names {}, which is not value, "
    "enclosing_type, line, or annotation with annotation: '*'"
)


@pytest.mark.parametrize(
    ("rules", "reason"),
    [
        (
            any_rule("fixed_name", annotation="Plain"),
            _NAMES.format("annotation"),
        ),
        (
            any_rule("unknown", template="{enclosing_type}|{owner}"),
            _NAMES.format("owner"),
        ),
        (
            any_rule("empty", template=""),
            "the id template of an annotation rule is empty",
        ),
        (
            any_rule("both").replace(
                "  match: {annotation: '*', ",
                "  match: {annotation: '*', each: 'parts.*', ",
            ),
            "with match.each, the id of an annotation rule is from one annotation_key or a "
            "template, not both",
        ),
    ],
)
def test_a_wrong_use_is_refused_before_any_file_is_read(
    tmp_path: Path, rules: str, reason: str
) -> None:
    name = rules.split("\n", 1)[0].removeprefix("- rule: ")
    assert _refused(tmp_path, rules) == [
        f"acme/rules/each.yaml: the rule {name} cannot be executed: {reason}"
    ]
