"""A template names the project's own tags, filters, functions and classes, and the map says so."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, plant

DJANGO: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [django_basic@0.1.1]\n",
    "manage.py": "",
    "shop/__init__.py": "",
    "shop/templatetags/__init__.py": "",
    "shop/templatetags/shop_tags.py": """\
from django import template
register = template.Library()
other = object()

@register.simple_tag
def total(): pass

@register.filter('cut2')
def do_cut(x): pass

@register.simple_tag(takes_context=True, name='badge')
def make_badge(context): pass

@other.filter
def notone(x): pass

def late(x): pass
register.filter('later', late)
def plain(): pass
""",
    "shop/templates/shop/a.html": """\
{% load shop_tags static %}
{% total %} {% badge %} {{ x|cut2 }} {{ x|later:"a|plain" }} {{ x|notone }} {% plain %}
{# {% make_badge %} #}
{% make_badge %} {{ x|do_cut }} {{ total }}
""",
    "shop/templates/shop/b.html": "{% total %}\n",
    "shop/templates/shop/c.html": "{% load total from shop_tags %}{% if x|cut2 %}{% endif %}\n",
}


def test_a_django_template_uses_a_tag_of_a_library_it_loads(tmp_path: Path) -> None:
    plant(tmp_path, DJANGO)
    page, tags = "django.template::shop/templates/shop/", "py::shop.templatetags.shop_tags."
    assert edges(mapped(tmp_path), "django_uses_tag") == {
        ("django_uses_tag", f"{page}a.html", f"{tags}{name}")
        for name in ("total", "do_cut", "make_badge", "late")
    } | {("django_uses_tag", f"{page}c.html", f"{tags}do_cut")} | {
        # No library the template loads registers these names.
        ("django_uses_tag", f"{page}a.html", "py::notone"),
        ("django_uses_tag", f"{page}a.html", "py::plain"),
        ("django_uses_tag", f"{page}b.html", "py::total"),
    }


FLASK: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [flask_basic@0.1.1]\n",
    "app/helpers.py": "def crop(x): pass\ndef when(x): pass\nclass Kinds: pass\n",
    "app/__init__.py": """\
from flask import Flask
from app.helpers import crop, when, Kinds
from app import helpers
import os

app = Flask(__name__)

@app.template_filter()
def shout(x): pass

@app.template_test('online')
def is_online(x): pass

def own(x): pass

app.jinja_env.filters['cut'] = crop
app.jinja_env.filters['made'] = make(app)
app.add_template_global(own)
app.add_template_filter(own, name='mine')
app.jinja_env.globals.update(Kinds=Kinds, join=os.path.join)
app.jinja_env.tests.update({'late': helpers.when})

def configure(app: Flask):
    filters = {}
    filters['when'] = when
    other = {}
    other['nope'] = when
    app.jinja_env.filters.update(filters)

def fake(thing):
    thing.jinja_env.filters['ghost'] = when
""",
    "app/templates/a.html": """\
{{ x|cut }} {{ y | when }} {{ z|shout }} {{ q|made }} {{ q|nope }} {{ q|ghost }} {{ q|trim }}
{% if u is online and v is not late %}{{ own(1) }}{% endif %} {{ Kinds.A }} {{ foo(join=1) }}
<p>own join mine</p> {{ "mine" }}
""",
    "app/templates/b.html": "{% set own = 1 %}{{ own }}{% for join in x %}{{ join }}{% endfor %}",
}


def test_a_jinja_template_uses_a_name_the_code_adds(tmp_path: Path) -> None:
    plant(tmp_path, FLASK)
    document = mapped(tmp_path)
    assert {to.partition("::")[2] for _, _, to in edges(document, "flask_uses_template_name")} == {
        "filter|cut", "filter|when", "filter|shout", "filter|made", "test|online", "test|late",
        "global|own", "global|Kinds",
        # Nothing the map reads adds these two.
        "filter|nope", "filter|ghost",
    }
    assert {(start.partition("|")[2], to) for _, start, to in edges(document, "flask_name_is")} == {
        ("cut", "py::app.helpers.crop"), ("when", "py::app.helpers.when"),
        ("shout", "py::app.shout"), ("online", "py::app.is_online"),
        ("late", "py::app.helpers.when"), ("own", "py::app.own"), ("mine", "py::app.own"),
        ("Kinds", "py.class::app.helpers.Kinds"),
    }
    added = {to for _, _, to in edges(document, "flask_adds_template_name")}
    assert "flask.template_name::filter|ghost" not in added


FASTAPI: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [fastapi_basic@0.1.1]\n",
    "app/__init__.py": """\
from fastapi.templating import Jinja2Templates
from app.h import money
templates = Jinja2Templates(directory="templates")
templates.env.filters['money'] = money
templates.env.globals.update(menu=money)
thing.env.filters['ghost'] = money
""",
    "app/h.py": """\
from app import templates as t
def money(x): pass
def setup():
    t.env.tests["rich"] = money
""",
    "app/templates/a.html": "{{ x|money }} {{ menu() }} {% if x is rich %}{% endif %}{{ x|ghost }}",
}


def test_a_fastapi_template_uses_a_name_the_code_adds(tmp_path: Path) -> None:
    plant(tmp_path, FASTAPI)
    document = mapped(tmp_path)
    used = {to.partition("::")[2] for _, _, to in edges(document, "fastapi_uses_template_name")}
    assert used == {"filter|money", "filter|ghost", "global|menu", "test|rich"}
    assert {to for _, _, to in edges(document, "fastapi_name_is")} == {"py::app.h.money"}


BLADE: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [laravel_basic@0.1.2]\n",
    "composer.json": '{"autoload":{"psr-4":{"App\\\\":"app/"}}}\n',
    "app/Icon.php": "<?php\nnamespace App;\nclass Icon {}\nclass Alert {}\n",
    "app/helpers.php": "<?php\nfunction setting($x) {}\nfunction unused($x) {}\n",
    "app/Providers/P.php": """\
<?php
namespace App\\Providers;
use Illuminate\\Support\\Facades\\Blade;
use App\\Alert;
class P { public function boot() {
  Blade::directive('icon', function ($e) { return 'x'; });
  Blade::if('admin', fn () => true);
  Blade::component('pkg-alert', Alert::class);
  Other::directive('nope', function ($e) {});
} }
""",
    "resources/views/a.blade.php": """\
@push('body', e((new \\App\\Icon($x))->make()))
<p>don't unused(1) {{ setting('unused(2)') }} @icon('x') @admin y @endadmin</p>
@php $a = count([]); $b->unused(3); @endphp
@nope('x') a@icon.com {{-- setting(1) --}} {{ Str::slug('x') }}
<script>unused(4)</script> {{ mystery() }}
""",
    "resources/views/b.blade.php": "<x-pkg-alert/>\n@inject('i', 'App\\Icon')\n",
}


def test_a_blade_view_names_functions_classes_and_directives(tmp_path: Path) -> None:
    plant(tmp_path, BLADE)
    document = mapped(tmp_path)

    def used(kind: str) -> set[tuple[str, str]]:
        return {(a.rpartition("::")[2], b.partition("::")[2]) for _, a, b in edges(document, kind)}

    assert used("view_calls_function") == {
        ("a", "e"), ("a", "setting"), ("a", "count"), ("a", "mystery"),
    }
    assert used("view_uses_class") == {
        ("a", "App\\Icon"), ("a", "Str"), ("b", "App\\Alert"), ("b", "App\\Icon"),
    }
    assert used("uses_directive") == {("a", "icon"), ("a", "admin")}
    assert nodes(document)["php.function::mystery"]["state"] == "unresolved"
