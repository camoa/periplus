"""``cause: both``: what the from end changes reaches the to end's users, and a change to the to
end reaches the from ends, as an interface method and the methods that implement it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _navigate import _document, _edge, _node
from test_demo_a_support import plant

from periplus.navigate import legend, walk


def _map(root: Path, both: bool = True) -> Path:
    """``M`` is implemented by ``a.m`` and ``b.m``, and ``c.m`` overrides ``a.m``. ``user`` calls
    ``M``, ``own`` calls ``a.m``, ``top`` calls ``user``, and ``user`` itself implements ``N``."""
    names = ["M", "N", "a.m", "b.m", "c.m", "user", "own", "top", "nuser"]
    edges = [
        _edge("meets", "f::a.m", "f::M"),
        _edge("meets", "f::b.m", "f::M"),
        _edge("overrides", "f::c.m", "f::a.m"),
        _edge("overrides", "f::other", "f::user"),
        _edge("calls", "f::user", "f::M"),
        _edge("calls", "f::own", "f::a.m"),
        _edge("calls", "f::top", "f::user"),
    ]
    causes = {"from": ["calls"], "to": ["meets", "overrides"]}
    if both:
        causes["both"] = ["meets", "overrides"]
    document = _document([_node(f"f::{n}", "t.f") for n in [*names, "other"]], edges, causes)
    path = root / "map.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _reached(path: Path, start: str, toward: str) -> dict[str, int]:
    report = walk.run_cause(path.parent, [f"f::{start}"], toward, None, (), None, path)
    assert isinstance(report, walk.CauseReport) and report.problems == ()
    return {r.id.removeprefix("f::"): r.hop for r in report.walked}


@pytest.mark.parametrize(
    ("start", "reached"),
    [
        # Down to each form and its forms, then to their callers.
        ("M", {"a.m": 1, "b.m": 1, "user": 1, "c.m": 2, "own": 2, "top": 2}),
        # Up to the declaration and its callers, not down to another form; down to its own forms.
        ("a.m", {"M": 1, "c.m": 1, "own": 1, "user": 2, "top": 3}),
        ("b.m", {"M": 1, "user": 2, "top": 3}),
    ],
)
def test_a_change_reaches_the_forms_and_not_their_siblings(
    tmp_path: Path, start: str, reached: dict[str, int]
) -> None:
    assert _reached(_map(tmp_path), start, "by") == reached


def test_the_row_of_a_declaration_says_its_users_reach_the_form(tmp_path: Path) -> None:
    path = _map(tmp_path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["realizing_kinds"] = ["meets", "overrides"]
    path.write_text(json.dumps(document), encoding="utf-8")
    report = walk.run_cause(tmp_path, ["f::a.m"], "by", 1, [], None, path)
    assert isinstance(report, walk.CauseReport)
    said = [r for r in walk.render_text(report).splitlines() if "through it]" in r]
    assert len(said) == 1 and said[0].startswith("  f::M  ")
    rows = json.loads(walk.render_json(report))["rows"]
    assert [r["id"] for r in rows if r.get("declares")] == ["f::M"]


def test_what_a_form_sets_off_is_unchanged(tmp_path: Path) -> None:
    assert _reached(_map(tmp_path), "M", "off") == {"a.m": 1, "b.m": 1, "c.m": 2}
    assert _reached(_map(tmp_path), "a.m", "off") == {"c.m": 1}


def test_a_map_without_the_list_walks_as_before(tmp_path: Path) -> None:
    assert _reached(_map(tmp_path, both=False), "M", "by") == {"user": 1, "top": 2}


def test_the_map_lists_a_both_kind_and_realizes_implies_it(tmp_path: Path) -> None:
    from periplus.map import run
    from periplus.preflight import check_runtime_dependencies

    manifest = "pack: kit\nversion: 0.0.1\ndepends: []\nfolders: {yard: ./yard}\nfiles:\n"
    manifest += "  types: {yard: {endings: [yard], reader: text}}\n"
    rules = r"""node_types:
- {name: kit.item, id_namespace: kit.item}
edge_kinds:
- {kind: writes, cause: both, from: kit.item, to: kit.item}
- {kind: forms, realizes: true, from: kit.item, to: kit.item}
- {kind: sets, cause: to, from: kit.item, to: kit.item}
rules:
"""
    for kind in ("writes", "forms", "sets"):
        text = rf"(?m)^(?<a>\w+) {kind} (?<b>\w+)"
        rules += f"""- rule: {kind}
  reads: file
  in: [yard]
  match: {{file: '*', filetype: yard, text: '{text}'}}
  id: {{from: {{capture: a}}}}
  emits:
  - edge: {{kind: {kind}, from: this_node, to: {{template: '{{b}}', types: [kit.item]}}}}
  confidence: declared
"""
    plant(
        tmp_path,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": manifest,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": rules,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "yard/a.yard": "a writes b\na forms b\na sets b\n",
        },
    )
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    document = json.loads((tmp_path / "map.json").read_text(encoding="utf-8"))
    assert document["cause_to_kinds"] == ["forms", "sets", "writes"]
    assert document["cause_both_kinds"] == ["forms", "writes"]
    said = legend.run(tmp_path, tmp_path / "map.json")
    text = legend.render_text(said)
    assert "writes  1  " in text and text.count("cause: both") == 2
