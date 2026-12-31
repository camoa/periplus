"""validate gives the folder problems map gives, with the same message and exit code."""

import json
from pathlib import Path

import pytest

from periplus.cli import main

FOLDER_EXIT = 18

RULES = """\
node_types:
- name: t.thing
  id_namespace: t.thing
rules:
- rule: thing
  reads: file
  in: [{in_folder}]
  match: {{file: '**', filetype: txt, text: '(?m)^(?<name>\\w+)'}}
  id: {{template: '{{name}}'}}
  emits: [{{node: {{type: t.thing}}}}]
  confidence: declared
"""

PACK = """\
pack: t
version: 0.1.0
depends: []
folders:
  src: {src}
files:
  types:
    txt:
      endings: [txt]
      reader: text
{path_values}"""

RELATIVE_TO = """\
      path_values:
        base: {relative_to: src, pattern: '^(?<b>.+)\\.txt$', template: '{b}'}
"""


def plant(
    root: Path, *, src: str, in_folder: str, path_values: str = "", settings_src: str | None = None
) -> None:
    pack = root / ".periplus" / "packs" / "t@0.1.0"
    (pack / "rules").mkdir(parents=True)
    (pack / "pack.yaml").write_text(PACK.format(src=src, path_values=path_values))
    (pack / "rules" / "r.yaml").write_text(RULES.format(in_folder=in_folder))
    settings = "periplus_version: 0\npacks:\n  - t@0.1.0\n"
    if settings_src is not None:
        settings += f"folders:\n  src: '{settings_src}'\n"
    (root / ".periplus" / "settings.yml").write_text(settings)
    (root / "src").mkdir()
    (root / "src" / "a.txt").write_text("alpha\n")


def run(root: Path, capsys, monkeypatch, *args: str) -> tuple[int, list[tuple[int, str]]]:
    """Call the entry function in the project and return the exit code and its problems."""
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root / "home"))
    capsys.readouterr()
    code = main([*args, "--format", "json"])
    report = json.loads(capsys.readouterr().out)
    return code, [(p["code"], p["message"]) for p in report["problems"]]


def folder_problems(problems: list[tuple[int, str]]) -> list[tuple[int, str]]:
    return [p for p in problems if p[0] == FOLDER_EXIT]


CASES = {
    "self": dict(src="'{src}/x'", in_folder="src", message="folder src refers back to itself"),
    "leaves": dict(
        src="../out", in_folder="src", message="folder value ../out leaves the project root"
    ),
    "relative": dict(
        src="./src",
        in_folder="src",
        path_values=RELATIVE_TO,
        settings_src="./**",
        message="the folder src, which a path value is relative_to, holds ** in its value",
    ),
}
UNDECLARED = dict(src="./src", in_folder="nope", message="folder nope is not declared")


def both(
    tmp_path: Path, capsys, monkeypatch, case: dict
) -> tuple[tuple[int, list], tuple[int, list]]:
    spec = {k: v for k, v in case.items() if k != "message"}
    plant(tmp_path, **spec)
    return (
        run(tmp_path, capsys, monkeypatch, "validate", "t"),
        run(tmp_path, capsys, monkeypatch, "map"),
    )


def test_validate_gives_map_problem_for_undeclared_folder_wo7(tmp_path, capsys, monkeypatch):
    (v_code, v_problems), (m_code, m_problems) = both(tmp_path, capsys, monkeypatch, UNDECLARED)
    assert m_code == FOLDER_EXIT
    assert folder_problems(m_problems) == [(FOLDER_EXIT, UNDECLARED["message"])]
    assert v_code == m_code
    assert folder_problems(v_problems) == folder_problems(m_problems)


@pytest.mark.parametrize("name", sorted(CASES))
def test_validate_gives_map_problem_for_each_other_folder_fault_wo7(
    tmp_path, capsys, monkeypatch, name
):
    case = CASES[name]
    (v_code, v_problems), (m_code, m_problems) = both(tmp_path, capsys, monkeypatch, case)
    assert folder_problems(m_problems) == [(FOLDER_EXIT, case["message"])]
    assert v_code == m_code == FOLDER_EXIT
    assert folder_problems(v_problems) == folder_problems(m_problems)


@pytest.mark.parametrize("name", ["undeclared", *sorted(CASES)])
def test_map_still_refuses_each_folder_fault_with_its_message_wo7(
    tmp_path, capsys, monkeypatch, name
):
    case = UNDECLARED if name == "undeclared" else CASES[name]
    _, (m_code, m_problems) = both(tmp_path, capsys, monkeypatch, case)
    assert m_code == FOLDER_EXIT
    assert folder_problems(m_problems) == [(FOLDER_EXIT, case["message"])]


def test_validate_resolves_a_folder_a_pinned_sibling_declares_as_map_does(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, src="./src", in_folder="lib")
    sibling = tmp_path / ".periplus" / "packs" / "u@0.1.0"
    sibling.mkdir()
    (sibling / "pack.yaml").write_text(
        "pack: u\nversion: 0.1.0\ndepends: []\nfolders:\n  lib: ./src\n"
    )
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - t@0.1.0\n  - u@0.1.0\n"
    )
    v_code, v_problems = run(tmp_path, capsys, monkeypatch, "validate", "t")
    m_code, m_problems = run(tmp_path, capsys, monkeypatch, "map")
    assert (m_code, folder_problems(m_problems)) == (0, [])
    assert (v_code, folder_problems(v_problems)) == (m_code, [])


def test_validate_gives_map_conflict_when_two_pinned_siblings_disagree_on_a_folder(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, src="./a", in_folder="src")
    sibling = tmp_path / ".periplus" / "packs" / "u@0.1.0"
    sibling.mkdir()
    (sibling / "pack.yaml").write_text(
        "pack: u\nversion: 0.1.0\ndepends: []\nfolders:\n  src: ./b\n"
    )
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - t@0.1.0\n  - u@0.1.0\n"
    )
    conflict = (
        FOLDER_EXIT,
        "folder src has different values in the loaded rutters: "
        "./a in t/pack.yaml; ./b in u/pack.yaml",
    )
    m_code, m_problems = run(tmp_path, capsys, monkeypatch, "map")
    assert (m_code, folder_problems(m_problems)) == (FOLDER_EXIT, [conflict])
    for pack in ("t", "u"):
        v_code, v_problems = run(tmp_path, capsys, monkeypatch, "validate", pack)
        assert (v_code, folder_problems(v_problems)) == (FOLDER_EXIT, [conflict])


def test_two_pinned_siblings_that_give_a_folder_the_same_value_agree(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, src="./src", in_folder="src")
    sibling = tmp_path / ".periplus" / "packs" / "u@0.1.0"
    sibling.mkdir()
    (sibling / "pack.yaml").write_text(
        "pack: u\nversion: 0.1.0\ndepends: []\nfolders:\n  src: ./src\n"
    )
    (tmp_path / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - t@0.1.0\n  - u@0.1.0\n"
    )
    m_code, m_problems = run(tmp_path, capsys, monkeypatch, "map")
    assert (m_code, folder_problems(m_problems)) == (0, [])
    for pack in ("t", "u"):
        v_code, v_problems = run(tmp_path, capsys, monkeypatch, "validate", pack)
        assert (v_code, folder_problems(v_problems)) == (0, [])


def _named_folder(tmp_path, capsys, monkeypatch, extra: str, depends: str = "[]"):
    plant(tmp_path, src="./src", in_folder="src")
    manifest = tmp_path / ".periplus" / "packs" / "t@0.1.0" / "pack.yaml"
    text = manifest.read_text().replace("depends: []", f"depends: {depends}")
    manifest.write_text(text + extra)
    return run(tmp_path, capsys, monkeypatch, "validate", "t")


@pytest.mark.parametrize(
    ("extra", "where", "folder"),
    [
        ("folder_candidates:\n  scr: [lib]\n", "folder_candidates", "scr"),
        ("folder_candidates:\n  src: ['{nope}/src']\n", "folder_candidates", "nope"),
        ("optional_folders: [extra]\n", "optional_folders", "extra"),
        ("detect:\n  any_of:\n    - path: '{nope}/a.txt'\n", "the detector path", "nope"),
    ],
)
def test_validate_refuses_a_folder_name_no_pack_it_depends_on_declares(
    tmp_path, capsys, monkeypatch, extra, where, folder
):
    code, problems = _named_folder(tmp_path, capsys, monkeypatch, extra)

    assert code == FOLDER_EXIT
    assert folder_problems(problems) == [
        (
            FOLDER_EXIT,
            f"t/pack.yaml: {where} names the folder {folder}, which neither t nor a rutter it "
            "depends on declares",
        )
    ]


def test_validate_takes_a_folder_name_a_dependency_declares(tmp_path, capsys, monkeypatch):
    extra = "folder_candidates:\n  lib: [src]\ndetect:\n  any_of:\n    - path: '{lib}/a.txt'\n"
    dependency = tmp_path / ".periplus" / "packs" / "u@0.1.0"
    dependency.mkdir(parents=True)
    (dependency / "pack.yaml").write_text(
        "pack: u\nversion: 0.1.0\ndepends: []\nfolders:\n  lib: ./lib\n"
    )
    code, problems = _named_folder(tmp_path, capsys, monkeypatch, extra, depends="[u]")

    assert (code, folder_problems(problems)) == (0, [])


def test_map_refuses_a_settings_folder_no_loaded_pack_declares(tmp_path, capsys, monkeypatch):
    plant(tmp_path, src="./src", in_folder="src")
    settings = tmp_path / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text() + "folders:\n  nosuch: ./src\n")
    code, problems = run(tmp_path, capsys, monkeypatch, "map")
    assert (code, folder_problems(problems)) == (
        FOLDER_EXIT,
        [
            (
                FOLDER_EXIT,
                "folder nosuch under folders in the settings is not declared by any loaded "
                "rutter; they declare: src",
            )
        ],
    )
    assert not (tmp_path / ".periplus" / "map.json").exists()
