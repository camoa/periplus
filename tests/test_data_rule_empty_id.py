"""A data rule whose id template names a value that is present and empty, as an entry's empty key,
makes no node and lists a skipped row that names the value, as a text rule does."""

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
    cfg: {endings: [cfg], reader: data, format: yaml}
"""

RULES = """\
node_types:
- {name: kit.item, id_namespace: kit.item}
rules:
- rule: by_key
  reads: file
  in: [src]
  match: {file: '*', filetype: cfg, each: '*'}
  id: {from: key}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: by_template
  reads: file
  in: [src]
  match: {file: '*', filetype: cfg, each: '*'}
  id: {template: 'c-{key}'}
  emits: [{node: {type: kit.item}}]
  confidence: declared
"""


def test_an_empty_key_in_an_id_lists_a_row_and_makes_no_node(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "src/list.cfg": "one: {name: x}\n'': {name: y}\n",
        },
    )
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("m.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    assert report.skipped == (
        ("src/list.cfg", 2, "by_key", "no id: the entry's own key is empty"),
        ("src/list.cfg", 2, "by_template", "no id: the entry's own key is empty"),
    ), report.skipped
    document = json.loads((tmp_path / "m.json").read_text())
    assert sorted(n["id"] for n in document["nodes"]) == ["kit.item::c-one", "kit.item::one"]
