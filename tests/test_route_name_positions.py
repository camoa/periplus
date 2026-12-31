"""A route name counts where Drupal takes one: the current route's test and an autocomplete key."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

MODULE = "web/modules/custom/shop"
CODE = """<?php

function shop_form(array &$form): void {
  $form['one'] = ['#autocomplete_route_name' => 'shop.find'];
  $form['two']["#autocomplete_route_name"] = "shop.other";
  $form['three'] = ['#title' => 'shop.page'];
}

function shop_page(): bool {
  if (\\Drupal::routeMatch()->getRouteName() === 'shop.page') {
    return TRUE;
  }
  return in_array(\\Drupal::routeMatch()->getRouteName(), [
    'user.login',
    "shop.find",
  ], TRUE);
}

function shop_not(): bool {
  $name = 'shop.page';
  \\Drupal::lock()->acquire('shop.page');
  if ($name->getRouteName() !== 'shop.other') {
    return in_array($name->other(), ['shop.page']);
  }
  return FALSE;
}
"""
BLOCK = """<?php

namespace Drupal\\shop;

class Access {
  public function allowed(): bool {
    return $this->routeMatch->getRouteName() == "shop.page";
  }
}
"""


def test_a_route_name_is_read_at_the_places_that_take_one(tmp_path: Path) -> None:
    plant(tmp_path, {
        f"{MODULE}/shop.info.yml": "name: Shop\ntype: module\n",
        f"{MODULE}/shop.routing.yml": "shop.page:\n  path: /p\nshop.find:\n  path: /f\n"
        "shop.other:\n  path: /o\n",
        f"{MODULE}/shop.module": CODE,
        f"{MODULE}/src/Access.php": BLOCK,
    })
    pin(tmp_path, "drupal_basic@0.6.2")
    document = mapped(tmp_path)
    route = "drupal.route::"
    assert edges(document, "links_to_route") == {
        ("links_to_route", "php.function::shop_form", route + "shop.find"),
        ("links_to_route", "php.function::shop_form", route + "shop.other"),
    }
    assert edges(document, "checks_route") == {
        ("checks_route", "php.function::shop_page", route + "shop.page"),
        ("checks_route", "php.function::shop_page", route + "user.login"),
        ("checks_route", "php.function::shop_page", route + "shop.find"),
        ("checks_route", "php.method::Drupal\\shop\\Access::allowed", route + "shop.page"),
    }
    lines = {
        e["to"]: e["locations"][0]["line"]
        for e in document["edges"]
        if e["kind"] == "checks_route" and e["from"].endswith("shop_page")
    }
    assert lines == {route + "shop.page": 10, route + "user.login": 14, route + "shop.find": 15}
