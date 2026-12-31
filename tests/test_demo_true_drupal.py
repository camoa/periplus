"""What a Drupal project writes about permissions, configuration keys and hooks is on its map."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import edges, mapped, nodes, pin, plant

SHOP = "web/modules/custom/shop"

FILES = {
    f"{SHOP}/shop.info.yml": "name: Shop\ntype: module\n",
    f"{SHOP}/shop.permissions.yml": "use shop:\n  title: Use the shop\n",
    f"{SHOP}/config/schema/shop.schema.yml": "shop.settings:\n  type: config_object\n"
    "  mapping:\n    limit:\n      type: integer\n    spare:\n      type: string\n",
    f"{SHOP}/config/install/shop.settings.yml": "limit: 5\nextra: a\nunused: b\n",
    "config/sync/shop.settings.yml": "limit: 7\n",
    "config/sync/mail.settings.yml": "api:\n  key: 'k'\n  other: x\n",
    f"{SHOP}/shop.module": r"""<?php
function shop_theme_suggestions_alter(array &$suggestions, array $variables, $hook) {}
function shop_preprocess_anything(&$variables) {}
function shop_page($account) {
  if (\Drupal::currentUser()->hasPermission('use shop')) {
    return ['#access' => $account?->hasPermission("see shop")];
  }
}
""",
    f"{SHOP}/src/Desk.php": r"""<?php
namespace Drupal\shop;
use Drupal\Core\Access\AccessResult;
class Desk {
  function access($account, $permission) {
    $this->hasPermission('no');
    $this->currentUser()->hasPermission('own shop');
    $account->hasPermission($permission);
    return AccessResult::allowedIfHasPermission($account, 'use shop')
      ->andIf(AccessResult::allowedIfHasPermissions($account, ['one', 'two'], 'OR'));
  }
  function read() {
    \Drupal::config('shop.settings')->get('limit');
    \Drupal::config('shop.settings')->get('extra');
    \Drupal::config('shop.settings')->get('gone');
    \Drupal::config('mail.settings')->get('api.key');
  }
}
""",
}


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root: Path = tmp_path_factory.mktemp("true_drupal")
    pin(root, "drupal_basic@0.6.2")
    plant(root, FILES)
    return mapped(root)


def test_a_permission_the_code_asks_for_by_name_is_an_edge(document: dict[str, Any]) -> None:
    ids = nodes(document)
    found = {
        (s.partition("::")[2], t.partition("::")[2], ids[t]["state"])
        for _, s, t in edges(document, "checks_permission")
    }
    desk = "Drupal\\shop\\Desk::access"
    assert found == {
        ("shop_page", "use shop", "mapped"),
        ("shop_page", "see shop", "unresolved"),
        (desk, "own shop", "unresolved"),
        (desk, "use shop", "mapped"),
        (desk, "one", "unresolved"),
        (desk, "two", "unresolved"),
    }


def test_a_key_a_config_file_writes_is_mapped_where_the_code_or_a_schema_names_it(
    document: dict[str, Any],
) -> None:
    keys = {
        i.partition("::")[2]: (n["state"], n.get("attributes"), len(n["locations"]))
        for i, n in nodes(document).items()
        if n["type"] == "drupal.config_key"
    }
    assert keys == {
        "shop.settings:limit": (
            "mapped",
            {"schema_type": "integer", "default_value": "5"},
            3,
        ),
        "shop.settings:spare": ("mapped", {"schema_type": "string"}, 1),
        "shop.settings:extra": ("mapped", {"default_value": "a"}, 1),
        "shop.settings:gone": ("unresolved", None, 0),
        "mail.settings:api.key": ("mapped", None, 1),
    }


def test_a_hook_core_names_exactly_is_no_instance_of_a_pattern(document: dict[str, Any]) -> None:
    instances = {(s.partition("::")[2], t) for _, s, t in edges(document, "instance_of_hook")}
    assert instances == {("preprocess_anything", "drupal.hook::preprocess_HOOK")}


def test_an_attribute_written_in_a_text_or_by_a_script_is_a_script_hook(tmp_path: Path) -> None:
    pin(tmp_path, "drupal_basic@0.6.2", "drupal_js_basic@0.3.1")
    plant(
        tmp_path,
        {
            f"{SHOP}/shop.info.yml": "name: Shop\ntype: module\n",
            f"{SHOP}/templates/shop-card.html.twig": "{% include 'x' with {\n"
            "  custom_attributes:\n"
            "    'data-open=now ' ~\n"
            "    'data-copy ' ~\n"
            "    'data-user=' ~ id,\n"
            "  more: 'data-start=\"/go\"',\n"
            "  names: ['data-read', 'x'],\n"
            "} only %}\n"
            "{{ attributes.setAttribute('data-set', 1) }}\n",
            f"{SHOP}/js/shop.js": "function build(link) {\n"
            "  link.attr('data-nid', 4).attr('id', 'shop-list').attr('id', 'row-' + 4);\n"
            "  link.setAttribute('data-uid', 5);\n"
            "  link.attr('data-read');\n"
            "}\n"
            "document.querySelector('[data-nid=\"4\"]');\n"
            "document.querySelector('[data-read]');\n",
        },
    )
    document = mapped(tmp_path)
    assert {t for _, _, t in edges(document, "writes_script_hook")} == {
        f"drupal.script_hook::[data-{n}]" for n in ("open", "copy", "user", "start", "set")
    }
    written = edges(document, "script_writes_script_hook")
    assert {(s.rpartition(":")[2], t.partition("::")[2]) for _, s, t in written} == {
        ("build", "[data-nid]"),
        ("build", "#shop-list"),
        ("build", "[data-uid]"),
    }
    assert nodes(document)["drupal.script_hook::[data-read]"]["state"] == "unresolved"
