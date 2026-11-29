"""An edge end keeps the keys or values its where globs select; absolute addresses make no node."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from test_library_scripts import MODULE, _map, _plant
from test_spans import _map as _map_report

import periplus
from periplus.engine.packload import _read_forward, _Unsupported

NOT_MATCHES = re.compile(
    r"( +)- not_matches: /?/\*\n +- not_matches: http:\*\n +- not_matches: https:\*\n"
)


def test_a_library_address_makes_no_node_and_no_edge(tmp_path: Path) -> None:
    _plant(tmp_path)
    libraries = tmp_path / MODULE / "mymodule.libraries.yml"
    libraries.write_text(
        "form:\n  js:\n    js/form.js: {}\n    js/extra.js: {}\n"
        "    https://cdn.example.com/lib.js: {type: external}\n"
        "    //cdn.example.com/other.js: {type: external}\n"
        "  dependencies:\n    - core/drupal\n"
    )
    document = _map(tmp_path)
    edges = [e for e in document["edges"] if e["kind"] == "library_includes_script"]
    assert len(edges) == 2
    assert not [n for n in document["nodes"] if "cdn.example.com" in str(n["id"])]


def test_a_matches_glob_keeps_exactly_the_keys_it_selects(tmp_path: Path) -> None:
    _plant(tmp_path)
    packs = tmp_path / ".periplus" / "packs"
    copy = packs / "js_copy@0.0.1"
    shutil.copytree(Path(periplus.__file__).parent / "packs" / "drupal_js_basic@0.2.0", copy)
    manifest = copy / "pack.yaml"
    manifest.write_text(manifest.read_text().replace("pack: drupal_js_basic", "pack: js_copy"))
    settings = tmp_path / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text().replace("drupal_js_basic@0.2.0", "js_copy@0.0.1"))
    rule = copy / "behavior" / "behavior.yaml"
    rule.write_text(NOT_MATCHES.sub(r"\1- matches: js/f*\n", rule.read_text()))
    edges = [e for e in _map(tmp_path)["edges"] if e["kind"] == "library_includes_script"]
    assert [e["to"] for e in edges] == [f"js.file::{MODULE}/js/form.js"]


LIST_END = {"from": [{"each": "js.*"}], "template": "{key}"}


def _end(*where: object) -> dict[str, object]:
    return {"kind": "k", "from": "this_node", "to": {**LIST_END, "where": list(where)}}


@pytest.mark.parametrize(
    "where",
    [
        [{"foo": "x"}, {"listed_at": "dependencies.config"}],
        [{"matches": "a*"}, {"matches": "b*"}],
        [{"listed_at": "a"}, {"listed_at": "b"}],
        [{"listed_at": None}, {"listed_at": "b"}],
        [{"matches": 3}],
        [{"not_matches": ["a"]}],
        [{"matches": "a*", "not_matches": "b*"}],
    ],
)
def test_a_where_the_engine_cannot_run_is_refused_naming_the_accepted_forms(
    where: list[object],
) -> None:
    with pytest.raises(_Unsupported, match="listed_at, matches .* and not_matches"):
        _read_forward(_end(*where))


def test_a_glob_without_an_each_part_is_refused() -> None:
    edge = _end({"matches": "a*"})
    edge["to"]["from"] = ["key"]  # type: ignore[index]
    with pytest.raises(_Unsupported, match="not_matches"):
        _read_forward(edge)


def test_a_key_end_keeps_the_values_its_matches_and_not_matches_globs_select(
    tmp_path: Path,
) -> None:
    """A value with a plus and no comma gives an edge per name. A value with a comma is removed by
    the not_matches glob, so the pattern's catch-all branch, which fills nothing, never runs on it
    and the value lists no row."""
    pack = tmp_path / ".periplus" / "packs" / "cfgs@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [cfgs@0.0.1]\n"
    )
    (pack / "pack.yaml").write_text(
        "pack: cfgs\nversion: 0.0.1\ndepends: []\nfolders:\n  src: ./src\nfiles:\n  types:\n"
        "    cfg: {endings: [cfg], reader: data, format: yaml}\n"
    )
    (pack / "rules" / "cfgs.yaml").write_text(
        """\
node_types:
- {name: cfgs.entry, id_namespace: cfgs.entry}
edge_kinds:
- {kind: wants_any, from: cfgs.entry, to: cfgs.entry}
rules:
- rule: deps
  reads: file
  in: [src]
  match: {file: '*', filetype: cfg, each: '*'}
  id: {from: key}
  emits:
  - edge:
      kind: wants_any
      from: this_node
      to:
        from: {key: wants}
        each: true
        where: [{matches: '*+*'}, {not_matches: '*,*'}]
        pattern: '.*,.*|(?<name>[^+]+)'
        template: '{name}'
  confidence: declared
"""
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.cfg").write_text(
        "a: {wants: b+c}\nb: {}\nc: {}\nd: {wants: 'b+c,a'}\ne: {wants: b}\n"
    )
    report, document = _map_report(tmp_path)
    assert report.problems == () and report.not_executed == (), report
    assert report.skipped == (), report
    edges = {(e["kind"], e["from"], e["to"]) for e in document["edges"]}
    assert edges == {
        ("wants_any", "cfgs.entry::a", "cfgs.entry::b"),
        ("wants_any", "cfgs.entry::a", "cfgs.entry::c"),
    }, edges


KEY_END = {"from": {"key": "wants"}}


@pytest.mark.parametrize(
    "where",
    [
        [{"matches": "a*"}, {"matches": "b*"}],
        [{"matches": 3}],
        [{"not_matches": ["a"]}],
        [{"matches": "a*", "not_matches": "b*"}],
        [{"listed_at": "a"}],
        [{"foo": "x"}],
        {"matches": "a*"},
    ],
)
def test_a_key_end_where_the_engine_cannot_run_is_refused_naming_the_accepted_forms(
    where: object,
) -> None:
    edge = {"kind": "k", "from": "this_node", "to": {**KEY_END, "where": where}}
    with pytest.raises(_Unsupported, match="matches .* and not_matches"):
        _read_forward(edge)
