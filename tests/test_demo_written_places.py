"""A folder, a path or a service id written in a place the rutters passed over: a bundler's alias,
a test for a service, the start of a URL, and the templates of an application class."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant

SHOP = "web/modules/custom/shop"
SERVICE = "drupal.service::shop.ledger"


def _ends(doc: dict[str, Any], kind: str) -> set[tuple[str, str, str]]:
    state = {node["id"]: node["state"] for node in doc["nodes"]}
    return {(e["from"], e["to"], state[e["to"]]) for e in doc["edges"] if e["kind"] == kind}


def test_an_alias_a_bundler_config_gives_a_literal_path_is_followed(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [typescript@0.3.1]\n"
            "values: {typescript_alias_root: src}\n",
            "tsconfig.json": "{}\n",
            "vite.config.ts": """\
import path from 'path';
export default {
  other: {'@none': path.resolve(__dirname, 'src/none')},
  resolve: {alias: {
    '@icons': path.resolve(__dirname, 'src/icons'),
    '@held': held,
    // '@old': path.resolve(__dirname, 'src/icons'),
  }},
};
""",
            "web/webpack.config.js": """\
module.exports = {resolve: {alias: [
  {find: '@ui', replacement: fileURLToPath(new URL('./ui', import.meta.url))},
]}};
""",
            "src/icons/index.ts": "export const all = 1;\n",
            "src/icons/cart.ts": "export const cart = 1;\n",
            "src/none/x.ts": "export const x = 1;\n",
            "web/ui/button.ts": "export const button = 1;\n",
            "web/app.ts": "import {button} from '@ui/button';\n",
            "src/app.ts": """\
import {all} from '@icons';
import {cart} from '@icons/cart';
import {x} from '@none/x';
import {y} from '@held/y';
import {z} from '@old/cart';
import {button} from '@ui/button';
""",
        },
    )
    doc = mapped(tmp_path)
    imports = {(a, b) for a, b, _ in _ends(doc, "imports")}
    assert {p for p in imports if "app" in p[0]} == {
        ("typescript.module::src/app", "typescript.module::src/icons"),
        ("typescript.module::src/app", "typescript.module::src/icons/cart"),
        ("typescript.module::web/app", "typescript.module::web/ui/button"),
    }
    assert {(b, s) for a, b, s in _ends(doc, "imports_name") if "app" in a} == {
        ("typescript.imported_name::@none/x", "unresolved"),
        ("typescript.imported_name::@held/y", "unresolved"),
        ("typescript.imported_name::@old/cart", "unresolved"),
        ("typescript.imported_name::@ui/button", "unresolved"),
    }


def test_a_test_for_a_service_and_the_start_of_a_url(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\n"
            "packs: [drupal_basic@0.6.2, drupal_js_basic@0.3.1]\n",
            f"{SHOP}/shop.info.yml": "name: Shop\ntype: module\ncore_version_requirement: ^11\n",
            f"{SHOP}/shop.services.yml": "services:\n  shop.ledger:\n    class: Drupal\\shop\\L\n",
            f"{SHOP}/src/Uses.php": """\
<?php
namespace Drupal\\shop;
use Psr\\Container\\ContainerInterface;
class Uses {
  public function __construct(private ContainerInterface $held) {}
  public function typed(ContainerInterface $container) { return $container->has('shop.ledger'); }
  public function property() { return $this->held->has('shop.ledger'); }
  public function local() {
    $c = \\Drupal::getContainer();
    return $c->has('shop.ledger') ? $c->get('shop.ledger') : NULL;
  }
  public function shortcut() { return \\Drupal::hasService('shop.missing'); }
  public function chained() { return \\Drupal::getContainer()->has('shop.ledger'); }
  public function twice($other) {
    $c = \\Drupal::getContainer();
    $c = $other;
    return $c->has('shop.ledger');
  }
  public function bag(Bag $bag) { return $bag->has('shop.ledger'); }
}
""",
            f"{SHOP}/js/shop.js": """\
$.get('/ledger/' + id, show);
fetch("/open/" + id + '/all');
fetch('/whole');
load('/not/' + id);
fetch(base + '/tail/' + id);
""",
        },
    )
    doc = mapped(tmp_path)
    uses = "php.method::Drupal\\shop\\Uses::"
    assert _ends(doc, "checks_service") == {
        (uses + "typed", SERVICE, "mapped"),
        (uses + "property", SERVICE, "mapped"),
        (uses + "local", SERVICE, "mapped"),
        (uses + "chained", SERVICE, "mapped"),
        (uses + "shortcut", "drupal.service::shop.missing", "unresolved"),
    }
    assert _ends(doc, "uses_service") == {(uses + "local", SERVICE, "mapped")}
    assert {(b, s) for _, b, s in _ends(doc, "script_requests_url_below")} == {
        ("js.url_prefix::/ledger/", "mapped"),
        ("js.url_prefix::/open/", "mapped"),
    }


FLASK: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [flask_basic@0.1.1]\n",
    "shop/core.py": "from flask import Flask\n\n\nclass Shop(Flask):\n    pass\n",
    "shop/templates/layout.html": "<html></html>\n",
    "shop/themes/dark/templates/layout.html": "{% extends 'layout.html' %}\n",
}


def test_an_application_class_reads_the_templates_beside_the_module_that_calls_it(
    tmp_path: Path,
) -> None:
    dark = "flask.template::shop/themes/dark/templates/layout.html"
    own = "flask.template::shop/templates/layout.html"
    makes = "from shop.core import Shop\n\n\ndef make():\n    return Shop('shop'{})\n"
    for given, end in (
        ("", (dark, own, "mapped")),
        (", template_folder='templates'", (dark, own, "mapped")),
        (", template_folder='views'", (dark, "flask.template::layout.html", "unresolved")),
    ):
        root = tmp_path / str(len(given))
        plant(root, {**FLASK, "shop/app.py": makes.format(given)})
        assert _ends(mapped(root), "flask_extends") == {end}, given


def test_a_name_theme_gives_that_two_folders_hold_is_chosen_at_run_time(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            **FLASK,
            "shop/app.py": "from flask import Flask\nfrom flask_themes2 import Themes\n\n"
            "app = Flask(__name__)\nThemes(app)\n",
            "shop/templates/page.html": '{% extends theme("layout.html") %}\n',
        },
    )
    page = "flask.template::shop/templates/page.html"
    ends = {end for end in _ends(mapped(tmp_path), "flask_extends") if end[0] == page}
    assert ends == {(page, "flask.themed_template::layout.html", "unknown_boundary")}
