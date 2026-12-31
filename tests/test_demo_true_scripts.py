"""Drupal scripts: a behavior is its script's own, and a shared function needs a written library."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

M = "web/modules/custom/shop"
T = "web/themes/custom/skin"
INFO = "name: X\ntype: {}\ncore_version_requirement: ^10\n"


def test_two_scripts_that_assign_one_behavior_name_are_two_behaviors(tmp_path: Path) -> None:
    pin(tmp_path, "drupal_basic@0.6.2", "drupal_js_basic@0.3.1")
    plant(
        tmp_path,
        {
            f"{M}/shop.info.yml": INFO.format("module"),
            f"{T}/skin.info.yml": INFO.format("theme"),
            f"{M}/js/form.js": "Drupal.behaviors.eval = {\n  attach() {},\n};\n"
            "Drupal.behaviors.lone = { attach() {} };\n",
            f"{T}/js/form.js": "Drupal.behaviors.eval = {\n"
            "  attach() { Drupal.behaviors.lone.attach(); },\n};\n"
            "function again() { Drupal.behaviors.eval.attach(); }\n",
            f"{T}/js/other.js": "function twice() { Drupal.behaviors.eval.attach(); }\n",
        },
    )
    document = mapped(tmp_path)
    behavior = "drupal.js_behavior::"
    assert edges(document, "behavior_in_module") | edges(document, "behavior_in_theme") == {
        ("behavior_in_module", f"{behavior}{M}/js/form.js:eval", "drupal.module::shop"),
        ("behavior_in_module", f"{behavior}{M}/js/form.js:lone", "drupal.module::shop"),
        ("behavior_in_theme", f"{behavior}{T}/js/form.js:eval", "drupal.theme::skin"),
    }
    theirs, ours = f"{behavior}{T}/js/form.js:eval", f"{behavior}{M}/js/form.js:lone"
    assert edges(document, "attaches_behavior") == {("attaches_behavior", theirs, ours)}
    assert edges(document, "js_calls") == {
        ("js_calls", theirs, ours),
        ("js_calls", f"js.function::{T}/js/form.js:again", theirs),
        ("js_calls", f"js.function::{T}/js/other.js:twice", f"{behavior}eval"),
    }
    assert nodes(document)[f"{behavior}eval"]["state"] == "unresolved"


def test_a_function_of_another_script_is_joined_by_a_library_that_lists_both(
    tmp_path: Path,
) -> None:
    pin(tmp_path, "drupal_basic@0.6.2", "drupal_js_basic@0.3.1")
    plant(
        tmp_path,
        {
            f"{M}/shop.info.yml": INFO.format("module"),
            f"{M}/shop.libraries.yml": "page:\n  js:\n    js/a.js: {}\n    js/b.js: {}\n"
            "  dependencies:\n    - shop/base\n"
            "base:\n  js:\n    js/base.js: {}\n",
            f"{M}/js/a.js": "function run() { sleep(1); age(); lost(); }\n",
            f"{M}/js/b.js": "const sleep = (ms) => ms;\n(function () { function lost() {} })();\n",
            f"{M}/js/base.js": "function age() {}\n",
            f"{M}/js/c.js": "function lost() {}\nfunction go() { sleep(2); }\n",
        },
    )
    document = mapped(tmp_path)
    run = f"js.function::{M}/js/a.js:run"
    assert edges(document, "js_calls") == {
        ("js_calls", run, f"js.function::{M}/js/b.js:sleep"),
        ("js_calls", run, f"js.function::{M}/js/base.js:age"),
        ("js_calls", run, "js.function::lost"),
        ("js_calls", f"js.function::{M}/js/c.js:go", "js.function::sleep"),
    }
