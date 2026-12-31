"""php_basic's calls on self, static and parent, its unqualified function calls inside a
namespace, and its @var names written with a backslash inside and none in front."""

import json
from pathlib import Path
from typing import Any

from test_demo_a_support import not_written

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

M, F = "php.method::", "php.function::"

BASE = """<?php
namespace App;

class Base extends \\Vendor\\Outside {
    public function hello() {
    }

    public static function make() {
    }
}
"""

CHILD = """<?php
namespace App;

class Child extends Base {
    public function hello() {
        parent::hello();
        self::helper();
        static::make();
        self::absent();
        parent::__construct();
        self::$name();
    }

    private static function helper() {
    }
}
"""

ALONE = """<?php
namespace App;

class Alone {
    public function run() {
        parent::run();
    }
}
"""


def _map(root: Path, files: dict[str, str]) -> tuple[dict[str, Any], MapReport]:
    settings = root / ".periplus" / "settings.yml"
    settings.parent.mkdir(parents=True)
    settings.write_text("periplus_version: 0\npacks: [php_basic@0.5.2]\n")
    for name, text in files.items():
        path = root / "src" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report
    return json.loads((root / "map.json").read_text()), report


def _calls(document: dict[str, Any]) -> dict[tuple[str, str], tuple[list[int], str, str]]:
    return {
        (e["from"], e["to"]): (
            sorted(loc["line"] for loc in e["locations"]),
            e["provenance"][0]["rule"],
            e["provenance"][0]["confidence"],
        )
        for e in document["edges"]
        if e["kind"] == "calls"
    }


def _state(document: dict[str, Any], node_id: str) -> str:
    (node,) = [n for n in document["nodes"] if n["id"] == node_id]
    return str(node["state"])


def test_self_static_and_parent_calls_end_at_the_class_or_ancestor_method(tmp_path: Path) -> None:
    """self and static look on the enclosing class, then its ancestors; parent on the parent, then
    its ancestors; a method no mapped class declares is unresolved under the class the walk
    started from; a variable name keeps only its runtime site; no scope row is skipped."""
    document, report = _map(tmp_path, {"Base.php": BASE, "Child.php": CHILD, "Alone.php": ALONE})
    hello = M + "App\\Child::hello"
    self_rule, parent_rule = "calls_self_method", "calls_parent_method"
    assert _calls(document) == {
        (hello, M + "App\\Base::hello"): ([6], parent_rule, "inferred"),
        (hello, M + "App\\Child::helper"): ([7], self_rule, "inferred"),
        (hello, M + "App\\Base::make"): ([8], self_rule, "inferred"),
        (hello, M + "App\\Child::absent"): ([9], self_rule, "inferred"),
        (hello, M + "App\\Base::__construct"): ([10], parent_rule, "inferred"),
    }
    assert _state(document, M + "App\\Child::absent") == "unresolved"
    assert _state(document, M + "App\\Base::__construct") == "unresolved"
    sites = {n["id"] for n in document["nodes"] if n["type"] == "php.call_site"}
    assert "php.call_site::App\\Alone::run::parent::run" in sites
    assert not [r for r in report.skipped if r[2] == "calls_static_method"], report.skipped


def test_a_parent_call_to_a_class_outside_the_map_stays_unresolved_under_the_parent(
    tmp_path: Path,
) -> None:
    opening = "public function hello() {\n"
    child = BASE.replace(opening, opening + "        parent::boot();\n")
    document, _ = _map(tmp_path, {"Base.php": child})
    assert _calls(document) == {
        (M + "App\\Base::hello", M + "Vendor\\Outside::boot"): (
            [6],
            "calls_parent_method",
            "inferred",
        ),
    }
    assert _state(document, M + "Vendor\\Outside::boot") == "unresolved"


FUNCTIONS = """<?php
namespace App;

function local() {
}

function caller() {
    local();
    t('x');
    both();
}
"""

GLOBAL = """<?php

function both() {
}
"""

NAMESPACED_BOTH = """<?php
namespace App;

function both() {
}
"""


def test_an_unqualified_call_tries_the_namespaced_name_first_and_the_global_one_second(
    tmp_path: Path,
) -> None:
    """A function outside the map is unresolved under its global name. When both a global and a
    namespaced function of one name are mapped, the call ends at the namespaced one, as in PHP."""
    document, _ = _map(
        tmp_path,
        {"App/f.php": FUNCTIONS, "global.php": GLOBAL, "App/both.php": NAMESPACED_BOTH},
    )
    caller = F + "App\\caller"
    assert _calls(document) == {
        (caller, F + "App\\local"): ([8], "calls_function", "declared"),
        (caller, F + "t"): ([9], "calls_function", "declared"),
        (caller, F + "App\\both"): ([10], "calls_function", "declared"),
    }
    assert _state(document, F + "t") == "unresolved"
    assert not [n for n in document["nodes"] if n["id"] == F + "App\\t"]


HOLDER = """<?php
namespace App;

use Ext\\Kit;

class Holder {
    /** @var Lib\\Mailer */
    protected $mailer;

    /** @var Other\\Thing */
    protected $thing;

    /** @var Lib\\Gone */
    protected $gone;

    /** @var Kit\\Tool */
    protected $tool;

    public function run() {
        $this->mailer->send();
        $this->thing->go();
        $this->gone->stop();
        $this->tool->make();
    }

    /** @var App\\Deep */
    protected $deep;
}
"""

MAILER = "<?php\nnamespace Lib;\n\nclass Mailer {\n    public function send() {\n    }\n}\n"
THING = "<?php\nnamespace App\\Other;\n\nclass Thing {\n    public function go() {\n    }\n}\n"


def test_a_var_name_with_a_backslash_inside_and_none_in_front_types_nothing(
    tmp_path: Path,
) -> None:
    """PHP reads @var Lib\\Mailer in the file's namespace, and code often means the full name: the
    text does not say which class it is, so the property gets no type and its call no edge. The
    call keeps its site."""
    document, _ = _map(
        tmp_path, {"App/Holder.php": HOLDER, "Lib/Mailer.php": MAILER, "Other/Thing.php": THING}
    )
    assert _calls(document) == {}
    assert not [e for e in document["edges"] if e["kind"] == "property_typed_as"]
    site = "php.call_site::App\\Holder::run::$this->"
    assert {n["id"] for n in document["nodes"] if n["type"] == "php.call_site"} == {
        site + call for call in ("mailer->send", "thing->go", "gone->stop", "tool->make")
    }


NOT_A_NAME = """<?php
namespace App;

class Page {
    public function run($fn, $arr) {
        $fn();
        f()();
        $arr['k']();
    }
}

function plain($fn) {
    $fn();
}
"""


def test_a_function_callee_that_is_not_a_written_name_lists_a_skipped_row(tmp_path: Path) -> None:
    """Each call keeps a mark: the row, or inside a class method the runtime site of $fn()."""
    document, report = _map(tmp_path, {"Page.php": NOT_A_NAME})
    rows = [(r[1], r[2], r[3]) for r in report.skipped if r[2] == "calls_function_not_a_name"]
    callees = ((7, "f()"), (8, "$arr['k']"), (13, "$fn"))
    assert rows == [
        (line, "calls_function_not_a_name", not_written("function", text)) for line, text in callees
    ]
    sites = [n["id"] for n in document["nodes"] if n["type"] == "php.call_site"]
    assert sites == ["php.call_site::App\\Page::run::$fn"]


def test_a_written_interface_and_trait_no_file_declares_take_the_type_the_clause_names(
    tmp_path: Path,
) -> None:
    """implements names an interface and a use in a class body a trait; neither end is given the
    first type of its kind by name."""
    text = (
        "<?php\nnamespace App;\n\nclass Thing implements \\Vendor\\Gone {\n"
        "    use \\Vendor\\Mixed;\n}\n"
    )
    document, _ = _map(tmp_path, {"Thing.php": text})
    types = {n["id"]: n["type"] for n in document["nodes"]}
    assert types["php.type::Vendor\\Gone"] == "php.interface"
    assert types["php.type::Vendor\\Mixed"] == "php.trait"


def test_a_static_call_ends_at_the_class_of_the_line_that_declares_the_method(
    tmp_path: Path,
) -> None:
    document, _ = _map(
        tmp_path,
        {
            "Base.php": "<?php\nnamespace App;\nabstract class Base extends \\Lib\\Root {\n"
            "  use Makes;\n  public static function many() {}\n"
            "  private static function hidden() {}\n}\n",
            "Makes.php": "<?php\nnamespace App;\ntrait Makes {\n"
            "  public static function one() {}\n}\n",
            "Child.php": "<?php\nnamespace App;\nclass Child extends Base {\n"
            "  public static function own() {}\n}\n",
            "Use.php": "<?php\nnamespace App\\Sub;\nuse App\\Child as C;\nclass User {\n"
            "  function go() {\n    C::many();\n    C::one();\n    C::own();\n    C::other();\n"
            "    C::hidden();\n    \\Lib\\Tool::run();\n  }\n}\n"
            "function plain() {\n  \\App\\Child::many();\n}\n",
        },
    )
    types = {n["id"]: n["type"] for n in document["nodes"] if n["state"] == "unresolved"}
    assert _calls(document) == {
        (M + "App\\Sub\\User::go", M + "App\\Base::many"): ([6], "calls_static_method", "declared"),
        (M + "App\\Sub\\User::go", M + "App\\Makes::one"): ([7], "calls_static_method", "declared"),
        (M + "App\\Sub\\User::go", M + "App\\Child::own"): ([8], "calls_static_method", "declared"),
        (M + "App\\Sub\\User::go", M + "App\\Child::other"): (
            [9],
            "calls_static_method",
            "declared",
        ),
        (M + "App\\Sub\\User::go", M + "App\\Base::hidden"): (
            [10],
            "calls_static_method",
            "declared",
        ),
        (M + "App\\Sub\\User::go", M + "Lib\\Tool::run"): ([11], "calls_static_method", "declared"),
        ("php.function::App\\Sub\\plain", M + "App\\Base::many"): (
            [15],
            "calls_static_method",
            "declared",
        ),
    }
    assert types == {
        M + "App\\Child::other": "php.undeclared_method",
        M + "Lib\\Tool::run": "php.method",
        "php.type::Lib\\Tool": "php.class_like",
        "php.type::Lib\\Root": "php.class_like",
    }


def test_a_static_call_elsewhere_does_not_change_where_this_and_self_end(tmp_path: Path) -> None:
    """The code writes Child::m() and Child::gone() too: a name so written is no declaration."""
    files = {
        "Base.php": "<?php\nnamespace App;\nclass Base extends \\Lib\\Root {\n"
        "  public static function m() {}\n}\n",
        "Child.php": "<?php\nnamespace App;\nclass Child extends Base {\n  function go() {\n"
        "    $this->m();\n    self::m();\n    $this->gone();\n    self::gone();\n  }\n}\n",
    }
    without, _ = _map(tmp_path / "a", files)
    files["Use.php"] = (
        "<?php\nnamespace App;\nfunction plain() {\n  Child::m();\n  Child::gone();\n}\n"
    )
    document, _ = _map(tmp_path / "b", files)
    go = M + "App\\Child::go"
    calls = {key: value for key, value in _calls(document).items() if key[0] == go}
    assert calls == _calls(without)
    assert set(calls) == {
        (go, M + "App\\Base::m"),
        (go, M + "Lib\\Root::gone"),
        (go, M + "App\\Child::gone"),
    }
