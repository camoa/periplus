"""A text rule names ``{file_stem}`` as other file rules do, and a whole-file rule takes values."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_demo_a_support import plant, rutter

from periplus.cli import main

MANIFEST = """\
pack: stem
version: 0.0.1
depends: []
values:
  app: The application's prefix.
folders:
  src: ./src/**
files:
  types:
    code:
      endings: [sx]
      reader: text
      path_values:
        area: {pattern: '^src/(?<area>\\w+)/', template: '{area}'}
"""

TYPES = """\
node_types:
- {name: stem.item, id_namespace: stem.item}
- {name: stem.file, id_namespace: stem.file}
rules:
"""

TEXT_RULE = """\
- rule: item
  reads: file
  in: [src]
  match: {file: '*', filetype: code, text: '(?m)^item (?<name>\\w+)$'}
  values:
    owner: {template: '{file_stem}', case: upper}
  id: {template: '{file_stem}.{name}'}
  emits:
  - node: {type: stem.item}
  - attribute: {name: owner, from: {value: owner}}
  confidence: declared
"""

WHOLE_FILE_RULE = """\
- rule: whole
  reads: file
  in: [src]
  match: {file: '*', filetype: code}
  values:
    module:
      template: '{app}/{area}/{file_stem}'
      normalize: [{replace: '/', with: '.'}]
      case: upper
  id: {template: '{module}'}
  emits: [{node: {type: stem.file}}]
  confidence: declared
"""


@pytest.fixture(autouse=True)
def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(tmp_path / "_config"))


def _map(root: Path, capsys: pytest.CaptureFixture[str], rule: str) -> dict[str, dict]:
    rutter(root, "stem", MANIFEST, {"stem.yaml": TYPES + rule})
    plant(
        root,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.sx": "item alpha\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(root / "out.json")])
    report = json.loads(capsys.readouterr().out)
    problems = report["problems"]
    assert (status, problems, report["not_executed"]) == (0, [], []), (problems, report)
    document = json.loads((root / "out.json").read_text(encoding="utf-8"))
    return {node["id"]: node for node in document["nodes"]}


def test_a_text_rule_names_file_stem_in_its_id_and_its_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = _map(tmp_path, capsys, TEXT_RULE)

    assert nodes["stem.item::one.alpha"]["attributes"] == {"owner": "ONE"}


def test_a_whole_file_rule_fills_its_values_from_path_settings_and_file_stem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nodes = _map(tmp_path, capsys, WHOLE_FILE_RULE)

    assert [n for n in nodes if n.startswith("stem.file::")] == ["stem.file::SHOP.LIB.ONE"]


@pytest.mark.parametrize("name", ["file_stem", "key"])
def test_a_whole_file_rule_value_named_as_an_engine_given_name_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    rule = WHOLE_FILE_RULE.replace("module:", f"{name}:").replace("'{module}'", f"'{{{name}}}'")
    rutter(tmp_path, "stem", MANIFEST, {"stem.yaml": TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.sx": "item alpha\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    problems = json.loads(capsys.readouterr().out)["problems"]

    assert status == 26
    assert [p["message"] for p in problems] == [
        f"stem/rules/stem.yaml: the rule whole cannot be executed: the value {name} of a file rule "
        "has a name the engine gives"
    ]


def test_a_text_rule_value_named_file_stem_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rule = TEXT_RULE.replace("owner: {template", "file_stem: {template").replace(
        "{value: owner}", "{value: file_stem}"
    )
    rutter(tmp_path, "stem", MANIFEST, {"stem.yaml": TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.sx": "item alpha\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    problems = json.loads(capsys.readouterr().out)["problems"]

    assert status == 26
    assert [p["message"] for p in problems] == [
        "stem/rules/stem.yaml: the rule item cannot be executed: the value file_stem of a text "
        "rule has a name the engine gives"
    ]


DATA_MANIFEST = MANIFEST.replace(
    "      endings: [sx]\n      reader: text\n",
    "      endings: [cfg]\n      reader: data\n      format: yaml\n",
)

DATA_TYPES = """\
node_types:
- {name: stem.entry, id_namespace: stem.entry}
- {name: stem.target, id_namespace: stem.target}
edge_kinds:
- {kind: points, from: stem.entry, to: stem.target}
rules:
"""

DATA_RULE = """\
- rule: entry
  reads: file
  in: [src]
  match: {file: '*', filetype: code, each: 'items.*'}
  values:
    owner: {template: '{app}-{file_stem}'}
  id: {template: '{key}'}
  emits:
  - edge: {kind: points, from: this_node, to: END}
  confidence: declared
"""


@pytest.mark.parametrize(
    ("end", "to"),
    [
        (
            "{from: {key: calls}, each: true, "
            "template: '{owner}|{area}|{file_stem}|{key}|{calls}'}",
            "shop-one|lib|one|alpha|x1",
        ),
        (
            "{from: {key: calls}, each: true, pattern: '^(?<call>.+)$', "
            "template: '{owner}|{area}|{file_stem}|{key}|{call}'}",
            "shop-one|lib|one|alpha|x1",
        ),
        (
            "{from: [{each: 'calls.*'}], template: '{owner}|{area}|{file_stem}|{key}'}",
            "shop-one|lib|one|x1",
        ),
    ],
    ids=["key", "pattern", "list"],
)
def test_a_data_rule_edge_end_fills_the_names_its_id_may_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], end: str, to: str
) -> None:
    """The rule's values, file_stem and the fire's key fill an edge end as they fill the id. In
    the list form an each part's key stands for the item, so the end names the item there."""
    rule = DATA_RULE.replace("END", end)
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    calls: [x1]\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    report = json.loads(capsys.readouterr().out)
    document = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))

    assert (status, report["problems"], report["skipped"]) == (0, [], [])
    assert [e["to"] for e in document["edges"] if e["kind"] == "points"] == [f"stem.target::{to}"]


@pytest.mark.parametrize(
    ("each", "end", "name"),
    [
        ("items.*", "{from: {key: calls}, each: true, template: '{nosuch}|{calls}'}", "nosuch"),
        ("items.*", "{from: [{each: 'calls.*'}], template: '{nosuch}|{key}'}", "nosuch"),
        ("items.*", "{from: [], template: '{nosuch}'}", "nosuch"),
        (None, "{from: {key: items.alpha.target}, template: '{key}|{target}'}", "key"),
        ("items.*", "{from: [{each: calls}], template: '{calls}|{key}'}", "calls"),
    ],
    ids=["key", "list", "file", "key-without-each", "each-part-segment"],
)
def test_a_data_rule_edge_end_naming_what_its_id_may_not_is_refused_at_load(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], each: str | None, end: str, name: str
) -> None:
    """A name no capture of the end, no key it reads and nothing the id may name gives is refused,
    as it is in the id, and not left to a skipped row at map time."""
    rule = DATA_RULE.replace("END", end)
    if each is None:
        rule = rule.replace(", each: 'items.*'}", "}").replace("'{key}'", "'{file_stem}'")
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    target: t1\n    calls: [x1]\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    problems = json.loads(capsys.readouterr().out)["problems"]

    assert status == 26
    assert [p["message"] for p in problems] == [
        f"stem/rules/stem.yaml: the rule entry cannot be executed: a template names {name}, which "
        "is no capture, value, path value or settings value the rule has"
    ]


def test_a_rule_value_names_the_fire_key_beside_an_each_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In the list form an each part's key fills ``key``; a value holding the fire's key names
    it."""
    rule = DATA_RULE.replace(
        "owner: {template: '{app}-{file_stem}'}", "entry: {template: '{key}'}"
    ).replace("END", "{from: [{each: 'calls.*'}], template: '{entry}|{key}'}")
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    calls: [x1, x2]\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    report = json.loads(capsys.readouterr().out)
    document = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))

    assert (status, report["problems"], report["skipped"]) == (0, [], [])
    assert [e["to"] for e in document["edges"] if e["kind"] == "points"] == [
        "stem.target::alpha|x1",
        "stem.target::alpha|x2",
    ]


@pytest.mark.parametrize(
    ("end", "to"),
    [
        ("{from: [{each: 'items.alpha.calls.*'}], template: '{owner}|{key}'}", "shop-one|x1"),
        ("{from: [], template: '{owner}|{file_stem}'}", "shop-one|one"),
    ],
    ids=["list-without-each", "file"],
)
def test_a_whole_file_data_rule_edge_end_fills_its_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], end: str, to: str
) -> None:
    """Without match.each the fire has no key, and a list form's each part still fills key."""
    rule = DATA_RULE.replace(", each: 'items.*'}", "}").replace("'{key}'", "'{file_stem}'")
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule.replace("END", end)})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    calls: [x1]\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    report = json.loads(capsys.readouterr().out)
    document = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))

    assert (status, report["problems"], report["skipped"]) == (0, [], [])
    assert [e["to"] for e in document["edges"] if e["kind"] == "points"] == [f"stem.target::{to}"]


@pytest.mark.parametrize(
    "end",
    [
        "{from: {key: owner}, template: '{owner}'}",
        "{from: {key: calls}, each: true, pattern: '^(?<owner>.+)$', template: '{owner}'}",
        "{from: [{key: owner}, {each: 'calls.*'}], template: '{owner}|{key}'}",
    ],
    ids=["key", "capture", "list"],
)
def test_an_edge_end_filling_the_name_of_a_rule_value_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], end: str
) -> None:
    """One name would mean the rule's value in the id and the file's text in the end."""
    rule = DATA_RULE.replace("END", end)
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    owner: o1\n    calls: [x1]\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    problems = json.loads(capsys.readouterr().out)["problems"]

    assert status == 19
    assert [p["message"] for p in problems] == [
        "stem/rules/stem.yaml: the rule entry names the value owner, which the end of its edge "
        "points also fills from the file"
    ]


@pytest.mark.parametrize(
    ("name", "what"),
    [
        ("area", "the path value area"),
        ("app", "the settings value app of {root}/.periplus/settings.yml"),
    ],
)
def test_an_edge_end_filling_the_name_of_a_path_or_settings_value_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, what: str
) -> None:
    rule = DATA_RULE.replace("END", f"{{from: {{key: {name}}}, template: '{{{name}}}'}}")
    rutter(tmp_path, "stem", DATA_MANIFEST, {"stem.yaml": DATA_TYPES + rule})
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\npacks:\n  - stem@0.0.1\nvalues:\n  app: shop\n"
            ),
            "src/lib/one.cfg": "items:\n  alpha:\n    area: a1\n    app: p1\n",
        },
    )
    capsys.readouterr()
    status = main(["map", "--format", "json", "--output", str(tmp_path / "out.json")])
    problems = [p["message"] for p in json.loads(capsys.readouterr().out)["problems"]]

    assert status == 19
    assert [m for m in problems if "end of its edge" in m] == [
        f"stem/rules/stem.yaml: the rule entry names {what.format(root=tmp_path)}, which the end "
        "of its edge points "
        "also fills from the file"
    ]
