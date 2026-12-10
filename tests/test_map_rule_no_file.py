"""A file rule whose file pattern can select none of the files its folders hold of its type and
ending is named in the report, with the reason: names are matched without their folder and
without their ending. A rule whose folders hold no such file, or whose pattern simply fits no
name there, is only a rule that fired zero times."""

from __future__ import annotations

import json
from pathlib import Path

from test_demo_a_support import plant

from periplus.map import render_json, render_text, run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: kit
version: 0.0.1
depends: []
folders:
  shop: ./shop
files:
  types:
    shop:
      endings: [shop, api.shop]
      reader: text
    note:
      endings: [note]
      reader: text
"""


def _rule(
    name: str, pattern: str, text: str = "field", filetype: str = "shop", ending: str = ""
) -> str:
    ends = f", ending: {ending}" if ending else ""
    return f"""- rule: {name}
  reads: file
  in: [shop]
  match: {{file: '{pattern}', filetype: {filetype}{ends}, text: '(?m)^{text} (?<name>\\w+)'}}
  id: {{from: {{capture: name}}}}
  emits: [{{node: {{type: kit.field}}}}]
  confidence: declared
"""


RULES = "node_types:\n- {name: kit.field, id_namespace: kit.field}\nrules:\n" + "".join(
    [
        _rule("bare", "fields-*"),
        _rule("deep", "**/fields-*"),
        _rule("ended", "fields-*.shop"),
        _rule("other", "zzz-*"),
        _rule("no_notes", "*", filetype="note"),
        _rule("read_but_unmatched", "*", text="nomatch"),
        _rule("deep_notes", "**/fields-*", filetype="note"),
        _rule("api_only", "*", ending="api.shop"),
        _rule("api_ended", "fields-*.shop", ending="api.shop"),
    ]
)


def _map(root: Path):
    plant(
        root,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "shop/fields-one.shop": "field a\nfield b\n",
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("m.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    return report


def test_each_rule_whose_pattern_cannot_select_a_file_there_is_named_with_its_reason(
    tmp_path: Path,
) -> None:
    report = _map(tmp_path)
    assert report.no_file == (
        ("kit", "deep", "**/fields-*", "names are matched without their folder, and it holds a /"),
        (
            "kit",
            "ended",
            "fields-*.shop",
            "names are matched without their ending, and it matches fields-one.shop with it",
        ),
    )


def test_no_row_when_no_file_of_the_type_and_ending_is_there_or_no_name_fits(
    tmp_path: Path,
) -> None:
    report = _map(tmp_path)
    for rule in ("no_notes", "other", "deep_notes", "api_only", "api_ended"):
        assert ("kit", rule) in report.idle, (rule, report.idle)
    named = [row[1] for row in report.no_file]
    assert named == ["deep", "ended"], named


def test_a_rule_that_read_files_and_matched_nothing_is_only_a_zero_fire(tmp_path: Path) -> None:
    report = _map(tmp_path)
    assert ("kit", "read_but_unmatched") in report.idle
    assert all(row[1] != "read_but_unmatched" for row in report.no_file)
    assert all(row[1] != "bare" for row in report.no_file)


def test_the_text_and_json_reports_carry_the_rows(tmp_path: Path) -> None:
    report = _map(tmp_path)
    text = render_text(report)
    heading = "Rules whose file pattern selected no file:\n"
    assert heading in text
    section = text.split(heading)[1].split("\n\n")[0]
    assert "  kit deep '**/fields-*': names are matched without their folder" in section
    assert "read_but_unmatched" not in section
    payload = json.loads(render_json(report))
    assert {
        "pack": "kit",
        "rule": "deep",
        "pattern": "**/fields-*",
        "reason": "names are matched without their folder, and it holds a /",
    } in payload["no_file"]
