"""Two Drupal templates of one file name are two nodes, and a written name ends at the file it
stands for, or unresolved."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

INFO = "name: X\ntype: %s\ncore_version_requirement: ^11\n"
THEME = """<?php

/**
 * Implements hook_theme().
 */
function shop_theme($existing, $type, $theme, $path) {
  return [
    'price_card' => ['variables' => ['price' => NULL]],
    'gone' => [
      'variables' => ['a' => NULL],
      'template' => 'nowhere',
    ],
  ];
}
"""
SHOP = "web/modules/custom/shop/templates/"
SITE = "web/themes/custom/site/templates/"


def test_a_template_is_its_file(tmp_path: Path) -> None:
    plant(tmp_path, {
        "web/modules/custom/shop/shop.info.yml": INFO % "module",
        "web/modules/custom/shop/shop.module": THEME,
        "web/modules/custom/other/other.info.yml": INFO % "module",
        "web/modules/custom/other/templates/price-card.html.twig": "<b>{{ price }}</b>\n",
        "web/themes/custom/site/site.info.yml": INFO % "theme",
        SHOP + "price-card.html.twig": "<p>{{ price }}</p>\n",
        SITE + "price-card.html.twig": "<i>{{ price }}</i>\n",
        SITE + "one.html.twig": "<i>{{ flag }}</i>\n",
        SITE + "page.html.twig": "{% include 'price-card.html.twig' %}\n"
        "{% include '@shop/price-card.html.twig' %}\n"
        "{% include 'one.html.twig' with { flag: 1 } %}\n"
        "{% include 'themes/custom/site/templates/price-card.html.twig' %}\n",
    })
    pin(tmp_path, "yaml_basic@0.1.0", "twig_basic@0.1.0", "php_basic@0.5.2", "drupal_basic@0.6.2")
    document = mapped(tmp_path)
    state = {
        n["id"].partition("::")[2]: n["state"]
        for n in document["nodes"]
        if n["type"] == "drupal.template"
    }
    page = f"drupal.template::{SITE}page.html.twig"
    lines = {
        (place["line"], edge["to"].partition("::")[2], state[edge["to"].partition("::")[2]])
        for edge in document["edges"]
        if edge["kind"] == "template_includes" and edge["from"] == page
        for place in edge["locations"]
    }
    assert lines == {
        (1, "price-card.html.twig", "unresolved"),
        (2, SHOP + "price-card.html.twig", "mapped"),
        (3, SITE + "one.html.twig", "mapped"),
        (4, SITE + "price-card.html.twig", "mapped"),
    }
    assert {(a.partition("::")[2], b.partition("::")[2])
            for _, a, b in edges(document, "theme_hook_template")} >= {
        ("price_card", SHOP + "price-card.html.twig"),
        ("price_card", SITE + "price-card.html.twig"),
        ("gone", "nowhere.html.twig"),
    }
    assert not [e for e in edges(document, "theme_hook_template") if "/other/" in e[2]]
    gone = [e for e in document["edges"] if e["from"] == "drupal.theme_hook::gone"
            and e["kind"] == "theme_hook_template"]
    assert [[p["line"] for p in e["locations"]] for e in gone] == [[11]]
    assert edges(document, "theme_overrides_template") >= {(
        "theme_overrides_template",
        "drupal.theme::site",
        f"drupal.template::{SHOP}price-card.html.twig",
    )}
    assert {a for _, a, _ in edges(document, "template_reads_variable")} == {
        f"drupal.template::{SHOP}price-card.html.twig",
        f"drupal.template::{SITE}price-card.html.twig",
    }
    assert ("template_reads_passed_variable", f"drupal.template::{SITE}one.html.twig",
            "drupal.template_variable::one.flag") in edges(document)


def test_a_hook_a_loop_registers_renders_the_copy_of_a_theme(tmp_path: Path) -> None:
    plant(tmp_path, {
        "web/modules/custom/shop/shop.info.yml": INFO % "module",
        "web/modules/custom/shop/shop.module": "<?php\n\nfunction shop_theme() {\n"
        "  foreach (['sheet'] as $n) {\n    $h[$n] = [];\n  }\n  return $h;\n}\n",
        "web/modules/custom/shop/src/Page.php": "<?php\n\nnamespace Drupal\\shop;\n\nclass Page {\n"
        "  public function show() {\n    return ['#theme' => 'sheet'];\n  }\n}\n",
        SHOP + "sheet.html.twig": "<p></p>\n",
        "web/themes/custom/site/site.info.yml": INFO % "theme",
        SITE + "sheet.html.twig": "<i></i>\n",
    })
    pin(tmp_path, "yaml_basic@0.1.0", "twig_basic@0.1.0", "php_basic@0.5.2", "drupal_basic@0.6.2")
    assert {b for _, _, b in edges(mapped(tmp_path), "theme_hook_template")} == {
        f"drupal.template::{SHOP}sheet.html.twig",
        f"drupal.template::{SITE}sheet.html.twig",
    }
