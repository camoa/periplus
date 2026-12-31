"""A ``<name>@latest`` pin follows the highest version of the rutter on the rutter search path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from test_demo_a_support import plant

from periplus.cli import main
from periplus.errors import ExitCode
from periplus.fresh import FreshReport
from periplus.fresh import render_json as fresh_json
from periplus.fresh import render_text as fresh_text
from periplus.fresh import run as fresh
from periplus.manifest import resolve_pack_order
from periplus.map import run as build
from periplus.preflight import check_runtime_dependencies
from periplus.resolution import ResolutionReport, resolve
from periplus.validate import validate

RULES = r"""node_types:
- {name: kit.word, id_namespace: kit.word}
rules:
- rule: word
  reads: file
  in: [src]
  match: {file: '*', filetype: t, text: '(?m)^(?<name>\w+)$'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.word}}]
  confidence: declared
"""


def _manifest(pack: str, version: str, depends: str = "[]") -> str:
    return (
        f"pack: {pack}\nversion: {version}\ndepends: {depends}\nfolders:\n  src: ./src/**\n"
        "files:\n  types:\n    t:\n      endings: [t]\n      reader: text\n"
    )


def _kit(folder: Path, version: str) -> None:
    """``kit@<version>`` under ``folder``, its rules the same at every version."""
    plant(
        folder / f"kit@{version}",
        {"pack.yaml": _manifest("kit", version), "rules/kit.yaml": RULES},
    )


def _env(root: Path) -> dict[str, str]:
    return {"PERIPLUS_CONFIG_DIR": str(root / "config")}


def _project(root: Path, pins: str, versions: tuple[str, ...] = ("0.9.0", "0.10.0")) -> Path:
    for version in versions:
        _kit(root / ".periplus/packs", version)
    plant(
        root,
        {
            ".periplus/settings.yml": f"periplus_version: 0\npacks: [{pins}]\n",
            "src/a.t": "alpha\nbeta\n",
        },
    )
    return root


def _resolved(root: Path) -> ResolutionReport:
    return resolve(start=root, env=_env(root), dependencies=check_runtime_dependencies())


def _map(root: Path) -> None:
    report = build(start=root, env=_env(root), dependencies=check_runtime_dependencies())
    assert report.problems == (), report.problems


def test_latest_takes_the_highest_version_by_number_not_by_text(tmp_path: Path) -> None:
    resolution = _resolved(_project(tmp_path, "kit@latest"))
    assert resolution.problems == ()
    assert [(m.pin, m.name.version) for m in resolution.packs] == [("kit@latest", "0.10.0")]
    assert resolution.packs[0].path.endswith("kit@0.10.0")


def test_a_map_from_latest_is_byte_identical_to_the_map_from_the_exact_pin(
    tmp_path: Path,
) -> None:
    latest = _project(tmp_path / "latest", "kit@latest")
    exact = _project(tmp_path / "exact", "kit@0.10.0")
    _map(latest)
    _map(exact)
    for name in ("map.json", "map.inputs.json"):
        written = (latest / ".periplus" / name).read_bytes()
        assert written == (exact / ".periplus" / name).read_bytes(), name
        assert b"latest" not in written, name
        assert b"0.10.0" in written, name


def test_latest_with_no_version_installed_exits_5_saying_so(tmp_path: Path) -> None:
    resolution = _resolved(_project(tmp_path, "nope@latest"))
    assert resolution.exit_code == ExitCode.PIN_UNMATCHED
    assert [p.message for p in resolution.problems] == [
        "no version of 'nope' is installed on the rutter search path"
    ]


@pytest.mark.parametrize(
    "other", ["1.0.0-rc1", "1.1", "v2.0.0", "abc", "latest", "9.0.0.1", " 2.0.0"]
)
def test_only_a_version_of_three_numbers_takes_part(tmp_path: Path, other: str) -> None:
    root = _project(tmp_path, "kit@latest", versions=("1.0.0",))
    (root / f".periplus/packs/kit@{other}").mkdir()
    resolution = _resolved(root)
    assert resolution.problems == ()
    assert [m.entry for m in resolution.packs] == ["kit@1.0.0"]


@pytest.mark.parametrize("folder", ["kit@1.1", "kit@latest"])
def test_a_name_with_no_valid_version_is_not_installed(tmp_path: Path, folder: str) -> None:
    root = _project(tmp_path, "kit@latest", versions=())
    (root / ".periplus/packs" / folder).mkdir(parents=True)
    resolution = _resolved(root)
    assert [p.message for p in resolution.problems] == [
        "no version of 'kit' is installed on the rutter search path"
    ]


def test_the_first_root_holding_the_name_wins_over_a_higher_version_further_on(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path, "kit@latest", versions=("0.9.0",))
    _kit(tmp_path / "config/packs", "0.10.0")
    resolution = _resolved(root)
    assert resolution.problems == ()
    assert [(m.root.kind, m.entry) for m in resolution.packs] == [("project", "kit@0.9.0")]


def test_a_later_root_serves_latest_when_the_first_holds_no_copy(tmp_path: Path) -> None:
    root = _project(tmp_path, "kit@latest", versions=())
    (root / ".periplus/packs").mkdir(parents=True)
    _kit(tmp_path / "config/packs", "0.9.0")
    _kit(tmp_path / "config/packs", "0.10.0")
    resolution = _resolved(root)
    assert resolution.problems == ()
    assert [(m.root.kind, m.entry) for m in resolution.packs] == [("user", "kit@0.10.0")]


def test_the_same_version_under_two_roots_is_no_clash_for_latest_and_stays_one_for_an_exact_pin(
    tmp_path: Path,
) -> None:
    latest = _project(tmp_path / "latest", "kit@latest")
    _kit(tmp_path / "latest/config/packs", "0.10.0")
    resolution = _resolved(latest)
    assert resolution.problems == ()
    assert [(m.root.kind, m.entry) for m in resolution.packs] == [("project", "kit@0.10.0")]
    exact = _project(tmp_path / "exact", "kit@0.10.0")
    _kit(tmp_path / "exact/config/packs", "0.10.0")
    assert _resolved(exact).exit_code == ExitCode.PIN_DUPLICATED


def test_latest_beside_an_exact_pin_of_another_version_is_refused_naming_both(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path, "kit@latest, kit@0.9.0")
    resolution = _resolved(root)
    assert resolution.problems == ()
    order, problems = resolve_pack_order(resolution.packs, resolution.candidates)
    assert [p.code for p in problems] == [ExitCode.DEPENDS_DUPLICATED]
    assert problems[0].message == "the rutter name 'kit' is carried by more than one directory"


@pytest.mark.parametrize("pins", ["kit@latest, kit@latest", "kit@latest, kit@0.10.0"])
def test_two_pins_that_resolve_to_one_folder_load_it_once(tmp_path: Path, pins: str) -> None:
    root = _project(tmp_path, pins)
    resolution = _resolved(root)
    order, problems = resolve_pack_order(resolution.packs, resolution.candidates)
    assert (problems, [p.path.rsplit("/", 1)[1] for p in order]) == ((), ["kit@0.10.0"])


def test_a_dependency_resolves_to_the_version_a_latest_pin_chose(tmp_path: Path) -> None:
    root = _project(tmp_path, "app@1.0.0, kit@latest")
    plant(root / ".periplus/packs/app@1.0.0", {"pack.yaml": _manifest("app", "1.0.0", "[kit]")})
    resolution = _resolved(root)
    order, problems = resolve_pack_order(resolution.packs, resolution.candidates)
    assert problems == ()
    assert [(p.name.pack, p.name.version) for p in order] == [("kit", "0.10.0"), ("app", "1.0.0")]


@pytest.mark.parametrize("requested", ["kit", "kit@latest"])
def test_validate_takes_the_copy_a_latest_pin_names(tmp_path: Path, requested: str) -> None:
    root = _project(tmp_path, "kit@latest")
    report = validate(root, _env(root), check_runtime_dependencies(), requested)
    assert (report.version, report.problems) == ("0.10.0", ())


def test_validate_latest_with_no_pin_takes_the_highest_copy(tmp_path: Path) -> None:
    root = _project(tmp_path, "kit@0.9.0")
    report = validate(root, _env(root), check_runtime_dependencies(), "kit@latest")
    assert (report.version, report.problems) == ("0.10.0", ())


def test_update_leaves_a_latest_pin_and_says_what_it_follows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, "kit@latest")
    before = (root / ".periplus/settings.yml").read_bytes()
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.chdir(root)
    assert main(["update"]) == 0
    assert capsys.readouterr().out == "kept kit@latest: follows the latest installed, 0.10.0\n"
    assert main(["update", "--format", "json"]) == 0
    kept = json.loads(capsys.readouterr().out)["kept"]
    assert kept == [{"pin": "kit@latest", "reason": "follows the latest installed, 0.10.0"}]
    assert (root / ".periplus/settings.yml").read_bytes() == before


def test_status_shows_the_pin_as_written_and_the_version_it_resolves_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, "kit@latest")
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.chdir(root)
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    matched = out.split("Matched rutters:\n")[1].splitlines()[0].split()
    assert matched[:3] == ["kit@latest", "->", "0.10.0"]


def _fresh(root: Path) -> FreshReport:
    return fresh(
        start=root, env=_env(root), dependencies=check_runtime_dependencies(), map_path=None
    )


def test_fresh_is_quiet_when_the_latest_version_is_the_one_the_map_names(tmp_path: Path) -> None:
    root = _project(tmp_path, "kit@latest")
    _map(root)
    report = _fresh(root)
    assert (report.state, report.exit_code) == ("fresh", ExitCode.OK)


@pytest.mark.parametrize("pins", ["kit@latest", "kit@0.9.0"])
def test_fresh_names_each_rutter_whose_version_differs_from_the_map(
    tmp_path: Path, pins: str
) -> None:
    root = _project(tmp_path, pins, versions=("0.9.0",))
    _map(root)
    _kit(root / ".periplus/packs", "0.10.0")
    if pins == "kit@0.9.0":
        (root / ".periplus/settings.yml").write_text("periplus_version: 0\npacks: [kit@0.10.0]\n")
    report = _fresh(root)
    assert (report.state, report.exit_code) == ("stale", ExitCode.MAP_STALE)
    assert report.versions == (("kit", "0.9.0", "0.10.0"),)
    assert report.packs == ((), (), ())
    lines = fresh_text(report).splitlines()
    settings = "same" if pins == "kit@latest" else "changed"
    assert lines[2] == (
        f"stale: files same; settings {settings}; 1 rutter version changed; tool same"
    )
    assert lines[3:5] == ["rutter versions changed:", "  kit: 0.9.0 in the map, 0.10.0 now"]
    payload = json.loads(fresh_json(report))
    assert payload["versions"] == [{"map": "0.9.0", "name": "kit", "now": "0.10.0"}]


def test_the_settings_schema_takes_latest_and_still_refuses_a_bad_pin() -> None:
    schema = json.loads(
        (
            Path(__file__).parents[1] / "src/periplus/contract/schema/project-settings.schema.json"
        ).read_text(encoding="utf-8")
    )
    validator = Draft202012Validator(schema)

    def errors(pin: str) -> list[str]:
        document = {"periplus_version": 0, "packs": [pin]}
        return [error.message for error in validator.iter_errors(document)]

    assert errors("kit@latest") == []
    assert errors("kit@0.10.0") == []
    for bad in ("kit", "kit@", "kit@1.0", "kit@latst", "kit@Latest"):
        assert errors(bad) != [], bad
