"""A call to a function the language itself gives ends at a boundary node, in PHP and in scripts."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant


def test_a_call_to_a_php_builtin_ends_at_its_boundary_node(tmp_path: Path) -> None:
    plant(tmp_path, {
        "src/a.php": "<?php\nnamespace App;\nuse function Aws\\serialize;\n"
        "function trim($x) { return $x; }\n"
        "function run($s) {\n  strlen($s);\n  \\strtolower($s);\n  trim($s);\n"
        "  absent($s);\n  serialize($s);\n}\n",
    })
    pin(tmp_path, "php_basic@0.5.2")
    document = mapped(tmp_path)
    ends = {t for _, f, t in edges(document, "calls")}
    states = {t: nodes(document)[t]["state"] for t in ends}
    assert states == {
        "php.function::strlen": "boundary",
        "php.function::strtolower": "boundary",
        "php.function::App\\trim": "mapped",
        "php.function::absent": "unresolved",
        "php.function::Aws\\serialize": "unresolved",
    }


def test_a_call_to_a_script_global_ends_at_its_boundary_node(tmp_path: Path) -> None:
    plant(tmp_path, {
        "js/a.js": "function fetch(u) {}\nfunction run() {\n  fetch('/a');\n"
        "  setTimeout(run, 5);\n  absent();\n}\n",
    })
    pin(tmp_path, "js_basic@0.0.4")
    document = mapped(tmp_path)
    ends = {t for _, f, t in edges(document, "js_calls")}
    states = {t: nodes(document)[t]["state"] for t in ends}
    assert states == {
        "js.function::js/a.js:fetch": "mapped",
        "js.function::setTimeout": "boundary",
        "js.function::absent": "unresolved",
    }
