"""A name given to a method or function that passes it on unchanged is the caller's name."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, plant

FLASK: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [flask_basic@0.1.1]\n",
    "app/__init__.py": "",
    "app/templates/a.html": "",
    "app/templates/b.html": "",
    "app/templates/c.html": """\
{% extends theme('b.html') %}{% include theme("a.html") %}
{% from theme('b.html') import x %}{% include other('a.html') %}
""",
    "app/h.py": """\
from flask import render_template as rt, render_template, Blueprint, Flask
from flask_themes2 import render_theme_template, Themes

def show(template: str, **context):
    return render_theme_template("aurora", template, **context)

def plain(title, tpl="x"):
    return render_template(tpl, title=title)

def changed(template):
    template = template + ".html"
    return render_template(template)

def joined(template):
    return render_template(template + ".html")

def maybe(template):
    return render_template(template if template else "b.html")

def other(template):
    return unknown(template)

def add_view(
    bp_or_app: Blueprint | Flask,
    routes: list[str],
    view_func: Callable[[int], str],
    **kwargs,
):
    for route in routes:
        bp_or_app.add_url_rule(route, view_func=view_func, **kwargs)
""",
    "app/views.py": """\
from flask import Blueprint, Flask
from app.h import show, plain, changed, joined, maybe, other, add_view
class Edit: pass
def listing(): return show("a.html", x=[1, 2])
def second(): return plain("t, x", "b.html")
def named(): return plain("t", tpl="a.html")
def starred(): return plain(*xs, "a.html")
def no(): changed("a"); joined("a"); maybe("a.html"); other("a.html")
def load(app):
    shop = Blueprint("shop", __name__)
    add_view(shop, routes=["/edit", "/edit/<int:id>"], view_func=Edit.as_view("edit"))
    add_view(unknown, routes=["/no"], view_func=Edit.as_view("edit"))
site = Flask(__name__)
add_view(site, ["/top"], Edit.as_view("top"))
""",
}


def test_a_flask_helper_passes_a_template_and_a_route_on(tmp_path: Path) -> None:
    plant(tmp_path, FLASK)
    doc = mapped(tmp_path)
    page = "flask.template::app/templates/"
    assert edges(doc, "flask_renders") == {
        ("flask_renders", "py::app.views.listing", f"{page}a.html"),
        ("flask_renders", "py::app.views.second", f"{page}b.html"),
        ("flask_renders", "py::app.views.named", f"{page}a.html"),
    }
    assert edges(doc, "flask_routes_to") == {
        ("flask_routes_to", f"flask.route::app.views:{route}", "py.class::app.views.Edit")
        for route in ("shop|/edit", "shop|/edit/<int:id>", "site|/top")
    }
    assert edges(doc, "flask_route_on") == {
        ("flask_route_on", "flask.route::app.views:shop|/edit", "flask.blueprint::shop"),
        ("flask_route_on", "flask.route::app.views:shop|/edit/<int:id>", "flask.blueprint::shop"),
        ("flask_route_on", "flask.route::app.views:site|/top", "flask.app::app.views.site"),
    }


def test_a_flask_template_names_a_template_through_flask_themes2(tmp_path: Path) -> None:
    plant(tmp_path, FLASK)
    page = "flask.template::app/templates/"
    kinds = {"flask_extends": "b", "flask_includes": "a", "flask_imports_template": "b"}
    doc = mapped(tmp_path)
    for kind, target in kinds.items():
        assert edges(doc, kind) == {(kind, f"{page}c.html", f"{page}{target}.html")}


DRUPAL: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [drupal_basic@0.6.2]\n",
    "web/modules/custom/shop/shop.info.yml": """\
name: Shop
type: module
core_version_requirement: ^11
""",
    "web/modules/custom/shop/src/Names.php": """\
<?php
namespace Drupal\\shop;
final class Names { const CLOSED = 'shop.closed'; const TYPE = 'node'; }
""",
    "web/modules/custom/shop/src/Base.php": """\
<?php
namespace Drupal\\shop;
use Drupal\\Core\\Extension\\ModuleHandlerInterface;
use Drupal\\Core\\Entity\\EntityTypeManagerInterface;
use Drupal\\Core\\Url;
use Symfony\\Component\\EventDispatcher\\EventDispatcherInterface;
class Base {
  public function __construct(private ModuleHandlerInterface $modules,
    private EventDispatcherInterface $events, private EntityTypeManagerInterface $types) {}
  protected function tell(string $key, string $hook, \\Closure $make, string $event): void {
    $this->modules->invokeAll($hook, [$key]);
    $this->events->dispatch($make(), $event);
  }
  protected function wipe(string $type): void { $this->types->getStorage($type)->load(1); }
  protected function link(string $route) { return Url::fromRoute($route); }
  protected function changed(string $type): void { $type = $type . '_x';
    $this->types->getStorage($type)->load(1); }
  protected function joined(string $type): void { $this->types->getStorage($type . '_x')->load(1); }
  protected function chosen(string $type): void {
    $this->types->getStorage($type ?: 'user')->load(1); }
}
""",
    "web/modules/custom/shop/src/Closer.php": """\
<?php
namespace Drupal\\shop;
class Closer extends Base {
  public function close($id): void {
    $this->tell(
      'k.' . date('Y', 1),
      'shop_closed',
      fn (): Closed => new Closed(
        $id,
        $this->x['a'],
      ),
      Names::CLOSED,
    );
    $this->wipe('user');
    $this->wipe(Names::TYPE);
    $this->link('shop.list');
  }
  public function no($v): void { $this->changed('block'); $this->joined('block');
    $this->chosen('block'); $this->wipe($v); $this->other->wipe('file'); }
}
""",
}


def test_a_drupal_method_passes_a_hook_an_event_a_type_and_a_route_on(tmp_path: Path) -> None:
    plant(tmp_path, DRUPAL)
    doc = mapped(tmp_path)
    close = "php.method::Drupal\\shop\\Closer::close"
    assert edges(doc, "invokes_hook") == {("invokes_hook", close, "drupal.hook::shop_closed")}
    assert edges(doc, "dispatched_by") == {
        ("dispatched_by", "drupal.event::shop.closed", close),
        (
            "dispatched_by",
            "drupal.runtime_event::Drupal\\shop\\Base::tell|$event~p:events",
            "php.method::Drupal\\shop\\Base::tell",
        ),
    }
    assert edges(doc, "uses_entity_type") == {
        ("uses_entity_type", close, f"drupal.entity_type::{name}") for name in ("node", "user")
    }
    assert edges(doc, "links_to_route") == {
        ("links_to_route", close, "drupal.route::shop.list"),
    }


SYMFONY: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [symfony_basic@0.1.1]\n",
    "templates/order/page.html.twig": "",
    "src/Controller/OrderController.php": """\
<?php
namespace App\\Controller;
use Symfony\\Bundle\\FrameworkBundle\\Controller\\AbstractController;
class OrderController extends AbstractController {
  private function listed(int $page, string $route) { return $this->redirectToRoute($route,
    ['p' => $page]); }
  private function shown(string $view) { return $this->render($view); }
  private function joined(string $route) { return $this->generateUrl($route . '_feed'); }
  private function changed(string $route) { $route .= '_x'; return $this->generateUrl($route); }
  private function chosen(string $route) { return $this->generateUrl($route ?: 'home'); }
  public function open() { return $this->listed(1, 'orders_open'); }
  public function page() { return self::shown('order/page.html.twig'); }
  public function no($r) { $this->joined('orders'); $this->changed('orders');
    $this->chosen('orders'); $this->listed(1, $r); }
}
""",
}


def test_a_symfony_method_passes_a_route_and_a_template_on(tmp_path: Path) -> None:
    plant(tmp_path, SYMFONY)
    doc = mapped(tmp_path)
    here = "php.method::App\\Controller\\OrderController::"
    assert edges(doc, "symfony_links_route") == {
        ("symfony_links_route", f"{here}open", "symfony.route::orders_open"),
    }
    assert {(e[1], e[2]) for e in edges(doc, "symfony_renders") if e[1] == f"{here}page"} == {
        (f"{here}page", "symfony.template::order/page.html.twig"),
    }
