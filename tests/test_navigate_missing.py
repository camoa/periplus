"""``periplus legend --missing``: what each rutter of the map says it does not read."""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from test_navigate_legend import DOCUMENT, SCHEMA, write_map

from periplus.errors import ExitCode
from periplus.navigate import missing

MANIFEST = """$schema: "x"

# The shop rutter: every shelf.
#
# Not mapped yet:
# - a shelf built from parts;
# - a shelf in another file.
#
# How a shelf is named: by its place.
# Missing results: a shelf the project alone declares.

pack: shop
"""


def _project(root: Path, manifest: str = MANIFEST) -> Path:
    path = write_map(root, {**DOCUMENT, "packs": [{"pack": "shop", "version": "1.0.0"}]})
    (root / ".periplus/settings.yml").write_text("packs: [shop@1.0.0]\n", encoding="utf-8")
    folder = root / ".periplus/packs/shop@1.0.0"
    folder.mkdir(parents=True)
    (folder / "pack.yaml").write_text(manifest, encoding="utf-8")
    return path


def test_the_parts_of_the_header_that_say_what_is_not_read_are_printed(tmp_path: Path) -> None:
    text = missing.render_text(missing.run(tmp_path, _project(tmp_path), {}))

    assert text.splitlines() == [
        "periplus legend --missing",
        "",
        "shop@1.0.0:",
        "  Not mapped yet:",
        "  - a shelf built from parts;",
        "  - a shelf in another file.",
        "  Missing results: a shelf the project alone declares.",
    ]


def test_a_header_with_no_such_part_is_printed_whole(tmp_path: Path) -> None:
    path = _project(tmp_path, "# Every shelf.\n# A bin gives no edge.\npack: shop\n")
    text = missing.render_text(missing.run(tmp_path, path, {}))

    assert text.splitlines()[2:] == [
        "shop@1.0.0:",
        "  its header names no part for this; the whole header:",
        "  Every shelf.",
        "  A bin gives no edge.",
    ]


def test_one_rutter_by_name_and_a_name_the_map_was_not_built_with(tmp_path: Path) -> None:
    path = _project(tmp_path)

    assert [r.rutter for r in missing.run(tmp_path, path, {}, "shop").rutters] == ["shop@1.0.0"]
    none = missing.run(tmp_path, path, {}, "other")
    assert (none.rutters, none.exit_code) == ((), ExitCode.OK)
    assert none.warnings == ("the map was not built with a rutter named 'other'",)


def test_a_rutter_that_is_not_installed_is_a_warning(tmp_path: Path) -> None:
    path = write_map(tmp_path, {**DOCUMENT, "packs": [{"pack": "gone", "version": "9.9.9"}]})
    report = missing.run(tmp_path, path, {})

    assert report.rutters == ()
    assert report.warnings == ("gone@9.9.9 is on no rutter path, so its list cannot be read",)


def test_json_holds_the_lines_by_rutter(tmp_path: Path) -> None:
    held = json.loads(missing.render_json(missing.run(tmp_path, _project(tmp_path), {})))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    ref = [{"$ref": "#/$defs/legend_missing"}]
    Draft202012Validator({**schema, "anyOf": ref}).validate(held)

    assert held["rutters"][0]["rutter"] == "shop@1.0.0"
    assert held["rutters"][0]["lines"][0] == "Not mapped yet:"
