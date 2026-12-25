"""A map with two or more units is written as a cover at ``.periplus/map.json`` and sheets under
``.periplus/map/``; every command reads the two forms as one document."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import pin, plant, rutter

from periplus.cli import main
from periplus.engine.emit import render
from periplus.navigate.mapfile import NotAMap, load_document

GO = {
    "main.go": 'package main\n\nimport (\n\t"fmt"\n\n\t"example.com/app/util"\n)\n\n'
    'func main() {\n\tutil.Help()\n\tfmt.Println("x")\n\thelper()\n}\n\nfunc helper() {}\n',
    "stack.go": "package main\n\nfunc fresh() []int { return nil }\n",
    "util/util.go": "package util\n\nfunc Help() { inner() }\n\nfunc inner() {}\n",
    "internal/deep/d.go": "package deep\n\nfunc Dig() {}\n",
    "api/v1/v1.go": "package v1\n\nfunc F() {}\n",
}


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "_config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")


def _project(root: Path) -> None:
    rutter(
        root,
        "app",
        "pack: app\nversion: 0.0.1\ndepends: [go_basic]\n",
        {"units.yaml": "units: [go.package]\n"},
    )
    pin(root, "go_basic@0.1.1", "app@0.0.1")
    settings = root / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text() + "values:\n  go_module: example.com/app\n")
    plant(root, GO)


def _map(capsys: pytest.CaptureFixture[str], *flags: str) -> dict[str, Any]:
    capsys.readouterr()
    code = main(["map", "--format", "json", *flags])
    report: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert (code, report["problems"]) == (0, []), report
    return report


def _single(root: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """The same run written as one file with ``--output``."""
    _map(capsys, "--output", "one.json")
    return (root / "one.json").read_text()


def _cover(root: Path) -> dict[str, Any]:
    cover: dict[str, Any] = json.loads((root / ".periplus" / "map.json").read_text())
    return cover


def _sheet_files(root: Path) -> list[str]:
    folder = root / ".periplus" / "map"
    return sorted(p.relative_to(root / ".periplus").as_posix() for p in folder.rglob("*.json"))


CHORES = (
    "pack: chores\nversion: 0.0.1\ndepends: []\nfolders:\n  lists: ./lists\n"
    "files:\n  types:\n    chores:\n      endings: [chores]\n      reader: text\n",
    {
        "chores.yaml": "node_types:\n- {name: chores.chore, id_namespace: chores.chore}\n"
        "edge_kinds:\n- {kind: waits_for, from: chores.chore, to: chores.chore}\n"
        "rules:\n- rule: chore\n  reads: file\n  in: [lists]\n"
        "  match: {file: '*', filetype: chores, text: '(?m)^chore (?<name>\\w+)$'}\n"
        "  id: {from: {capture: name}}\n  emits:\n  - node: {type: chores.chore}\n"
        "  confidence: declared\n"
        "- rule: chore_waits\n  reads: file\n  in: [lists]\n"
        "  match: {file: '*', filetype: chores,\n"
        "    text: '(?m)^(?<name>\\w+) after (?<after>\\w+)$'}\n"
        "  id: {from: {capture: name}}\n  emits:\n"
        "  - edge: {kind: waits_for, from: this_node, to: {from: {capture: after}}}\n"
        "  confidence: declared\n",
    },
)


def test_render_writes_one_member_per_line_with_no_indentation() -> None:
    document = {
        "nodes": [{"id": "b", "locations": []}, {"id": "a"}],
        "counts": {"nodes": 2, "edges_by_kind": {"x": 1}},
        "edges": [],
        "legend": {},
        "periplus_map_version": 0,
        "roots": ["."],
        "generated_by": "caf\u00e9",
    }
    assert render(document) == (
        "{\n"
        '"counts":{\n"edges_by_kind":{"x":1},\n"nodes":2\n},\n'
        '"edges":[],\n'
        '"generated_by":"caf\\u00e9",\n'
        '"legend":{},\n'
        '"nodes":[\n{"id":"b","locations":[]},\n{"id":"a"}\n],\n'
        '"periplus_map_version":0,\n'
        '"roots":[\n"."\n]\n'
        "}\n"
    )
    assert json.loads(render(document)) == document
    assert render({}) == "{}\n"


@pytest.mark.parametrize("project", ["one unit", "no unit type"])
def test_a_project_with_fewer_than_two_units_keeps_one_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], project: str
) -> None:
    if project == "one unit":
        _project(tmp_path)
        for folder in ("util", "internal", "api"):
            for file in (tmp_path / folder).rglob("*.go"):
                file.unlink()
    else:
        # A text-reader pack and no other: no loaded pack lists a unit.
        rutter(tmp_path, "chores", *CHORES)
        pin(tmp_path, "chores@0.0.1")
        plant(tmp_path, {"lists/home.chores": "chore dishes\ndishes after sweeping\n"})
    report = _map(capsys)
    assert report["map"] == str(tmp_path / ".periplus" / "map.json")
    single = (tmp_path / ".periplus" / "map.json").read_text()
    assert "periplus_cover_version" not in json.loads(single)
    assert single == _single(tmp_path, capsys)
    assert not (tmp_path / ".periplus" / "map").exists()


def test_a_project_with_two_or_more_units_is_a_cover_with_one_sheet_per_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    single = _single(tmp_path, capsys)
    report = _map(capsys)

    assert report["map"] == str(tmp_path / ".periplus" / "map.json")
    cover = _cover(tmp_path)
    assert sorted(cover) == ["map", "periplus_cover_version", "sheets", "unit_types"]
    assert cover["periplus_cover_version"] == 0
    assert cover["unit_types"] == ["go.package"]
    assert "nodes" not in cover["map"] and "edges" not in cover["map"]
    rows = {row["file"]: row for row in cover["sheets"]}
    assert list(rows) == [
        "map/@root.json",
        "map/@unlocated.json",
        "map/api/v1.json",
        "map/internal/deep.json",
        "map/util.json",
    ]
    assert _sheet_files(tmp_path) == list(rows)
    assert (rows["map/util.json"]["folder"], rows["map/util.json"]["unit"]) == (
        "util",
        "go.package::example.com/app/util",
    )
    assert (rows["map/@root.json"]["folder"], rows["map/@root.json"]["unit"]) == (
        "",
        "go.package::example.com/app",
    )
    assert (rows["map/@unlocated.json"]["folder"], rows["map/@unlocated.json"]["unit"]) == (
        None,
        None,
    )
    util = json.loads((tmp_path / ".periplus" / "map" / "util.json").read_text())
    assert sorted(util) == ["edges", "nodes", "periplus_sheet_version"]
    assert [n["id"] for n in util["nodes"]] == [
        "go.function::example.com/app/util.Help",
        "go.function::example.com/app/util.inner",
        "go.package::example.com/app/util",
    ]
    assert {e["from"] for e in util["edges"]} <= {n["id"] for n in util["nodes"]}
    # The call from main to util.Help lives with its from node, in the root sheet.
    root_sheet = json.loads((tmp_path / ".periplus" / "map" / "@root.json").read_text())
    assert any(
        e["from"] == "go.function::example.com/app.main"
        and e["to"] == "go.function::example.com/app/util.Help"
        for e in root_sheet["edges"]
    )
    assert rows["map/util.json"]["nodes"] == 3
    assert rows["map/util.json"]["edges"] == len(util["edges"])
    for written in [
        tmp_path / ".periplus" / "map.json",
        *(tmp_path / ".periplus" / "map").rglob("*.json"),
    ]:
        text = written.read_text()
        assert text == render(json.loads(text)), written

    _, document = load_document(tmp_path, None)
    assert render(document) == single


def test_files_outside_every_unit_are_one_sheet_per_folder() -> None:
    from periplus.sheets import cover_and_sheets

    def unit(file: str) -> dict[str, Any]:
        return {**_node(file), "id": f"t.unit::{file}", "type": "t.unit"}

    nodes = [
        _node("README"),
        _node("docs/a.md"),
        _node("docs/deep/b.md"),
        unit("u/u.info"),
        _node("u/x"),
        _node("u/deep/z"),
        unit("u/sub/sub.info"),
        _node("u/sub/y"),
        {**_node("-"), "id": "t.file::away", "locations": []},
    ]
    document: dict[str, Any] = {
        "edges": [],
        "nodes": sorted(nodes, key=lambda n: n["id"]),
        "type_hierarchy": [{"parent": None, "type": "t.file"}, {"parent": None, "type": "t.unit"}],
    }
    cover, sheets = cover_and_sheets(document, ["t.unit"])
    held = {
        f: [n["id"].partition("::")[2] for n in json.loads(s)["nodes"]] for f, s in sheets.items()
    }
    assert held == {
        "map/@root.json": ["README"],
        "map/@unlocated.json": ["away"],
        "map/docs.json": ["docs/a.md"],
        "map/docs/deep.json": ["docs/deep/b.md"],
        "map/u.json": ["u/deep/z", "u/x", "u/u.info"],
        "map/u/sub.json": ["u/sub/y", "u/sub/sub.info"],
    }
    rows = {r["file"]: (r["folder"], r["unit"]) for r in json.loads(cover)["sheets"]}
    assert rows == {
        "map/@root.json": ("", None),
        "map/@unlocated.json": (None, None),
        "map/docs.json": ("docs", None),
        "map/docs/deep.json": ("docs/deep", None),
        "map/u.json": ("u", "t.unit::u/u.info"),
        "map/u/sub.json": ("u/sub", "t.unit::u/sub/sub.info"),
    }


def test_a_map_that_drops_to_one_unit_is_one_file_and_its_sheets_go(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    _map(capsys)
    tree = {p: p.read_bytes() for p in (tmp_path / ".periplus").rglob("*") if p.is_file()}
    moved = tmp_path.parent / f"{tmp_path.name}-kept"
    moved.mkdir()
    for folder in ("util", "internal", "api"):
        (tmp_path / folder).rename(moved / folder)
    _map(capsys)
    assert not (tmp_path / ".periplus" / "map").exists()
    assert (tmp_path / ".periplus" / "map.json").read_text() == _single(tmp_path, capsys)
    (tmp_path / "one.json").unlink()
    (tmp_path / "one.inputs.json").unlink()
    for folder in ("util", "internal", "api"):
        (moved / folder).rename(tmp_path / folder)
    _map(capsys)
    again = {p: p.read_bytes() for p in (tmp_path / ".periplus").rglob("*") if p.is_file()}
    assert again == tree


@pytest.mark.parametrize("fault", ["edited", "missing", "outside"])
def test_a_cover_that_does_not_match_its_sheets_is_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    _project(tmp_path)
    _map(capsys)
    sheet = tmp_path / ".periplus" / "map" / "util.json"
    if fault == "edited":
        sheet.write_text(sheet.read_text().replace("inner", "outer"))
    elif fault == "missing":
        sheet.unlink()
    else:
        # A copy outside the cover's folder, with the digest the cover holds.
        (tmp_path / "util.json").write_bytes(sheet.read_bytes())
        cover = _cover(tmp_path)
        cover["sheets"][-1]["file"] = "../util.json"
        (tmp_path / ".periplus" / "map.json").write_text(render(cover))
    with pytest.raises(NotAMap, match="run periplus map"):
        load_document(tmp_path, None)
    capsys.readouterr()
    assert main(["types"]) == 30


def test_each_read_command_prints_the_same_from_the_cover_as_from_one_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    single = _single(tmp_path, capsys)
    _map(capsys)
    for command in (
        ["types"],
        ["find", "Help"],
        ["show", "go.function::example.com/app.main"],
        ["reach", "go.function::example.com/app/util.inner"],
    ):
        capsys.readouterr()
        split = (main(command), capsys.readouterr().out)
        whole = (main([*command, "--map", "one.json"]), capsys.readouterr().out)
        assert split[0] == whole[0] == 0
        assert split[1].replace(" --map one.json", "") == whole[1].replace(" --map one.json", "")
    assert (tmp_path / "one.json").read_text() == single


def _split(root: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Map the project as the five sheets of the worked example; the single file's text."""
    _project(root)
    single = _single(root, capsys)
    _map(capsys)
    return single


def _sheet(root: Path, file: str) -> dict[str, Any]:
    sheet: dict[str, Any] = json.loads((root / ".periplus" / file).read_text())
    return sheet


def _reseal(root: Path, file: str, sheet: dict[str, Any]) -> None:
    """Write ``sheet`` as ``file`` and set the cover's digest for it, so only the planted fault
    is wrong."""
    from periplus.mapshared import short_digest

    text = render(sheet)
    (root / ".periplus" / file).write_text(text)
    cover = _cover(root)
    for row in cover["sheets"]:
        if row["file"] == file:
            row["digest"] = short_digest(text.encode("utf-8"))
    (root / ".periplus" / "map.json").write_text(render(cover))


INNER = "go.function::example.com/app/util.inner"
HELP = "go.function::example.com/app/util.Help"


def _plant(root: Path, fault: str) -> None:
    folder = root / ".periplus"
    util, v1 = _sheet(root, "map/util.json"), _sheet(root, "map/api/v1.json")
    if fault == "edited":
        (folder / "map/util.json").write_text(render(util).replace("inner", "outer"))
    elif fault == "deleted":
        (folder / "map/util.json").unlink()
    elif fault == "stray":
        (folder / "map/api/old.json").write_text("{}\n")
    elif fault == "outside":
        (root / "util.json").write_bytes((folder / "map/util.json").read_bytes())
        cover = _cover(root)
        cover["sheets"][-1]["file"] = "../util.json"
        (folder / "map.json").write_text(render(cover))
    elif fault == "wrong sheet":
        moved = [n for n in util["nodes"] if n["id"] == INNER]
        util["nodes"] = [n for n in util["nodes"] if n["id"] != INNER]
        v1["nodes"] = sorted(v1["nodes"] + moved, key=lambda n: n["id"])
        going = [e for e in util["edges"] if e["from"] == INNER]
        util["edges"] = [e for e in util["edges"] if e["from"] != INNER]
        v1["edges"] = sorted(v1["edges"] + going, key=lambda e: (e["kind"], e["from"], e["to"]))
        _reseal(root, "map/util.json", util)
        _reseal(root, "map/api/v1.json", v1)
    elif fault == "twice":
        v1["nodes"] = sorted(
            v1["nodes"] + [n for n in util["nodes"] if n["id"] == INNER], key=lambda n: n["id"]
        )
        _reseal(root, "map/api/v1.json", v1)
    elif fault == "edge away":
        going = [e for e in util["edges"] if e["from"] == HELP][:1]
        util["edges"] = [e for e in util["edges"] if e not in going]
        v1["edges"] = sorted(v1["edges"] + going, key=lambda e: (e["kind"], e["from"], e["to"]))
        _reseal(root, "map/util.json", util)
        _reseal(root, "map/api/v1.json", v1)
    elif fault == "edge end":
        edge = dict(next(e for e in util["edges"] if e["from"] == HELP))
        edge["to"] = "go.function::example.com/app/util.nowhere"
        util["edges"] = sorted(
            util["edges"] + [edge], key=lambda e: (e["kind"], e["from"], e["to"])
        )
        _reseal(root, "map/util.json", util)
    elif fault == "counts":
        cover = _cover(root)
        cover["map"]["counts"]["nodes"] += 1
        (folder / "map.json").write_text(render(cover))
    elif fault == "cover schema":
        cover = _cover(root)
        cover["unit_types"] = "big"
        (folder / "map.json").write_text(render(cover))
    elif fault == "sheet schema":
        util["extra"] = 1
        _reseal(root, "map/util.json", util)


def test_check_map_passes_a_split_map_with_its_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _split(tmp_path, capsys)
    capsys.readouterr()
    assert main(["check-map"]) == 0
    assert (
        capsys.readouterr().out == f"{tmp_path / '.periplus' / 'map.json'} matches the map schema\n"
    )


@pytest.mark.parametrize(
    ("fault", "says"),
    [
        ("edited", "lists the sheet map/util.json, which does not match its digest"),
        ("deleted", "lists the sheet map/util.json, which cannot be read"),
        ("stray", "map/api/old.json is under map/ and the cover does not list it"),
        ("outside", "lists the sheet ../util.json, which is outside the cover's folder"),
        (
            "wrong sheet",
            f"map/api/v1.json holds the node {INNER}, which the layout puts in map/util.json",
        ),
        ("twice", f"the node {INNER} is in map/api/v1.json and in map/util.json"),
        ("edge away", f"map/api/v1.json holds an edge from {HELP}, whose node is in map/util.json"),
        ("edge end", "names go.function::example.com/app/util.nowhere, which no sheet holds"),
        ("counts", "counts do not match the nodes and edges its sheets hold"),
        ("cover schema", "does not match the cover schema"),
        ("sheet schema", "lists the sheet map/util.json, which does not match the sheet schema"),
    ],
)
def test_check_map_refuses_each_planted_fault_in_a_split_map(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str, says: str
) -> None:
    _split(tmp_path, capsys)
    _plant(tmp_path, fault)
    capsys.readouterr()
    assert main(["check-map"]) == 30
    out = capsys.readouterr().out
    assert says in out, out
    assert out.count("\n") == 1, out


def test_fresh_checks_the_sheet_digests(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _split(tmp_path, capsys)
    capsys.readouterr()
    assert main(["fresh"]) == 0
    _plant(tmp_path, "edited")
    capsys.readouterr()
    assert main(["fresh"]) == 30
    assert "map/util.json, which does not match its digest" in capsys.readouterr().out


@pytest.mark.parametrize(
    "command",
    [
        ["slice", "--from", "go.function::example.com/app.main"],
        ["extract", "go.function::example.com/app.main"],
        ["join", ".periplus/map.json", "one.json"],
    ],
)
def test_out_may_not_name_a_sheet_of_the_map_being_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    _split(tmp_path, capsys)
    sheet = tmp_path / ".periplus" / "map" / "util.json"
    before = sheet.read_bytes()
    capsys.readouterr()
    assert main([*command, "--out", ".periplus/map/util.json"]) == 27
    assert "being read; choose another file" in capsys.readouterr().out
    assert sheet.read_bytes() == before


def _node(file: str) -> dict[str, Any]:
    return {
        "id": f"t.file::{file}",
        "locations": [{"file": file, "line": 1}],
        "state": "mapped",
        "type": "t.file",
    }


@pytest.mark.parametrize("fault", ["sheet twice", "node twice"])
def test_a_cover_that_lists_a_sheet_or_a_node_twice_is_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    _split(tmp_path, capsys)
    if fault == "sheet twice":
        cover = _cover(tmp_path)
        cover["sheets"].append(next(r for r in cover["sheets"] if r["file"] == "map/util.json"))
        (tmp_path / ".periplus" / "map.json").write_text(render(cover))
        says = "lists the sheet map/util.json twice"
    else:
        _plant(tmp_path, "twice")
        says = f"the node {INNER} is in map/api/v1.json and in map/util.json"
    with pytest.raises(NotAMap, match="run periplus map") as refused:
        load_document(tmp_path, None)
    assert says in str(refused.value)
    capsys.readouterr()
    assert main(["types"]) == 30
    assert "run periplus map" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("key", "value", "says"),
    [
        ("nodes", 4, "row for map/util.json says nodes 4, and the sheet holds 3"),
        ("edges", 99, "row for map/util.json says edges 99, and the sheet holds"),
        ("folder", "api", 'row for map/util.json says folder "api", and the layout gives "util"'),
        ("unit", None, "row for map/util.json says unit null, and the layout gives"),
    ],
)
def test_check_map_refuses_a_cover_row_that_does_not_match_its_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str, value: object, says: str
) -> None:
    _split(tmp_path, capsys)
    cover = _cover(tmp_path)
    next(r for r in cover["sheets"] if r["file"] == "map/util.json")[key] = value
    (tmp_path / ".periplus" / "map.json").write_text(render(cover))
    capsys.readouterr()
    assert main(["check-map"]) == 30
    out = capsys.readouterr().out
    assert says in out, out


def test_the_layout_refuses_two_sheets_of_one_name() -> None:
    from periplus.sheets import _Layout

    layout = _Layout({"edges": []})
    node = _node("a.yml")
    layout.add("map/a.json", [node], layout.body([node]), "", None)
    with pytest.raises(RuntimeError, match="engine fault: two sheets named map/a.json"):
        layout.add("map/a.json", [node], layout.body([node]), "", None)
    with pytest.raises(RuntimeError, match="engine fault: two sheets named map/A.json"):
        layout.add("map/A.json", [node], layout.body([node]), "", None)


def test_two_folders_whose_names_differ_only_by_case_share_one_sheet() -> None:
    from periplus.sheets import cover_and_sheets, homes

    nodes = [_node("loose/a"), _node("Loose/b"), _node("loose/c")]
    document: dict[str, Any] = {"edges": [], "nodes": sorted(nodes, key=lambda n: n["id"])}
    cover, sheets = cover_and_sheets(document, [])
    assert {f: [n["id"] for n in json.loads(s)["nodes"]] for f, s in sheets.items()} == {
        "map/Loose.json": ["t.file::Loose/b", "t.file::loose/a", "t.file::loose/c"]
    }
    assert [(r["file"], r["folder"]) for r in json.loads(cover)["sheets"]] == [
        ("map/Loose.json", "Loose")
    ]
    assert set(homes(document, [])[0].values()) == {"map/Loose.json"}


def test_a_shared_sheet_takes_the_unit_of_the_first_folder_in_its_group_that_is_a_unit() -> None:
    from periplus.sheets import cover_and_sheets, homes

    def unit(folder: str) -> dict[str, Any]:
        return {**_node(f"{folder}/u"), "id": f"t.unit::{folder}", "type": "t.unit"}

    nodes = [_node("LOOSE/a"), unit("Loose"), unit("loose")]
    document: dict[str, Any] = {"edges": [], "nodes": sorted(nodes, key=lambda n: n["id"])}
    cover, _ = cover_and_sheets(document, ["t.unit"])
    rows = json.loads(cover)["sheets"]
    assert [(r["file"], r["folder"], r["unit"]) for r in rows] == [
        ("map/LOOSE.json", "LOOSE", "t.unit::Loose")
    ]
    assert homes(document, ["t.unit"])[1] == {row["file"]: row for row in rows}


def test_a_project_with_two_folders_of_one_name_but_case_maps_and_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    plant(
        tmp_path,
        {
            "loose/l.go": "package loose\n\nfunc L() {}\n",
            "Loose/u.go": "package Loose\n\nfunc U() {}\n",
        },
    )
    _map(capsys)
    assert "map/Loose.json" in _sheet_files(tmp_path)
    assert "map/loose.json" not in _sheet_files(tmp_path)
    capsys.readouterr()
    assert main(["check-map"]) == 0, capsys.readouterr().out


def test_an_interrupted_single_file_write_leaves_the_old_map(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from periplus.errors import ExitCode
    from periplus.map import write_document

    _project(tmp_path)
    document = json.loads(_single(tmp_path, capsys))
    target = tmp_path / ".periplus" / "map.json"
    target.write_text("old\n")

    def half(self: Path, data: bytes) -> int:
        with self.open("wb") as handle:
            handle.write(data[: len(data) // 2])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", half)
    problems = write_document(document, target)
    assert [p.code for p in problems] == [ExitCode.OUTPUT_UNWRITABLE]
    assert target.read_text() == "old\n"


def test_the_writer_removes_its_own_leftover_temporary_sheets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _split(tmp_path, capsys)
    sheets = tmp_path / ".periplus" / "map"
    (sheets / "util").mkdir()
    (sheets / "util" / ".gone.json.tmp").write_text("{")
    (sheets / ".util.json.tmp").write_text("{")
    _map(capsys)
    assert not (sheets / ".util.json.tmp").exists()
    assert not (sheets / "util").exists()
    (sheets / ".util.json.tmp").write_text("{")
    _one_unit(tmp_path)
    _map(capsys)
    assert not sheets.exists()


def _one_unit(root: Path) -> None:
    """Leave the project one Go package, the root's, so its map is one file."""
    for folder in ("util", "internal", "api"):
        for file in (root / folder).rglob("*.go"):
            file.unlink()


def test_check_map_reports_a_sheet_left_beside_a_single_file_map(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    _one_unit(tmp_path)
    _map(capsys)
    plant(tmp_path, {".periplus/map/util.json": "{}\n"})
    capsys.readouterr()
    assert main(["check-map"]) == 30
    out = capsys.readouterr().out
    assert "map/util.json is under map/" in out and "delete it" in out, out


def test_a_single_file_over_a_cover_deletes_the_sheets_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from periplus.map import write_document

    single = _split(tmp_path, capsys)
    target = tmp_path / ".periplus" / "map.json"
    cover = target.read_text()

    def fail(self: Path, data: bytes) -> int:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patched:
        patched.setattr(Path, "write_bytes", fail)
        assert write_document(json.loads(single), target) != ()
    assert target.read_text() == cover
    assert _sheet_files(tmp_path) == []
    capsys.readouterr()
    assert main(["types"]) == 30
    assert "run periplus map" in capsys.readouterr().out


@pytest.mark.parametrize("split", [False, True])
def test_a_symlinked_map_is_written_through_its_target_and_keeps_its_mode(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], split: bool
) -> None:
    _project(tmp_path)
    if not split:
        _one_unit(tmp_path)
    real = tmp_path / "kept" / "real.json"
    real.parent.mkdir()
    real.write_text("{}\n")
    real.chmod(0o640)
    link = tmp_path / ".periplus" / "map.json"
    link.symlink_to(real)
    _map(capsys)
    assert link.is_symlink() and link.resolve() == real
    assert real.stat().st_mode & 0o777 == 0o640
    assert ("periplus_cover_version" in json.loads(real.read_text())) is split
    capsys.readouterr()
    assert main(["types"]) == 0


@pytest.mark.parametrize("damage", ["cut before the cover", "cover not json"])
def test_periplus_map_recovers_a_split_write_cut_or_a_damaged_cover(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    import periplus.sheets

    _project(tmp_path)
    target = tmp_path / ".periplus" / "map.json"
    if damage == "cut before the cover":
        replace = periplus.sheets.replace_file

        def cut(path: Path, data: bytes) -> None:
            if path.name == "map.json":
                raise OSError(28, "No space left on device")
            replace(path, data)

        with monkeypatch.context() as patched:
            patched.setattr(periplus.sheets, "replace_file", cut)
            capsys.readouterr()
            assert main(["map"]) == 27
        assert not target.exists() and _sheet_files(tmp_path)
    else:
        _map(capsys)
        target.write_text("{not json")
    _map(capsys)
    capsys.readouterr()
    assert main(["check-map"]) == 0, capsys.readouterr().out


def test_periplus_map_after_a_damaged_cover_deletes_the_sheets_the_new_map_does_not_use(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import shutil

    _project(tmp_path)
    _map(capsys)
    target = tmp_path / ".periplus" / "map.json"
    target.write_text("{not json")
    plant(tmp_path, {".periplus/kept.json": "{}\n"})
    shutil.rmtree(tmp_path / "api")
    _map(capsys)
    capsys.readouterr()
    assert main(["check-map"]) == 0, capsys.readouterr().out
    assert (tmp_path / ".periplus" / "kept.json").read_text() == "{}\n"


def test_no_command_writes_into_the_map_folder_beside_a_single_file_map(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path)
    _one_unit(tmp_path)
    _map(capsys)
    capsys.readouterr()
    assert main(["map", "--output", ".periplus/map/new.json"]) == 27
    assert "where a map's sheets are written; choose another file" in capsys.readouterr().out
    assert (
        main(
            [
                "slice",
                "--from",
                "go.function::example.com/app.main",
                "--out",
                ".periplus/map/piece.json",
            ]
        )
        == 27
    )
    assert "where a map's sheets are written; choose another file" in capsys.readouterr().out
    assert not (tmp_path / ".periplus" / "map").exists()


@pytest.mark.parametrize(
    "command",
    [
        ["slice", "--from", "go.function::example.com/app.main"],
        ["extract", "go.function::example.com/app.main"],
        ["join", ".periplus/map.json", "one.json"],
        ["common", ".periplus/map.json", "one.json"],
        ["minus", ".periplus/map.json", "one.json"],
    ],
)
def test_every_command_that_writes_a_map_writes_one_item_per_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    _split(tmp_path, capsys)
    capsys.readouterr()
    assert main([*command, "--out", "out.json"]) == 0
    text = (tmp_path / "out.json").read_text()
    lines = {line.removesuffix(",") for line in text.splitlines()}
    written = json.loads(text)
    assert text == render(written)
    # The map minus itself is empty; the others hold nodes.
    assert bool(written["nodes"]) is (command[0] != "minus")
    for item in [*written["nodes"], *written["edges"]]:
        assert json.dumps(item, sort_keys=True, separators=(",", ":")) in lines, item
    assert not any(line.startswith(" ") for line in text.splitlines())


@pytest.mark.parametrize(
    "command",
    [
        ["map", "--output"],
        ["slice", "--from", "go.function::example.com/app.main", "--out"],
        ["extract", "go.function::example.com/app.main", "--out"],
        ["join", ".periplus/map.json", "one.json", "--out"],
        ["common", ".periplus/map.json", "one.json", "--out"],
        ["minus", ".periplus/map.json", "one.json", "--out"],
    ],
)
def test_no_command_writes_one_file_into_the_sheet_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    _split(tmp_path, capsys)
    capsys.readouterr()
    assert main([*command, ".periplus/map/new.json"]) == 27
    assert "where a map's sheets are written; choose another file" in capsys.readouterr().out
    assert not (tmp_path / ".periplus" / "map" / "new.json").exists()


def test_single_prints_a_cover_and_its_single_file_as_the_same_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    single = _split(tmp_path, capsys)
    capsys.readouterr()
    split = (main(["single"]), capsys.readouterr())
    whole = (main(["single", "--map", "one.json"]), capsys.readouterr())
    assert (split[0], split[1].out, split[1].err) == (0, single, "")
    assert (whole[0], whole[1].out, whole[1].err) == (0, single, "")


def test_single_out_writes_the_single_file_and_refuses_the_map_it_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    single = _split(tmp_path, capsys)
    assert main(["single", "--out", "again.json"]) == 0
    assert (tmp_path / "again.json").read_text() == single
    assert main(["single", "--out", ".periplus/map.json"]) == 27
    assert main(["single", "--out", ".periplus/map/x.json"]) == 27


def test_single_refuses_a_damaged_cover(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _split(tmp_path, capsys)
    sheet = tmp_path / ".periplus" / "map" / "util.json"
    sheet.write_text(sheet.read_text().replace("inner", "outer"))
    capsys.readouterr()
    assert main(["single"]) == 30
    out = capsys.readouterr()
    assert out.out == "" and "does not match its digest" in out.err, out


def test_a_linked_map_folder_is_not_walked_for_files_to_delete(tmp_path: Path) -> None:
    from periplus.sheets import sheet_files

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.json").write_text("{}", encoding="utf-8")
    project = tmp_path / "project" / ".periplus"
    project.mkdir(parents=True)
    (project / "map").symlink_to(elsewhere, target_is_directory=True)
    assert sheet_files(project) == set()
