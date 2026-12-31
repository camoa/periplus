"""A path a function builds for an include, a view's permission and a decorator's .inner argument
each have an edge."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant


def test_an_include_of_a_built_path_is_an_unknown_boundary(tmp_path: Path) -> None:
    plant(tmp_path, {
        "a.php": "<?php\nfunction load($n) {\n  require_once __DIR__ . '/x/' . $n;\n"
                 "  include 'plain.php';\n  include('plain2.php');\n}\n"
                 "class Kit {\n  function run() {\n    return include $this->file;\n  }\n}\n"
                 "require $top;\n",
    })
    pin(tmp_path, "php_basic@0.5.2")
    document = mapped(tmp_path)

    assert {(a, b) for kind, a, b in edges(document) if kind == "includes_built_path"} == {
        ("php.function::load", "php.built_include::load|__DIR__ . '/x/' . $n"),
        ("php.method::Kit::run", "php.built_include::Kit::run|$this->file"),
    }
    states = {n["state"] for n in document["nodes"] if n["type"] == "php.built_include"}
    assert states == {"unknown_boundary"}


def test_a_view_asks_for_a_permission_and_a_decorator_takes_what_it_replaces(
    tmp_path: Path,
) -> None:
    module = "web/modules/custom/shop/"
    view = (
        "id: orders\ndisplay:\n  default:\n    display_plugin: default\n    display_options:\n"
        "      access:\n        type: perm\n        options:\n          perm: 'see orders'\n"
        "  page_1:\n    display_plugin: page\n    display_options:\n      path: orders\n"
        "      access:\n        type: role\n        options:\n          role:\n            a: a\n"
    )
    plant(tmp_path, {
        module + "shop.info.yml": "name: Shop\ntype: module\ncore_version_requirement: ^11\n",
        module + "shop.permissions.yml": "see orders:\n  title: See orders\n",
        module + "shop.services.yml": "services:\n  shop.a:\n    class: Drupal\\shop\\A\n"
        "  shop.b:\n    class: Drupal\\shop\\B\n    decorates: shop.a\n"
        "    arguments: ['@shop.b.inner', '%x%']\n",
        module + "config/install/views.view.orders.yml": view,
    })
    pin(tmp_path, "drupal_basic@0.6.2", "php_basic@0.5.2", "yaml_basic@0.1.0", "twig_basic@0.1.0")
    found = edges(mapped(tmp_path))

    assert [(a, b) for kind, a, b in found if kind == "view_requires_permission"] == [
        ("drupal.config::views.view.orders", "drupal.permission::see orders")
    ]
    assert ("injects_service", "drupal.service::shop.b", "drupal.service::shop.a") in found
