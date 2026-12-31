"""php_basic's reference rules on a planted project: plain and static calls, the PHP internal
functions it leaves out, and a rutter that narrows php_basic's source."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from test_demo_a_support import NO_HOLDER

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

UTIL = """\
<?php

namespace App\\Lib;

function helper()
{
}

class Util
{
    public static function make()
    {
        helper();
    }
}
"""

# Every call sits past line 256, where tree-sitter 0.26.0 once lost its reference to a point.
PADDING = "".join(f"// padding line {i}\n" for i in range(1, 281))
MAIN = (
    "<?php\n\n"
    + PADDING
    + """\
namespace App;

use App\\Lib\\Util;
use App\\Lib as L;
use function App\\Lib\\helper as h;

local();

function local()
{
}

function caller($obj)
{
    local();
    L\\helper();
    \\App\\Lib\\helper();
    Util::make();
    \\Drupal::service('x');
    missing();
    strlen('x');
    h();
    isset($x);
    empty($y);
    $obj->m();
    $f = function () {
        local();
    };
}

class Main
{
    public function run()
    {
        local();
        $this->other();
        self::other();
        static::other();
        Util::make();
        Util::absent();
    }

    public function other()
    {
    }
}
"""
)

F, M = "php.function::", "php.method::"
CALLER, RUN = F + "App\\caller", M + "App\\Main::run"
MAKE = M + "App\\Lib\\Util::make"


def _plant(root: Path, settings: str = "  - php_basic@0.5.2\n") -> list[str]:
    (root / ".periplus").mkdir(exist_ok=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks:\n" + settings)
    (root / "src" / "App").mkdir(parents=True, exist_ok=True)
    (root / "src" / "Lib").mkdir(parents=True, exist_ok=True)
    (root / "src" / "Lib" / "Util.php").write_text(UTIL)
    (root / "src" / "App" / "Main.php").write_text(MAIN)
    return MAIN.splitlines()


def _map(root: Path, name: str = "map.json") -> tuple[dict[str, Any], MapReport]:
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path(name),
    )
    assert report.problems == () and report.not_executed == (), report
    assert report.map_path is not None
    return json.loads(Path(report.map_path).read_text()), report


def _at(lines: list[str], pattern: str) -> list[int]:
    found = [n for n, text in enumerate(lines, 1) if re.fullmatch(pattern, text)]
    assert found, pattern
    return found


def _calls(document: dict[str, Any], kind: str = "calls") -> dict[tuple[str, str], list[int]]:
    return {
        (e["from"], e["to"]): sorted(loc["line"] for loc in e["locations"])
        for e in document["edges"]
        if e["kind"] == kind
    }


def test_plain_and_static_calls_give_a_calls_edge_by_exact_value(tmp_path: Path) -> None:
    """Through an alias, a full name, a used class and a use function alias, h(); a miss ends at
    an unresolved node that keeps what was searched for; an unqualified miss ends at the global
    name; self::, static:: and $this-> end at the enclosing class's method."""
    lines = _plant(tmp_path)
    document, _ = _map(tmp_path)
    closure, method = _at(lines, r"        local\(\);")
    expected = {  # (from, to): (lines, searched_for when unresolved)
        (CALLER, F + "App\\local"): (_at(lines, r"    local\(\);") + [closure], None),
        (CALLER, F + "App\\Lib\\helper"): (
            _at(lines, r"    L\\helper\(\);")
            + _at(lines, r"    \\App\\Lib\\helper\(\);")
            + _at(lines, r"    h\(\);"),
            None,
        ),
        (CALLER, MAKE): (_at(lines, r"    Util::make\(\);"), None),
        (CALLER, M + "Drupal::service"): (
            _at(lines, r"    \\Drupal::service\('x'\);"),
            "Drupal::service",
        ),
        (CALLER, F + "missing"): (_at(lines, r"    missing\(\);"), "missing"),
        (CALLER, F + "strlen"): (_at(lines, r"    strlen\('x'\);"), "strlen"),
        (RUN, F + "App\\local"): ([method], None),
        (RUN, M + "App\\Main::other"): (
            _at(lines, r"        \$this->other\(\);")
            + _at(lines, r"        self::other\(\);")
            + _at(lines, r"        static::other\(\);"),
            None,
        ),
        (RUN, MAKE): (_at(lines, r"        Util::make\(\);"), None),
        (RUN, M + "App\\Lib\\Util::absent"): (
            _at(lines, r"        Util::absent\(\);"),
            "App\\Lib\\Util::absent",
        ),
        (MAKE, F + "App\\Lib\\helper"): (
            [n for n, text in enumerate(UTIL.splitlines(), 1) if text == "        helper();"],
            None,
        ),
    }
    assert min(n for ls, _ in expected.values() for n in ls if n > 20) > 256
    assert _calls(document) == {k: sorted(ls) for k, (ls, _) in expected.items()}
    for edge in (e for e in document["edges"] if e["kind"] == "calls"):
        static = "::" in edge["to"].split("::", 1)[1]
        function_rules = {"calls_function", "calls_qualified_function"}
        rules = {"calls_static_method"} if static else function_rules
        confidence, count = "declared", 1
        if edge["to"] == M + "App\\Main::other":
            rules, confidence, count = {"calls_self_method", "calls_this_method"}, "inferred", 2
        if edge["to"] == F + "App\\Lib\\helper" and edge["from"] == CALLER:
            count = 2
        assert len(edge["provenance"]) == count, edge
        for provenance in edge["provenance"]:
            assert provenance["rule"] in rules, edge
            assert (provenance["confidence"], provenance["pack"]) == (confidence, "php_basic"), edge
    nodes = {n["id"]: n for n in document["nodes"]}
    for (_, end), (_, searched) in expected.items():
        if searched is None:
            assert nodes[end]["state"] == "mapped", nodes[end]
        elif searched == "strlen":
            assert nodes[end]["state"] == "boundary", nodes[end]
        else:
            assert nodes[end]["state"] == "unresolved", nodes[end]
            # Util is the project's own class, and no class of the project declares absent().
            own = end == M + "App\\Lib\\Util::absent"
            kind = "php.undeclared_method" if own else end.split("::")[0]
            assert nodes[end]["type"] == kind, nodes[end]
            assert nodes[end]["unresolved_detail"]["searched_for"] == searched, nodes[end]


def test_language_constructs_and_object_calls_give_no_edge_and_a_call_outside_is_skipped(
    tmp_path: Path,
) -> None:
    """isset and empty are skip_names; strlen, a builtin, is a boundary node; a call on an object
    other than $this gives nothing;
    a call outside any function is listed as skipped with its reason, and self:: and static:: are
    not."""
    lines = _plant(tmp_path)
    document, report = _map(tmp_path)
    calls = [e for e in document["edges"] if e["kind"] == "calls"]
    constructs = _at(lines, r"    isset\(\$x\);") + _at(lines, r"    empty\(\$y\);")
    objects = _at(lines, r"    \$obj->m\(\);")
    for edge in calls:
        assert not {loc["line"] for loc in edge["locations"]} & set(constructs + objects), edge
    names = {n["id"].rsplit("\\", 1)[-1] for n in document["nodes"]}
    assert not names & {"isset", "empty"}, names
    assert sorted(report.skipped) == sorted(
        [
            (
                "src/App/Main.php",
                _at(lines, r"local\(\);")[0],
                "calls_function",
                NO_HOLDER,
            ),
        ]
    )


def test_a_rutter_can_narrow_php_basics_source_and_read_an_extra_folder_by_its_own_rule(
    tmp_path: Path,
) -> None:
    """The rule reads src and extra; the declaration rules read only src, so the call in extra
    is skipped and gets no phantom source node. The rule writes its end as to: {type: ...}."""
    lines = _plant(tmp_path)
    plain, _ = _map(tmp_path, "plain.json")
    pack = tmp_path / ".periplus" / "packs" / "calls@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (tmp_path / "extra").mkdir()
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - calls@0.0.1\n"
    )
    (pack / "pack.yaml").write_text(
        "pack: calls\nversion: 0.0.1\ndepends: [php_basic]\nfolders:\n  code: ./src/**\n"
        "  extra: ./extra/**\n  source: ./src/**\n"
    )
    (pack / "rules" / "calls.yaml").write_text(
        "edge_kinds:\n- kind: calls_planted\n  from: [php.function, php.method]\n"
        "  to: [php.function, php.method]\nrules:\n- rule: call_function\n  reads: file\n"
        "  in: [code, extra]\n  match: {reference: function_call_expression, name_child: function,"
        " filetype: php, skip_names: [isset, empty],"
        " where: [{name_matches: {child: function, pattern: '[^\\W\\d]\\w*'}}]}\n"
        "  emits:\n  - edge:\n      kind: calls_planted\n      from: enclosing_declaration\n"
        "      to: {type: php.function, fallback: [as_written], on_miss: unresolved,"
        " on_miss_name: fallback, imports_table: function}\n  confidence: declared\n"
    )
    (tmp_path / "extra" / "Side.php").write_text("<?php\n\nfunction side()\n{\n    local();\n}\n")
    document, report = _map(tmp_path, "planted.json")
    want = {
        (e["from"], e["to"]): sorted(loc["line"] for loc in e["locations"])
        for e in plain["edges"]
        if e["kind"] == "calls"
        and [p["rule"] for p in e["provenance"]] == ["calls_function"]
    }
    # h() shares its edge with the two qualified calls, which calls_qualified_function reads.
    want[(CALLER, F + "App\\Lib\\helper")] = _at(lines, r"    h\(\);")
    assert _calls(document, "calls_planted") == want
    nodes = {n["id"]: n for n in document["nodes"]}
    assert nodes["php.function::missing"]["type"] == "php.function"
    assert not [n for n in nodes if n.endswith("::side")], "phantom source"
    assert all("extra/" not in place["file"] for e in document["edges"] for place in e["locations"])
    assert ("extra/Side.php", 5, "call_function") in {(s[0], s[1], s[2]) for s in report.skipped}


BUILTINS = """\
<?php

namespace App;

function own()
{
}

function caller($text, $list)
{
    $data = json_decode($text);
    $n = count($list);
    $len = strlen($text);
    $has = in_array('x', $list);
    own();
}
"""


def test_functions_php_reports_as_internal_are_boundary_nodes_beside_a_declared_one(
    tmp_path: Path,
) -> None:
    (tmp_path / ".periplus").mkdir()
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - php_basic@0.5.2\n"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "Main.php").write_text(BUILTINS)
    document, report = _map(tmp_path)
    own_call = BUILTINS.splitlines().index("    own();") + 1
    functions = {n["id"]: n["state"] for n in document["nodes"] if n["type"] == "php.function"}
    builtins = {F + name: "boundary" for name in ("json_decode", "count", "strlen", "in_array")}
    own = {F + "App\\caller": "mapped", F + "App\\own": "mapped"}
    assert functions == own | builtins
    assert _calls(document)[(F + "App\\caller", F + "App\\own")] == [own_call]
    assert not [row for row in report.skipped if row[2] == "calls_function"], report.skipped


GROUPED = """\
<?php
namespace App;
use App\\Lib\\{Util, Other as O, function helper, const LIMIT};
use function App\\Lib\\{h2, h3};
class User extends Util {
  public function run() {
    Util::make();
    O::go();
    helper::x();
    LIMIT::y();
    h2::z();
  }
}
"""

GROUPED_LIB = """\
<?php
namespace App\\Lib;
class Util { public static function make() {} }
class Other { public static function go() {} }
"""


def test_a_grouped_use_binds_each_class_member_and_no_function_or_const(tmp_path: Path) -> None:
    """use A\\{B, C as D, function f, const X}; binds B and D under the prefix, so B::m() and
    D::m() and extends B resolve to them; a function or const member, and a grouped use function,
    bind no class name, so f::m() stays in the file's namespace."""
    (tmp_path / ".periplus").mkdir()
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - php_basic@0.5.2\n"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "User.php").write_text(GROUPED)
    (tmp_path / "src" / "Lib.php").write_text(GROUPED_LIB)
    document, _ = _map(tmp_path)
    lines = GROUPED.splitlines()
    run = "php.method::App\\User::run"
    assert _calls(document) == {
        (run, "php.method::App\\Lib\\Util::make"): _at(lines, r"\s*Util::make\(\);"),
        (run, "php.method::App\\Lib\\Other::go"): _at(lines, r"\s*O::go\(\);"),
        (run, "php.method::App\\helper::x"): _at(lines, r"\s*helper::x\(\);"),
        (run, "php.method::App\\LIMIT::y"): _at(lines, r"\s*LIMIT::y\(\);"),
        (run, "php.method::App\\h2::z"): _at(lines, r"\s*h2::z\(\);"),
    }
    inherits = {(e["from"], e["to"]) for e in document["edges"] if e["kind"] == "inherits"}
    assert inherits == {("php.type::App\\User", "php.type::App\\Lib\\Util")}
