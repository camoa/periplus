"""The map report names an unresolved id that equals a mapped id of its type once the marks at
either end of its name are dropped, with the rule that made it."""

from __future__ import annotations

import json
from pathlib import Path

from test_demo_a_support import map_project, pin, plant, rutter

from periplus.map import render_json, render_text

MANIFEST = """\
pack: crate
version: 0.0.1
depends: []
folders:
  hold: ./hold
files:
  types:
    box:
      endings: [box]
      reader: data
      format: yaml
"""

RULES = """\
node_types:
- {name: crate.item, id_namespace: crate.item}
edge_kinds:
- {kind: holds, from: crate.item, to: crate.item}
rules:
- rule: item
  reads: file
  in: [hold]
  match: {file: '*', filetype: box, each: 'items.*'}
  id: {from: key}
  emits: [{node: {type: crate.item}}]
  confidence: declared
- rule: holds
  reads: file
  in: [hold]
  match: {file: '*', filetype: box, each: 'items.*'}
  id: {from: key}
  emits:
  - edge: {kind: holds, from: this_node, to: {from: {key: holds}, on_miss: unresolved}}
  confidence: declared
"""

CRATE = """\
items:
  hammer:
    holds: '\\saw'
  saw:
    holds: 'nail!'
  drill:
    holds: 'bit!'
"""


def test_an_unresolved_id_a_mapped_id_matches_without_its_end_marks_is_a_report_row(
    tmp_path: Path,
) -> None:
    rutter(tmp_path, "crate", MANIFEST, {"crate.yaml": RULES})
    pin(tmp_path, "crate@0.0.1")
    plant(tmp_path, {"hold/a.box": CRATE, "hold/b.box": "items:\n  bit:\n    holds: saw\n"})
    report, document = map_project(tmp_path)

    unresolved = {n["id"] for n in document["nodes"] if n["state"] == "unresolved"}
    assert unresolved == {"crate.item::\\saw", "crate.item::nail!", "crate.item::bit!"}
    assert report.near_misses == (
        ("crate.item::\\saw", "crate.item::saw", "crate/holds", "unresolved"),
        ("crate.item::bit!", "crate.item::bit", "crate/holds", "unresolved"),
    )
    text = render_text(report)
    assert "crate/holds: crate.item::\\\\saw is unresolved; the map holds crate.item::saw" in text
    assert json.loads(render_json(report))["near_misses"][0] == {
        "id": "crate.item::\\saw",
        "state": "unresolved",
        "mapped": "crate.item::saw",
        "rule": "crate/holds",
    }


def test_without_a_near_miss_the_text_report_prints_no_such_section(tmp_path: Path) -> None:
    rutter(tmp_path, "crate", MANIFEST, {"crate.yaml": RULES})
    pin(tmp_path, "crate@0.0.1")
    plant(tmp_path, {"hold/a.box": "items:\n  saw:\n    holds: nail\n"})
    report, _ = map_project(tmp_path)

    assert report.near_misses == ()
    assert "mapped id" not in render_text(report)


def test_a_referenced_end_a_mapped_id_matches_without_its_end_marks_is_a_report_row(
    tmp_path: Path,
) -> None:
    # Without on_miss, a data edge end no file defines is referenced, not unresolved.
    rutter(tmp_path, "crate", MANIFEST, {"crate.yaml": RULES.replace(", on_miss: unresolved", "")})
    pin(tmp_path, "crate@0.0.1")
    plant(tmp_path, {"hold/a.box": CRATE, "hold/b.box": "items:\n  bit:\n    holds: saw\n"})
    report, document = map_project(tmp_path)

    referenced = {n["id"] for n in document["nodes"] if n["state"] == "referenced"}
    assert referenced == {"crate.item::\\saw", "crate.item::nail!", "crate.item::bit!"}
    assert report.near_misses == (
        ("crate.item::\\saw", "crate.item::saw", "crate/holds", "referenced"),
        ("crate.item::bit!", "crate.item::bit", "crate/holds", "referenced"),
    )
    text = render_text(report)
    assert "crate/holds: crate.item::\\\\saw is referenced; the map holds crate.item::saw" in text
    assert json.loads(render_json(report))["near_misses"][0] == {
        "id": "crate.item::\\saw",
        "state": "referenced",
        "mapped": "crate.item::saw",
        "rule": "crate/holds",
    }
