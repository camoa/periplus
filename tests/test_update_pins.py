"""``periplus update`` and a pack pinned at one version under two roots."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from periplus.cli import main
from periplus.errors import ExitCode


def _site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pins: list[str]) -> Path:
    """A project pinning ``pins``, one extra root named in ``pack_paths``, and a user config dir."""
    root = tmp_path / "project"
    (root / ".periplus" / "packs").mkdir(parents=True)
    listing = "".join(f"  - {pin}\n" for pin in pins)
    (root / ".periplus" / "settings.yml").write_text(
        f"packs:\n{listing}pack_paths:\n  - ../extra\n", encoding="utf-8"
    )
    (tmp_path / "extra").mkdir()
    config = tmp_path / "userconf"
    config.mkdir()
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(config))
    monkeypatch.chdir(root)
    return root


def test_distinct_pins_in_two_roots_print_what_they_printed_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _site(tmp_path, monkeypatch, ["alpha@1.0.0", "beta@1.0.0"])
    _rutter(root / ".periplus" / "packs", "alpha")
    _rutter(tmp_path / "extra", "beta")

    code = main(["update"])

    assert code == 0
    assert capsys.readouterr().out == (
        "kept alpha@1.0.0: shipped from the project's own rutters\n"
        "kept beta@1.0.0: shipped from a pack_paths root\n"
        "checked alpha@1.0.0: loads\n"
    )


def test_one_pin_in_two_roots_exits_with_the_duplicate_code_and_names_both_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _site(tmp_path, monkeypatch, ["dup@1.0.0"])
    (root / ".periplus" / "packs" / "dup@1.0.0").mkdir()
    (tmp_path / "extra" / "dup@1.0.0").mkdir()

    code = main(["update"])

    assert code == ExitCode.PIN_DUPLICATED
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "the rutter directory 'dup@1.0.0' was found under more than one root"
    assert [line.strip() for line in lines[1:]] == [
        str(root / ".periplus" / "packs"),
        str(tmp_path / "extra"),
    ]


def test_roots_whose_names_hold_a_comma_and_space_print_whole_one_per_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "project, one"
    (root / ".periplus" / "packs" / "dup@1.0.0").mkdir(parents=True)
    (tmp_path / "extra, two" / "dup@1.0.0").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text(
        "packs:\n  - dup@1.0.0\npack_paths:\n  - ../extra, two\n", encoding="utf-8"
    )
    config = tmp_path / "userconf"
    config.mkdir()
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(config))
    monkeypatch.chdir(root)

    code = main(["update"])

    assert code == ExitCode.PIN_DUPLICATED
    lines = capsys.readouterr().out.splitlines()
    assert [line.strip() for line in lines[1:]] == [
        str(root / ".periplus" / "packs"),
        str(tmp_path / "extra, two"),
    ]


_BROKEN_RULE = """rules:
- rule: r
  reads: file
  in: [source]
  match: {file: '**', filetype: text}
  id: {template: '{path}'}
  emits: [{node: {type: nowhere.thing}}]
  confidence: declared
"""


def _rutter(packs: Path, name: str, rules: str | None = None) -> None:
    """A project rutter ``name@1.0.0`` under ``packs``, with ``rules`` as its one rule file."""
    directory = packs / f"{name}@1.0.0"
    directory.mkdir()
    (directory / "pack.yaml").write_text(
        f"pack: {name}\nversion: 1.0.0\ndepends: []\n", encoding="utf-8"
    )
    if rules is not None:
        (directory / "rules.yaml").write_text(rules, encoding="utf-8")


def test_each_project_rutter_is_checked_and_the_lowest_problem_code_is_the_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _site(tmp_path, monkeypatch, ["good@1.0.0", "bad@1.0.0"])
    _rutter(root / ".periplus" / "packs", "good")
    _rutter(root / ".periplus" / "packs", "bad", _BROKEN_RULE)

    code = main(["update"])

    assert code == ExitCode.UNDECLARED_TYPE
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == [
        "kept good@1.0.0: shipped from the project's own rutters",
        "kept bad@1.0.0: shipped from the project's own rutters",
    ]
    assert lines[2] == "checked good@1.0.0: loads"
    assert [": ".join(line.split(": ")[:2]) for line in lines[3:]] == [
        "checked bad@1.0.0: error 23",
        "checked bad@1.0.0: error 26",
    ]
    assert "nowhere.thing" in lines[3]


def test_a_schema_error_of_a_project_rutter_is_reported_with_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _site(tmp_path, monkeypatch, ["bad@1.0.0"])
    _rutter(root / ".periplus" / "packs", "bad", _BROKEN_RULE.replace(", filetype: text", ""))

    code = main(["update"])

    assert code == ExitCode.SCHEMA_INVALID
    out = capsys.readouterr().out
    assert "checked bad@1.0.0: error 16: bad/rules.yaml $.rules[0].match: " in out
    assert "'filetype' is a required property" in out


def test_the_json_form_carries_the_check_under_its_own_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _site(tmp_path, monkeypatch, ["good@1.0.0", "bad@1.0.0"])
    _rutter(root / ".periplus" / "packs", "good")
    _rutter(root / ".periplus" / "packs", "bad", _BROKEN_RULE)

    code = main(["update", "--format", "json"])

    assert code == ExitCode.UNDECLARED_TYPE
    report = json.loads(capsys.readouterr().out)
    assert set(report) == {"changed", "kept", "problems", "checked"}
    assert report["checked"][0] == {"pin": "good@1.0.0", "problems": []}
    assert report["checked"][1]["pin"] == "bad@1.0.0"
    assert [p["code"] for p in report["checked"][1]["problems"]] == [23, 26]


def test_a_project_without_its_own_rutters_prints_nothing_new(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _site(tmp_path, monkeypatch, ["beta@1.0.0"])
    (tmp_path / "extra" / "beta@1.0.0").mkdir()

    code = main(["update"])

    assert code == 0
    assert capsys.readouterr().out == "kept beta@1.0.0: shipped from a pack_paths root\n"
