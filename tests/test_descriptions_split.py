"""The descriptions reader merges .periplus/descriptions.yaml with each file under
.periplus/descriptions/, so every command prints what it prints for the one merged file."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_navigate_fingerprint import DESCRIBED, _project

from periplus.cli import main

NOT_A_MAP = 30
#: The entries of DESCRIBED for the code in folder m, and the rest.
FOLDER_M = """\
nodes:
  meth::C::run:
    text: Runs the
      cart.
    file: m/C.php
    line: 4
  "meth::C::go":
    file: m/C.php
    line: 8   # where it starts
    text: Returns one.
edges:
- from: meth::C::run
  kind: calls
  to: meth::C::go
  text: Calls go.
  file: m/C.php
  line: 5
"""
REST = """\
# Written by hand; this comment stays.
nodes:
  gone::x:
    text: Gone.
    file: m/old.php
    line: 1
"""
COMMANDS = [
    ["show", "meth::C::run"],
    ["show", "meth::C::go"],
    ["find", "cart"],
    ["find", "go", "--edges"],
    ["undescribed"],
    ["undescribed", "--ids"],
    ["stale"],
    ["stamp"],
    ["stale"],
    ["stamp", "--all"],
]


def _split(root: Path, rest: str = REST, folder: str = FOLDER_M) -> Path:
    path = _project(root, rest)
    (root / ".periplus/descriptions").mkdir()
    (root / ".periplus/descriptions/m.yaml").write_text(folder, encoding="utf-8")
    return path


def _out(capsys: pytest.CaptureFixture[str], root: Path, args: list[str]) -> tuple[int, str]:
    code = main([*args, "--map", str(root / ".periplus/map.json")])
    captured = capsys.readouterr()
    return code, (captured.out + captured.err).replace(str(root), "ROOT")


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_every_command_prints_the_same_from_split_files_as_from_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fmt: str
) -> None:
    one, split = tmp_path / "one", tmp_path / "split"
    one.mkdir()
    split.mkdir()
    _project(one)
    _split(split)

    for args in COMMANDS:
        args = args if "--ids" in args else [*args, "--format", fmt]
        assert _out(capsys, split, args) == _out(capsys, one, args), args
    assert "fingerprint" in (split / ".periplus/descriptions/m.yaml").read_text(encoding="utf-8")


def test_only_a_folder_file_is_still_a_descriptions_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _split(tmp_path)
    (tmp_path / ".periplus/descriptions.yaml").unlink()

    code, out = _out(capsys, tmp_path, ["stale"])
    assert code == 0
    assert "2 node entries" in out
    code, out = _out(capsys, tmp_path, ["stamp"])
    assert (code, "stamped 2 node entries" in out) == (0, True)


def test_a_node_entry_in_two_files_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _split(tmp_path, DESCRIBED)

    code, out = _out(capsys, tmp_path, ["show", "meth::C::run"])
    assert code == NOT_A_MAP
    assert (
        "ROOT/.periplus/descriptions/m.yaml: the node entry meth::C::run is also in "
        "ROOT/.periplus/descriptions.yaml"
    ) in out
    assert "description: none" in out


def test_a_bad_folder_file_is_refused_by_its_own_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _split(tmp_path, folder="nodes: [unclosed\n")

    code, out = _out(capsys, tmp_path, ["undescribed"])
    assert code == NOT_A_MAP
    assert "ROOT/.periplus/descriptions/m.yaml is not readable YAML" in out


def test_a_map_outside_a_project_reads_no_descriptions_folder_beside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "p").mkdir()
    loose = tmp_path / "loose"
    (loose / "descriptions").mkdir(parents=True)
    (loose / "map.json").write_bytes(_project(tmp_path / "p").read_bytes())
    (loose / "descriptions.yaml").write_text(REST, encoding="utf-8")
    (loose / "descriptions/m.yaml").write_text(FOLDER_M, encoding="utf-8")
    capsys.readouterr()
    with_folder = (main(["show", "meth::C::run", "--map", str(loose / "map.json")]),)
    with_folder += (capsys.readouterr().out,)
    (loose / "descriptions/m.yaml").unlink()
    without = (main(["show", "meth::C::run", "--map", str(loose / "map.json")]),)
    without += (capsys.readouterr().out,)
    assert with_folder == without
    assert "Runs the" not in with_folder[1]
