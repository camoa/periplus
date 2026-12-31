"""A fact sits at the line that writes it, and a fact a file's name states at its first line."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant

SHOP = "web/modules/custom/shop"
CARD = "web/themes/custom/shop_theme/templates/block--sale.html.twig"
FILES: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [drush_basic@0.1.3]\n",
    f"{SHOP}/shop.info.yml": "name: Shop\ntype: module\ncore_version_requirement: ^11\n",
    "web/themes/custom/shop_theme/shop_theme.info.yml": """\
name: Shop theme
type: theme
core_version_requirement: ^11
""",
    CARD: "{# A sale. #}\n<div>\n</div>\n",
    f"{SHOP}/src/Commands/ShopCommands.php": """\
<?php
namespace Drupal\\shop\\Commands;
class ShopCommands {
  /**
   * Closes the ledger.
   *
   * @command shop:close
   * @aliases close-shop, cs
   * @option force
   */
  public function close($options = ['force' => FALSE]) {}

  /**
   * @aliases no-command
   */
  public function other() {}
}
""",
}


def _lines(doc: dict[str, Any], kind: str) -> dict[str, list[int]]:
    return {
        edge["from"]: [at["line"] for at in edge["locations"]]
        for edge in doc["edges"]
        if edge["kind"] == kind
    }


def test_a_drush_command_and_its_aliases_sit_at_their_tags(tmp_path: Path) -> None:
    plant(tmp_path, FILES)
    doc = mapped(tmp_path)
    assert _lines(doc, "command_method") == {"drush.command::shop:close": [7]}
    assert _lines(doc, "command_class") == {"drush.command::shop:close": [7]}
    assert _lines(doc, "alias_of_command") == {
        "drush.command_alias::close-shop": [8],
        "drush.command_alias::cs": [8],
    }


def test_what_a_template_file_name_states_sits_at_its_first_line(tmp_path: Path) -> None:
    plant(tmp_path, FILES)
    assert _lines(mapped(tmp_path), "suggests_theme_hook") == {f"drupal.template::{CARD}": [1]}
