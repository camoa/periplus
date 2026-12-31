"""An ``edge_attribute`` step reads the sites of an edge: a value holds only where it is written."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import map_project, mapped, plant

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files: {types: {yard: {endings: [yard], reader: text}}}
"""

#: ``read <user> <thing> <part> <how>`` reads a part of a thing; every read of one thing by one
#: user is one ``names`` edge.
RULES = r"""node_types:
- {name: own.user, id_namespace: own.user}
- {name: own.thing, id_namespace: own.thing}
- {name: own.part, id_namespace: own.part}
edge_kinds:
- {kind: names, from: own.user, to: own.thing}
- {kind: reads, from: own.user, to: own.part}
edge_attributes:
- {name: part, on: [names], description: the part read}
- {name: how, on: [names], description: how it is read}
rules:
- rule: user
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^user (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.user}}]
  confidence: declared
- rule: names
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^read (?<name>\w+) (?<thing>\w+) (?<part>\w+) (?<how>\w+)'}
  id: {from: {capture: name}}
  emits:
  - edge:
      kind: names
      from: this_node
      to: {from: {capture: thing}}
      attributes: {part: {template: '{part}'}, how: {template: '{how}'}}
  confidence: declared
- rule: reads
  reads: map
  match:
    node_type: own.user
    follow: STEPS
  emits: [{edge: {kind: reads, from: this_node, to: {template: '{part}|{how}', types: [own.part]}}}]
  confidence: inferred
"""  # noqa: E501

YARD = "user a\nread a box lid slow\nread a box key fast\nread a box lid slow\n"

EXPECTED = [("own.part::key|fast", [3]), ("own.part::lid|slow", [2, 4])]


@pytest.mark.parametrize(
    "steps",
    [
        "[{edge: names}, {edge_attribute: part}, {edge_attribute: how}, {place: edge}]",
        "[{edge: names}, {place: edge}, {edge_attribute: part}, {edge_attribute: how}]",
        "[{edge: names}, {edge_attribute: how}, {place: edge}, {edge_attribute: part}]",
    ],
)
def test_a_value_holds_only_at_the_sites_that_write_it(tmp_path: Path, steps: str) -> None:
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES.replace("STEPS", steps),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )
    reads = [e for e in mapped(tmp_path)["edges"] if e["kind"] == "reads"]
    assert [(e["to"], [p["line"] for p in e["locations"]]) for e in reads] == EXPECTED
    assert [e["occurrences"] for e in reads] == [1, 2]


def test_a_try_right_after_an_edge_reads_a_value_the_edge_may_lack(tmp_path: Path) -> None:
    rules = (
        RULES.replace(r" (?<part>\w+) (?<how>\w+)'", r" (?<part>\w+)(?: (?<how>\w+))?'")
        .replace("STEPS", "[{edge: names}, {place: edge}, {try: [{edge_attribute: how}]}]")
        .replace("to: {template: '{part}|{how}', types: [own.part]}", "to: matched_node")
        .replace("from: own.user, to: own.part}", "from: own.user, to: own.thing}")
        .replace("matched_node}}]", "matched_node, attributes: {how: {template: '{how}'}}}}]")
        .replace("on: [names], description: how", "on: [names, reads], description: how")
    )
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": "user a\nread a box lid slow\nread a cup key\nread a jar lid fast\n"
            "read a jar key\n",
        },
    )
    reads = [e for e in mapped(tmp_path)["edges"] if e["kind"] == "reads"]
    assert [
        (e["to"], e.get("attributes"), [p["line"] for p in e["locations"]]) for e in reads
    ] == [
        ("own.thing::box", {"how": "slow"}, [2]),
        ("own.thing::cup", None, [3]),
        ("own.thing::jar", {"how": "fast"}, [4, 5]),
    ]


def test_a_try_that_follows_no_edge_reads_no_edge_attribute(tmp_path: Path) -> None:
    steps = "[{edge: names}, {id_matches: 'box'}, {try: [{edge_attribute: how}]}]"
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES.replace("STEPS", steps),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )
    refusals = " ".join(problem.message for problem in map_project(tmp_path)[0].problems)
    assert "the follow step edge_attribute comes right after an edge step" in refusals
