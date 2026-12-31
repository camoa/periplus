"""An edge of a reference rule sits at the line that writes the name of its end."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import mapped, pin, plant, rutter

MANIFEST = "pack: own\nversion: 0.0.1\ndepends: [python_basic]\n"

RULES = r"""node_types:
- {name: own.name, id_namespace: own.name}
edge_kinds:
- {kind: calls_name, from: py.function, to: own.name}
- {kind: gives_text, from: py.function, to: own.name}
- {kind: gives_name, from: py.function, to: own.name}
- {kind: calls_at, from: py.function, to: own.name}
rules:
- rule: calls_name
  reads: file
  in: [python_source]
  match: {reference: call, name_child: function, filetype: python}
  emits:
  - edge: {kind: calls_name, from: enclosing_declaration, to: {types: [own.name]}}
  - edge: {kind: calls_at, from: enclosing_declaration, to: {template: 'at {line}', types: [own.name]}}
  confidence: declared
- rule: gives_text
  reads: file
  in: [python_source]
  match:
    reference: call
    name_child: function
    filetype: python
    where: [{name_matches: {child: arguments, pattern: '(?s)\((?:[^"]*)"(?<text>\w+)".*'}}]
  emits:
  - edge: {kind: gives_text, from: enclosing_declaration, to: {template: '{text}', types: [own.name]}}
  confidence: declared
- rule: gives_name
  reads: file
  in: [python_source]
  match:
    reference: call
    name_child: function
    filetype: python
    each: {child: arguments, of: [identifier], pattern: '(?<given>\w+)'}
  emits:
  - edge: {kind: gives_name, from: enclosing_declaration, to: {template: '{given}', types: [own.name]}}
  confidence: declared
"""  # noqa: E501

SOURCE = """\
def f(a, b):
    a.one(
        b,
        "two",
    )
    (a
        .three
        .four())
"""


def test_an_edge_sits_at_the_line_that_writes_its_end(tmp_path: Path) -> None:
    plant(tmp_path, {"app.py": SOURCE})
    rutter(tmp_path, "own", MANIFEST, {"own.yaml": RULES})
    pin(tmp_path, "python_basic@0.1.3", "own@0.0.1")
    found = {
        (e["kind"], e["to"], e["locations"][0]["line"])
        for e in mapped(tmp_path)["edges"]
        if e["to"].startswith("own.name::")
    }
    assert found == {
        ("calls_name", "own.name::a.one", 2),
        ("gives_name", "own.name::b", 3),
        ("gives_text", "own.name::two", 4),
        ("calls_name", "own.name::a\n        .three\n        .four", 8),
        # A line in a template is the matched node's own.
        ("calls_at", "own.name::at 2", 2),
        ("calls_at", "own.name::at 6", 6),
    }


TEXT_MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files: {types: {yard: {endings: [yard], reader: text}}}
"""

TEXT_RULES = r"""node_types:
- {name: own.box, id_namespace: own.box}
- {name: own.name, id_namespace: own.name}
edge_kinds:
- {kind: holds, from: own.box, to: own.name}
rules:
- rule: box
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^box (?<box>\w+)\s+holds (?<thing>\w+)'}
  id: {from: {capture: box}}
  emits: [{node: {type: own.box}}]
  confidence: declared
- rule: holds
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^box (?<box>\w+)\s+holds (?<thing>\w+)'}
  values:
    lower: {from: {capture: thing}, case: lower}
  id: {from: {capture: box}}
  emits:
  - edge: {kind: holds, from: this_node, to: {template: '{box}|{thing}', types: [own.name]}}
  - edge: {kind: holds, from: this_node, to: {template: '{lower}', types: [own.name]}}
  - edge: {kind: holds, from: this_node, to: {template: '{box}|{line}', types: [own.name]}}
  confidence: declared
"""


def test_an_edge_of_a_text_rule_sits_at_the_line_that_writes_its_end(tmp_path: Path) -> None:
    plant(tmp_path, {"yard/a.yard": "box one\n  holds Ball\n"})
    rutter(tmp_path, "own", TEXT_MANIFEST, {"own.yaml": TEXT_RULES})
    pin(tmp_path, "own@0.0.1")
    found = {(e["to"], e["locations"][0]["line"]) for e in mapped(tmp_path)["edges"]}
    assert found == {
        ("own.name::one|Ball", 2),
        ("own.name::ball", 2),
        ("own.name::one|1", 1),
    }
