"""A template end that writes a whole id, its id namespace first, types the node it makes by that
namespace; a template whose namespace no type the end allows has is refused at load."""

from __future__ import annotations

import json
from pathlib import Path

from periplus.engine.emit import _claim_ends
from periplus.engine.packload import EdgeKind, TypeInfo
from periplus.engine.rules import FoundEdge
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: chain
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    fleet:
      endings: [fleet]
      reader: text
"""

# chain.anchor sorts before chain.boat, so a type picked by name order alone is the wrong one.
RULES = r"""node_types:
- {name: chain.ship, id_namespace: chain.ship}
- {name: chain.anchor, id_namespace: chain.anchor}
- {name: chain.boat, id_namespace: chain.boat}
- {name: chain.crew, id_namespace: chain.crew}
edge_kinds:
- {kind: tows, from: chain.ship, to: [chain.anchor, chain.boat]}
rules:
- rule: ship
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: chain.ship}}]
  confidence: declared
- rule: tows_boat
  reads: map
  match:
    node_type: chain.ship
    where: [{id_matches: '^chain\.ship::(?<name>\w+)$'}]
  emits:
  - edge:
      kind: tows
      from: this_node
      to: {template: 'chain.boat::B{name}', on_miss: unresolved}
  confidence: declared
- rule: tows_boat_typed
  reads: map
  match:
    node_type: chain.ship
    where: [{id_matches: '^chain\.ship::(?<name>\w+)$'}]
  emits:
  - edge:
      kind: tows
      from: this_node
      to: {template: 'chain.boat::C{name}', type: chain.boat, on_miss: unresolved}
  confidence: declared
"""


def _map(root: Path, rules: str) -> MapReport:
    pack = root / ".periplus" / "packs" / "chain@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [chain@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "chain.yaml").write_text(rules)
    (root / "yard").mkdir()
    (root / "yard" / "one.fleet").write_text("ship Alpha\n")
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def test_an_unresolved_end_takes_the_type_its_id_namespace_names(tmp_path: Path) -> None:
    report = _map(tmp_path, RULES)
    assert report.problems == (), report
    nodes = json.loads((tmp_path / "map.json").read_text())["nodes"]
    assert {n["id"]: (n["type"], n["state"]) for n in nodes} == {
        "chain.ship::Alpha": ("chain.ship", "mapped"),
        "chain.boat::BAlpha": ("chain.boat", "unresolved"),
        "chain.boat::CAlpha": ("chain.boat", "unresolved"),
    }


def test_a_template_namespace_the_end_does_not_allow_is_refused_at_load(tmp_path: Path) -> None:
    rules = RULES.replace("'chain.boat::B{name}'", "'chain.crew::B{name}'").replace(
        "'chain.boat::C{name}', type: chain.boat", "'chain.anchor::C{name}', type: chain.boat"
    )
    report = _map(tmp_path, rules)
    assert [(p.code, p.message) for p in report.problems] == [
        (
            26,
            "chain/rules/chain.yaml: the rule tows_boat cannot be executed: the template at the "
            "to end of tows names the id namespace chain.crew, which no type the end allows has",
        ),
        (
            26,
            "chain/rules/chain.yaml: the rule tows_boat_typed cannot be executed: the template at "
            "the to end of tows names the id namespace chain.anchor, which no type the end "
            "allows has",
        ),
    ]


def test_a_template_end_of_one_type_needs_no_shared_namespace_of_the_kind(tmp_path: Path) -> None:
    """A bare template end with type takes that type's id namespace, as with types, though the
    kind's types at that end have two."""
    rules = RULES.replace(
        "'chain.boat::B{name}', on_miss", "'B{name}', type: chain.boat, on_miss"
    )
    report = _map(tmp_path, rules)
    assert report.problems == (), report
    nodes = json.loads((tmp_path / "map.json").read_text())["nodes"]
    assert ("chain.boat::BAlpha", "chain.boat") in {(n["id"], n["type"]) for n in nodes}


def test_an_end_whose_namespace_no_claimed_type_has_stops_with_22() -> None:
    """The build refuses an end no rule found whose id namespace none of the types its edges claim
    has, rather than give it a type of another namespace."""
    types = {
        name: TypeInfo(name, name, None, "chain")
        for name in ("chain.ship", "chain.anchor", "chain.boat", "chain.crew")
    }
    kinds = {"tows": EdgeKind("tows", ("chain.ship",), ("chain.anchor", "chain.boat"))}
    key = ("tows", "chain.ship::Alpha", "chain.crew::BAlpha")
    edge = FoundEdge(*key, "yard/one.fleet", 1, "chain", "tows_boat", "declared")
    merged = {"chain.ship::Alpha": {"id": key[1], "type": "chain.ship", "state": "mapped"}}
    _, _, illegal = _claim_ends({key: [edge]}, merged, {key[1]: []}, None, types, kinds)
    assert [(p.code, p.message) for p in illegal] == [
        (
            22,
            "the edge tows from chain.ship::Alpha to chain.crew::BAlpha ends at "
            "chain.crew::BAlpha, whose id namespace chain.crew no type its edges claim there "
            "has; made by chain/tows_boat at yard/one.fleet:1; an end's id begins with the id "
            "namespace of its type: write the end's template under a namespace of a type the "
            "kind allows there",
        )
    ]


# chain.anchor and chain.boat share the id namespace chain.boat and lie on no one chain.
SIBLINGS = RULES.replace(
    "- {name: chain.anchor, id_namespace: chain.anchor}",
    "- {name: chain.anchor, id_namespace: chain.boat}",
)


def test_an_untyped_end_of_two_sibling_types_of_one_namespace_is_refused_at_load(
    tmp_path: Path,
) -> None:
    """Neither a whole id nor a bare template says which of two types sharing its namespace the
    end is, so the rule is refused rather than given the first type by name."""
    rules = SIBLINGS.replace("'chain.boat::C{name}', type: chain.boat", "'C{name}'")
    report = _map(tmp_path, rules)
    reason = (
        "the template at the to end of tows names the id namespace chain.boat, which "
        "chain.anchor and chain.boat share and which lie on no one type chain: name the end's "
        "type with type or types"
    )
    assert [(p.code, p.message) for p in report.problems] == [
        (26, f"chain/rules/chain.yaml: the rule {rule} cannot be executed: {reason}")
        for rule in ("tows_boat", "tows_boat_typed")
    ]


def test_an_end_that_names_its_type_takes_it_beside_a_sibling_of_its_namespace(
    tmp_path: Path,
) -> None:
    rules = SIBLINGS.replace(
        "'chain.boat::B{name}', on_miss", "'chain.boat::B{name}', type: chain.boat, on_miss"
    )
    report = _map(tmp_path, rules)
    assert report.problems == (), report
    nodes = json.loads((tmp_path / "map.json").read_text())["nodes"]
    assert {n["id"]: n["type"] for n in nodes} == {
        "chain.ship::Alpha": "chain.ship",
        "chain.boat::BAlpha": "chain.boat",
        "chain.boat::CAlpha": "chain.boat",
    }
