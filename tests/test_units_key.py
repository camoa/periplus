"""A pack file's ``units`` key lists node types; each must be one the pack or a rutter it depends on
declares, and the loaded rules carry the names."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_demo_a_support import pin, plant, rutter

from periplus.cli import main
from periplus.engine.check import checked
from periplus.manifest import resolve_pack_order
from periplus.preflight import check_runtime_dependencies
from periplus.resolution import resolve

MANIFEST = "pack: app\nversion: 0.0.1\ndepends: [go_basic]\n"


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "_config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home"))


def _project(root: Path, units: str) -> None:
    rutter(root, "app", MANIFEST, {"units.yaml": f"units: {units}\n"})
    pin(root, "go_basic@0.1.2", "app@0.0.1")
    settings = root / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text() + "values:\n  go_module: example.com/app\n")
    plant(root, {"main.go": "package main\n"})


def _validate(capsys: pytest.CaptureFixture[str]) -> tuple[int, list[tuple[int, str]]]:
    capsys.readouterr()
    code = main(["validate", "app", "--format", "json"])
    report = json.loads(capsys.readouterr().out)
    assert report["errors"] == []
    return code, [(p["code"], p["message"]) for p in report["problems"]]


def test_a_type_a_dependency_declares_is_a_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, "[go.package]")
    assert _validate(capsys) == (0, [])
    resolution = resolve(start=tmp_path, env={}, dependencies=check_runtime_dependencies())
    packs, _ = resolve_pack_order(resolution.packs, resolution.candidates)
    rule_set, problems = checked(packs, require_values=False)
    assert problems == []
    assert rule_set is not None and rule_set.units == ("go.package",)


def test_a_type_no_visible_pack_declares_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, "[go.package, no.such]")
    code, problems = _validate(capsys)
    assert code != 0
    assert problems == [
        (
            19,
            "app/rules/units.yaml: units lists no.such, which neither app nor a rutter it "
            "depends on declares",
        )
    ]
