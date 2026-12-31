"""The map report names each pattern that took files out, who wrote it, and how many it took."""

from __future__ import annotations

import json
from pathlib import Path

from periplus.map import MapReport, render_json, render_text, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: yard
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  exclude: ['**/*_test.fleet']
  types:
    fleet:
      endings: [fleet]
      reader: text
"""
RULES = r"""node_types:
- {name: yard.ship, id_namespace: yard.ship}
rules:
- rule: ship
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: yard.ship}}]
  confidence: declared
"""
SETTINGS = """\
periplus_version: 0
packs: [yard@0.0.1]
exclude: ['yard/old*', '**/a_*', 'nowhere/**']
first_party:
  include: ['yard/**']
  exclude: ['yard/lent*']
"""
FILES = ("one", "a_test", "b_test", "a_plain", "old", "lent")


def _map(root: Path, settings: str = SETTINGS) -> MapReport:
    pack = root / ".periplus" / "packs" / "yard@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text(settings)
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "yard.yaml").write_text(RULES)
    (root / "yard").mkdir()
    for name in FILES:
        (root / "yard" / f"{name}.fleet").write_text(f"ship {name}\n")
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def test_each_file_taken_out_counts_for_the_first_pattern_that_takes_it(tmp_path: Path) -> None:
    report = _map(tmp_path)

    assert report.problems == (), report
    assert (report.selected, report.excluded) == (1, 5)
    assert json.loads(render_json(report))["excluded_by"] == [
        {"pattern": "**/a_*", "by": "exclude in the settings", "files": 2},
        {"pattern": "**/*_test.fleet", "by": "rutter yard", "files": 1},
        {"pattern": "yard/lent*", "by": "first_party.exclude in the settings", "files": 1},
        {"pattern": "yard/old*", "by": "exclude in the settings", "files": 1},
    ]
    text = render_text(report)
    assert (
        "Files excluded, by the pattern that took them out:\n"
        "  **/a_* 2, exclude in the settings\n"
        "  **/*_test.fleet 1, rutter yard\n"
    ) in text


def test_a_file_outside_the_first_party_folders_says_so(tmp_path: Path) -> None:
    report = _map(tmp_path, SETTINGS.replace("['yard/**']", "['yard/o*']"))

    rows = json.loads(render_json(report))["excluded_by"]
    outside = "outside first_party.include"
    assert rows[0] == {"pattern": None, "by": f"{outside} in the settings", "files": 4}
    assert f"  {outside} in the settings 4\n" in render_text(report)
