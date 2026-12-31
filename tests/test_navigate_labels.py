"""The label a row prints identifies its thing, a word finds a name in any spelling, and a word
that fits several things lists the likeliest first."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _navigate import _document, _edge, _node

from periplus.navigate import find, show
from periplus.navigate.ids import resolve
from periplus.navigate.mapfile import MapIndex, NodeNotFound
from periplus.navigate.names import Names
from periplus.navigate.words import Word

CLASS = "app.type::Shop\\Service\\QuotaManager"
METHOD = "app.method::Shop\\Service\\Listener::run"
BODY = "{$captured=$event;}"
NODES = [
    _node("app.module::shop", "app.module", line=1, file="shop.yml"),
    _node("app.service::shop.quota_manager", "app.service", line=2, file="services.yml"),
    _node("app.service::config.factory", "app.service", state="referenced"),
    _node("app.service::entity_type.manager", "app.service", state="referenced"),
    _node(CLASS, "app.class", line=3, file="src/QuotaManager.php"),
    _node(f"{CLASS}::__construct", "app.method", line=5, file="src/QuotaManager.php"),
    _node("app.param::Shop\\A::go::$quotaManager", "app.param", line=9),
    _node("app.param::Shop\\B::go::$quotaManager", "app.param", line=9, file="src/B.php"),
    _node("app.type::Shop\\Service\\Listener", "app.class", line=2, file="src/Listener.php"),
    _node(METHOD, "app.method", line=4, file="src/Listener.php"),
    _node(f"app.listener::Shop\\Service\\Listener::run|fn($event): void{BODY}", "app.listener",
          state="unknown_boundary", line=6, file="src/Listener.php"),
    _node("app.closure::Shop\\Service\\Listener::run::closure@7:9", "app.closure", line=7,
          file="src/Listener.php"),
    _node("py.module::shop.tools", "py.module", line=1, file="shop/tools.py"),
    _node("py.function::shop.tools.helper", "py.function", line=3, file="shop/tools.py"),
    _node("py.external::json.dumps", "py.external", state="referenced"),
]
DOCUMENT = _document(
    NODES,
    [_edge("in_module", "app.service::shop.quota_manager", "app.module::shop", 2)],
    grouping_kinds=["in_module"],
    part_types={"app.param": 100, "app.closure": 100},
)


@pytest.mark.parametrize(
    ("node_id", "label"),
    [
        ("app.service::config.factory", "config.factory"),
        ("app.service::entity_type.manager", "entity_type.manager"),
        ("app.service::shop.quota_manager", "shop.quota_manager"),
        ("py.external::json.dumps", "json.dumps"),
        ("py.function::shop.tools.helper", "helper"),
        (CLASS, "Service\\QuotaManager"),
        (METHOD, "run"),
        ("app.param::Shop\\A::go::$quotaManager", "A::go::$quotaManager"),
        ("app.closure::Shop\\Service\\Listener::run::closure@7:9", "run::closure@7:9"),
        (f"app.listener::Shop\\Service\\Listener::run|fn($event): void{BODY}",
         f"Listener::run|fn($event): void{BODY}"),
    ],
)
def test_a_label_keeps_the_things_own_name_whole(node_id: str, label: str) -> None:
    index = MapIndex(DOCUMENT)
    names = Names(index)
    assert names.short(node_id) == label
    assert resolve(index, label)[0] == node_id


def test_every_label_is_taken_back_to_its_own_node() -> None:
    index = MapIndex(DOCUMENT)
    names = Names(index)
    assert [resolve(index, names.short(i))[0] for i in index.nodes] == list(index.nodes)


@pytest.mark.parametrize(
    ("word", "text", "held"),
    [
        ("quota_manager", "QuotaManager", True),
        ("QuotaManager", "ai.quota_manager", True),
        ("quota-manager", "app.type::Shop\\QuotaManagerFactory", True),
        ("quota.manager", "quota manager", True),
        ("HTMLParser", "html_parser", True),
        ("Shop\\\\Quota", "Shop\\Quota", True),
        ("quota_manager", "QuotaLimitManager", False),
        ("quota_manager", "manager_quota", False),
        ("quota_managers", "QuotaManager", False),
        ("manager", "QuotaManager", True),
        ("quotamanager", "quota_manager", False),
        ("uota_manager", "QuotaManager", False),
        ("#pre_render", "preRender", False),
        ("$this->quota", "this quota", False),
    ],
)
def test_a_word_holds_a_name_in_any_spelling_and_nothing_looser(
    word: str, text: str, held: bool
) -> None:
    assert Word(word).within(text) is held


def _write(root: Path) -> Path:
    path = root / "map.json"
    path.write_text(json.dumps(DOCUMENT), encoding="utf-8")
    return path


@pytest.mark.parametrize("word", ["quota_manager", "QuotaManager", "quota-manager"])
def test_find_lists_a_name_in_each_spelling_containers_first(word: str, tmp_path: Path) -> None:
    report = find.run(tmp_path, find.FindOptions(word, (), 0, _write(tmp_path)))
    assert [row.id for row in report.matches.items] == [
        CLASS,
        "app.service::shop.quota_manager",
        f"{CLASS}::__construct",
        "app.param::Shop\\A::go::$quotaManager",
        "app.param::Shop\\B::go::$quotaManager",
    ]


def test_a_tie_lists_the_whole_name_then_main_things_then_containers() -> None:
    more = [
        _node("app.type::Other\\QuotaManager", "app.class", line=1, file="tests/Q.php"),
        _node("app.method::A\\Holder::quotaManager", "app.method", line=2, file="src/H.php"),
        _node("app.type::A\\Holder", "app.class", line=1, file="src/H.php"),
        _node("app.word::quotaManager", "app.word", line=9, file="src/z.php"),
    ]
    parts = {"app.param": 100, "app.closure": 100}
    index = MapIndex(
        _document([*NODES, *more], [], supporting_paths=["tests/**"], part_types=parts)
    )
    with pytest.raises(NodeNotFound) as raised:
        resolve(index, "quotamanager")
    assert [c["id"] for c in raised.value.detail["candidates"]] == [
        "app.word::quotaManager",
        CLASS,
        "app.method::A\\Holder::quotaManager",
        "app.param::Shop\\A::go::$quotaManager",
        "app.param::Shop\\B::go::$quotaManager",
        "app.type::Other\\QuotaManager",
    ]


def test_a_tie_says_how_to_pick_one_and_how_to_see_the_rest(tmp_path: Path) -> None:
    nodes = [_node(f"t::n{i:02}::run", line=1) for i in range(25)]
    path = tmp_path / "map.json"
    path.write_text(json.dumps(_document(nodes, [])), encoding="utf-8")
    lines = show.render_text(show.run(tmp_path, "run", 50, path)).splitlines()
    assert lines[1] == (
        "error 31: 'run' matches 25 nodes; run the command again with one of these ids, the "
        "likeliest first"
    )
    assert lines[2] == "  t::n00::run  t.x  src/a.php:1"
    assert lines[-1] == f"  and 5 more: periplus find run --map {path} lists them"
