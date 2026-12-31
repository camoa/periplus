"""The gaps skill: its runnable commands and its shipped gap-read program."""

from __future__ import annotations

import json
import re
import runpy
from pathlib import Path
from typing import Any

import pytest
from _skills import ROOT, _section

SKILL = ROOT / "src" / "periplus" / "skills" / "periplus-gaps" / "SKILL.md"
GAP_READ = SKILL.parent / "scripts" / "gap_read.py"


def _run_gap_read(map_file: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the shipped gap-read program in-process on `map_file`; return what it printed."""
    capsys.readouterr()
    runpy.run_path(str(GAP_READ), run_name="gap_read")["main"]([str(map_file)])
    return capsys.readouterr().out


def _fields(line: str) -> list[str]:
    return re.split(r"\s{2,}", line.strip())


def _count(line: str) -> int | None:
    last = line.split()[-1:] or [""]
    return int(last[0]) if last[0].isdigit() else None


def _node(
    node_id: str,
    node_type: str,
    state: str = "mapped",
    rule: str = "function",
    pack: str = "python_text",
    file: str | None = "shop/a.py",
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "id": node_id,
        "locations": [{"file": file, "line": 1}] if file else [],
        "provenance": [{"confidence": "declared", "pack": pack, "rule": rule, "sets": ["id"]}],
        "state": state,
        "type": node_type,
    }
    if state == "unresolved":
        node["unresolved_detail"] = {
            "found": "no mapped node of this name",
            "rule": f"{pack}/{rule}",
            "searched_for": node_id.split("::")[1],
            "types_tried": [node_type],
        }
    return node


def _edge(
    src: str,
    dst: str,
    kind: str = "imports",
    confidence: str = "declared",
    file: str = "shop/a.py",
    line: int = 2,
) -> dict[str, Any]:
    return {
        "from": src,
        "to": dst,
        "kind": kind,
        "locations": [{"file": file, "line": line}],
        "occurrences": 1,
        "provenance": [{"confidence": confidence, "pack": "python_text", "rule": "call"}],
    }


def _write_map(
    path: Path,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]] | None = None,
    hierarchy: list[dict[str, Any]] | None = None,
    packs: list[str] | None = None,
) -> Path:
    edges = edges or []
    by_state: dict[str, int] = {}
    for n in nodes:
        by_state[n["state"]] = by_state.get(n["state"], 0) + 1
    document = {
        "counts": {"edges": len(edges), "nodes": len(nodes), "nodes_by_state": by_state},
        "edges": edges,
        "generated_by": "periplus 0.4.1",
        "nodes": nodes,
        "packs": [{"pack": p, "version": "0.1.0"} for p in packs or ["python_text"]],
        "periplus_map_version": 0,
        "roots": ["."],
        "settings": ".periplus/settings.yml",
        "type_hierarchy": hierarchy
        or [{"parent": None, "type": t} for t in sorted({n["type"] for n in nodes})],
    }
    path.write_text(json.dumps(document, indent=1, sort_keys=True))
    return path


def _state_lines(resolution: list[str]) -> dict[str, int]:
    counted: dict[str, int] = {}
    for line in resolution:
        word = line.split()[0].lower() if line.split() else ""
        if (
            word in ("referenced", "unresolved", "inferred", "mentioned")
            and _count(line) is not None
        ):
            counted[word] = _count(line) or 0
    return counted


def _first_party_lines(resolution: list[str]) -> list[tuple[int, int]]:
    found = [re.search(r"first-party\s+(\d+)\s+outside\s+(\d+)", x) for x in resolution]
    return [(int(m.group(1)), int(m.group(2))) for m in found if m]


@pytest.mark.criterion(id="c2")
def test_resolution_gaps_count_each_state_with_a_first_party_split_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = [_node(f"python.module::m{i}", "python.module", rule="module") for i in range(2)]
    nodes.append(_node("python.module::m2", "python.module", rule="module", file=None))
    nodes += [
        _node(f"python.module::ref{i}", "python.module", "referenced", "import_first", file=None)
        for i in range(3)
    ]
    nodes += [
        _node(f"python.function::un{i}", "python.function", "unresolved", "call", file=None)
        for i in range(2)
    ]
    edges = [
        _edge("python.module::m0", "python.function::un0", "calls", "inferred"),
        _edge("python.module::m0", "python.function::un1", "calls", "inferred"),
        _edge("python.module::m1", "python.function::un0", "calls", "inferred"),
        _edge("python.module::m1", "python.module::ref0", "imports", "inferred"),
        _edge("python.module::m2", "python.function::un1", "calls", "inferred"),
        _edge("python.module::m0", "python.module::m1", "imports", "declared"),
        _edge("python.module::m1", "python.module::m0", "imports", "mentioned"),
    ]
    map_file = _write_map(tmp_path / "map.json", nodes, edges)
    out = _run_gap_read(map_file, capsys)
    resolution = _section(out, "Resolution gaps")
    assert _state_lines(resolution) == {
        "referenced": 3,
        "unresolved": 2,
        "inferred": 5,
        "mentioned": 1,
    }, out
    splits = _first_party_lines(resolution)
    assert len(splits) == 4, resolution
    by_state = dict(zip(_state_lines(resolution), splits, strict=True))
    assert by_state["referenced"] == (0, 3), resolution
    assert by_state["unresolved"] == (0, 2), resolution
    assert by_state["inferred"] == (4, 1), resolution
    assert by_state["mentioned"] == (1, 0), resolution


@pytest.mark.criterion(id="c2")
def test_detail_gaps_group_nodes_by_rule_and_the_discriminator_for_that_rule_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = [
        _node(f"drupal.config::eca.model_{i}", "drupal.config", rule="any_config_file")
        for i in range(3)
    ]
    nodes.append(_node("drupal.config::system.site", "drupal.config", rule="any_config_file"))
    nodes += [
        _node("php.class::Drupal\\mymod\\One", "php.class", rule="class_decl"),
        _node("php.class::Drupal\\mymod\\Two", "php.class", rule="class_decl"),
        _node("php.class::Drupal\\other\\Three", "php.class", rule="class_decl"),
        _node("php.class::Loose", "php.class", rule="class_decl"),
    ]
    nodes += [_node(f"php.function::f{i}", "php.function", rule="function_decl") for i in range(2)]
    out = _run_gap_read(_write_map(tmp_path / "map.json", nodes), capsys)
    rows = [_fields(x) for x in _section(out, "Detail gaps")]
    triples = {
        tuple(r)
        for r in rows
        if len(r) == 3 and r[0] in ("any_config_file", "class_decl", "function_decl")
    }
    assert triples == {
        ("any_config_file", "eca", "3"),
        ("any_config_file", "system", "1"),
        ("class_decl", "mymod", "2"),
        ("class_decl", "other", "1"),
        ("class_decl", "none", "1"),
        ("function_decl", "-", "2"),
    }, rows


@pytest.mark.criterion(id="c2")
def test_detail_gaps_list_each_parent_type_with_present_children_and_none_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = [_node(f"generic.a::item{i}", "generic.a", rule="a_rule") for i in range(2)]
    hierarchy: list[dict[str, Any]] = [
        {"parent": None, "type": "generic.thing"},
        {"parent": "generic.thing", "type": "generic.a"},
        {"parent": "generic.thing", "type": "generic.b"},
        {"parent": None, "type": "generic.lonely"},
    ]
    map_file = _write_map(tmp_path / "map.json", nodes, hierarchy=hierarchy)
    out = _run_gap_read(map_file, capsys)
    rows = [_fields(x) for x in _section(out, "Detail gaps")]
    child_rows = {tuple(r) for r in rows if len(r) == 3 and r[0].startswith("generic.")}
    assert ("generic.thing", "generic.a", "2") in child_rows, rows
    assert ("generic.thing", "generic.b", "0") in child_rows, rows
    assert ("generic.lonely", "none", "0") in child_rows, rows


@pytest.mark.criterion(id="c2")
def test_detail_gaps_rank_referenced_modules_by_distinct_leaning_nodes_and_pack_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = [_node(f"php.class::m{i}", "php.class", rule="class_decl") for i in range(3)]
    nodes += [
        _node(f"drupal.module::{m}", "drupal.module", "referenced", "info", "drupal", None)
        for m in ("eca", "views", "alpha")
    ]
    nodes += [
        _node("php.type::Drupal\\token\\A", "php.type", "referenced", "use", "php", None),
        _node("php.type::Drupal\\token\\B", "php.type", "referenced", "use", "php", None),
    ]
    edges = [_edge(f"php.class::m{i}", "drupal.module::views") for i in range(3)]
    edges += [
        _edge("php.class::m0", "php.type::Drupal\\token\\A"),
        _edge("php.class::m0", "php.type::Drupal\\token\\B"),
        _edge("php.class::m1", "php.type::Drupal\\token\\A"),
        _edge("php.class::m0", "drupal.module::alpha"),
        _edge("php.class::m1", "drupal.module::alpha"),
        _edge("php.class::m0", "drupal.module::eca"),
    ]
    map_file = _write_map(
        tmp_path / "map.json",
        nodes,
        edges,
        packs=["python_text", "ecalike", "eca_first", "eca_second", "token", "views_ui"],
    )
    out = _run_gap_read(map_file, capsys)
    modules = [_fields(x) for x in _section(out, "Detail gaps") if "rutter:" in x]
    assert modules == [
        ["views", "3", "rutter: views_ui"],
        ["alpha", "2", "rutter: none"],
        ["token", "2", "rutter: token"],
        ["eca", "1", "rutter: eca_first"],
    ], modules


def test_detail_gaps_group_unresolved_nodes_by_type_then_the_lead_of_the_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    names = {
        "drupal.service": ("shop.mailer", "shop.loader", "pay.gate"),
        "drupal.hook": ("shop_item_alter", "pay_done", "pay_failed", "cron"),
        "drupal.event": ("Drupal\\pay\\Event\\Paid", "Acme\\Bus\\Sent"),
    }
    nodes = [
        _node(f"{t}::{n}", t, "unresolved", "ref", "drupal", None)
        for t, found in names.items()
        for n in found
    ]
    nodes.append(_node("drupal.service::shop.known", "drupal.service", "referenced", file=None))
    out = _run_gap_read(_write_map(tmp_path / "map.json", nodes), capsys)
    lines = [_fields(x) for x in _section(out, "Detail gaps") if x.startswith("unresolved  ")]
    assert lines == [
        ["unresolved", "drupal.event", "Acme", "1"],
        ["unresolved", "drupal.event", "pay", "1"],
        ["unresolved", "drupal.hook", "pay", "2"],
        ["unresolved", "drupal.hook", "cron", "1"],
        ["unresolved", "drupal.hook", "shop", "1"],
        ["unresolved", "drupal.service", "shop", "2"],
        ["unresolved", "drupal.service", "pay", "1"],
    ], lines


@pytest.mark.criterion(id="c3")
def test_site_faults_print_apart_with_file_and_line_and_never_as_rule_gaps_c3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def call(src: str, dst: str, file: str, line: int) -> dict[str, Any]:
        return _edge(src, dst, "calls", file=file, line=line)

    nodes = [
        _node("php.type::Foo", "php.type", rule="class", pack="php", file="src/Foo.php"),
        _node("php.method::Foo::have", "php.method", rule="method", pack="php", file="src/Foo.php"),
        _node("php.method::Foo::missing", "php.method", "referenced", "call", "php", None),
        _node("php.type::Child", "php.type", rule="class", pack="php", file="src/Child.php"),
        _node("php.type::Base", "php.type", "referenced", "extends", "php", None),
        _node("php.method::Child::inherited", "php.method", "referenced", "call", "php", None),
        _node("php.type::Sub", "php.type", rule="class", pack="php", file="src/Sub.php"),
        _node("php.type::Mid", "php.type", rule="class", pack="php", file="src/Mid.php"),
        _node("php.method::Mid::up", "php.method", rule="method", pack="php", file="src/Mid.php"),
        _node("php.method::Sub::up", "php.method", "referenced", "call", "php", None),
        _node(
            "drupal.module::mymod", "drupal.module", rule="info", pack="drupal", file="m.info.yml"
        ),
        _node(
            "drupal.library::mymod/gone", "drupal.library", "referenced", "attach", "drupal", None
        ),
        _node("drupal.library::far/lib", "drupal.library", "referenced", "attach", "drupal", None),
        _node("php.type::Drupal\\mymod\\Gone", "php.type", "referenced", "use", "php", None),
        _node("php.type::Drupal\\far\\Thing", "php.type", "referenced", "use", "php", None),
        _node("php.method::a_caller", "php.method", rule="method", pack="php", file="src/c.php"),
    ]
    edges = [
        _edge("php.type::Foo", "php.method::Foo::have", "contains"),
        _edge("php.type::Child", "php.type::Base", "inherits"),
        _edge("php.type::Sub", "php.type::Mid", "inherits"),
        _edge("php.type::Mid", "php.method::Mid::up", "contains"),
        call("php.method::a_caller", "php.method::Foo::missing", "src/c.php", 12),
        call("php.method::a_caller", "php.method::Foo::missing", "src/z.php", 40),
        call("php.method::a_caller", "php.method::Child::inherited", "src/c.php", 13),
        call("php.method::a_caller", "php.method::Sub::up", "src/c.php", 14),
        call("php.method::a_caller", "drupal.library::mymod/gone", "src/lib.php", 21),
        call("php.method::a_caller", "drupal.library::far/lib", "src/lib.php", 22),
        call("php.method::a_caller", "php.type::Drupal\\mymod\\Gone", "src/use.php", 31),
        call("php.method::a_caller", "php.type::Drupal\\far\\Thing", "src/use.php", 32),
    ]
    map_file = _write_map(tmp_path / "map.json", nodes, edges)
    out = _run_gap_read(map_file, capsys)
    faults = [_fields(x) for x in _section(out, "Site faults")]
    assert sorted(faults) == sorted(
        [
            ["php.method::Foo::missing", "src/c.php:12", "method no class defines"],
            ["drupal.library::mymod/gone", "src/lib.php:21", "library no libraries file defines"],
            ["php.type::Drupal\\mymod\\Gone", "src/use.php:31", "class no file holds"],
        ]
    ), faults
    detail = _section(out, "Detail gaps")
    modules = [_fields(x) for x in detail if "rutter:" in x]
    assert [m[:2] for m in modules] == [["far", "1"]], f"fault nodes counted as gaps: {detail}"
    for fault in faults:
        assert fault[0] not in "\n".join(detail), f"{fault[0]} listed as a missing rule: {detail}"


@pytest.mark.criterion(id="c5")
def test_unknown_boundaries_list_each_marked_node_with_file_line_and_rule_c5(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def marked(node_id: str, file: str | None, line: int) -> dict[str, Any]:
        node = _node(node_id, "php.call_site", rule="find_call_site", pack="php", file=file)
        node["locations"] = [{"file": file, "line": line}] if file else []
        node["attributes"] = {"resolution": "runtime"}
        node["provenance"].append(
            {
                "confidence": "declared",
                "pack": "php",
                "rule": "find_runtime_member_call",
                "sets": ["id", "resolution"],
            }
        )
        return node

    nodes = [
        marked("php.call_site::App\\Page::run::$this->$name", "src/Page.php", 17),
        marked("php.call_site::App\\Page::run::$fn", "src/Page.php", 23),
        marked("php.call_site::App\\Page::run::$far", None, 0),
        _node("php.call_site::App\\Page::run::$this->helper->go", "php.call_site", rule="x"),
        _node("php.method::App\\Page::gone", "php.method", "referenced", "call", "php", None),
        _node("php.method::App\\Page::lost", "php.method", "unresolved", "call", "php", None),
    ]
    map_file = _write_map(tmp_path / "map.json", nodes)
    out = _run_gap_read(map_file, capsys)
    unknown = _section(out, "Unknown boundaries")
    rows = sorted(_fields(x) for x in unknown if len(_fields(x)) == 3 and ":" in _fields(x)[1])
    assert rows == [
        ["php.call_site::App\\Page::run::$fn", "src/Page.php:23", "php.find_runtime_member_call"],
        [
            "php.call_site::App\\Page::run::$this->$name",
            "src/Page.php:17",
            "php.find_runtime_member_call",
        ],
    ], unknown
    assert 3 in {_count(x) for x in unknown}, f"no count line of 3: {unknown}"
    assert _first_party_lines(unknown) == [(2, 1)], f"first-party split: {unknown}"
    listed = "\n".join(unknown)
    for other in ("App\\Page::gone", "App\\Page::lost", "run::$this->helper->go"):
        assert other not in listed, f"{other} listed as an unknown boundary: {unknown}"
    assert _state_lines(_section(out, "Resolution gaps")).get("referenced") == 1, out


def _plain_map(tmp_path: Path) -> Path:
    """Class-likes of an invented stack, so no stack name in the program can make the test pass."""

    def cls(name: str, file: str, node_type: str = "lang.class") -> dict[str, Any]:
        return _node(f"lang.type::{name}", node_type, rule="class", pack="lang", file=file)

    def outside(name: str, node_type: str, state: str) -> dict[str, Any]:
        return _node(f"lang.type::{name}", node_type, state, "class", "lang", None)

    nodes = [
        outside("Out\\Base", "lang.class_like", "declared"),
        outside("Out\\Iface", "lang.interface", "referenced"),
        outside("Out\\Attr", "lang.class", "referenced"),
        cls("App\\Mid", "app/Mid.x"),
        cls("App\\A", "app/A.x"),
        cls("App\\B", "app/B.x"),
        cls("App\\C", "app/C.x"),
        cls("App\\Mid2", "app/Mid2.x"),
        cls("App\\D", "app/D.x"),
        cls("App\\Form", "app/Form.x", "fw.form_class"),
        cls("App\\Svc", "app/Svc.x"),
        cls("App\\Shared", "app/Svc.x"),
        cls("App\\Plain", "app/Plain.x"),
        cls("App\\Plug", "app/Plug.x"),
        cls("App\\Plug2", "app/Plug2.x"),
        _node("fw.service::svc", "fw.service", rule="service", pack="fw", file="app/Svc.x"),
    ]
    edges = [
        _edge("lang.type::App\\Mid", "lang.type::Out\\Base", "inherits"),
        _edge("lang.type::App\\A", "lang.type::App\\Mid", "inherits"),
        _edge("lang.type::App\\B", "lang.type::Out\\Base", "inherits"),
        _edge("lang.type::App\\B", "lang.type::Out\\Iface", "implements"),
        _edge("lang.type::App\\C", "lang.type::Out\\Iface", "implements"),
        _edge("lang.type::App\\Mid2", "lang.type::Out\\Iface", "implements"),
        _edge("lang.type::App\\D", "lang.type::App\\Mid2", "inherits"),
        _edge("lang.type::App\\Form", "lang.type::Out\\Base", "inherits"),
        _edge("lang.type::App\\Svc", "lang.type::Out\\Base", "inherits"),
        _edge("fw.service::svc", "lang.type::App\\Svc", "service_class"),
        _edge("lang.type::App\\Shared", "lang.type::Out\\Base", "inherits"),
        _edge("lang.type::App\\Plain", "lang.type::App\\A", "calls"),
        _edge("lang.type::App\\Plug", "lang.type::Out\\Attr", "has_attribute"),
        _edge("lang.type::App\\Plug2", "lang.type::Out\\Attr", "has_attribute"),
        _edge("lang.type::App\\Plug2", "lang.type::Out\\Base", "inherits"),
    ]
    hierarchy: list[dict[str, Any]] = [
        {"parent": None, "type": "lang.class_like"},
        {"parent": "lang.class_like", "type": "lang.class"},
        {"parent": "lang.class_like", "type": "lang.interface"},
        {"parent": "lang.class", "type": "fw.form_class"},
        {"parent": None, "type": "fw.service"},
    ]
    return _write_map(tmp_path / "map.json", nodes, edges, hierarchy, ["lang", "fw"])


@pytest.mark.criterion(id="c2")
def test_plain_classes_group_by_the_first_outside_parent_then_interface_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _run_gap_read(_plain_map(tmp_path), capsys)
    rows = [_fields(x) for x in _section(out, "Plain classes")]
    assert ["claimed", "2"] in rows, rows
    assert ["plain", "10"] in rows, rows
    assert ["inherits", "lang.type::Out\\Base", "5", "lang.type::App\\A"] in rows, rows
    assert ["implements", "lang.type::Out\\Iface", "3", "lang.type::App\\C"] in rows, rows
    assert ["none", "1"] in rows, rows
    grouped = [r for r in rows if r[0] in ("inherits", "implements")]
    assert len(grouped) == 2, f"a claimed class was grouped: {rows}"


@pytest.mark.criterion(id="c2")
def test_plain_classes_group_by_attribute_class_beside_the_parent_groups_c2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _run_gap_read(_plain_map(tmp_path), capsys)
    rows = [_fields(x) for x in _section(out, "Plain classes")]
    attributes = [r for r in rows if r[0] == "has_attribute"]
    assert attributes == [["has_attribute", "lang.type::Out\\Attr", "2", "lang.type::App\\Plug"]]


@pytest.mark.criterion(id="c3")
def test_site_faults_cover_theme_libraries_menu_parents_and_undeclared_theme_hooks_c3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def ext(node_id: str, node_type: str, file: str) -> dict[str, Any]:
        return _node(node_id, node_type, rule="info", pack="drupal", file=file)

    def ref(node_id: str, node_type: str) -> dict[str, Any]:
        return _node(node_id, node_type, "referenced", "use", "drupal", None)

    caller = "php.type::Drupal\\mymod\\Page"
    card = "modules/mymod/templates/my-card.html.twig"
    item_list = "themes/mytheme/item-list.html.twig"
    nodes = [
        ext("drupal.theme::mytheme", "drupal.theme", "themes/mytheme/mytheme.info.yml"),
        ext("drupal.module::mymod", "drupal.module", "modules/mymod/mymod.info.yml"),
        ext(caller, "php.class", "modules/mymod/src/Page.php"),
        ext("drupal.library::mytheme/fooBar", "drupal.library", "themes/mytheme/t.libraries.yml"),
        ref("drupal.library::mytheme/FooBar", "drupal.library"),
        ref("drupal.library::mytheme/gone", "drupal.library"),
        ref("drupal.library::othertheme/x", "drupal.library"),
        ext("drupal.menu_link::mymod.child", "drupal.menu_link", "modules/mymod/m.links.menu.yml"),
        ref("drupal.menu_link::mymod.parent", "drupal.menu_link"),
        ref("drupal.menu_link::system.admin", "drupal.menu_link"),
        ref("drupal.menu_link::mymod.base:derived", "drupal.menu_link"),
        ext(f"drupal.template::{card}", "drupal.template", card),
        ext(f"drupal.template::{item_list}", "drupal.template", item_list),
        ref("drupal.theme_hook::my_card", "drupal.theme_hook"),
        ref("drupal.theme_hook::item_list", "drupal.theme_hook"),
        ref("drupal.theme_hook::table", "drupal.theme_hook"),
    ]
    edges = [
        _edge(caller, "drupal.library::mytheme/FooBar", "attaches_library", line=5),
        _edge(caller, "drupal.library::mytheme/gone", "attaches_library", line=6),
        _edge(caller, "drupal.library::othertheme/x", "attaches_library", line=7),
        _edge("drupal.menu_link::mymod.child", "drupal.menu_link::mymod.parent", "child_of_link"),
        _edge("drupal.menu_link::mymod.child", "drupal.menu_link::system.admin", "child_of_link"),
        _edge(
            "drupal.menu_link::mymod.child", "drupal.menu_link::mymod.base:derived", "child_of_link"
        ),
        _edge(caller, "drupal.theme_hook::my_card", "renders_theme_hook", line=8),
        _edge(caller, "drupal.theme_hook::item_list", "renders_theme_hook", line=9),
        _edge(caller, "drupal.theme_hook::table", "renders_theme_hook", line=10),
    ]
    out = _run_gap_read(_write_map(tmp_path / "map.json", nodes, edges), capsys)
    faults = sorted(_fields(x) for x in _section(out, "Site faults"))
    assert faults == [
        [
            "drupal.library::mytheme/FooBar",
            "shop/a.py:5",
            "library no libraries file defines",
            "near drupal.library::mytheme/fooBar",
        ],
        ["drupal.library::mytheme/gone", "shop/a.py:6", "library no libraries file defines"],
        ["drupal.menu_link::mymod.parent", "shop/a.py:2", "menu link no links file defines"],
        ["drupal.theme_hook::my_card", "shop/a.py:8", "theme hook no hook_theme declares"],
    ], faults
