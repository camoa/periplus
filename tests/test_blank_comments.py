"""A comment states nothing: a text rule reads spaces in its place, and a tree condition reads the
text of the code without its comments."""

from __future__ import annotations

from pathlib import Path

import pytest
from _own_pack import MANIFEST as TREE_MANIFEST
from test_demo_a_support import mapped, plant

TEXT_MANIFEST = r"""pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files:
  types:
    yard:
      endings: [yard]
      reader: text
      sections:
      - {name: comment, open: '//', close: '\n'BLANK}
      - {name: string, open: "'", close: "'"}
"""

TEXT_RULES = r"""node_types:
- {name: own.box, id_namespace: own.box}
rules:
- rule: box
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: 'box \[\s*(?:(?!lid)[^\]])*?lid ''(?<lid>[^'']*)'''READS}
  id: {from: {capture: lid}}
  emits: [{node: {type: own.box}}]
  confidence: declared
"""

YARD = "box [\n  // lid 'old'\n  size 'a // b' lid 'new'\n]\n"


def _boxes(root: Path, blank: str, reads: str = "") -> dict[str, int]:
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": TEXT_MANIFEST.replace("BLANK", blank),
            ".periplus/packs/own@0.0.1/rules/own.yaml": TEXT_RULES.replace("READS", reads),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )
    return {n["id"]: n["locations"][0]["line"] for n in mapped(root)["nodes"]}


def test_a_match_that_runs_through_a_blank_section_reads_no_word_of_it(tmp_path: Path) -> None:
    assert _boxes(tmp_path, ", blank: true") == {"own.box::new": 1}


@pytest.mark.parametrize(
    ("blank", "reads"), [("", ""), (", blank: true", ", reads_sections: [comment]")]
)
def test_a_rule_that_reads_the_section_and_a_section_not_blank_keep_its_text(
    tmp_path: Path, blank: str, reads: str
) -> None:
    assert _boxes(tmp_path, blank, reads) == {"own.box::old": 1}


SPAN = """      spans:
      - name: shelf
        open: '\\n(?=// shelf (?<shelf>\\w+))'
        balance: ['(?!x)x', '(?=box)']
"""
SPAN_RULES = r"""node_types:
- {name: own.box, id_namespace: own.box}
rules:
- rule: box
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: 'lid (?<lid>\w+)'READS}
  values: {shelf: {from: {enclosing: shelf, capture: shelf}}}
  id: {template: "{shelf}{lid}"}
  emits: [{node: {type: own.box}}]
  confidence: declared
"""


@pytest.mark.parametrize(
    ("reads", "found"), [(", reads_sections: [comment]", {"own.box::oaklow": 2}), ("", {})]
)
def test_a_rule_that_reads_a_blank_section_finds_the_spans_written_in_it(
    tmp_path: Path, reads: str, found: dict[str, int]
) -> None:
    manifest = TEXT_MANIFEST.replace("BLANK", ", blank: true") + SPAN
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": manifest,
            ".periplus/packs/own@0.0.1/rules/own.yaml": SPAN_RULES.replace("READS", reads),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": "\n// shelf oak lid low\nbox\n",
        },
    )
    assert {n["id"]: n["locations"][0]["line"] for n in mapped(tmp_path)["nodes"]} == found


TREE_RULES = r"""node_types:
- {name: own.call, id_namespace: own.call}
rules:
- rule: call
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: arguments, pattern: '(?s)\(.*flag.*\)'}}]
  id: {from: [declared_name, arguments], template: '{declared_name}{arguments}'}
  emits: [{node: {type: own.call}}]
  confidence: declared
"""


@pytest.mark.parametrize("comment", ["  comment: comment\n", ""])
def test_a_tree_condition_and_an_id_read_no_comment_of_the_code(
    tmp_path: Path, comment: str
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": TREE_MANIFEST + comment,
            ".periplus/packs/own@0.0.1/rules/own.yaml": TREE_RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "src/a.php": "<?php\na(1 /* flag */);\nb('flag', // no\n  2);\n",
        },
    )
    ids = {n["id"].removeprefix("own.call::") for n in mapped(tmp_path)["nodes"]}
    if comment:
        assert ids == {"b('flag',      \n  2)"}
    else:
        assert ids == {"a(1 /* flag */)", "b('flag', // no\n  2)"}
