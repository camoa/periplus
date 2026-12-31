"""The climb a within condition reads stops at the match's nearest holder, so two within conditions
that name only holder types, with none in common, can never both hold: the rule is refused at load.
A declaration id that names enclosing_method inside a function that a method holds lists a row."""

from __future__ import annotations

from pathlib import Path

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

RULES = r"""node_types:
- {name: own.inner, id_namespace: own.inner}
rules:
- rule: inner_in_method
  reads: file
  in: [python_source]
  match:
    declaration: function_definition
    name_child: name
    body_child: body
    filetype: python
    where: [{within: [function_definition]}, {within: [class_definition]}]
  id:
    from: [enclosing_type, enclosing_method, declared_name]
    template: '{enclosing_type}.{enclosing_method}.{declared_name}'
  emits: [{node: {type: own.inner}}]
  confidence: declared
- rule: inner_by_method
  reads: file
  in: [python_source]
  match:
    declaration: function_definition
    name_child: name
    body_child: body
    filetype: python
    where: [{within: [function_definition]}]
  id: {from: [enclosing_method, declared_name], template: 'm.{enclosing_method}.{declared_name}'}
  emits: [{node: {type: own.inner}}]
  confidence: declared
"""

SOURCE = """\
class Cart:
    def total(self):
        def helper():
            return 1
        return helper()
"""


def _map(root: Path, rules: str = RULES) -> MapReport:
    pack = root / ".periplus" / "packs" / "own@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [python_basic@0.1.3, own@0.0.1]\n"
    )
    (pack / "pack.yaml").write_text(
        "pack: own\nversion: 0.0.1\ndepends: [python_basic]\nfolders:\n  python_source: ./**\n"
        "files:\n  extends: python_basic\n"
    )
    (pack / "rules" / "own.yaml").write_text(rules)
    (root / "shop").mkdir()
    (root / "shop" / "cart.py").write_text(SOURCE)
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def test_two_within_conditions_of_holder_types_with_none_shared_are_refused(
    tmp_path: Path,
) -> None:
    report = _map(tmp_path)
    assert [(p.code, p.message) for p in report.problems] == [
        (
            26,
            "own/rules/own.yaml: the rule inner_in_method cannot be executed: the within "
            "conditions name only holder types, function_definition and class_definition, with "
            "none in common, and the climb from a match stops at its nearest holder, so no match "
            "passes both",
        )
    ], report.problems


def test_an_id_naming_enclosing_method_inside_a_held_function_lists_a_row(
    tmp_path: Path,
) -> None:
    by_method = RULES.index("- rule: inner_by_method")
    report = _map(tmp_path, RULES[: RULES.index("- rule: inner_in_method")] + RULES[by_method:])
    assert report.problems == (), report.problems
    assert [row for row in report.skipped if row[2] == "inner_by_method"] == [
        (
            "shop/cart.py",
            3,
            "inner_by_method",
            "the id source enclosing_method is absent: no member of shop.cart.Cart.total holds it",
        )
    ], report.skipped
