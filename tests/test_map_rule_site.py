"""A map rule's fire sits only where the matched node's own edge that its walk took is written."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import mapped, plant

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files: {types: {yard: {endings: [yard], reader: text}}}
"""

#: ``pass <name> <value>`` hands one name a value: each line is a site of the node of the name.
#: ``in <user> <name>`` is a use of the name by a user, one more site of that node.
RULES = r"""node_types:
- {name: own.name, id_namespace: own.name}
- {name: own.value, id_namespace: own.value}
- {name: own.user, id_namespace: own.user}
edge_kinds:
- {kind: given, from: own.name, to: own.value}
- {kind: name_in, from: own.name, to: own.user}
- {kind: comes_from, from: own.name, to: own.value}
- {kind: uses, from: own.user, to: own.name}
rules:
- &value
  rule: value
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^(?:pass \w+|value) (?<value>\w+)'}
  id: {from: {capture: value}}
  emits: [{node: {type: own.value}}]
  confidence: declared
- rule: user
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^in (?<user>\w+)'}
  id: {from: {capture: user}}
  emits: [{node: {type: own.user}}]
  confidence: declared
- rule: name
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^(?:pass|in \w+) (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.name}}]
  confidence: declared
- rule: given
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^pass (?<name>\w+) (?<value>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: given, from: this_node, to: {from: {capture: value}}}}]
  confidence: declared
- rule: name_in
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^in (?<user>\w+) (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: name_in, from: this_node, to: {from: {capture: user}}}}]
  confidence: declared
- rule: comes_from
  reads: map
  match: {node_type: own.name, follow: STEPS}
  emits: [{edge: {kind: comes_from, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: uses
  reads: map
  match:
    node_type: own.name
    where: [{id_matches: '^(?<whole>own\.name::.+)$'}]
    follow: [{node: '{whole}'}, {edge: name_in}]
  emits: [{edge: {kind: uses, from: matched_node, to: this_node}}]
  confidence: inferred
"""

YARD = "pass flag red\npass flag blue\nin ann flag\nin bob flag\npass flag red\n"


def _sites(root: Path, steps: str) -> dict[tuple[str, str, str], list[int]]:
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES.replace("STEPS", steps),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )
    return {
        (e["kind"], e["from"].split("::")[1], e["to"].split("::")[1]): [
            p["line"] for p in e["locations"]
        ]
        for e in mapped(root)["edges"]
        if e["kind"] in ("comes_from", "uses")
    }


@pytest.mark.parametrize(
    "steps", ["[{edge: given}]", "[{try: [{edge: given}]}, {id_matches: '^own\\.value::'}]"]
)
def test_an_edge_sits_only_where_the_edge_it_was_read_from_is_written(
    tmp_path: Path, steps: str
) -> None:
    assert _sites(tmp_path, steps) == {
        ("comes_from", "flag", "red"): [1, 5],
        ("comes_from", "flag", "blue"): [2],
        ("uses", "ann", "flag"): [3],
        ("uses", "bob", "flag"): [4],
    }
