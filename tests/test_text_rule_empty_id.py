"""A text rule whose id capture, or a value its id template names, matched empty text makes no
node and lists a skipped row that names the empty value; an id capture that took no part makes
nothing and lists no row, since the line does not state the thing."""

from __future__ import annotations

import json
from pathlib import Path

from test_demo_a_support import plant

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: kit
version: 0.0.1
depends: []
folders:
  src: ./src
files:
  types:
    row: {endings: [row], reader: text}
"""

RULES = r"""node_types:
- {name: kit.item, id_namespace: kit.item}
rules:
- rule: by_capture
  reads: file
  in: [src]
  match: {file: '*', filetype: row, text: '(?m)^item,(?<key>[^,\n]*),(?<label>[^,\n]*)$'}
  id: {from: {capture: key}}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: by_template
  reads: file
  in: [src]
  match: {file: '*', filetype: row, text: '(?m)^item,(?<key>[^,\n]*),(?<label>[^,\n]*)$'}
  id: {template: 't-{key}.{label}'}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: by_value
  reads: file
  in: [src]
  match: {file: '*', filetype: row, text: '(?m)^item,(?<key>[^,\n]*),(?<label>[^,\n]*)$'}
  values:
    kept: {from: {capture: label}, normalize: [{replace: '^first$', with: ''}]}
  id: {template: 'v-{kept}'}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: optional
  reads: file
  in: [src]
  match: {file: '*', filetype: row, text: '(?m)^opt(?:,(?<key>\w*))?$'}
  id: {from: {capture: key}}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: optional_template
  reads: file
  in: [src]
  match: {file: '*', filetype: row, text: '(?m)^opt(?:,(?<key>\w*))?$'}
  id: {template: 'o-{key}'}
  emits: [{node: {type: kit.item}}]
  confidence: declared
"""


def _map(root: Path):
    plant(
        root,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "src/list.row": "item,a,first\nitem,,second\nopt\nopt,b\n",
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("m.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    return report, json.loads((root / "m.json").read_text())


def test_an_empty_id_capture_or_template_value_lists_a_row_naming_it(tmp_path: Path) -> None:
    report, document = _map(tmp_path)
    assert report.skipped == (
        ("src/list.row", 2, "by_capture", "no id: capture key matched empty text"),
        ("src/list.row", 2, "by_template", "no id: key matched empty text"),
    ), report.skipped
    ids = sorted(node["id"] for node in document["nodes"])
    assert ids == [
        "kit.item::a",
        "kit.item::b",
        "kit.item::o-b",
        "kit.item::t-a.first",
        "kit.item::v-second",
    ], ids
