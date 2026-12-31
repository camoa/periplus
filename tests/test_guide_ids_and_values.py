"""The author guide's examples of ``place_in_id`` and ``copies_value`` map as the guide says."""

from __future__ import annotations

import re
from pathlib import Path

from test_demo_a_support import mapped, plant

GUIDE = Path(__file__).parent.parent / "docs" / "rutter-author-guide-abilities.md"
PACK = """\
pack: acme
version: 0.0.1
depends: []
folders: {src: ./src}
files: {types: {tab: {endings: [tab], reader: text}}}
"""


def _guide(root: Path, name: str, text: str) -> dict[str, dict[str, object]]:
    fence = re.search(rf"```yaml acme@0\.0\.1/rules/{name}\n(.*?)```", GUIDE.read_text(), re.S)
    assert fence
    plant(
        root,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [acme@0.0.1]\n",
            ".periplus/packs/acme@0.0.1/pack.yaml": PACK,
            f".periplus/packs/acme@0.0.1/rules/{name}": fence[1],
            "src/a.tab": text,
        },
    )
    return {n["id"]: n.get("attributes") or {} for n in mapped(root)["nodes"]}


def test_the_guides_closures_keep_their_ids_when_the_lines_move(tmp_path: Path) -> None:
    text = "owner run\nclosure in run\nclosure in run\n"
    ids = {"acme.owner::run", "acme.closure::run|closure#1", "acme.closure::run|closure#2"}
    assert set(_guide(tmp_path / "a", "closures.yaml", text)) == ids
    assert set(_guide(tmp_path / "b", "closures.yaml", "\n\n" + text)) == ids


def test_the_guides_option_with_a_listed_word_holds_no_value(tmp_path: Path) -> None:
    found = _guide(tmp_path, "defaults.yaml", "set color red\nset api_key abc\n")
    assert found == {"acme.option::color": {"acme_default": "red"}, "acme.option::api_key": {}}
