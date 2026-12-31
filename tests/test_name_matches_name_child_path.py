"""A name_matches condition written as a pattern alone tests the rule's name_child; a declaration
rule whose name_child is a path is refused with that cause and the form that names its child."""

from __future__ import annotations

from typing import Any

from periplus.engine import packload


def _declaration(name_child: object, name_matches: object) -> packload.Rule:
    item: dict[str, Any] = {
        "rule": "returns",
        "reads": "file",
        "in": ["code"],
        "match": {
            "declaration": "return_statement",
            "name_child": name_child,
            "filetype": "go",
            "where": [{"name_matches": name_matches}],
        },
        "id": {
            "from": ["go_file", "declared_name"],
            "template": "{go_file}:{line}|{declared_name}",
        },
        "emits": [{"node": {"type": "own.return"}}],
        "confidence": "declared",
    }
    return packload._read_rule("own", item)


def test_a_pattern_alone_beside_a_name_child_path_names_the_true_cause() -> None:
    rule = _declaration(["expression_list"], "(?<var>[A-Za-z_]\\w*)")
    assert not rule.supported
    assert rule.reason == (
        "a name_matches condition written as a pattern alone tests a name_child of one field or "
        "node type, and this name_child is a path; write it as {child, pattern}"
    ), rule.reason


def test_the_child_and_pattern_form_beside_a_name_child_path_is_read() -> None:
    rule = _declaration(
        ["expression_list"], {"child": "expression_list", "pattern": "(?<var>[A-Za-z_]\\w*)"}
    )
    assert rule.supported, rule.reason
