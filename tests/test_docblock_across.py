"""``match.docblock_across`` lists the tree node types that may stand between a declaration and its
docblock, each alone or with a pattern the sibling's text must fit. Without it, the docblock is the
comment right before the declaration. With it, the walk back passes the siblings it lists, and the
docblock is the first sibling it does not pass, when that is a comment. One walk serves an
annotation rule and a declaration rule's docblock source alike.

The pack is an invented one on the PHP grammar. Every name here is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_annotation_each import MANIFEST, TYPES, _entries, _home  # noqa: F401
from test_demo_a_support import map_project, pin, plant, rutter

from periplus.engine import packload


def annotation_rule(name: str, across: str = "") -> str:
    more = f", docblock_across: {across}" if across else ""
    return f"""\
- rule: {name}
  reads: file
  in: [source]
  match: {{annotation: Thing, filetype: php, where: [{{applies_to: class_declaration}}]{more}}}
  id: {{from: {{annotation_key: id}}}}
  emits: [{{node: {{type: acme.entry}}}}]
  confidence: declared
"""


def docblock_rule(name: str, across: str = "") -> str:
    more = f"\n    docblock_across: {across}" if across else ""
    return f"""\
- rule: {name}
  reads: file
  in: [source]
  match:
    declaration: class_declaration
    name_child: name
    filetype: php{more}
  id:
    from: [declared_name, {{docblock: '@Thing\\(id = "(?<thing>\\w+)"'}}]
    template: '{{declared_name}}|{{thing}}'
  emits: [{{node: {{type: acme.entry}}}}]
  confidence: declared
"""


NOTE = """\
<?php

namespace Acme;

/**
 * @Thing(id = "noted")
 */
// A note.
#[Marker]
class Noted {}
"""

ABOVE = """\
<?php

/**
 * @Thing(id = "above")
 */

namespace Acme;

use Acme\\Other;

class Above {}
"""

OWN = """\
<?php

/**
 * @Thing(id = "file")
 */

namespace Acme;

/**
 * @Thing(id = "own")
 */
class Own {}
"""

FAR = """\
<?php

namespace Acme;

/**
 * @Thing(id = "far")
 */
/**
 * Words only.
 */
class Far {}
"""

BEHIND = """\
<?php

namespace Acme;

/**
 * @Thing(id = "behind")
 */
function helper() {}

class Behind {}
"""

SOURCES = {
    "src/Noted.php": NOTE,
    "src/Above.php": ABOVE,
    "src/Own.php": OWN,
    "src/Far.php": FAR,
    "src/Behind.php": BEHIND,
}


def project(root: Path, rules: str) -> None:
    rutter(root, "acme", MANIFEST, {"types.yaml": TYPES, "each.yaml": f"rules:\n{rules}"})
    pin(root, "acme@0.0.1")
    plant(root, SOURCES)


def _mapped(root: Path) -> dict[str, Any]:
    report, document = map_project(root)
    assert report.problems == () and report.not_executed == (), report
    return document


def test_without_the_key_only_the_comment_right_before_is_read(tmp_path: Path) -> None:
    project(tmp_path, annotation_rule("plain") + docblock_rule("plain_source"))
    document = _mapped(tmp_path)
    # The attribute sits inside the declaration, so the note alone stands in the way.
    assert _entries(document, "plain") == {"acme.entry::own": 10}
    assert _entries(document, "plain_source") == {"acme.entry::Own|own": 12}


ACROSS = "[{type: comment, pattern: '^//'}, namespace_definition, namespace_use_declaration]"


def test_the_walk_passes_the_listed_siblings_and_stops_at_the_first_comment_it_does_not_pass(
    tmp_path: Path,
) -> None:
    across = ACROSS
    project(tmp_path, annotation_rule("across", across) + docblock_rule("across_source", across))
    document = _mapped(tmp_path)
    # Own's docblock is nearer than the file's; Far's is the words-only one, which the pattern
    # does not pass; a function stands before Behind's.
    assert _entries(document, "across") == {
        "acme.entry::noted": 6,
        "acme.entry::above": 4,
        "acme.entry::own": 10,
    }
    assert _entries(document, "across_source") == {
        "acme.entry::Noted|noted": 10,
        "acme.entry::Above|above": 11,
        "acme.entry::Own|own": 12,
    }


def test_a_comment_stops_the_walk_unless_an_entry_passes_it(tmp_path: Path) -> None:
    rules = annotation_rule("namespace_only", "[namespace_definition]")
    rules += annotation_rule("every_comment", "[comment, namespace_definition]")
    project(tmp_path, rules)
    document = _mapped(tmp_path)
    # The note stands before Noted's docblock; Above's import stands before the namespace.
    assert _entries(document, "namespace_only") == {"acme.entry::own": 10}
    # Every comment passed, the walk reaches no docblock.
    assert _entries(document, "every_comment") == {}


def _refused(root: Path, rules: str) -> list[str]:
    project(root, rules)
    report, document = map_project(root)
    assert document == {}
    return [problem.message for problem in report.problems]


@pytest.mark.parametrize(
    ("rules", "reason"),
    [
        (
            annotation_rule("unknown", "[comment, nothing_here]"),
            "match.docblock_across names nothing_here, no node type of the php grammar",
        ),
        (
            annotation_rule("unknown_entry", "[{type: nothing_here, pattern: x}]"),
            "match.docblock_across names nothing_here, no node type of the php grammar",
        ),
        (
            docblock_rule("no_source", "[comment]").replace(
                "    from: [declared_name, {docblock: '@Thing\\(id = \"(?<thing>\\w+)\"'}]\n"
                "    template: '{declared_name}|{thing}'\n",
                "    from: declared_name\n",
            ),
            "match.docblock_across needs a docblock source of the id",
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


@pytest.mark.parametrize(
    "across", ["comment", [], [""], [3], [{"type": "comment"}], [{"type": "", "pattern": "x"}]]
)
def test_a_value_that_is_not_a_list_of_node_types_is_refused_by_the_loader_and_the_schema(
    tmp_path: Path, across: object
) -> None:
    item = {
        "rule": "r",
        "reads": "file",
        "in": ["source"],
        "match": {
            "annotation": "Thing",
            "filetype": "php",
            "where": [{"applies_to": "class_declaration"}],
            "docblock_across": across,
        },
        "id": {"from": {"annotation_key": "id"}},
        "emits": [{"node": {"type": "acme.entry"}}],
        "confidence": "declared",
    }
    rule = packload._read_rule("p", item)
    assert (rule.supported, rule.reason) == (
        False,
        "match.docblock_across is a list of tree node types, each alone or as {type, pattern}",
    )
    rutter(tmp_path, "acme", MANIFEST, {"types.yaml": TYPES, "each.yaml": "rules: []\n"})
    plant(
        tmp_path,
        {".periplus/packs/acme@0.0.1/rules/bad.yaml": json.dumps({"rules": [item]})},
    )
    pin(tmp_path, "acme@0.0.1")
    report, _ = map_project(tmp_path)
    assert [p.message.split(": ", 1)[0] for p in report.problems] == [
        "acme/rules/bad.yaml $.rules[0].match.docblock_across"
        + ("" if isinstance(across, (str, list)) and len(across) != 1 else "[0]")
    ]


FUNCTION_RULE = """\
- rule: helper_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: declared_name}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
"""


@pytest.mark.parametrize(
    ("rules", "name", "listed"),
    [
        (
            annotation_rule("past_function", "[function_definition, comment]") + FUNCTION_RULE,
            "past_function",
            "function_definition",
        ),
        (docblock_rule("past_own", "[class_declaration]"), "past_own", "class_declaration"),
    ],
    ids=["another_rule", "own_rule"],
)
def test_an_entry_a_declaration_rule_matches_is_refused(
    tmp_path: Path, rules: str, name: str, listed: str
) -> None:
    # Passing a declaration, the walk would read that declaration's docblock as this one's.
    assert _refused(tmp_path, rules) == [
        f"acme/rules/each.yaml: the rule {name} cannot be executed: match.docblock_across lists "
        f"{listed}, a node type a declaration rule of php files matches; the walk back would pass "
        "that declaration and read its docblock"
    ]
