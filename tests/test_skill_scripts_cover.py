"""The skill scripts gap_read.py and measure.py read a cover through ``periplus single``, as the
single file."""

from __future__ import annotations

import json
import os
import runpy
import sys
from pathlib import Path

import pytest
from test_demo_a_support import pin, plant

from periplus.cli import main

SKILLS = Path(__file__).resolve().parent.parent / "src" / "periplus" / "skills"
GAP_READ = SKILLS / "periplus-gaps" / "scripts" / "gap_read.py"
MEASURE = SKILLS / "periplus-rutter" / "scripts" / "measure.py"

GO = {
    "main.go": 'package main\n\nimport (\n\t"fmt"\n\n\t"example.com/app/util"\n)\n\n'
    'func main() {\n\tutil.Help()\n\tfmt.Println("x")\n\thelper()\n}\n\nfunc helper() {}\n',
    "util/util.go": "package util\n\nfunc Help() { inner() }\n\nfunc inner() {}\n",
    "api/v1/v1.go": "package v1\n\nfunc F() {}\n",
}


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "_config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    # The scripts run the periplus on PATH; this is the one under test.
    monkeypatch.setenv("PATH", f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}")


def _split(root: Path, capsys: pytest.CaptureFixture[str]) -> tuple[Path, Path]:
    """The project mapped as a cover with sheets, and the same run as one file."""
    pin(root, "go_basic@0.1.1")
    settings = root / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text() + "values:\n  go_module: example.com/app\n")
    plant(root, GO)
    assert main(["map", "--output", "one.json"]) == 0
    assert main(["map"]) == 0
    capsys.readouterr()
    cover = root / ".periplus" / "map.json"
    assert "periplus_cover_version" in json.loads(cover.read_text())
    return cover, root / "one.json"


def _run(script: Path, args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    code = runpy.run_path(str(script), run_name="script")["main"](args)
    out = capsys.readouterr()
    return code, out.out + out.err


def test_gap_read_prints_the_same_report_from_a_cover_and_from_one_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cover, one = _split(tmp_path, capsys)
    from_one = _run(GAP_READ, [str(one)], capsys)
    assert from_one[0] == 0 and "Resolution gaps" in from_one[1]
    assert _run(GAP_READ, [str(cover)], capsys) == from_one


def test_gap_read_skipped_lists_the_rows_with_no_edge_at_their_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cover, one = _split(tmp_path, capsys)
    edge = json.loads(one.read_text())["edges"][0]["locations"][0]
    report = tmp_path / "report.json"
    rows = [
        {"file": edge["file"], "line": edge["line"], "rule": "r1", "reason": "held"},
        {"file": "main.go", "line": 999, "rule": "r2", "reason": "no edge here"},
    ]
    report.write_text(json.dumps({"skipped": rows}))
    expected = (0, "main.go 999 r2 no edge here\n")
    assert _run(GAP_READ, [str(one), "--skipped", str(report)], capsys) == expected
    assert _run(GAP_READ, [str(cover), "--skipped", str(report)], capsys) == expected


def test_measure_prints_the_same_from_covers_and_from_single_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cover, one = _split(tmp_path, capsys)
    before = tmp_path / "before"
    before.mkdir()
    (before / "map.json").write_bytes(cover.read_bytes())
    for sheet in (tmp_path / ".periplus" / "map").rglob("*.json"):
        target = before / sheet.relative_to(tmp_path / ".periplus")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(sheet.read_bytes())
    old_one = tmp_path / "old-one.json"
    old_one.write_bytes(one.read_bytes())
    plant(tmp_path, {"api/v1/w.go": "package v1\n\nfunc G() { F() }\n"})
    assert main(["map", "--output", "one.json"]) == 0
    assert main(["map"]) == 0
    from_one = _run(MEASURE, [str(old_one), str(one), "go_basic/function"], capsys)
    assert from_one[0] == 0 and "added nodes  1" in from_one[1]
    assert _run(MEASURE, [str(before / "map.json"), str(cover), "go_basic/function"], capsys) == (
        from_one
    )


@pytest.mark.parametrize("script", [GAP_READ, MEASURE])
def test_a_script_refuses_a_cover_whose_sheet_was_edited(
    script: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cover, _ = _split(tmp_path, capsys)
    sheet = cover.parent / json.loads(cover.read_text())["sheets"][0]["file"]
    sheet.write_text(sheet.read_text().replace('"nodes"', '"nodes" ', 1))
    args = [str(cover)] if script == GAP_READ else [str(cover), str(cover)]
    code, out = _run(script, args, capsys)
    assert code == 2 and "does not match its digest" in out, out


@pytest.mark.parametrize("script", [GAP_READ, MEASURE])
@pytest.mark.parametrize("fault", ["sheet twice", "node twice"])
def test_a_script_refuses_a_sheet_listed_twice_or_a_node_in_two_sheets(
    script: Path, fault: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from periplus.engine.emit import render
    from periplus.mapshared import short_digest

    cover_path, _ = _split(tmp_path, capsys)
    cover = json.loads(cover_path.read_text())
    rows = {row["file"]: row for row in cover["sheets"]}
    if fault == "sheet twice":
        cover["sheets"].append(rows["map/util.json"])
        says = f"{cover_path} lists the sheet map/util.json twice; run periplus map"
    else:
        node = json.loads((cover_path.parent / "map/util.json").read_text())["nodes"][0]
        v1 = json.loads((cover_path.parent / "map/api/v1.json").read_text())
        v1["nodes"] = sorted([*v1["nodes"], node], key=lambda n: n["id"])
        text = render(v1)
        (cover_path.parent / "map/api/v1.json").write_text(text)
        rows["map/api/v1.json"]["digest"] = short_digest(text.encode("utf-8"))
        says = (
            f"{cover_path}: the node {node['id']} is in map/api/v1.json and in map/util.json; "
            "run periplus map"
        )
    cover_path.write_text(render(cover))
    args = [str(cover_path)] if script == GAP_READ else [str(cover_path), str(cover_path)]
    code, out = _run(script, args, capsys)
    assert code == 2 and says in out, out


@pytest.mark.parametrize("script", [GAP_READ, MEASURE])
@pytest.mark.parametrize("key", ["digest", "file"])
def test_a_script_refuses_a_cover_row_missing_its_digest_or_file(
    script: Path, key: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from periplus.engine.emit import render

    cover_path, _ = _split(tmp_path, capsys)
    cover = json.loads(cover_path.read_text())
    del cover["sheets"][0][key]
    cover_path.write_text(render(cover))
    args = [str(cover_path)] if script == GAP_READ else [str(cover_path), str(cover_path)]
    code, out = _run(script, args, capsys)
    assert code == 2 and "cannot read" in out and "damaged cover" in out, out


@pytest.mark.parametrize("script", [GAP_READ, MEASURE])
@pytest.mark.parametrize("damage", ["missing", "not an object"])
def test_a_script_refuses_a_cover_whose_map_key_is_missing_or_not_an_object(
    script: Path, damage: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from periplus.engine.emit import render

    cover_path, _ = _split(tmp_path, capsys)
    cover = json.loads(cover_path.read_text())
    if damage == "missing":
        del cover["map"]
    else:
        cover["map"] = ["x"]
    cover_path.write_text(render(cover))
    args = [str(cover_path)] if script == GAP_READ else [str(cover_path), str(cover_path)]
    code, out = _run(script, args, capsys)
    assert code == 2 and "cannot read" in out and "damaged cover" in out, out


@pytest.mark.parametrize("script", [GAP_READ, MEASURE])
def test_a_script_says_it_cannot_read_a_cover_when_periplus_is_missing(
    script: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cover, _ = _split(tmp_path, capsys)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    args = [str(cover)] if script == GAP_READ else [str(cover), str(cover)]
    code, out = _run(script, args, capsys)
    assert code == 2 and "cannot read" in out and "periplus single cannot run" in out, out
