"""Tests for ``split.item``: a text rule's list read from its start, an item, a separator, an item,
so a separator inside a quoted or bracketed item does not cut it. An optional named group of
``item`` picks the value each item gives; an item it does not reach makes nothing and still counts.

The pack is invented, so it is also the proof that a third-party pack reads every item with no
engine change. Every name here is invented.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from periplus.engine import packload
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: acme
version: 0.0.1
depends: []
folders:
  src: ./**
files:
  types:
    lst:
      endings: [lst]
      reader: text
      path_values:
        stem: {pattern: '^(?<s>[^/.]+)\\.lst$', template: '{s}'}
"""

LIST = r"(?m)^use (?<owner>\w+): \[(?<args>[^\]]*(?:\][^\]\n]*)*)\]$"
ITEM = r"'[^']*'|\[[^\]]*\]|\w+"
SEP = r"\s*,\s*"
TARGET = rf"'@(?<target>\w+)'|{ITEM}"


def q(pattern: str) -> str:
    """``pattern`` as a single-quoted YAML scalar."""
    return "'" + pattern.replace("'", "''") + "'"


def split(item: str, on: str = SEP) -> str:
    return f"split: {{group: args, on: {q(on)}, item: {q(item)}}}"


RULES = rf"""
node_types:
- {{name: acme.arg, id_namespace: acme.arg}}
- {{name: acme.target, id_namespace: acme.target}}
edge_kinds:
- {{kind: gets, cause: none, from: acme.arg, to: acme.target}}
attributes:
- {{name: text, on: [acme.arg], description: "The item as written."}}
rules:
- rule: arg
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: {q(LIST)}, {split(ITEM)}}}
  id: {{template: '{{owner}}|{{index}}'}}
  line: {{capture: args}}
  emits: [{{node: {{type: acme.arg}}}}, {{attribute: {{name: text, template: '{{args}}'}}}}]
  confidence: declared
- rule: gets
  reads: file
  in: [src]
  match: {{file: '*', filetype: lst, text: {q(LIST)}, {split(TARGET)}}}
  id: {{template: '{{owner}}|{{index}}'}}
  line: {{capture: target}}
  emits:
  - {{edge: {{kind: gets, from: this_node, to: {{template: '{{target}}', types: [acme.target]}}}}}}
  confidence: declared
"""

TEXT = """\
use kit: ['a, b', '@ledger', [c, d], 7, '@journal']
use wide: ['@cash',
  x, '@bank']
use stops: [a, b, #c, '@late']
use gap: [a x, '@late']
use trail: [a, b, ]
use pad: [a, b  ]
"""


def _run(root: Path) -> MapReport:
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def _plant(root: Path, rules: str, source: str) -> None:
    pack = root / ".periplus" / "packs" / "acme@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [acme@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "r.yaml").write_text(rules)
    (root / "inv.lst").write_text(source)


def _map(root: Path, rules: str = RULES, source: str = TEXT) -> Any:
    _plant(root, rules, source)
    report = _run(root)
    assert report.problems == () and report.not_executed == (), report
    return json.loads((root / "map.json").read_text())


def _args(document: Any) -> list[tuple[str, int, str]]:
    return sorted(
        (n["id"], n["locations"][0]["line"], n["attributes"]["text"])
        for n in document["nodes"]
        if n["type"] == "acme.arg"
    )


def _gets(document: Any) -> list[tuple[str, str, int]]:
    return sorted(
        (e["from"], e["to"], e["locations"][0]["line"])
        for e in document["edges"]
        if e["kind"] == "gets"
    )


def test_a_separator_inside_a_quoted_or_bracketed_item_does_not_cut_it(tmp_path: Path) -> None:
    """``'a, b'`` and ``[c, d]`` are one item each, so ``7`` is item 4."""
    args = [a for a in _args(_map(tmp_path)) if a[0].startswith("acme.arg::kit|")]
    assert args == [
        ("acme.arg::kit|1", 1, "'a, b'"),
        ("acme.arg::kit|2", 1, "'@ledger'"),
        ("acme.arg::kit|3", 1, "[c, d]"),
        ("acme.arg::kit|4", 1, "7"),
        ("acme.arg::kit|5", 1, "'@journal'"),
    ]


def test_an_item_the_group_does_not_reach_makes_nothing_and_still_counts(tmp_path: Path) -> None:
    """Only ``'@ledger'`` and ``'@journal'`` give the group a value; their numbers stay 2 and 5."""
    gets = [g for g in _gets(_map(tmp_path)) if g[0].startswith("acme.arg::kit|")]
    assert gets == [
        ("acme.arg::kit|2", "acme.target::ledger", 1),
        ("acme.arg::kit|5", "acme.target::journal", 1),
    ]


def test_the_items_group_sits_at_its_own_line(tmp_path: Path) -> None:
    """``'@bank'`` on line 3 is item 3 of the list that starts on line 2."""
    document = _map(tmp_path)
    assert [g for g in _gets(document) if g[0].startswith("acme.arg::wide|")] == [
        ("acme.arg::wide|1", "acme.target::cash", 2),
        ("acme.arg::wide|3", "acme.target::bank", 3),
    ]
    assert [a for a in _args(document) if a[0].startswith("acme.arg::wide|")] == [
        ("acme.arg::wide|1", 2, "'@cash'"),
        ("acme.arg::wide|2", 3, "x"),
        ("acme.arg::wide|3", 3, "'@bank'"),
    ]


def test_the_reading_stops_where_no_item_or_no_separator_follows(tmp_path: Path) -> None:
    """``#c`` is no item, so ``'@late'`` after it is not read; ``a`` and ``b`` are. In ``a x``, no
    separator follows ``a``, so only ``a`` is read."""
    document = _map(tmp_path)
    assert [a[0] for a in _args(document) if a[0].startswith("acme.arg::stops|")] == [
        "acme.arg::stops|1",
        "acme.arg::stops|2",
    ]
    assert [a[0] for a in _args(document) if a[0].startswith("acme.arg::gap|")] == [
        "acme.arg::gap|1"
    ]
    lists = ("acme.arg::stops|", "acme.arg::gap|")
    assert not [g for g in _gets(document) if g[0].startswith(lists)]


def test_a_separator_that_takes_no_character_ends_the_reading(tmp_path: Path) -> None:
    """``on`` matches empty text before ``;``: the reading stops there and does not loop."""
    rules = RULES.replace(split(ITEM), split(r"\w+", ",|(?=;)"))
    document = _map(tmp_path, rules, "use mix: [a,b;c]\n")
    assert [a[:1] + a[2:] for a in _args(document)] == [
        ("acme.arg::mix|1", "a"),
        ("acme.arg::mix|2", "b"),
    ]


_STOP = "the items before item {0} are read; item {0} is not read, or is read only in part"


def test_a_reading_that_stops_before_the_lists_end_is_one_skipped_row(tmp_path: Path) -> None:
    """``stops`` is read to ``b`` and stops at item 3, at line 4; in ``gap``, ``a x`` is item 1,
    read only in part, at line 5: one row per list and rule, at the line of the stop. A list read
    to its end, or to a trailing separator or spaces, as ``trail`` and ``pad``, gives none."""
    _plant(tmp_path, RULES, TEXT)
    rows = sorted(_run(tmp_path).skipped)
    assert rows == sorted(
        [
            ("inv.lst", 4, "arg", _STOP.format(3)),
            ("inv.lst", 4, "gets", _STOP.format(3)),
            ("inv.lst", 5, "arg", _STOP.format(1)),
            ("inv.lst", 5, "gets", _STOP.format(1)),
        ]
    ), rows


def test_a_list_that_starts_with_no_item_is_one_skipped_row(tmp_path: Path) -> None:
    _plant(tmp_path, RULES, "use none: [#a, b]\n")
    rows = [row[1:] for row in _run(tmp_path).skipped]
    reason = "no item of the list is read; it does not start with an item"
    assert sorted(rows) == [(1, "arg", reason), (1, "gets", reason)], rows


def test_without_item_the_value_is_still_cut_at_each_separator(tmp_path: Path) -> None:
    rules = RULES.replace(split(ITEM), f"split: {{group: args, on: {q(SEP)}}}")
    args = [a for a in _args(_map(tmp_path, rules)) if a[0].startswith("acme.arg::kit|")]
    assert [a[2] for a in args][:2] == ["'a", "b'"]


def _text(split: object, text: str = r"use (?<owner>\w+): \[(?<args>.*)\]") -> dict[str, Any]:
    return {
        "rule": "r",
        "reads": "file",
        "in": ["src"],
        "match": {"file": "*", "filetype": "lst", "text": text, "split": split},
        "id": {"template": "{owner}:{index}"},
        "emits": [{"node": {"type": "acme.t"}}],
        "confidence": "declared",
    }


def _taken(name: str) -> str:
    return (
        f"the group of a split's item is named {name}, which match.text, a value or the engine "
        "gives"
    )


_TWO = "the item of a split has more than one named group"
_EMPTY = "the item of a split matches empty text, so write one that takes at least one character"
_NONE = (
    "the item of a split takes no character anywhere, so write one that takes at least one "
    "character"
)
_SHAPE = (
    "a split is one mapping {group: <name>, on: <pattern>} with an optional item: <pattern>; a "
    "rule splits one group"
)


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        (_text({"group": "args", "on": ",", "item": r"(?<a>\w)(?<b>\w)"}), _TWO),
        (_text({"group": "args", "on": ",", "item": ""}), _EMPTY),
        (_text({"group": "args", "on": ",", "item": r"\w*"}), _EMPTY),
        (_text({"group": "args", "on": ",", "item": "(?=a)"}), _NONE),
        (_text({"group": "args", "on": ",", "trim": "x"}), _SHAPE),
        (_text({"group": "args", "on": ",", "item": r"(?<owner>\w+)"}), _taken("owner")),
        (_text({"group": "args", "on": ",", "item": r"(?<args>\w+)"}), _taken("args")),
        (_text({"group": "args", "on": ",", "item": r"(?<index>\w+)"}), _taken("index")),
        (_text({"group": "args", "on": ",", "item": r"(?<file_stem>\w+)"}), _taken("file_stem")),
        (
            {
                **_text({"group": "args", "on": ",", "item": r"(?<v>\w+)"}),
                "values": {"v": {"template": "{owner}"}},
            },
            _taken("v"),
        ),
        (
            {
                "rule": "r",
                "reads": "file",
                "in": ["source"],
                "match": {
                    "declaration": "function_definition",
                    "name_child": "name",
                    "filetype": "php",
                },
                "id": {
                    "from": [
                        "declared_name",
                        {
                            "docblock": r"@t\s+(?<t>.+)",
                            "split": {"group": "t", "on": ",", "item": r"\w+"},
                        },
                    ],
                    "template": "{declared_name}:{t}",
                },
                "emits": [{"node": {"type": "acme.t"}}],
                "confidence": "declared",
            },
            "the item of a split belongs to a text rule; a docblock source's split cuts at on "
            "alone",
        ),
    ],
)
def test_a_wrong_use_of_item_is_refused_at_load(item: dict[str, Any], reason: str) -> None:
    rule = packload._read_rule("p", item)
    assert not rule.supported
    assert rule.reason == reason, rule.reason


def test_an_items_group_named_as_a_path_value_is_refused(tmp_path: Path) -> None:
    rules = RULES.replace("'@(?<target>\\w+)'", "'@(?<stem>\\w+)'").replace("{target}", "{stem}")
    rules = rules.replace("capture: target", "capture: stem")
    _plant(tmp_path, rules, TEXT)
    report = _run(tmp_path)
    assert any("stem" in p.message for p in report.problems), report.problems


def test_a_template_and_the_line_may_name_the_items_group() -> None:
    rule = packload._read_rule(
        "p",
        {
            **_text({"group": "args", "on": ",", "item": r"'@(?<target>\w+)'|\w+"}),
            "id": {"template": "{owner}:{index}:{target}"},
            "line": {"capture": "target"},
        },
    )
    assert rule.supported, rule.reason


def _schema_errors(item: dict[str, Any]) -> list[str]:
    schema = json.loads(
        (resources.files("periplus.contract") / "schema" / "pack-file.schema.json").read_text()
    )
    validator = jsonschema.Draft202012Validator(schema)
    return [error.message for error in validator.iter_errors({"rules": [item]})]


@pytest.mark.parametrize(
    ("item", "accepted"),
    [
        (_text({"group": "args", "on": ",", "item": r"\w+"}), True),
        (_text({"group": "args", "on": ",", "item": 3}), False),
        (_text({"group": "args", "item": r"\w+"}), False),
    ],
)
def test_the_schema_accepts_the_shapes_the_loader_accepts(
    item: dict[str, Any], accepted: bool
) -> None:
    assert (_schema_errors(item) == []) is accepted, _schema_errors(item)
    assert packload._read_rule("p", item).supported is accepted
