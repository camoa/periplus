"""Two packs that each give a value for a folder a pack they both depend on declares, and that do
not depend on each other, add their values up."""

import json
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

from periplus.cli import main
from periplus.engine.select import folder_values

FOLDER_EXIT = 18

RULES = """\
node_types:
- name: b.thing
  id_namespace: b.thing
rules:
- rule: thing
  reads: file
  in: [src]
  match: {file: '**', filetype: txt, text: '(?m)^(?<name>\\w+)'}
  id: {template: '{name}'}
  emits: [{node: {type: b.thing}}]
  confidence: declared
"""

BASE = """\
pack: b
version: 0.1.0
depends: []
folders:
  src: ./base
files:
  types:
    txt:
      endings: [txt]
      reader: text
"""


def plant(root: Path, packs: dict[str, tuple[str, str | None]], pins: list[str]) -> None:
    """The base pack b, each named pack with its depends and its src value, the pins, and one file
    per folder, holding the folder's name."""
    folder = root / ".periplus" / "packs"
    (folder / "b@0.1.0" / "rules").mkdir(parents=True)
    (folder / "b@0.1.0" / "pack.yaml").write_text(BASE)
    (folder / "b@0.1.0" / "rules" / "r.yaml").write_text(RULES)
    for name, (depends, src) in packs.items():
        (folder / f"{name}@0.1.0").mkdir()
        text = f"pack: {name}\nversion: 0.1.0\ndepends: {depends}\n"
        if src is not None:
            text += f"folders:\n  src: {src}\n"
        (folder / f"{name}@0.1.0" / "pack.yaml").write_text(text)
    settings = "periplus_version: 0\npacks:\n" + "".join(f"  - {p}@0.1.0\n" for p in pins)
    (root / ".periplus" / "settings.yml").write_text(settings)
    for name in ("base", "p", "q", "s", "u"):
        (root / name).mkdir()
        (root / name / "a.txt").write_text(f"{name}\n")


def run(root: Path, capsys, monkeypatch, *args: str) -> tuple[int, list[tuple[int, str]]]:
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root / "home"))
    capsys.readouterr()
    code = main([*args, "--format", "json"])
    report = json.loads(capsys.readouterr().out)
    return code, [(p["code"], p["message"]) for p in report["problems"]]


def things(root: Path) -> list[str]:
    nodes = json.loads((root / ".periplus" / "map.json").read_text())["nodes"]
    return sorted(n["id"] for n in nodes if n["id"].startswith("b.thing::"))


SIBLINGS = {"p": ("[b]", "./p"), "q": ("[b]", "./q")}


def test_two_siblings_add_their_values_for_a_folder_their_common_dependency_declares(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, SIBLINGS, ["p", "q"])

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert (code, problems) == (0, [])
    assert things(tmp_path) == ["b.thing::p", "b.thing::q"]


def test_validate_takes_the_added_values_as_map_does(tmp_path, capsys, monkeypatch):
    plant(tmp_path, SIBLINGS, ["p", "q"])

    for pack in ("p", "q"):
        code, problems = run(tmp_path, capsys, monkeypatch, "validate", pack)
        assert (code, [p for p in problems if p[0] == FOLDER_EXIT]) == (0, [])


def test_a_pack_that_depends_on_both_siblings_replaces_their_values(tmp_path, capsys, monkeypatch):
    plant(tmp_path, {**SIBLINGS, "s": ("[p, q]", "./s")}, ["s"])

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert (code, problems) == (0, [])
    assert things(tmp_path) == ["b.thing::s"]


def test_a_sibling_that_gives_no_value_leaves_the_others_value_alone(tmp_path, capsys, monkeypatch):
    plant(tmp_path, {"p": ("[b]", "./p"), "q": ("[b]", None)}, ["p", "q"])

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert (code, problems) == (0, [])
    assert things(tmp_path) == ["b.thing::p"]


def test_two_unrelated_packs_that_give_a_folder_different_values_are_still_refused(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, {"p": ("[b]", "./p"), "u": ("[]", "./u")}, ["p", "u"])

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert code == FOLDER_EXIT
    assert problems == [
        (
            FOLDER_EXIT,
            "folder src has different values in the loaded rutters: "
            "./base in b/pack.yaml; ./p in p/pack.yaml; ./u in u/pack.yaml",
        )
    ]


def test_siblings_whose_common_dependency_does_not_declare_the_folder_are_still_refused(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, {"p": ("[b]", "./p"), "q": ("[b]", "./q")}, ["p", "q"])
    base = tmp_path / ".periplus" / "packs" / "b@0.1.0"
    (base / "pack.yaml").write_text(BASE.replace("  src: ./base", "  other: ./base"))
    for name in ("p", "q"):
        manifest = tmp_path / ".periplus" / "packs" / f"{name}@0.1.0" / "pack.yaml"
        manifest.write_text(manifest.read_text().replace("  src:", "  lib:"))

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert code == FOLDER_EXIT
    assert (
        FOLDER_EXIT,
        "folder lib has different values in the loaded rutters: "
        "./p in p/pack.yaml; ./q in q/pack.yaml",
    ) in problems


def test_a_project_folder_setting_wins_over_the_added_values(tmp_path, capsys, monkeypatch):
    plant(tmp_path, SIBLINGS, ["p", "q"])
    settings = tmp_path / ".periplus" / "settings.yml"
    settings.write_text(settings.read_text() + "folders:\n  src: ./s\n")

    code, problems = run(tmp_path, capsys, monkeypatch, "map")

    assert (code, problems) == (0, [])
    assert things(tmp_path) == ["b.thing::s"]


def test_the_added_values_do_not_depend_on_the_order_of_the_pins(tmp_path, capsys, monkeypatch):
    maps = []
    for name, pins in (("one", ["p", "q"]), ("two", ["q", "p"])):
        root = tmp_path / name
        root.mkdir()
        # q's value comes first in sorted order, p's first in pin order.
        plant(root, {"p": ("[b]", "[./p, ./base]"), "q": ("[b]", "./base")}, pins)
        code, problems = run(root, capsys, monkeypatch, "map")
        assert (code, problems) == (0, [])
        assert things(root) == ["b.thing::base", "b.thing::p"]
        maps.append((root / ".periplus" / "map.json").read_bytes())
    assert maps[0] == maps[1]


def _stub(pack: str, depends: list[str], src: object) -> SimpleNamespace:
    """The two fields ``folder_values`` reads of a loaded pack."""
    document = {"depends": depends, "folders": {"src": src}}
    return SimpleNamespace(
        name=SimpleNamespace(pack=pack), manifest=SimpleNamespace(document=document)
    )


def test_the_added_value_is_sorted_and_holds_each_item_once_in_any_pack_order():
    base = _stub("b", [], "./base")
    p = _stub("p", ["b"], ["./z", "./m"])
    q = _stub("q", ["b"], ["./m", "./a"])

    settled = {folder_values([*order])[1]["src"] for order in permutations([base, p, q])}

    assert settled == {("./a", "./m", "./z")}


def report_of(root: Path, capsys, monkeypatch, form: str) -> str:
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root / "home"))
    capsys.readouterr()
    main(["map", "--format", form])
    return capsys.readouterr().out


def test_the_report_names_each_added_folder_its_packs_and_the_joined_value(
    tmp_path, capsys, monkeypatch
):
    plant(tmp_path, {"p": ("[b]", "[./p, ./base]"), "q": ("[b]", "./q")}, ["q", "p"])

    text = report_of(tmp_path, capsys, monkeypatch, "text")
    rows = json.loads(report_of(tmp_path, capsys, monkeypatch, "json"))["added_folders"]

    assert (
        "Folders whose values rutters that do not depend on each other add up:\n"
        "  src: p gives ./base, ./p; q gives ./q; used ./base, ./p, ./q\n"
    ) in text
    assert rows == [
        {
            "folder": "src",
            "given": [{"pack": "p", "value": ["./base", "./p"]}, {"pack": "q", "value": ["./q"]}],
            "used": ["./base", "./p", "./q"],
        }
    ]


def test_no_added_folder_prints_no_section(tmp_path, capsys, monkeypatch):
    for name, packs, extra in (
        ("one", {"p": ("[b]", "./p")}, ""),
        ("set", SIBLINGS, "folders:\n  src: ./s\n"),
    ):
        root = tmp_path / name
        root.mkdir()
        plant(root, packs, list(packs))
        settings = root / ".periplus" / "settings.yml"
        settings.write_text(settings.read_text() + extra)

        assert "add up" not in report_of(root, capsys, monkeypatch, "text")
        assert json.loads(report_of(root, capsys, monkeypatch, "json"))["added_folders"] == []
