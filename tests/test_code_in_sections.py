"""A section may hold code again, as a template literal does between ${ and }: a text rule reads
that part as it reads the code around the section."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import map_project, mapped, plant

MANIFEST = r"""pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files:
  types:
    yard:
      endings: [yard]
      reader: text
      sections:
      - {name: quote, open: "'", close: "'"}
      - name: template
        open: '`'
        close: '(?:[^`\\]|\\.)*`'
        code: {open: '(?<!\\)\$\{', balance: ['{', '}']}
      spans:
      - {name: body, open: 'make (?<maker>\w+) (?=\{)', balance: ['{', '}']}
"""

RULES = r"""node_types:
- {name: own.call, id_namespace: own.call}
rules:
- rule: call
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '\bcall (?<name>\w+)'}
  values: {maker: {from: {enclosing: body, capture: maker}, join: '.'}}
  id: {template: '{maker}/{name}'}
  emits: [{node: {type: own.call}}]
  confidence: declared
"""


def _calls(root: Path, text: str) -> set[str]:
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": text,
        },
    )
    return {n["id"].removeprefix("own.call::") for n in mapped(root)["nodes"]}


@pytest.mark.parametrize(
    ("text", "calls"),
    [
        ("make a { `call no ${call yes} call no2` call after }", {"a/yes", "a/after"}),
        # A brace of the code does not end the part, one in a quote counts for nothing, and a
        # template in the part has parts of its own.
        (
            "make a { `${ {k: '}'} call one } call no ${`call no2 ${call two}`}` }",
            {"a/one", "a/two"},
        ),
        (r"make a { `\${call no}` call after }", {"a/after"}),
        # The part that never ends runs to the end of the file, as a section does.
        ("make a { `call no ${call yes", {"a/yes"}),
    ],
)
def test_the_code_in_a_section_is_read_and_the_rest_is_not(
    tmp_path: Path, text: str, calls: set[str]
) -> None:
    assert _calls(tmp_path, text) == calls


def test_a_code_part_with_one_token_for_both_ends_is_refused(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST.replace(
                "\\$\\{', balance: ['{', '}']", "%', balance: ['%', '%']"
            ),
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": "",
        },
    )
    report, _ = map_project(tmp_path)
    assert "the file type yard: " in report.problems[0].message
