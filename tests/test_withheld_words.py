"""``withheld_words``: a value written beside a name that holds one of a rutter's listed words, as a
password in a configuration file, never reaches the map."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: yard
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    fleet:
      endings: [fleet]
      reader: text
"""
RULES = r"""withheld_words: [key, password]
node_types:
- {name: yard.setting, id_namespace: yard.setting}
- {name: yard.step, id_namespace: yard.step}
edge_kinds:
- {kind: step_of, from: yard.step, to: yard.setting}
attributes:
- {name: given, on: [yard.setting], copies_value: true}
rules:
- rule: setting
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^set (?<name>\S+) (?<value>\S+)$'}
  id: {from: {capture: name}}
  emits:
  - node: {type: yard.setting}
  - attribute: {name: given, from: {capture: value}}
  confidence: declared
- rule: step
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^run (?<step>.+?) on (?<name>\S+)$'}
  id: {from: {capture: step}}
  emits:
  - node: {type: yard.step}
  confidence: declared
- rule: step_joined
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^run (?<step>.+?) on (?<name>\S+)$'}
  id: {from: {capture: step}}
  emits:
  - edge: {kind: step_of, from: this_node, to: {template: '{name}', types: [yard.setting]}}
  confidence: declared
"""
FLEET = """\
set dock.name north
set dock.apiKey s3cr3t1
set dock.password.first s3cr3t2
run connect('north')->setPassword('s3cr3t3') on dock.name
run ['api_key' => "s3cr3t4", 'at' => 'north'] on dock.name
run open(https://user:s3cr3t5@dock.example/x) on dock.name
run key('s3cr3t6') on dock.name
run key('s3cr3t7') on dock.name
"""


def _map(root: Path, rules: str = RULES) -> MapReport:
    pack = root / ".periplus" / "packs" / "yard@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [yard@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "yard.yaml").write_text(rules)
    (root / "yard").mkdir()
    (root / "yard" / "one.fleet").write_text(FLEET)
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def test_no_value_beside_a_listed_word_reaches_the_map(tmp_path: Path) -> None:
    """Two things whose names differ in the value alone stay two."""
    report = _map(tmp_path)

    assert report.problems == (), report
    text = (tmp_path / "map.json").read_text()
    assert "s3cr3t" not in text
    found = json.loads(text)
    assert {n["id"]: n.get("attributes", {}) for n in found["nodes"]} == {
        "yard.setting::dock.name": {"given": "north"},
        "yard.setting::dock.apiKey": {},
        "yard.setting::dock.password.first": {},
        "yard.step::connect('north')->setPassword('…')": {},
        "yard.step::['api_key' => \"…\", 'at' => 'north']": {},
        "yard.step::open(https://…@dock.example/x)": {},
        "yard.step::key('…')": {},
        "yard.step::key('…')#2": {},
    }
    assert {e["from"] for e in found["edges"]} == {
        n["id"] for n in found["nodes"] if n["type"] == "yard.step"
    }


@pytest.mark.parametrize(
    ("was", "given", "said"),
    [
        (
            "withheld_words: [key, password]\n",
            "",
            "the attribute given of yard copies a value, and neither yard nor a rutter it depends "
            "on lists withheld_words",
        ),
        ("[key, password]", "[k.y]", "withheld_words"),
        ("[key, password]", "[]", "withheld_words"),
    ],
)
def test_a_copied_value_with_no_listed_words_is_refused(
    tmp_path: Path, was: str, given: str, said: str
) -> None:
    report = _map(tmp_path, RULES.replace(was, given))

    assert any(said in p.message for p in report.problems), report.problems
    assert not (tmp_path / "map.json").exists()
