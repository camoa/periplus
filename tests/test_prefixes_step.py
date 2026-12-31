"""A map rule's ``prefixes`` step: the node of the longest prefix of a value, cut at a separator
the rule names, that a rule found, at any depth."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest
from test_demo_a_support import plant

import periplus.engine.rules as rules_module
from periplus.map import run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    yard:
      endings: [yard]
      reader: text
"""

#: ``box <path>`` declares a box, ``owner <path>`` gives that box an owner, ``item <path> <name>``
#: puts an item at a path, and ``tag <path> <name>`` tags a box with an owner it makes. MAP is the
#: ``match`` of the map rule under test, ``nearest``, which emits ``in_box`` from the item to the
#: node its follow reaches.
RULES = r"""node_types:
- {name: own.box, id_namespace: own.box}
- {name: own.owner, id_namespace: own.owner}
- {name: own.item, id_namespace: own.item}
edge_kinds:
- {kind: owned_by, from: own.box, to: own.owner}
- {kind: tagged, from: own.box, to: own.owner}
- {kind: in_box, from: own.item, to: [own.box, own.owner, own.item]}
rules:
- rule: box
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^box (?<path>\S+)$'}
  id: {from: {capture: path}}
  emits: [{node: {type: own.box}}]
  confidence: declared
- rule: owner
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^owner (?<path>\S+)$'}
  id: {from: {capture: path}}
  emits: [{node: {type: own.owner}}]
  confidence: declared
- rule: box_owner
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^owner (?<path>\S+)$'}
  id: {from: {capture: path}}
  emits: [{edge: {kind: owned_by, from: {template: '{path}', type: own.box}, to: this_node}}]
  confidence: declared
- rule: tag_owner
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^tag (?<path>\S+) (?<name>\w+)$'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.owner}}]
  confidence: declared
- rule: tag
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^tag (?<path>\S+) (?<name>\w+)$'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: tagged, from: {template: '{path}', type: own.box}, to: this_node}}]
  confidence: declared
- rule: item
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^item (?<path>\S*) (?<name>\w+)$'}
  id: {template: '{path}|{name}'}
  emits: [{node: {type: own.item}}]
  confidence: declared
- rule: nearest
  reads: map
  match:
MAP
  emits: [{edge: {kind: in_box, from: this_node, to: matched_node}}]
  confidence: declared
"""

WHERE = r"""    node_type: own.item
    where: [{id_matches: '^own\.item::(?<path>[^|]*)\|'}]"""

#: The nearest box at or above the item's path, cut at ``/``. STEP replaces the whole step.
NEAREST = (
    WHERE
    + """
    follow:
    - STEP"""
)

SLASH = "prefixes: {of: '{path}', on: '/', as: box, node: 'own.box::{box}'}"


def _map(
    root: Path,
    match: str,
    yard: str,
    output: str = "map.json",
    extra: str = "",
):
    """The report and map of one run, the map rule's ``match`` given as indented YAML lines, and
    ``extra`` rules after the others."""
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES.replace("MAP", match) + extra,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": yard,
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path(output),
    )
    document = json.loads((root / output).read_text()) if report.map_path else {}
    return report, document


def _in_box(document) -> list[tuple[str, str]]:
    return sorted((e["from"], e["to"]) for e in document.get("edges", []) if e["kind"] == "in_box")


def _refused(report) -> list[str]:
    return [p.message for p in report.problems if "nearest" in p.message]


def _clean(report) -> None:
    assert report.problems == () and report.not_executed == (), report


# Which prefix the step reaches.


def test_the_nearest_box_wins_over_a_farther_one(tmp_path: Path) -> None:
    yard = "box a\nbox a/b\nitem a/b/c/d x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a/b/c/d|x", "own.box::a/b")]


def test_the_whole_value_is_the_first_prefix(tmp_path: Path) -> None:
    yard = "box a\nbox a/b\nitem a/b x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a/b|x", "own.box::a/b")]


def test_a_box_at_any_depth_above_is_found(tmp_path: Path) -> None:
    deep = "/".join("abcdefghijkl")
    yard = f"box a\nitem {deep} x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard)
    _clean(report)
    assert _in_box(doc) == [(f"own.item::{deep}|x", "own.box::a")]


def test_a_value_with_no_separator_is_its_own_one_prefix(tmp_path: Path) -> None:
    yard = "box a\nitem a x\nitem b y\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a|x", "own.box::a")]


def test_an_empty_value_and_an_empty_prefix_are_never_tried(tmp_path: Path) -> None:
    # The item . x leaves path empty after the dot, and /a y has an empty first part. Were the
    # empty text a prefix, the template would give own.box::root.
    match = r"""    node_type: own.item
    where: [{id_matches: '^own\.item::\.?(?<path>[^|]*)\|'}]
    follow:
    - prefixes: {of: '{path}', on: '/', as: box, node: 'own.box::root{box}'}"""
    yard = "box root\nbox root/a\nitem . x\nitem /a y\nitem /q z\n"
    report, doc = _map(tmp_path, match, yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::/a|y", "own.box::root/a")]


def test_the_separator_comes_from_the_rule(tmp_path: Path) -> None:
    yard = "box a.b\nitem a.b.c x\n"
    dot = SLASH.replace("'/'", "'.'")
    report, doc = _map(tmp_path, NEAREST.replace("STEP", dot), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a.b.c|x", "own.box::a.b")]
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard, "slash.json")
    _clean(report)
    assert _in_box(doc) == []


def test_a_separator_of_several_characters_cuts_only_there(tmp_path: Path) -> None:
    yard = "box a-b\nbox a\nitem a-b--c x\n"
    step = SLASH.replace("'/'", "'--'")
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a-b--c|x", "own.box::a-b")]


def test_the_nearest_box_blocks_a_farther_one_when_the_steps_after_it_reach_nothing(
    tmp_path: Path,
) -> None:
    # a has an owner and a/b has none: the walk stops at a/b and reaches nothing.
    yard = "box a\nowner a\nbox a/b\nitem a/b/c x\nitem a/d y\n"
    step = SLASH + "\n    - edge: owned_by"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a/d|y", "own.owner::a")]


def test_the_prefix_is_known_to_the_steps_after_it(tmp_path: Path) -> None:
    yard = "box a\nowner a\nitem a/b x\n"
    step = SLASH + "\n    - node: 'own.owner::{box}'"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a/b|x", "own.owner::a")]


def test_a_prefixes_step_runs_inside_unless_and_try(tmp_path: Path) -> None:
    # An item whose nearest box has an owner is passed; one with no box falls back to itself.
    match = (
        WHERE
        + """
    follow: [{try: [{"""
        + SLASH
        + """}]}]
    unless: [[{"""
        + SLASH
        + """}, {edge: owned_by}]]"""
    )
    rules_yard = "box a\nowner a\nbox b\nitem a/x x\nitem b/y y\nitem c/z z\n"
    report, doc = _map(tmp_path, match, rules_yard)
    _clean(report)
    assert _in_box(doc) == [
        ("own.item::b/y|y", "own.box::b"),
        ("own.item::c/z|z", "own.item::c/z|z"),
    ]


def test_two_runs_give_the_same_map(tmp_path: Path) -> None:
    yard = "box a\nbox a/b\nbox a/b/c\nitem a/b/c/d x\nitem a/q y\n"
    _map(tmp_path, NEAREST.replace("STEP", SLASH), yard, "one.json")
    _map(tmp_path, NEAREST.replace("STEP", SLASH), yard, "two.json")
    assert (tmp_path / "one.json").read_bytes() == (tmp_path / "two.json").read_bytes()


# What is refused before any file is read.


def test_a_node_template_that_does_not_name_the_prefix_is_refused(tmp_path: Path) -> None:
    step = "prefixes: {of: '{path}', on: '/', as: box, node: 'own.box::{path}'}"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(
        m.endswith("the node template of the follow step prefixes does not name {box}")
        for m in _refused(report)
    ), report
    assert _in_box(doc) == []


def test_a_name_of_that_nothing_captures_is_refused(tmp_path: Path) -> None:
    step = "prefixes: {of: '{where}', on: '/', as: box, node: 'own.box::{box}'}"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(
        "the follow step prefixes {where} names where, which no id_matches captures before it" in m
        for m in _refused(report)
    ), report
    assert _in_box(doc) == []


def test_a_prefix_name_already_captured_is_refused(tmp_path: Path) -> None:
    step = "prefixes: {of: '{path}', on: '/', as: path, node: 'own.box::{path}'}"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(
        "the follow step prefixes {path} gives the capture path, which a step before it "
        "already captures" in m
        for m in _refused(report)
    ), report
    assert _in_box(doc) == []


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("{of: '{path}', on: '', as: box, node: 'own.box::{box}'}", ".on: '' should be non-empty"),
        ("{of: '{path}', as: box, node: 'own.box::{box}'}", "'on' is a required property"),
        (
            "{of: '{path}', on: '/', as: box, node: 'own.box::{box}', from: x}",
            "Additional properties are not allowed ('from' was unexpected)",
        ),
        ("'own.box::{path}'", "'own.box::{path}' is not of type 'object'"),
        (
            "{of: '{path}', on: '/', as: Box, node: 'own.box::{Box}'}",
            "'Box' does not match '^[a-z][a-z0-9_]*$'",
        ),
    ],
)
def test_a_prefixes_step_of_another_shape_is_refused(
    tmp_path: Path, value: str, message: str
) -> None:
    report, doc = _map(tmp_path, NEAREST.replace("STEP", "prefixes: " + value), "item a x\n")
    assert any(
        ".match.follow[0].prefixes" in p.message and p.message.endswith(message)
        for p in report.problems
    ), report
    assert _in_box(doc) == []


# every: each prefix whose node exists, not only the nearest.

EVERY = "prefixes: {of: '{path}', on: /, as: box, every: true, node: 'own.box::{box}'}"


def test_every_reaches_each_prefix_with_a_node(tmp_path: Path) -> None:
    yard = "box a\nbox a/b\nbox a/b/c/d\nitem a/b/c/d/e x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", EVERY), yard)
    _clean(report)
    assert _in_box(doc) == [
        ("own.item::a/b/c/d/e|x", "own.box::a"),
        ("own.item::a/b/c/d/e|x", "own.box::a/b"),
        ("own.item::a/b/c/d/e|x", "own.box::a/b/c/d"),
    ]


def test_every_goes_on_past_a_nearer_node_the_later_steps_leave(tmp_path: Path) -> None:
    yard = "box a\nowner a\nbox a/b\nitem a/b/c x\n"
    step = EVERY + "\n    - edge: owned_by"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a/b/c|x", "own.owner::a")]


@pytest.mark.parametrize(("step", "passed"), [(SLASH, False), (EVERY, True)])
def test_in_unless_every_asks_whether_any_prefix_passes_the_later_steps(
    tmp_path: Path, step: str, passed: bool
) -> None:
    # The nearer box a/b has no owner and the farther box a has one.
    match = NEAREST.replace("STEP", SLASH) + "\n    unless: [[{" + step + "}, {edge: owned_by}]]"
    yard = "box a\nowner a\nbox a/b\nitem a/b/c x\n"
    report, doc = _map(tmp_path, match, yard)
    _clean(report)
    assert _in_box(doc) == ([] if passed else [("own.item::a/b/c|x", "own.box::a/b")])


@pytest.mark.parametrize(("step", "refused"), [(SLASH, False), (EVERY, True)])
def test_in_not_every_asks_whether_any_prefix_passes_the_later_steps(
    tmp_path: Path, step: str, refused: bool
) -> None:
    match = NEAREST.replace("STEP", "not: [{" + step + "}, {edge: owned_by}]\n    - " + SLASH)
    yard = "box a\nowner a\nbox a/b\nitem a/b/c x\n"
    report, doc = _map(tmp_path, match, yard)
    _clean(report)
    assert _in_box(doc) == ([] if refused else [("own.item::a/b/c|x", "own.box::a/b")])


def test_every_runs_inside_a_try(tmp_path: Path) -> None:
    # x reaches the owner of the farther box a; y has no box, so the try lets it fall back.
    match = NEAREST.replace("STEP", "try: [{" + EVERY + "}, {edge: owned_by}]")
    yard = "box a\nowner a\nbox a/b\nitem a/b/c x\nitem q/r y\n"
    report, doc = _map(tmp_path, match, yard)
    _clean(report)
    assert _in_box(doc) == [
        ("own.item::a/b/c|x", "own.owner::a"),
        ("own.item::q/r|y", "own.item::q/r|y"),
    ]


# join: the prefix is written with another separator than the one it is cut at.


def test_join_writes_the_prefix_with_its_own_separator(tmp_path: Path) -> None:
    step = r"prefixes: {of: '{path}', on: '\', join: /, as: box, node: 'own.box::{box}'}"
    yard = "box a/b\nitem a\\b\\c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a\\b\\c|x", "own.box::a/b")]


def test_join_also_writes_the_prefix_the_later_steps_read(tmp_path: Path) -> None:
    step = (
        r"prefixes: {of: '{path}', on: '\', join: /, as: box, node: 'own.box::{box}'}"
        "\n    - node: 'own.owner::{box}'"
    )
    yard = "box a/b\nowner a/b\nitem a\\b\\c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a\\b\\c|x", "own.owner::a/b")]


# rest: the parts each prefix leaves off, each written as one fixed text.

STARS = (
    "prefixes: {of: '{path}', on: ., as: box, every: true, rest: {as: stars, each_part: '*'}, "
    "node: 'own.box::{box}.{stars}'}"
)


def test_rest_writes_one_text_per_part_left_off(tmp_path: Path) -> None:
    yard = "box a.*.*\nbox a.b.*\nbox a.*\nitem a.b.c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", STARS), yard)
    _clean(report)
    assert _in_box(doc) == [
        ("own.item::a.b.c|x", "own.box::a.*.*"),
        ("own.item::a.b.c|x", "own.box::a.b.*"),
    ]


def test_rest_is_empty_for_the_whole_value(tmp_path: Path) -> None:
    step = (
        "prefixes: {of: '{path}', on: ., as: box, rest: {as: stars, each_part: '*'}, "
        "node: 'own.box::{box}{stars}'}"
    )
    yard = "box a.b\nbox a*\nitem a.b x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a.b|x", "own.box::a.b")]


def test_rest_parts_are_joined_by_join(tmp_path: Path) -> None:
    step = (
        r"prefixes: {of: '{path}', on: '\', join: /, as: box, rest: {as: tail, each_part: x}, "
        "node: 'own.box::{box}/{tail}'}"
    )
    yard = "box a/x/x\nitem a\\b\\c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), yard)
    _clean(report)
    assert _in_box(doc) == [("own.item::a\\b\\c|x", "own.box::a/x/x")]


def test_two_every_runs_give_the_same_map(tmp_path: Path) -> None:
    yard = "box a.*.*\nbox a.b.*\nbox a.*\nitem a.b.c x\nitem a.q y\n"
    _map(tmp_path, NEAREST.replace("STEP", STARS), yard, "one.json")
    _map(tmp_path, NEAREST.replace("STEP", STARS), yard, "two.json")
    assert (tmp_path / "one.json").read_bytes() == (tmp_path / "two.json").read_bytes()


# Refused before any file is read: the new keys.


@pytest.mark.parametrize(
    ("step", "message"),
    [
        (
            "prefixes: {of: '{path}', on: ., as: box, rest: {as: box, each_part: '*'}, "
            "node: 'own.box::{box}'}",
            "the follow step prefixes {path} gives the capture box, which a step before it "
            "already captures",
        ),
        (
            "prefixes: {of: '{path}', on: ., as: box, rest: {as: path, each_part: '*'}, "
            "node: 'own.box::{box}'}",
            "the follow step prefixes {path} gives the capture path, which a step before it "
            "already captures",
        ),
    ],
)
def test_a_rest_name_already_captured_is_refused(tmp_path: Path, step: str, message: str) -> None:
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(message in m for m in _refused(report)), report
    assert _in_box(doc) == []


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (
            "{of: '{path}', on: /, as: box, every: 'yes', node: 'own.box::{box}'}",
            "'yes' is not of type 'boolean'",
        ),
        (
            "{of: '{path}', on: /, as: box, rest: {as: stars}, node: 'own.box::{box}'}",
            "'each_part' is a required property",
        ),
        (
            "{of: '{path}', on: /, as: box, join: 3, node: 'own.box::{box}'}",
            "3 is not of type 'string'",
        ),
    ],
)
def test_a_new_key_of_another_shape_is_refused(tmp_path: Path, value: str, message: str) -> None:
    report, doc = _map(tmp_path, NEAREST.replace("STEP", "prefixes: " + value), "item a x\n")
    assert any(
        ".match.follow[0].prefixes" in p.message and p.message.endswith(message)
        for p in report.problems
    ), report
    assert _in_box(doc) == []


#: A step of each kind with a value of the wrong type, and the end of the message that refuses it.
WRONG_STEPS = [
    ("{edge: 5}", "edge: 5 is not of type 'string'"),
    ("{incoming_edge: [in_box]}", "incoming_edge: ['in_box'] is not of type 'string'"),
    ("{edge_attribute: 5}", "edge_attribute: 5 is not of type 'string'"),
    ("{place: x}", "place: 'x' is not one of ['edge']"),
    ("{ancestors: in_box}", "ancestors: 'in_box' is not of type 'array'"),
    ("{node: 5}", "node: 5 is not of type 'string'"),
    ("{id_matches: 5}", "id_matches: 5 is not of type 'string'"),
    ("{in_table: x}", "in_table: 'x' is not of type 'object'"),
    ("{prefixes: {of: '{path}', as: box, node: 'own.box::{box}'}}", "'on' is a required property"),
    ("{bogus: 1}", "('bogus' was unexpected)"),
]


@pytest.mark.parametrize("holder", ["try", "not"])
@pytest.mark.parametrize(("inner", "message"), WRONG_STEPS)
def test_a_step_of_the_wrong_shape_inside_try_or_not_is_refused(
    tmp_path: Path, holder: str, inner: str, message: str
) -> None:
    step = f"{holder}: [{inner}]"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(
        f"a step inside {holder} is not a follow step the rutter schema allows: " in m
        and m.endswith(message)
        for m in _refused(report)
    ), report
    assert _in_box(doc) == []


@pytest.mark.parametrize("chain", ["unless", "unless_matched"])
@pytest.mark.parametrize(("inner", "message"), WRONG_STEPS)
def test_a_step_of_the_wrong_shape_in_an_unless_chain_is_refused(
    tmp_path: Path, chain: str, inner: str, message: str
) -> None:
    match = NEAREST.replace("STEP", SLASH) + f"\n    {chain}: [[{inner}]]"
    report, doc = _map(tmp_path, match, "box a\nitem a x\n")
    assert any(f".match.{chain}[0][0]" in p.message for p in report.problems), report
    assert _in_box(doc) == []


def test_an_empty_of_is_refused(tmp_path: Path) -> None:
    step = "prefixes: {of: '', on: /, as: box, node: 'own.box::{box}'}"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", step), "box a\nitem a x\n")
    assert any(
        ".match.follow[0].prefixes.of" in p.message and p.message.endswith("should be non-empty")
        for p in report.problems
    ), report
    assert _in_box(doc) == []


# A node a map rule made: the walk cannot read it, as a node step cannot.

MADE_BOX = r"""- rule: made_box
  reads: map
  match:
    node_type: own.item
    where: [{id_matches: '^own\.item::(?<p>[^|]+)\|z$'}]
  id: {template: '{p}'}
  emits: [{node: {type: own.box}}]
  confidence: declared
"""

MADE_ROW = "follows to own.box::a/b, which the rule own/made_box worked out"


def test_a_nearer_node_a_map_rule_made_stops_the_walk_as_a_node_step_does(tmp_path: Path) -> None:
    yard = "box a\nitem a/b z\nitem a/b/c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", SLASH), yard, extra=MADE_BOX)
    assert _in_box(doc) == []
    rows = [(line, why) for _, line, _, why in report.skipped]
    assert [line for line, why in rows if why.startswith(MADE_ROW)] == [2, 3], report.skipped


def test_with_every_a_node_a_map_rule_made_gives_nothing_and_the_others_go_on(
    tmp_path: Path,
) -> None:
    yard = "box a\nitem a/b z\nitem a/b/c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", EVERY), yard, extra=MADE_BOX)
    assert _in_box(doc) == [("own.item::a/b/c|x", "own.box::a"), ("own.item::a/b|z", "own.box::a")]
    rows = [line for _, line, _, why in report.skipped if why.startswith(MADE_ROW)]
    assert rows == [2, 3], report.skipped


# Each prefix's captures stay its own.


def test_a_prefix_tried_inside_a_try_that_reaches_nothing_leaves_no_capture(
    tmp_path: Path,
) -> None:
    # Neither box has an owner, so the try reaches nothing and the step after it has no box.
    match = NEAREST.replace(
        "STEP", "try: [{" + EVERY + "}, {edge: owned_by}]\n    - node: 'own.box::{box}'"
    )
    report, doc = _map(tmp_path, match, "box a\nbox a/b\nitem a/b/c x\n")
    _clean(report)
    assert _in_box(doc) == []


def test_every_keeps_each_result_of_each_prefix(tmp_path: Path) -> None:
    yard = "box a\nbox a/b\ntag a/b p\ntag a/b q\ntag a r\nitem a/b/c x\n"
    report, doc = _map(tmp_path, NEAREST.replace("STEP", EVERY + "\n    - edge: tagged"), yard)
    _clean(report)
    assert _in_box(doc) == [
        ("own.item::a/b/c|x", "own.owner::p"),
        ("own.item::a/b/c|x", "own.owner::q"),
        ("own.item::a/b/c|x", "own.owner::r"),
    ]


def _reruns(monkeypatch) -> list[frozenset[str]]:
    """The seeds of each run of the map passes again, recorded as they start."""
    seeds: list[frozenset[str]] = []
    first = rules_module.run_map_rules

    def counted(*args, **kwargs):
        seed = inspect.signature(first).bind(*args, **kwargs).arguments.get("seed")
        if seed:
            seeds.append(seed)
        return first(*args, **kwargs)

    monkeypatch.setattr(rules_module, "run_map_rules", counted)
    return seeds


def test_a_node_step_that_names_a_node_a_map_rule_made_runs_the_passes_once(
    tmp_path: Path, monkeypatch
) -> None:
    seeds = _reruns(monkeypatch)
    yard = "box a\nitem a/b z\nitem a/b/c x\n"
    match = NEAREST.replace("STEP", "node: 'own.box::a/b'")
    _, doc = _map(tmp_path, match, yard, extra=MADE_BOX)
    assert _in_box(doc) == []
    assert seeds == []


def test_a_prefixes_step_that_passed_over_a_node_a_map_rule_made_runs_the_passes_again(
    tmp_path: Path, monkeypatch
) -> None:
    seeds = _reruns(monkeypatch)
    yard = "box a\nitem a/b z\nitem a/b/c x\n"
    _map(tmp_path, NEAREST.replace("STEP", SLASH), yard, extra=MADE_BOX)
    assert seeds == [frozenset({"own.box::a/b"})]


#: Makes the box ``a/b`` only while the item sits in the box ``a``, so while nearest passes it.
MADE_WHILE_IN_A = r"""- rule: made_box
  reads: map
  match:
    node_type: own.item
    where: [{id_matches: '^own\.item::(?<p>[^|]+)/[^/|]+\|x$'}]
    follow: [{edge: in_box}, {id_matches: '^own\.box::a$'}]
  id: {template: '{p}'}
  emits: [{node: {type: own.box}}]
  confidence: declared
"""


def test_a_nearest_node_that_exists_only_with_the_rule_s_own_edge_is_reported(
    tmp_path: Path,
) -> None:
    report, doc = _map(
        tmp_path, NEAREST.replace("STEP", SLASH), "box a\nitem a/b/c x\n", extra=MADE_WHILE_IN_A
    )
    assert _in_box(doc) == []
    assert ("yard/a.yard", 2, "nearest", DEPENDS.format("own.box::a/b")) in report.skipped, report


DEPENDS = (
    "its nearest match {} is a node a map rule makes only when this rule's own edge exists, so "
    "the rule gives nothing here"
)
