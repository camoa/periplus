"""A Python name counts by what the code binds it to: an import, a star import, a listed class.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
from test_demo_a_support import mapped, plant

SHOP: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [python_basic@0.1.3]
""",
    "shop/around.py": """\
from .base import Conf, helper


def make(Conf, helper):
    class Kid(Conf):
        pass

    def typed(x: Conf) -> Conf:
        return x.debug

    def outer():
        def inner():
            helper()

        return inner

    return Kid, typed, outer


def plain(x: Conf) -> Conf:
    def inner():
        helper()

    return inner


def shut(helper):
    class Body:
        x = helper()

    return Body
""",
    "shop/base.py": """\
from .deep import carried
def helper(): pass
def other(): pass
def _hidden(): pass
class Wallet:
    def spend(self): pass
wallet = Wallet()
LIMIT = Wallet()


class Conf:
    debug = False
""",
    "shop/deep.py": """\
def carried(): pass
""",
    "shop/listed.py": """\
__all__ = ["only", 'Two']  # x
def only(): pass
def unlisted(): pass
class Two: pass
""",
    "shop/scoped.py": """\
from .base import helper
from .base import wallet
from .base import other as other3


def one():
    from .deep import carried as helper
    helper()


def two():
    from .base import (
        other,
        helper,
    )
    helper()
    other()


def three():
    helper()


def four():
    from .deep import (
        x,
        other,
    )
    other()


def comp(items):
    [wallet.spend() for wallet in items]
    [y for a, helper in items if helper()]


def lam():
    return lambda wallet: wallet.spend()


def nest():
    a, (wallet, c) = 1, (2, 3)
    wallet.spend()
    for a, (helper, b) in []:
        helper()


def five():
    from .deep import (
        Two,
        carried as other3,
    )


def six():
    other3()


class First:
    def m(self):
        pass


class Both(First, Outside):
    def m(self):
        super().m()


def eleventh(x):
    (a, b), (c, d), (e, f), (g, h), (i, j), (helper, (wallet, k)) = x
    wallet.spend(); helper()
def cases(x):
    match x:
        case [helper, Kind(1, own=wallet)]:
            wallet.spend(); helper()
def second(x):
    (a, b), (c, (d, wallet)) = x
    wallet.spend()
    for [a, b], [c, helper] in x:
        helper()


def held(x):
    with x as (a, wallet):
        wallet.spend()
""",
    "shop/shadow.py": """\
from .base import wallet, helper
import os
store = helper()

def param(wallet, helper):
    wallet.spend(); helper()
def assigned():
    wallet = make()
    os, x = 1, 2
    wallet.spend(); os.path.join('a')
    def inner():
        wallet.spend()
def uses():
    wallet.spend(); helper(); os.path.join('a')
def glob():
    global wallet
    wallet = 3
    wallet.spend()
def loop():
    for wallet in []:
        wallet.spend()
    with x() as helper:
        helper()
class A:
    def m(self): pass
class B:
    def m(self): pass
class C(A, B):
    def m(self): super().m()
class D(A):
    def m(self): super().m()
""",
    "shop/star.py": '''\
from .base import *
from shop.listed import *
from outside import *
from .deep import carried as other2
"""
import json
from .deep import ghost
"""
def helper(): pass

def go():
    helper(); other(); _hidden(); only(); unlisted(); Two(); wallet.spend(); mystery(); carried(); json.dumps(1); ghost()
''',  # noqa: E501
    "shop/typed.py": """\
from .base import Conf
from .base import wallet
from .base import helper


class Child(Conf):
    own = 2


def read(conf: Conf, child: Child, other):
    return conf.debug, child.debug, child.own, other.debug


def held(box):
    box.wallet = wallet.spend()
    box.helper = helper()
    box[helper] = 1
    wallet.limit = 3
    wallet.spend()
    a, (b, helper2) = 1, (2, 3)


def bound():
    a, (wallet, c) = 1, (2, 3)
    wallet.spend()
    [helper, d] = 1, 2
    helper()
""",
}

WEB: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [python_basic@0.1.3, fastapi_basic@0.1.1, flask_basic@0.1.1, django_basic@0.1.1, python_bad_code@0.1.1]
""",  # noqa: E501
    "around.py": """\
from django.contrib import admin
from django.db.models.signals import post_save
from django.urls import path
from fastapi import Depends
from flask import Flask, current_app, template_rendered

from hooks import a
from main import setup, app

site = Flask(__name__)


def view(request):
    pass


def handler(sender):
    pass


def routes(view, setup):
    return [path("own/", view), path("bound/", setup)]


def wire(post_save, template_rendered):
    post_save.connect(handler)
    template_rendered.connect(handler)


def wire_handler(handler):
    from django.db.models import signals
    signals.post_delete.connect(handler)


def make(Model, setup):
    admin.site.register(Model)

    def endpoint(x=Depends(setup)):
        pass

    return endpoint


def rules(site, view):
    site.add_url_rule("/param", view_func=view)


def rules_of_site(view):
    site.add_url_rule("/own-view", view_func=view)


def mounted(app):
    app.mount("/files", object())
""",
    "cmds.py": """\
import click
from flask import Flask
from flask.cli import AppGroup
app = Flask(__name__)
grp = AppGroup("grp")
bot = Bot()
@click.group()
def top(): pass
@top.command()
def sub(): pass
@grp.command("named")
def ing(): pass
@bot.command("ping")
def ping(): pass
top.add_command(ing)
bot.add_command(ping)
bot.add_command(external)
app.cli.add_command(external)


import click
import outside.cli as outside_cli


@click.group()
def tools():
    pass


tools.add_command(outside_cli.show)
parser.add_command(outside_cli.hidden)


def fill(tools):
    tools.add_command(outside_cli.other)
""",
    "fl.py": """\
from flask import *
app = Flask(__name__)
@app.route("/x")
def x():
    return render_template("a.html")
""",
    "hooks.py": """\
from flask import Flask
app = Flask(__name__)
@app.before_request
def a(): pass
@app.errorhandler(404)
def b(e): pass
@bus.errorhandler(500)
def c(e): pass
@app.template_filter("fmt")
def d(v): pass
@app.endpoint("ep")
def e(): pass
app.register_error_handler(401, c)
bus.before_request(d)
""",
    "late.py": """\
from hooks import app as site
from main import app


def attach(app, site):
    @app.get("/late")
    def late():
        pass

    @site.route("/older")
    def older():
        pass


@app.get("/own")
def own():
    pass


@site.route("/mine")
def mine():
    pass


def here():
    from main import app

    @app.get("/here")
    def inner():
        pass
""",
    "main.py": """\
from fastapi import FastAPI, APIRouter
from starlette.applications import Starlette
app = FastAPI()
star = Starlette()
bus = Bus()

async def on_err(r, e): pass
def boot(): pass

app.add_exception_handler(ValueError, on_err)
star.add_event_handler("startup", boot)
bus.add_event_handler("startup", boot)

def setup(app: FastAPI, bus):
    app.add_exception_handler(404, on_err)
    bus.add_exception_handler(404, on_err)
def later():
    app.add_event_handler("shutdown", boot)

@app.exception_handler(KeyError)
async def proven(r, e): pass
@bus.exception_handler(KeyError)
async def unproven(r, e): pass
@app.middleware("http")
async def mw(r, n): pass
def ev(eval): eval("1")
def ev2(): eval("1")
""",
    "other.py": """\
from main import app, boot
app.add_event_handler("startup", boot)
""",
    "plain.py": """\
from django.contrib import admin
from django.db.models.signals import post_save
from django.urls import path
from fastapi import Depends
from flask import Flask, template_rendered

from main import setup, app

site = Flask(__name__)


class Thing:
    pass


def view(request):
    pass


def handler(sender):
    pass


def wire():
    post_save.connect(handler)
    template_rendered.connect(handler)
    admin.site.register(Thing)
    site.add_url_rule("/view", view_func=view)
    app.mount("/files", object())
    return [path("own/", view), path("bound/", setup)]


def endpoint(x=Depends(setup)):
    pass
""",
    "urls.py": """\
from django.urls import *
from main import setup
urlpatterns = [path("a/", setup, name="a"), nothing("b/")]
""",
}


def _edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["kind"], edge["from"], edge["to"]) for edge in document["edges"]}


@pytest.fixture(scope="module")
def shop(tmp_path_factory: pytest.TempPathFactory) -> set[tuple[str, str, str]]:
    root = tmp_path_factory.mktemp("shop")
    plant(root, {**SHOP, "shop/__init__.py": ""})
    return _edges(mapped(root))


@pytest.fixture(scope="module")
def web(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("web")
    plant(root, WEB)
    return mapped(root)


def _called(edges: set[tuple[str, str, str]], caller: str) -> set[str]:
    return {end for kind, start, end in edges if start == caller and kind == "py_calls"}


def test_a_star_import_binds_the_names_the_module_writes(
    shop: set[tuple[str, str, str]],
) -> None:
    """The names of __all__, else the public top-level names; a name bound here comes first."""
    assert _called(shop, "py::shop.star.go") == {
        "py::shop.base.Wallet.spend",
        "py::shop.base.other",
        "py::shop.deep.carried",
        "py::shop.listed.only",
        "py::shop.star.helper",
    }
    assert ("py_instantiates", "py::shop.star.go", "py.class::shop.listed.Two") in shop


@pytest.mark.parametrize("name", ["param", "assigned", "glob", "loop"])
def test_a_local_name_is_not_the_import_of_that_name(
    shop: set[tuple[str, str, str]], name: str
) -> None:
    assert _called(shop, f"py::shop.shadow.{name}") == set()


@pytest.mark.parametrize(
    "name",
    ["one", "two", "four", "comp", "lam", "nest", "eleventh", "cases", "second", "held"],
)
def test_a_name_the_function_binds_hides_the_module_import(
    shop: set[tuple[str, str, str]], name: str
) -> None:
    """By an import of its own, a comprehension, a lambda or a nested target."""
    assert _called(shop, f"py::shop.scoped.{name}") == set()


def test_an_import_in_a_function_does_not_reach_another_function(
    shop: set[tuple[str, str, str]],
) -> None:
    assert _called(shop, "py::shop.scoped.three") == {"py::shop.base.helper"}
    assert _called(shop, "py::shop.scoped.six") == {"py::shop.base.other"}


def test_an_attribute_that_is_assigned_binds_no_name(shop: set[tuple[str, str, str]]) -> None:
    spend, helper = "py::shop.base.Wallet.spend", "py::shop.base.helper"
    assert _called(shop, "py::shop.typed.held") == {spend, helper}


def test_an_annotated_parameter_gives_its_attribute_reads(
    shop: set[tuple[str, str, str]],
) -> None:
    read = {end for kind, start, end in shop if kind == "py_reads_attribute"}
    assert read == {
        "py.variable::shop.base.Conf.debug",
        "py.variable::shop.typed.Child.own",
    }


def test_super_reaches_the_first_base_that_declares_the_method(
    shop: set[tuple[str, str, str]],
) -> None:
    assert _called(shop, "py::shop.scoped.Both.m") == {
        "py::shop.scoped.First.m",
        "py::builtins.super",
    }


def test_a_name_of_any_function_around_hides_the_module_name(
    shop: set[tuple[str, str, str]],
) -> None:
    """A base, an annotation, a call two functions deep and one in a class body."""
    held = {
        (kind, start.rsplit("::", 1)[1], end)
        for kind, start, end in shop
        if "shop.around." in start
        and kind in ("py_calls", "py_inherits", "py_parameter_type", "py_returns")
    }
    assert held == {
        ("py_calls", "shop.around.plain.inner", "py::shop.base.helper"),
        ("py_parameter_type", "shop.around.plain", "py.class::shop.base.Conf"),
        ("py_returns", "shop.around.plain", "py.class::shop.base.Conf"),
    }


JOINS = {
    "django_admin_for",
    "django_receives",
    "django_routes_to",
    "fastapi_depends_on",
    "flask_receives",
    "flask_route_on",
    "flask_routes_to",
}


def test_a_command_added_to_a_proven_group_needs_no_other_proof(web: dict[str, Any]) -> None:
    added = {edge["to"] for edge in web["edges"] if edge["kind"] == "flask_adds_command"}
    assert added == {"py::cmds.external", "py::cmds.ing", "py::outside.cli.show"}


def test_a_framework_call_on_a_parameter_names_nothing_of_the_module(web: dict[str, Any]) -> None:
    """The same calls join in plain.py, where no function binds the names."""
    found = {
        module: {
            (edge["kind"], edge["to"])
            for edge in web["edges"]
            if edge["kind"] in JOINS and f"::{module}" in edge["from"]
        }
        for module in ("around", "plain")
    }
    assert found["around"] == {("flask_route_on", "flask.app::around.site")}
    assert found["plain"] == {
        ("django_admin_for", "py.class::plain.Thing"),
        ("django_receives", "py::django.db.models.signals.post_save"),
        ("django_routes_to", "py::main.setup"),
        ("django_routes_to", "py::plain.view"),
        ("fastapi_depends_on", "py::main.setup"),
        ("flask_receives", "py::flask.template_rendered"),
        ("flask_route_on", "flask.app::plain.site"),
        ("flask_routes_to", "py::plain.view"),
    }
    assert not any("around:/param" in node["id"] for node in web["nodes"])


def test_a_route_on_a_parameter_is_no_route_of_the_module_application(web: dict[str, Any]) -> None:
    routes = {
        (node["type"], node["id"].rsplit("|", 1)[1])
        for node in web["nodes"]
        if node["type"] in ("fastapi.route", "flask.route") and node["id"].count("|") == 2
    }
    assert routes == {
        ("fastapi.route", "/here"),
        ("fastapi.route", "/own"),
        ("flask.route", "/mine"),
        ("flask.route", "/x"),
    }


def test_a_star_import_of_flask_and_django_binds_the_listed_names(web: dict[str, Any]) -> None:
    edges = _edges(web)
    assert ("flask_creates_app", "py::fl", "flask.app::fl.app") in edges
    assert ("flask_routes_to", "flask.route::fl.x|app|/x", "py::fl.x") in edges
    assert ("flask_renders", "py::fl.x", "flask.template::a.html") in edges
    assert ("django_routes_to", "django.url::urls:/a/", "py::main.setup") in edges


def test_a_handler_needs_a_proven_application(web: dict[str, Any]) -> None:
    edges = {each for each in _edges(web) if each[0] == "fastapi_registers_handler"}
    assert edges == {
        ("fastapi_registers_handler", "py::main", "py::main.boot"),
        ("fastapi_registers_handler", "py::main", "py::main.on_err"),
        ("fastapi_registers_handler", "py::main", "fastapi.unknown_registration::main|bus"),
        ("fastapi_registers_handler", "py::main.setup", "py::main.on_err"),
        (
            "fastapi_registers_handler",
            "py::main.setup",
            "fastapi.unknown_registration::main.setup|bus",
        ),
        ("fastapi_registers_handler", "py::main.later", "py::main.boot"),
        ("fastapi_registers_handler", "py::other", "py::main.boot"),
    }
    marks = {
        node["id"]: node["state"]
        for node in web["nodes"]
        if node["id"].startswith("fastapi.unknown_registration::")
    }
    assert set(marks.values()) == {"unknown_boundary"}


def test_a_hook_of_another_object_is_no_flask_hook(web: dict[str, Any]) -> None:
    hooks = {start for kind, start, _ in _edges(web) if kind == "flask_hooks"}
    assert hooks == {"py::hooks.a", "py::hooks.b", "py::hooks.d", "py::hooks.e"}


def test_eval_of_a_parameter_is_no_builtin(web: dict[str, Any]) -> None:
    marked = {start for kind, start, _ in _edges(web) if kind == "py_uses_bad_practice"}
    assert marked == {"py::main.ev2"}


def test_a_model_label_no_file_declares_ends_at_its_own_text(tmp_path: Path) -> None:
    models = """\
        from django.db import models

        class Order(models.Model):
            page = models.ForeignKey("wagtailcore.Page", on_delete=models.CASCADE)
            shop = models.ForeignKey("shop.Shop", on_delete=models.CASCADE)

        class Shop(models.Model):
            pass
        """
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [django_basic@0.1.1]\n",
            "shop/__init__.py": "",
            "shop/models.py": dedent(models),
        },
    )
    edges = mapped(tmp_path)["edges"]
    assert {e["to"] for e in edges if e["kind"] == "django_relates_to"} == {
        "py::wagtailcore.Page",
        "py.class::shop.models.Shop",
    }
