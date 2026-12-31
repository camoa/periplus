"""Who attaches a library, read with drupal_basic alone."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, plant

SHOP = "web/modules/custom/shop"
FILES: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [drupal_basic@0.6.2]\n",
    f"{SHOP}/shop.info.yml": "name: Shop\ntype: module\ncore_version_requirement: ^11\n",
    f"{SHOP}/shop.libraries.yml": "cart:\n  js:\n    js/cart.js: {}\n",
    f"{SHOP}/templates/shop-x.html.twig": "{{ attach_library('shop/cart') }}\n",
    f"{SHOP}/components/card/card.component.yml": "name: Card\n",
    f"{SHOP}/components/card/card.twig": "{{ attach_library('shop/cart') }}\n",
    f"{SHOP}/shop.module": """\
<?php
function shop_page_attachments(array &$a) { $a['#attached']['library'][] = 'shop/cart'; }
function shop_two() { return ['#attached' => ['library' => ['shop/cart', 'core/drupal']]]; }
class ShopInModule { function m(&$a) { $a['#attached']['library'][] = 'shop/cart'; } }
""",
    f"{SHOP}/src/P.php": """\
<?php
namespace Drupal\\shop;
class P {
  function m() { return ['#attached' => ['library' => ['shop/cart']]]; }
  function n() { $b['#attached']['library'][] = 'shop/cart'; }
}
""",
}


def test_drupal_basic_alone_reads_who_attaches_a_library(tmp_path: Path) -> None:
    plant(tmp_path, FILES)
    doc = mapped(tmp_path)
    cart = "drupal.library::shop/cart"
    kind = "attaches_library"
    assert edges(doc, kind) == {
        (kind, "php.function::shop_page_attachments", cart),
        (kind, "php.function::shop_two", cart),
        (kind, "php.function::shop_two", "drupal.library::core/drupal"),
        (kind, "php.method::ShopInModule::m", cart),
        (kind, "php.method::Drupal\\shop\\P::m", cart),
        (kind, "php.method::Drupal\\shop\\P::n", cart),
    }
    assert edges(doc, "template_attaches_library") == {
        ("template_attaches_library", f"drupal.template::{SHOP}/templates/shop-x.html.twig", cart)
    }
    assert edges(doc, "component_attaches_library") == {
        ("component_attaches_library", "drupal.component::card", cart)
    }
