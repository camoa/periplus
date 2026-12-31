"""What the report says of the project the rutters do not cover: the files outside every rule's
folder, counted by folder, and a skipped row only where no rule made the edge."""

from __future__ import annotations

import json
from pathlib import Path

from test_demo_a_support import plant

from periplus.map import MapReport, _joined_elsewhere, render_json, render_text, run
from periplus.preflight import check_runtime_dependencies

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

RULES = r"""node_types:
- {name: kit.item, id_namespace: kit.item}
rules:
- rule: item
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^item (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.item}}]
  confidence: declared
"""


def _map(root: Path, files: dict[str, str], settings: str = "") -> MapReport:
    plant(
        root,
        {
            ".periplus/packs/kit@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/kit@0.0.1/rules/kit.yaml": RULES,
            ".periplus/settings.yml": f"periplus_version: 0\npacks: [kit@0.0.1]\n{settings}",
            "yard/a.yard": "item a\n",
            **files,
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    return report


def test_files_outside_every_folder_are_counted_at_the_topmost_folder_no_rule_covers(
    tmp_path: Path,
) -> None:
    report = _map(tmp_path, {"shop/x/a.py": "", "shop/b.py": "", "run.sh": "", "yard/n.md": ""})
    assert report.outside == ((".", 1), ("shop", 2))
    assert report.unread == ("yard/n.md",)
    text = render_text(report)
    assert "outside   3" in text
    assert "  shop 2" in text
    assert '"outside": [' in render_json(report)


def test_ignored_and_excluded_files_are_not_counted(tmp_path: Path) -> None:
    ignore = "# built\n/out/\n*.log\n!keep.log\n__pycache__\nshop/*.tmp\n"
    files = {
        ".gitignore": ignore,
        "out/a.js": "",
        "shop/out/a.js": "",
        "shop/a.log": "",
        "shop/keep.log": "",
        "shop/__pycache__/a.pyc": "",
        "shop/a.tmp": "",
        "shop/in/a.tmp": "",
        "shop/in/.gitignore": "b.*\n",
        "shop/in/b.txt": "",
        "lib/c.js": "",
    }
    report = _map(tmp_path, files, "exclude: ['lib/**']\n")
    # The .gitignore files themselves, shop/out/a.js, shop/keep.log and shop/in/a.tmp.
    assert report.outside == ((".", 1), ("shop", 4))


def test_a_skipped_row_goes_when_a_rule_made_the_edge_of_that_name_at_that_line() -> None:
    none = "the code does not say the package of `{}`, so the map has no edge"
    rows = [
        ("a.go", 3, "calls", none.format("n.Tell")),
        ("a.go", 4, "calls", none.format("n.Tell")),
        ("a.go", 5, "calls", none.format("a.Close")),
        ("a.go", 6, "calls", "argument 0 is not a text literal"),
        ("a.go", 7, "calls", none.format("tell")),
        ("a.go", 8, "calls", none.format("a.Close")),
        ("a.go", 8, "calls", none.format("c.Close")),
        ("a.go", 9, "calls", none.format("a.Ask")),
        ("a.go", 10, "calls", none.format("$tell")),
    ]
    edges = [
        ("a.go", 3, {"Tell"}, "go.method::shop.N.Tell"),
        ("a.go", 5, {"Close"}, "go.method::shop.B.Close"),
        ("a.go", 6, {"Tell"}, "go.method::shop.N.Tell"),
        ("a.go", 7, {"tell"}, "go.function::shop.Say"),
        ("a.go", 8, {"Close", "a.Close"}, "go.method::shop.A.Close"),
        ("a.go", 9, {"Ask"}, "go.method::shop.A.Ask"),
        ("a.go", 10, {"tell"}, "js.function::$tell"),
    ]
    lines = {3: "n.Tell(s.Notify)", 4: "n.Tell()", 5: "a.Close(); b.Close()", 6: "n.Tell(x)"}
    lines |= {7: "tell(tell())", 8: "a.Close(); c.Close()", 9: "a.Ask(a.Ask())", 10: "$tell($tell)"}
    left = _joined_elsewhere(rows, edges, lambda file, line: lines[line])
    assert left == [*rows[1:4], rows[6]]


_IMPORTED = {
    "src/View.tsx": """import Dialog from '@ui/dialog';
import Copy from '@ui/icons/FileCopy';
import {Row} from '@ui/table';

export const View = ({onClose}) => {
  onClose();
  return (
    <Dialog><Copy/></Dialog>
  );
};
export const Rows = () => <Row><Row/></Row>;
""",
}


def test_no_skipped_row_names_what_an_edge_at_its_line_joins(tmp_path: Path) -> None:
    settings = "periplus_version: 0\npacks: [typescript@0.3.1, react@0.2.1]\n"
    settings += "values: {typescript_alias_root: src/}\n"
    plant(tmp_path, {".periplus/settings.yml": settings, **_IMPORTED})
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    said = {(file, line, why.split("`")[1]) for file, line, _, why in report.skipped if "`" in why}
    edges = json.loads(Path(report.map_path or "").read_text())["edges"]
    ends = {edge["to"] for edge in edges if edge["kind"] == "renders_component"}
    assert "typescript.outside_name::@ui/icons/FileCopy:default" in ends
    # A prop is no name the file declares or imports, so its row stays.
    assert said == {("src/View.tsx", 6, "onClose")}


def test_two_receivers_joined_to_one_method_on_one_line_leave_no_row(tmp_path: Path) -> None:
    settings = "periplus_version: 0\npacks: [go_basic@0.1.2]\nvalues: {go_module: shop.test/app}\n"
    source = (
        "package app\n\ntype Part struct{}\n\nfunc (p Part) Loud() bool { return true }\n\n"
        "func (p Part) Same(a Part, b *Part) bool {\n"
        "\treturn a.Loud() == b.Loud() && p.Loud()\n}\n"
    )
    plant(tmp_path, {".periplus/settings.yml": settings, "go.mod": "", "app.go": source})
    report = run(
        start=tmp_path,
        env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == (), report.problems
    edges = json.loads(Path(report.map_path or "").read_text())["edges"]
    assert "go.method::shop.test/app.Part.Loud" in {e["to"] for e in edges}
    assert [row for row in report.skipped if "Loud" in row[3]] == []
