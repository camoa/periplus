"""Uses the code writes as a name: a page model another names, and a service a test puts in the
container."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant


def _ends(document: dict[str, Any], *kinds: str) -> set[tuple[str, str, str]]:
    return {(e["kind"], e["from"], e["to"]) for e in document["edges"] if e["kind"] in kinds}


def test_a_page_model_named_by_a_parental_key_or_a_page_type_list_has_an_edge(
    tmp_path: Path,
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": (
                "periplus_version: 0\n"
                "packs: [python_basic@0.1.3, django_basic@0.1.1, wagtail_basic@0.1.1]\n"
            ),
            "manage.py": "",
            "site/__init__.py": "",
            "site/settings.py": 'INSTALLED_APPS = ["site.blog", "site.shop", "wagtail"]\n',
            "site/shop/__init__.py": "",
            "site/shop/models.py": (
                "from wagtail.models import Page\n\n\nclass ShopPage(Page):\n    pass\n"
            ),
            "site/blog/__init__.py": "",
            "site/blog/models.py": """\
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from other.fields import ParentalKey as OtherKey
from wagtail.models import Page


class Tag:
    post = ParentalKey("Post", related_name="tags")
    shops = ParentalManyToManyField(to="shop.ShopPage")
    other = OtherKey("Post")


class Post(Page):
    parent_page_types = ["Index", "shop.ShopPage"]


class Index(Page):
    subpage_types = ["Post", "wagtailcore.Page"]
    other_types = ["Post"]
""",
        },
    )
    document = mapped(tmp_path)
    blog = "site.blog.models"
    assert _ends(document, "django_relates_to", "wagtail_allows_page_type") == {
        ("django_relates_to", f"py.variable::{blog}.Tag.post", f"py.class::{blog}.Post"),
        (
            "django_relates_to",
            f"py.variable::{blog}.Tag.shops",
            "py.class::site.shop.models.ShopPage",
        ),
        ("wagtail_allows_page_type", f"py.class::{blog}.Post", f"py.class::{blog}.Index"),
        (
            "wagtail_allows_page_type",
            f"py.class::{blog}.Post",
            "py.class::site.shop.models.ShopPage",
        ),
        ("wagtail_allows_page_type", f"py.class::{blog}.Index", f"py.class::{blog}.Post"),
        ("wagtail_allows_page_type", f"py.class::{blog}.Index", "py::wagtailcore.models.Page"),
    }


def test_a_service_put_in_the_container_of_a_core_test_has_an_edge(tmp_path: Path) -> None:
    """Not a set() on a member that is no container, nor in a class with no such base."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [drupal_basic@0.6.2]\n",
            "web/modules/custom/shop/shop.info.yml": "name: Shop\ntype: module\n",
            "web/modules/custom/shop/shop.services.yml": (
                "services:\n  shop.cart:\n    class: Drupal\\shop\\Cart\n"
            ),
            "web/modules/custom/shop/src/Cart.php": (
                "<?php\nnamespace Drupal\\shop;\nclass Cart {}\n"
            ),
            "web/modules/custom/shop/tests/src/Kernel/CartTest.php": """\
<?php
namespace Drupal\\Tests\\shop\\Kernel;
use Drupal\\KernelTests\\KernelTestBase;
class CartTest extends KernelTestBase {
  public function testCart(): void {
    $this->container->set('shop.cart', new class {
      public function a() { return 'x'; }
    });
    $this->state->set('shop.other', 1);
    $this->container->set($name, 1);
  }
}
class Plain {
  public function run() { $this->container->set('shop.cart', 1); }
}
""",
        },
    )
    method = "php.method::Drupal\\Tests\\shop\\Kernel\\CartTest::testCart"
    assert _ends(mapped(tmp_path), "puts_service") == {
        ("puts_service", method, "drupal.service::shop.cart")
    }


def test_a_property_a_method_names_has_an_edge_to_the_class_that_declares_it(
    tmp_path: Path,
) -> None:
    """Not a property nothing declares, of another object, private to a parent, or that a call names
    as a method."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n",
            "src/Base.php": """\
<?php
namespace App;
trait Held { public $held; }
class Base { protected int $limit = 1; public static $pool; private $own; }
class Child extends Base {
  use Held;
  public function __construct(private Base $base) {}
  function run($x) {
    $this->limit = 2;
    self::$pool = $this->held;
    $this->base->run();
    return $this->missing . $x->limit . $this->limit() . $this->own;
  }
}
class Other { function go() { return Child::$pool; } }
""",
        },
    )
    run, go = "php.method::App\\Child::run", "php.method::App\\Other::go"
    assert _ends(mapped(tmp_path), "uses_property") == {
        ("uses_property", run, "php.property::App\\Base::$limit"),
        ("uses_property", run, "php.property::App\\Base::$pool"),
        ("uses_property", run, "php.property::App\\Held::$held"),
        ("uses_property", run, "php.property::App\\Child::$base"),
        ("uses_property", go, "php.property::App\\Base::$pool"),
    }


def test_a_class_variable_read_through_its_class_or_self_has_an_edge(tmp_path: Path) -> None:
    """Not a parameter that hides the class, an attribute only a method assigns, or a call."""
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
            "pyproject.toml": "[project]\nname = 'shop'\n",
            "shop/__init__.py": "",
            "shop/color.py": """\
class Color:
    RED = 1
    BLUE = 2

    def name(self):
        self.seen = self.BLUE
        return self.seen


class Dark(Color):
    @classmethod
    def first(cls):
        return cls.RED


def local():
    return Color.RED


def hidden(Color):
    return Color.RED
""",
            "shop/use.py": """\
from shop.color import Color, Dark


def go():
    return Dark.BLUE, Color.name(None)
""",
        },
    )
    red, blue = "py.variable::shop.color.Color.RED", "py.variable::shop.color.Color.BLUE"
    assert _ends(mapped(tmp_path), "py_reads_attribute") == {
        ("py_reads_attribute", "py::shop.color.Color.name", blue),
        ("py_reads_attribute", "py::shop.color.Dark.first", red),
        ("py_reads_attribute", "py::shop.color.local", red),
        ("py_reads_attribute", "py::shop.use.go", blue),
    }
