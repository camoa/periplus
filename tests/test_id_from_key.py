"""A data rule's id read from a key of its document, and its edge between this_node and one end."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import map_project, mapped, pin, plant, rutter

from periplus.errors import ExitCode

MANIFEST = """\
pack: kit
version: 0.0.1
depends: [yaml_basic, php_basic]
folders: {recipes: ./recipes}
files:
  types:
    recipe_text: {endings: [yml], reader: text}
"""

RULES = """\
node_types:
- {name: kit.recipe, id_namespace: kit.recipe}
edge_kinds:
- {kind: needs, cause: none, from: kit.recipe, to: kit.recipe}
attributes:
- {name: label, on: [kit.recipe], description: the label}
rules:
- rule: recipe
  reads: file
  in: [recipes]
  match: {file: '*', filetype: yaml}
  id: {from: {key: recipe.id}}
  emits:
  - node: {type: kit.recipe}
  - attribute: {name: label, from: {key: label}}
  confidence: declared
- rule: recipe_needs
  reads: file
  in: [recipes]
  match: {file: '*', filetype: yaml}
  id: {from: {key: recipe.id}, normalize: [{replace: '-', with: _}]}
  emits:
  - edge: {kind: needs, from: this_node, to: {from: {key: needs}, each: true, type: kit.recipe}}
  confidence: declared
"""

FILES: dict[str, str | bytes] = {
    "recipes/soup.yml": "label: Soup\nrecipe: {id: tomato_soup}\nneeds: [stock]\n",
    "recipes/stock_2.yml": "label: Stock\nrecipe: {id: stock}\nneeds: []\n",
    "recipes/number.yml": "label: Number\nrecipe: {id: 7}\n",
    "recipes/none.yml": "label: No id\nneeds: [stock]\n",
    "recipes/null.yml": "label: Null id\nrecipe: {id: }\n",
    "recipes/list.yml": "label: List\nrecipe: {id: [a, b]}\n",
    "recipes/empty.yml": "label: Empty\nrecipe: {id: ''}\n",
}


def _project(root: Path, rules: str = RULES) -> None:
    rutter(root, "kit", MANIFEST, {"kit.yaml": rules})
    pin(root, "kit@0.0.1")
    plant(root, FILES)


def _nodes(document: dict[str, Any]) -> dict[str, tuple[str, Any]]:
    return {n["id"]: (n["state"], n.get("attributes")) for n in document["nodes"]}


def test_a_document_is_named_by_the_key_it_writes_not_by_its_file(tmp_path: Path) -> None:
    _project(tmp_path)
    document = mapped(tmp_path)
    assert _nodes(document) == {
        "kit.recipe::tomato_soup": ("mapped", {"label": "Soup"}),
        "kit.recipe::stock": ("mapped", {"label": "Stock"}),
        "kit.recipe::7": ("mapped", {"label": "Number"}),
    }
    assert [(e["from"], e["to"]) for e in document["edges"]] == [
        ("kit.recipe::tomato_soup", "kit.recipe::stock")
    ]


def test_a_document_without_the_key_lists_a_row(tmp_path: Path) -> None:
    _project(tmp_path)
    report, _ = map_project(tmp_path)
    assert [row for row in report.skipped if row[2] == "recipe"] == [
        (
            f"recipes/{name}.yml",
            1,
            "recipe",
            "no id: the value under recipe.id is empty or not text",
        )
        for name in ("empty", "list", "none", "null")
    ]


def test_an_entry_is_named_by_a_key_of_its_own(tmp_path: Path) -> None:
    rules = RULES.replace("filetype: yaml}", "filetype: yaml, each: 'parts.*'}").replace(
        "recipe.id", "id"
    )
    _project(tmp_path, rules)
    plant(tmp_path, {"recipes/soup.yml": "parts:\n  a: {id: one, label: A}\n  b: {id: two}\n"})
    assert set(_nodes(mapped(tmp_path))) == {"kit.recipe::one", "kit.recipe::two"}


def test_a_template_puts_the_key_beside_other_names(tmp_path: Path) -> None:
    rules = RULES.replace("{from: {key: recipe.id}}", "{from: {key: recipe.id}, template: ID}")
    _project(tmp_path, rules.replace("ID", "'{file_stem}/{value}'"))
    assert "kit.recipe::stock_2/stock" in _nodes(mapped(tmp_path))


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        (
            "id: {from: {key: recipe.id}}",
            "id: {from: {key: 'recipe.*'}}",
            "an id from a key names one key: recipe.* holds a star",
        ),
        (
            "id: {from: {key: recipe.id}}",
            "id: {from: {key: recipe.id}, template: 'r'}",
            "the template of an id from a key does not name {value}, the key's text",
        ),
        (
            "id: {from: {key: recipe.id}}",
            "values: {value: {template: x}}\n  id: {from: {key: recipe.id}}",
            "the value value of a file rule has a name the engine gives",
        ),
        (
            "from: this_node, to: {from: {key: needs}",
            "from: {from: {key: label}}, to: {from: {key: needs}",
            "an edge of a data rule joins this_node to one other end",
        ),
        (
            "match: {file: '*', filetype: yaml}\n  id: {from: {key: recipe.id}}",
            "match: {file: '*', filetype: recipe_text, text: 'label'}\n"
            "  id: {from: {key: recipe.id}}",
            "only the id of a data rule is read from a key of the document",
        ),
        (
            "match: {file: '*', filetype: yaml}\n  id: {from: {key: recipe.id}}",
            "match: {declaration: class_declaration, name_child: name, filetype: php}\n"
            "  id: {from: {key: recipe.id}}",
            "only the id of a data rule is read from a key of the document",
        ),
    ],
)
def test_a_wrong_use_is_refused(tmp_path: Path, old: str, new: str, said: str) -> None:
    assert old in RULES
    _project(tmp_path, RULES.replace(old, new, 1))
    report, _ = map_project(tmp_path)
    (problem,) = report.problems
    assert problem.code == ExitCode.RULE_NOT_EXECUTABLE
    assert said in problem.message
