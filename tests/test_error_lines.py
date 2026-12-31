"""An error prints as a sentence, ``error 31: ...``, in every command's text form; and an id
prints with the backslashes the code writes, in every command's text form."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from _navigate import _document, _edge, _node

from periplus.cli import main
from periplus.errors import ExitCode, Problem
from periplus.report import _escape

CART = "app.type::Shop\\nice\\Cart"
RUN = f"{CART}::run"


def _project(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    call = _edge("app_calls", RUN, "app.type::Shop\\Total", 4)
    call["attributes"] = {"argument": "Shop\\Total"}
    held = _node(CART, "app.type", line=2, attributes={"parent": "Shop\\Base", "tags": ["a\\b"]})
    nodes = [held, _node(RUN, "app.method", line=3), _node("app.type::Shop\\Total", "app.type")]
    edges = [_edge("app_has_method", CART, RUN, 3), call]
    document = _document(nodes, edges, {"from": ["app_calls"], "none": ["app_has_method"]},
                         grouping_kinds=["app_has_method"], part_types=["app.method"])
    (root / ".periplus").mkdir()
    (root / ".periplus" / "map.json").write_text(json.dumps(document))
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: []\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(root / "none"))


COMMANDS = [
    ["find", "cart"], ["find", CART, "--ids"], ["show", CART], ["show", RUN],
    ["neighbors", RUN], ["neighbors", RUN, "--full"], ["neighbors", RUN, "--raw"],
    ["affected", "Total"], ["reach", RUN], ["depth", RUN], ["only", RUN], ["hubs", RUN],
    ["members", CART], ["pieces", CART, RUN], ["count", CART, "Shop\\No"], ["files", CART],
    ["in", "src/a.php"], ["at", "src/a.php:3"], ["path", RUN, "app.type::Shop\\Total"],
    ["slice", CART], ["order", CART, RUN], ["undescribed"], ["types"], ["legend"],
    ["show", "Shop\\nope"], ["export", "--format", "mermaid"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=" ".join)
def test_text_output_writes_each_backslash_once(
    command: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _project(tmp_path, monkeypatch)
    main(command)
    out = "".join(capsys.readouterr())
    assert "\\\\" not in out, out


def test_both_forms_of_an_id_are_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _project(tmp_path, monkeypatch)
    for given in (CART, CART.replace("\\", "\\\\")):
        assert main(["show", given]) == ExitCode.OK
        assert capsys.readouterr().out.splitlines()[0] == f"periplus show {CART}"


def test_a_text_with_a_control_character_is_escaped_whole() -> None:
    assert _escape("Shop\\nice") == "Shop\\nice"
    assert _escape("Shop\\nice\n") == "Shop\\\\nice\\n"


REFUSED = [
    (["show", "nope"], ExitCode.NODE_NOT_FOUND),
    (["neighbors", "nope"], ExitCode.NODE_NOT_FOUND),
    (["path", "nope", "nope"], ExitCode.NODE_NOT_FOUND),
    (["find", "x", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["types", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["check-map", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["fresh", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["export", "--format", "dot", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["single", "--map", "gone.json"], ExitCode.MAP_NOT_FOUND),
    (["init"], ExitCode.TARGET_EXISTS),
    (["status", "--settings", "gone.yml"], ExitCode.NO_SETTINGS),
    (["map", "--settings", "gone.yml"], ExitCode.NO_SETTINGS),
    (["validate", "gone"], ExitCode.PACK_UNKNOWN),
    (["spec", "gone"], ExitCode.PACK_UNKNOWN),
]


@pytest.mark.parametrize(("command", "code"), REFUSED, ids=str)
def test_an_error_line_names_its_code_in_words(
    command: list[str], code: ExitCode, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _project(tmp_path, monkeypatch)
    assert main(command) == code
    text = "".join(capsys.readouterr())
    assert re.search(rf"^ *error {int(code)}: \w", text, re.M), text
    assert not re.search(rf"^ *{int(code)} ", text, re.M), text


def test_grammars_install_names_the_code_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _project(tmp_path, monkeypatch)
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: ['gone@0.0.1']\n"
    )
    monkeypatch.delenv("PERIPLUS_NO_INSTALL")
    main(["grammars", "install"])
    assert capsys.readouterr().out.startswith("error 5: ")


def test_a_checked_rutter_with_a_problem_names_the_code() -> None:
    from periplus.update import Checked, UpdateReport, render_checked

    problem = Problem(ExitCode.SCHEMA_INVALID, "a key is wrong", {})
    report = UpdateReport((), (), (), checked=(Checked("own@0.0.1", (problem,)),))
    code = int(ExitCode.SCHEMA_INVALID)
    assert render_checked(report) == f"checked own@0.0.1: error {code}: a key is wrong\n"


@pytest.mark.parametrize("command", [["find", "x"], ["types"], ["legend"]])
def test_a_command_that_read_no_map_says_only_that(
    command: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = tmp_path / "gone.json"

    assert main([*command, "--map", str(gone)]) == 29
    assert capsys.readouterr().out.splitlines() == [
        f"periplus {command[0]}",
        f"error 29: no map at {gone}; run periplus map",
    ]
