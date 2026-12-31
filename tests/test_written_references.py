"""References the code writes in a form the rutters did not read: a call inside a nested function,
an assignment to an attribute, a setting, a static file, ``new self()``, a method used as a value,
and the names of a template, a theme hook or a route built at run time."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant


def test_python_nested_calls_attribute_writes_and_django_settings(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3", "django_basic@0.1.1")
    plant(
        tmp_path,
        {
            "manage.py": "import os\n\nos.environ.setdefault('DJANGO_SETTINGS_MODULE', "
            "'proj.settings')\n",
            "proj/__init__.py": "",
            "proj/settings.py": "INSTALLED_APPS = ['shop']\nPAGE_SIZE = 5\n",
            "shop/__init__.py": "",
            "shop/views.py": "from django.conf import settings\nfrom django.shortcuts import "
            "render\n\n\nclass Cart:\n    total = 0\n\n    def dump(self):\n"
            "        return 1\n\n\nDEFAULTS = Cart().dump()\n"
            "\n\ndef helper():\n    return 1\n\n\n"
            "def outer(request, cart: Cart):\n    def inner():\n        return helper()\n\n"
            "    cart.total = settings.PAGE_SIZE\n    size = settings.NOT_SET\n"
            "    return render(request, 'shop/cart.html')\n",
            "shop/templates/shop/cart.html": '{% load static %}<script src="{% static '
            "'shop/cart.js' %}\"></script>\n<img src=\"{% static 'gone.png' %}\">\n",
            "shop/static/shop/cart.js": "let a = 1;\n",
        },
    )
    document = mapped(tmp_path)
    states = {i: n["state"] for i, n in nodes(document).items()}
    calls = {(s.split("::")[1], t) for _, s, t in edges(document, "py_calls")}
    assert ("shop.views", "py::shop.views.Cart.dump") in calls
    assert [t for s, t in calls if s.endswith("inner")] == ["py::shop.views.helper"]
    assert {t for _, _, t in edges(document, "py_writes_attribute")} == {
        "py.variable::shop.views.Cart.total"
    }
    reads = {t: states[t] for _, _, t in edges(document, "django_reads_setting")}
    assert reads == {
        "django.setting::PAGE_SIZE": "mapped",
        "py::django.conf.settings.NOT_SET": "unresolved",
    }
    assert {t.split("::")[1]: states[t] for _, _, t in edges(document, "django_uses_static")} == {
        "shop/cart.js": "mapped",
        "gone.png": "unresolved",
    }


def test_php_new_self_and_drupal_names_built_at_run_time(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2", "yaml_basic@0.1.0", "twig_basic@0.1.0", "drupal_basic@0.6.2")
    module = "web/modules/custom/shop/"
    plant(
        tmp_path,
        {
            f"{module}shop.info.yml": "name: Shop\ntype: module\n",
            f"{module}src/Page.php": "<?php\n\nnamespace Drupal\\shop;\n\nclass Page {\n\n"
            "  public $size = 1;\n\n  public static function make() {\n    $page = new self();\n"
            "    $page->size = 2;\n    $page->fill();\n    return $page;\n  }\n\n"
            "  public function fill() {}\n\n  public function build($theme) {\n"
            "    $known = 'shop_known';\n    $a = ['#theme' => $known];\n"
            "    return ['#theme' => $theme];\n  }\n\n}\n",
            f"{module}templates/shop-page.html.twig": "{% include 'x/' ~ file %}\n"
            "{% include '@shop/part.html.twig' %}\n",
            f"{module}templates/part.html.twig": "<p>part</p>\n",
        },
    )
    document = mapped(tmp_path)
    states = {i: n["state"] for i, n in nodes(document).items()}
    page = "Drupal\\shop\\Page"
    assert {t for _, s, t in edges(document, "calls") if s.endswith("::make")} == {
        f"php.method::{page}::fill"
    }
    assert {t for _, s, t in edges(document, "uses_property") if s.endswith("::make")} == {
        f"php.property::{page}::$size"
    }
    assert {t: states[t] for _, _, t in edges(document, "renders_runtime_theme_hook")} == {
        f"drupal.runtime_theme_hook::{page}::build::$theme": "unknown_boundary"
    }
    assert {t for _, _, t in edges(document, "renders_theme_hook")} == {
        "drupal.theme_hook::shop_known"
    }
    included = {t: states[t] for _, _, t in edges(document, "template_includes")}
    built = [t for t, state in included.items() if state == "unknown_boundary"]
    assert [t.split("|")[1] for t in built] == ["'x/' ~ file"]
    assert len(included) == 2


def test_symfony_environment_names_assets_and_stimulus_controllers(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2", "yaml_basic@0.1.0", "twig_basic@0.1.0", "symfony_basic@0.1.1")
    plant(
        tmp_path,
        {
            "config/mail.yaml": "framework:\n    mailer:\n"
            "        dsn: '%env(MAILER_DSN)%'\n        port: '%env(int:MAIL_PORT)%'\n",
            "templates/base.html.twig": "<link href=\"{{ asset('css/app.css') }}\">\n"
            "<img src=\"{{ asset('gone.png') }}\">\n{# {{ asset('old.png') }} #}\n"
            '<div data-controller="cart user--menu gone"></div>\n{{ include(name) }}\n',
            "public/css/app.css": "a {}\n",
            "assets/controllers/cart_controller.js": "export default class {}\n",
            "assets/controllers/user/menu_controller.js": "export default class {}\n",
        },
    )
    document = mapped(tmp_path)
    states = {i: n["state"] for i, n in nodes(document).items()}
    assert {t for _, _, t in edges(document, "symfony_config_uses_parameter")} == {
        "symfony.parameter::env(MAILER_DSN)",
        "symfony.parameter::env(MAIL_PORT)",
    }
    assert {t: states[t] for _, _, t in edges(document, "symfony_uses_asset")} == {
        "symfony.asset::css/app.css": "mapped",
        "symfony.asset::gone.png": "unresolved",
    }
    assert {t: states[t] for _, _, t in edges(document, "symfony_uses_stimulus")} == {
        "symfony.stimulus_controller::cart": "mapped",
        "symfony.stimulus_controller::user--menu": "mapped",
        "symfony.stimulus_controller::gone": "unresolved",
    }
    built = {i for i in states if i.startswith("symfony.runtime_template::")}
    assert {states[i] for i in built} == {"unknown_boundary"}
    assert len(built) == 1


def test_go_method_values_held_functions_results_and_built_routes(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [go_basic@0.1.2, "
            "nethttp_basic@0.1.1]\nvalues: {go_module: example.com/app}\n",
            "go.mod": "module example.com/app\n",
            "main.go": 'package main\n\nimport "net/http"\n\ntype User struct{ Name string }\n\n'
            "type Store struct{ done func() }\n\n"
            "func (s *Store) Find() (*User, error) { return nil, nil }\n\n"
            "func (s *Store) Close() { s.done() }\n\nfunc onExit(f func()) {}\n\n"
            "func serve(w http.ResponseWriter, r *http.Request) {}\n\n"
            "func run(s *Store, base string) string {\n\tonExit(s.Close)\n"
            "\tu, err := s.Find()\n\t_ = err\n\tmux := http.NewServeMux()\n"
            '\tmux.HandleFunc(base+"/", serve)\n\treturn u.Name\n}\n',
        },
    )
    document = mapped(tmp_path)
    found = nodes(document)
    app = "example.com/app"
    refers = {(s, t) for _, s, t in edges(document, "go_references")}
    assert (f"go.function::{app}.run", f"go.method::{app}.Store.Close") in refers
    fields = {(s, t) for _, s, t in edges(document, "go_uses_field")}
    assert (f"go.function::{app}.run", f"go.field::{app}.User.Name") in fields
    assert (f"go.method::{app}.Store.Close", f"go.field::{app}.Store.done") in fields
    held = [t for _, s, t in edges(document, "go_calls") if s.endswith("Store.Close")]
    assert [found[t]["state"] for t in held] == ["unknown_boundary"]
    route = f'nethttp.route::{app}|base+"/"'
    assert found[route]["state"] == "unknown_boundary"
    assert "nethttp_path" not in found[route]["attributes"]
    assert {t for _, s, t in edges(document, "nethttp_routes_to") if s == route} == {
        f"go.function::{app}.serve"
    }


def test_a_flask_command_and_its_group_through_each_way_a_group_is_named(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3", "flask_basic@0.1.1")
    head = "import click\nfrom flask.cli import AppGroup\n"
    plant(
        tmp_path,
        {
            "shop/__init__.py": "",
            "shop/cli.py": f"{head}\n\n@click.group()\ndef users():\n    pass\n\n\n"
            "@users.group('deep')\ndef deep():\n    pass\n\n\n@deep.command('x')\n"
            "def deeper():\n    pass\n\n\ntools = AppGroup('tools')\n\n\n"
            "@tools.command('t')\ndef tool():\n    pass\n",
            "shop/more.py": "from shop.cli import tools, users\n\n\n@users.command('y')\n"
            "def more():\n    pass\n\n\n@tools.command('z')\ndef other():\n    pass\n\n\n"
            "class Bus:\n    def command(self, name):\n        return lambda f: f\n\n\n"
            "bus = Bus()\n\n\n@bus.command('no')\ndef none():\n    pass\n",
        },
    )
    document = mapped(tmp_path)
    assert {(s, t) for _, s, t in edges(document, "flask_in_group")} == {
        ("py::shop.cli.deep", "py::shop.cli.users"),
        ("py::shop.cli.deeper", "py::shop.cli.deep"),
        ("py::shop.cli.tool", "py.variable::shop.cli.tools"),
        ("py::shop.more.more", "py::shop.cli.users"),
        ("py::shop.more.other", "py.variable::shop.cli.tools"),
    }
    types = {i: n["type"] for i, n in nodes(document).items()}
    assert {i.split(".")[-1] for i, t in types.items() if t == "flask.cli_command"} == {
        "deeper",
        "tool",
        "more",
        "other",
    }


def test_a_comment_after_a_python_decorator_leaves_the_decorator_as_written(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3")
    plant(
        tmp_path,
        {
            "shop/__init__.py": "",
            "shop/errors.py": "class Bad(Exception):\n    @classmethod  # no cover\n"
            "    def make(cls):\n        return cls(1)\n",
        },
    )
    document = mapped(tmp_path)
    assert nodes(document)["py::shop.errors.Bad.make"]["attributes"] == {"role": "classmethod"}
    assert edges(document, "py_instantiates") == {
        ("py_instantiates", "py::shop.errors.Bad.make", "py.class::shop.errors.Bad")
    }


def test_a_call_on_what_another_call_gives_is_not_the_first_call(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2")
    plant(
        tmp_path,
        {
            "src/Box.php": "<?php\nnamespace Shop;\nclass Box {\n"
            "  public function on(array $a) {}\n  public function go() {}\n"
            "  public function run() {\n    (new Box())->on([1]);\n"
            "    (new Box())->on(array(2))->go();\n  }\n}\n",
        },
    )
    assert {t for _, _, t in edges(mapped(tmp_path), "calls")} == {"php.method::Shop\\Box::on"}


def test_a_gin_handler_that_a_chain_gives_is_not_the_first_call_of_it(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [go_basic@0.1.2, "
            "gin_basic@0.1.1]\nvalues: {go_module: shop}\n",
            "main.go": 'package main\n\nimport "github.com/gin-gonic/gin"\n\n'
            "type Maker struct{}\n\nfunc (m Maker) With(n int) Maker { return m }\n\n"
            "func (m Maker) Build(n int) gin.HandlerFunc { return nil }\n\n"
            "func Direct(n int) gin.HandlerFunc { return nil }\n\n"
            "func Make() Maker { return Maker{} }\n\n"
            "func main() {\n\tr := gin.New()\n\tr.Use(Direct(1))\n"
            "\tr.Use(Make().Build((2)))\n}\n",
        },
    )
    drawn = {(k, t) for k, _, t in edges(mapped(tmp_path)) if k.startswith("gin_")}
    assert any(t.endswith("shop.Direct") for _, t in drawn), drawn
    assert not any(t.endswith(".Make") for _, t in drawn), drawn
