"""A map rule that read the map before another map rule finished it: after the passes, every map
rule runs once more over the finished map, changing nothing, and the report lists each fact that
differs. ``validate`` names a withhold rule that follows an edge kind only map rules make."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_demo_a_support import plant
from test_prefixes_step import MADE_BOX, MADE_WHILE_IN_A, NEAREST, SLASH
from test_prefixes_step import _map as _prefixes_map

import periplus.engine.rules as rules_module
from periplus.errors import ExitCode
from periplus.map import render_json, render_text, run
from periplus.preflight import check_runtime_dependencies
from periplus.validate import validate

MANIFEST = """\
pack: kit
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

#: ``item <name>`` declares an item, ``box <name>`` a box, and ``put <item> <box>`` puts an item in
#: a box. ``claim`` joins each item to the box it was put in; the rules under test follow.
RULES = r"""node_types:
- {name: kit.item, id_namespace: kit.item}
- {name: kit.box, id_namespace: kit.box}
- {name: kit.call, id_namespace: kit.call}
edge_kinds:
- {kind: put, from: kit.item, to: kit.box}
- {kind: owned_by, from: kit.item, to: kit.box}
- {kind: stray, from: kit.item, to: kit.item}
- {kind: tagged, from: kit.item, to: [kit.box, kit.item]}
- {kind: rings, from: kit.call, to: kit.call}
rules:
- rule: item
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^item (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: box
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^box (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.box}}]
  confidence: declared
- rule: call
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^call (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.call}}]
  confidence: declared
- rule: put
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^put (?<name>\w+) (?<box>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: put, from: this_node, to: {from: {capture: box}}}}]
  confidence: declared
- rule: claim
  reads: map
  match:
    node_type: kit.item
    follow: [{edge: put}]
  emits: [{edge: {kind: owned_by, from: this_node, to: matched_node}}]
  confidence: inferred
"""

#: Marks each item that no box owns, reading the map at the start of its pass.
ORPHAN = r"""- rule: orphan
  reads: map
  match:
    node_type: kit.item
    unless: [[{edge: owned_by}]]
  emits: [{edge: {kind: stray, from: this_node, to: this_node}}]
  confidence: inferred
"""

#: Tags each item with its owner, else with itself.
PICK = r"""- rule: pick
  reads: map
  match:
    node_type: kit.item
    follow: [{try: [{edge: owned_by}]}]
  emits: [{edge: {kind: tagged, from: this_node, to: matched_node}}]
  confidence: inferred
"""

#: Follows the edges ``claim`` makes: the passes give it each one.
OWNER_TAG = r"""- rule: owner_tag
  reads: map
  match:
    node_type: kit.item
    follow: [{edge: owned_by}]
  emits: [{edge: {kind: tagged, from: this_node, to: matched_node}}]
  confidence: inferred
"""

#: ``mark`` runs in the last pass and gives the call of each box's name one more place, at the box;
#: ``ring`` runs in the passes before it and makes an edge at each place of a call.
MARKED_LAST = r"""- rule: mark
  reads: map
  match:
    node_type: kit.box
    where: [{id_matches: '^kit\.box::(?<name>\w+)$'}]
  id: {template: '{name}'}
  emits:
  - node: {type: kit.call}
  - attribute: {name: resolution, template: runtime}
  confidence: inferred
- rule: ring
  reads: map
  match:
    node_type: kit.call
  emits: [{edge: {kind: rings, from: this_node, to: this_node}}]
  confidence: inferred
"""

#: Takes out each item a map rule joined to a box, before any map rule runs.
DROP_OWNED = r"""- rule: drop_owned
  reads: map
  match:
    node_type: kit.item
    follow: [{edge: owned_by}]
  emits: [{withhold: this_node}]
  confidence: inferred
"""

YARD = "item a\nbox x\nput a x\nitem b\n"
STRAY_A = "edge stray kit.item::a -> kit.item::a"
OWNED_IN_1 = (
    "this rule read the map at the start of pass 1, before kit/claim made owned_by edges in pass 1"
)
CLAIM_A = "kit/claim made edge owned_by kit.item::a -> kit.box::x in pass 1"


def _plant(root: Path, extra: str, yard: str = YARD) -> None:
    plant(
        root,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": RULES + extra,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "yard/a.yard": yard,
        },
    )


def _map(root: Path, extra: str, yard: str = YARD):
    _plant(root, extra, yard)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    return report, (root / "map.json").read_bytes()


def test_an_unless_that_read_the_map_too_early_lists_the_fact_and_the_rule_that_changed_it(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path, ORPHAN)
    assert report.read_early == (
        (
            "kit",
            "orphan",
            "yard/a.yard",
            1,
            STRAY_A,
            True,
            f"this rule read the map at the start of pass 1, before {CLAIM_A}",
        ),
    )


def test_a_fact_made_at_two_places_is_taken_out_whole_and_named(tmp_path: Path) -> None:
    """``claim`` makes one edge at each place of the item: two records that state one fact."""
    report, _ = _map(tmp_path, ORPHAN, "item a\nitem a\nbox x\nput a x\n")
    why = f"this rule read the map at the start of pass 1, before {CLAIM_A}"
    assert report.read_early == tuple(
        ("kit", "orphan", "yard/a.yard", line, STRAY_A, True, why) for line in (1, 2)
    )


def test_records_that_state_one_fact_at_one_place_are_searched_in_one_order() -> None:
    """The budget of the search ends at a row, so their order may not come from a set."""
    strong, weak = (
        rules_module.FoundEdge("stray", "a", "a", "a.yard", 1, "kit", "orphan", said)
        for said in ("declared", "inferred")
    )
    finished = rules_module._Finished([], [], [], [], set())
    rows = [
        rules_module._differ({}, now, finished, {("kit", "orphan"): 1}, ("kit", "orphan"))
        for now in ({strong: "a", weak: "a"}, {weak: "a", strong: "a"})
    ]
    assert rows[0] == rows[1]


def test_the_row_shows_in_the_text_and_the_json_report(tmp_path: Path) -> None:
    report, _ = _map(tmp_path, ORPHAN)
    assert "Map rules that read the map before it was finished:" in render_text(report)
    assert (
        f"  kit orphan yard/a.yard:1 in the map, not on the finished map: {STRAY_A}: "
        f"this rule read the map at the start of pass 1, before {CLAIM_A}"
    ) in render_text(report)
    assert json.loads(render_json(report))["read_early"] == [
        {
            "pack": "kit",
            "rule": "orphan",
            "file": "yard/a.yard",
            "line": 1,
            "fact": STRAY_A,
            "in_map": True,
            "reason": f"this rule read the map at the start of pass 1, before {CLAIM_A}",
        }
    ]


def test_a_result_no_single_later_fact_changed_names_the_rule_and_what_it_made(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path, ORPHAN, "item a\nbox x\nbox y\nput a x\nput a y\n")
    assert report.read_early == (
        (
            "kit",
            "orphan",
            "yard/a.yard",
            1,
            STRAY_A,
            True,
            OWNED_IN_1,
        ),
    )


#: Marks each item with neither an owner nor a tag: on the finished map both refuse it.
TWICE_REFUSED = r"""- rule: orphan
  reads: map
  match:
    node_type: kit.item
    unless: [[{edge: owned_by}], [{edge: tagged}]]
  emits: [{edge: {kind: stray, from: this_node, to: this_node}}]
  confidence: inferred
"""


def test_a_result_no_one_key_changed_lists_the_plain_reason_and_the_makers(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path, TWICE_REFUSED + OWNER_TAG)
    assert report.read_early == (
        (
            "kit",
            "orphan",
            "yard/a.yard",
            1,
            STRAY_A,
            True,
            # The walk stops at the first chain that holds, so it reads owned_by alone.
            "the rule does not give this on the finished map; kit/claim made owned_by edges that "
            "it reads",
        ),
    )


#: Each item put in the one box ``hub`` is refused once any item is owned by that box.
HUB = r"""- rule: lonely
  reads: map
  match:
    node_type: kit.item
    unless: [[{edge: put}, {incoming_edge: owned_by}]]
  emits: [{edge: {kind: stray, from: this_node, to: this_node}}]
  confidence: inferred
"""


def test_the_cause_search_tries_a_bounded_number_of_maps_however_many_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tries: list[int] = []
    fires: list[int] = []
    real_tries, real_fires = rules_module._gives_back, rules_module._Finished.fires

    def tried(*args):
        tries.append(1)
        return real_tries(*args)

    def fired(*args, **kwargs):
        fires.append(1)
        return real_fires(*args, **kwargs)

    monkeypatch.setattr(rules_module, "_gives_back", tried)
    monkeypatch.setattr(rules_module._Finished, "fires", fired)
    yard = "box hub\n" + "".join(f"item i{k}\nput i{k} hub\n" for k in range(40))
    report, _ = _map(tmp_path, HUB, yard)
    assert len(report.read_early) == 40
    # The first rows name what made the difference; the rest name the rule that makes what the
    # rule's steps walk.
    assert [row[6] for row in report.read_early].count(
        OWNED_IN_1
    ) == rules_module._ROWS
    assert {row[6] for row in report.read_early} == {
        OWNED_IN_1,
        "the rule does not give this on the finished map; kit/claim made owned_by edges that it "
        "reads",
    }
    # One search for the rows that share their keys, and a read of the first rows only.
    assert len(tries) <= 1 + rules_module._TRIES, len(tries)
    assert len(fires) <= rules_module._ROWS + 1 + rules_module._TRIES, len(fires)


def test_a_try_that_took_its_fallback_too_early_lists_the_fallback(tmp_path: Path) -> None:
    report, _ = _map(tmp_path, PICK)
    assert report.read_early == (
        (
            "kit",
            "pick",
            "yard/a.yard",
            1,
            "edge tagged kit.item::a -> kit.item::a",
            True,
            f"this rule read the map at the start of pass 1, before {CLAIM_A}",
        ),
    )


def test_a_fact_the_finished_map_gives_that_no_pass_made_is_a_row_of_the_second_kind(
    tmp_path: Path,
) -> None:
    report, _ = _map(tmp_path, MARKED_LAST, "call x\nbox x\n")
    assert report.read_early == (
        (
            "kit",
            "ring",
            "yard/a.yard",
            2,
            "edge rings kit.call::x -> kit.call::x",
            False,
            "this rule last read the map at the start of pass 2, before kit/mark made node "
            "kit.call kit.call::x in pass 3; kit/mark runs in the last pass, after every other "
            "map rule, as each rule that emits only attributes or a run-time mark does",
        ),
    )


#: ``mark`` runs in the last pass and makes each call again, with its own type at its own place.
REMARKED_LAST = MARKED_LAST.replace("kit.box\n", "kit.call\n").replace(r"kit\.box", r"kit\.call")


def test_a_last_pass_that_repeats_what_the_map_held_runs_no_rule_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fires: list[int] = []
    real = rules_module._Finished.fires

    def fired(*args, **kwargs):
        fires.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(rules_module._Finished, "fires", fired)
    report, _ = _map(tmp_path, REMARKED_LAST, "call x\n")
    assert report.map_passes[-1][1] == (("kit", "mark", 1),), report.map_passes
    assert report.read_early == () and fires == []


def test_a_rule_that_follows_another_map_rule_s_edges_lists_no_row(tmp_path: Path) -> None:
    report, _ = _map(tmp_path, OWNER_TAG)
    assert report.read_early == ()


#: Tags each item with its box only where the item has no tag yet: on the finished map its own
#: edge refuses it, which is the rule's own doing.
ONCE = r"""- rule: once
  reads: map
  match:
    node_type: kit.item
    unless: [[{edge: tagged}]]
    follow: [{edge: put}]
  emits: [{edge: {kind: tagged, from: this_node, to: matched_node}}]
  confidence: inferred
"""


def test_a_rule_that_refuses_where_its_own_edge_is_lists_no_row(tmp_path: Path) -> None:
    report, _ = _map(tmp_path, ONCE)
    assert ("kit", "once", 1) in report.executed and report.read_early == ()


def test_a_run_whose_map_rules_made_nothing_runs_them_no_second_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    real = rules_module._read_early

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(rules_module, "_read_early", counted)
    report, _ = _map(tmp_path, "", "item b\n")
    assert report.read_early == () and calls == []


def test_a_rule_set_without_map_rules_lists_no_row(tmp_path: Path) -> None:
    rules = RULES.split("- rule: claim")[0]
    plant(
        tmp_path,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": rules,
            ".periplus/settings.yml": "periplus_version: 0\npacks: [kit@0.0.1]\n",
            "yard/a.yard": YARD,
        },
    )
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.read_early == ()
    assert json.loads(render_json(report))["read_early"] == []


@pytest.mark.parametrize(
    "extra, yard",
    [
        (MADE_BOX, "box a\nitem a/b z\nitem a/b/c x\n"),
        (MADE_WHILE_IN_A, "box a\nitem a/b/c x\nbox q\nitem q/r y\n"),
    ],
    ids=["made_box", "made_while_in_a"],
)
def test_the_run_again_for_a_prefixes_walk_lists_no_row(
    tmp_path: Path, extra: str, yard: str
) -> None:
    report, _ = _prefixes_map(tmp_path, NEAREST.replace("STEP", SLASH), yard, extra=extra)
    assert report.skipped and report.read_early == (), report


def test_two_runs_give_the_same_report(tmp_path: Path) -> None:
    first, _ = _map(tmp_path / "one", ORPHAN + PICK)
    second, _ = _map(tmp_path / "two", ORPHAN + PICK)
    assert len(first.read_early) == 2
    assert render_json(first).replace(str(tmp_path / "one"), "") == render_json(second).replace(
        str(tmp_path / "two"), ""
    )


def test_the_check_leaves_the_map_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, checked = _map(tmp_path / "checked", ORPHAN + PICK + MARKED_LAST, YARD + "call x\n")
    monkeypatch.setattr(rules_module, "_read_early", lambda *args, **kwargs: ([], set()))
    report, unchecked = _map(tmp_path / "unchecked", ORPHAN + PICK + MARKED_LAST, YARD + "call x\n")
    assert report.read_early == ()
    assert checked == unchecked


def _validate(root: Path, extra: str):
    _plant(root, extra)
    return validate(
        root,
        {"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        check_runtime_dependencies(),
        "kit",
    )


def test_validate_names_a_withhold_rule_that_follows_an_edge_kind_only_map_rules_make(
    tmp_path: Path,
) -> None:
    report = _validate(tmp_path, DROP_OWNED)
    assert [(p.code, p.message) for p in report.problems] == [
        (
            ExitCode.RULE_NOT_EXECUTABLE,
            "kit/drop_owned follows owned_by edges, which only map rules make (kit/claim); a "
            "withhold rule runs before every map rule, so it never reaches one",
        )
    ]


#: Makes ``put`` edges too, which the file rule ``put`` also makes.
PUT_BACK = r"""- rule: put_back
  reads: map
  match:
    node_type: kit.item
    follow: [{edge: owned_by}]
  emits: [{edge: {kind: put, from: this_node, to: matched_node}}]
  confidence: inferred
"""


def test_validate_lets_a_withhold_rule_follow_an_edge_kind_a_file_rule_makes(
    tmp_path: Path,
) -> None:
    report = _validate(tmp_path, DROP_OWNED.replace("edge: owned_by", "edge: put") + PUT_BACK)
    assert report.problems == ()


#: Ends each item no box owns at an id nothing declares, so no map rule can walk to it.
LOST = r"""- rule: lost
  reads: map
  match:
    node_type: kit.item
    unless: [[{edge: owned_by}]]
  emits:
  - edge:
      kind: stray
      from: this_node
      to: {template: nowhere, types: [kit.item], on_miss: unresolved}
  confidence: inferred
"""


def test_an_edge_no_rule_can_read_is_taken_back_when_the_finished_map_refuses_it(
    tmp_path: Path,
) -> None:
    """``claim`` owns chair in the pass ``lost`` runs in, so ``lost`` marked it too early. Its end
    is no id a rule found, so no other answer rests on it: the edge goes and lists no row."""
    report, written = _map(tmp_path, LOST, "item chair\nitem lamp\nbox red\nput chair red\n")
    edges = json.loads(written)["edges"]
    stray = [(e["from"], e["to"]) for e in edges if e["kind"] == "stray"]
    assert stray == [("kit.item::lamp", "kit.item::nowhere")]
    assert report.read_early == ()
