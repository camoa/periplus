"""Two things of one kind on one line, or on two objects, are two nodes, each with its own edges."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant


def _settings(packs: str, more: str = "") -> dict[str, str | bytes]:
    return {".periplus/settings.yml": f"periplus_version: 0\npacks: [{packs}]\n{more}"}


def _edges(root: Path, files: dict[str, str | bytes], *kinds: str) -> set[tuple[str, str, str]]:
    plant(root, files)
    edges = mapped(root)["edges"]
    return {(e["kind"], e["from"], e["to"]) for e in edges if e["kind"] in kinds}


GO = """\
package a

import (
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/labstack/echo/v4"
)

func gins() {
	r := gin.New()
	r.GET("/one", func(c *gin.Context) { c.Next() }, func(c *gin.Context) { c.JSON(200, nil) })
	r.GET("/twin", func(c *gin.Context) {}, func(c *gin.Context) {})
}

func echos() {
	e := echo.New()
	e.GET("/two", func(c echo.Context) error { return c.JSON(200, nil) }, func(n echo.HandlerFunc) echo.HandlerFunc { return n })
}

func muxes(mux *http.ServeMux) {
	k := func(w http.ResponseWriter, r *http.Request) { func() {}() }
	v := func() http.Handler { return nil }()
	mux.HandleFunc("/k", k)
	mux.Handle("/v", v)
	mux.HandleFunc("/lit", func(w http.ResponseWriter, r *http.Request) { func() {}() })
}
"""  # noqa: E501


def test_two_go_function_literals_on_one_line_are_two_nodes(tmp_path: Path) -> None:
    packs = "go_basic@0.1.2, gin_basic@0.1.1, echo_basic@0.1.1, nethttp_basic@0.1.1"
    found = _edges(
        tmp_path,
        {
            **_settings(packs, "values: {go_module: example.com/app}\n"),
            "go.mod": "module example.com/app\n",
            "a.go": GO,
        },
        "gin_handled_by_literal",
        "gin_middleware_literal",
        "gin_responds",
        "echo_handled_by_literal",
        "echo_middleware_literal",
        "echo_responds",
        "nethttp_routes_to",
    )
    literal = "go.func_literal::example.com/app."
    assert found == {
        (
            "gin_handled_by_literal",
            "gin.route::example.com/app.gins|GET /one",
            f"{literal}gins|func#2",
        ),
        (
            "gin_middleware_literal",
            "gin.route::example.com/app.gins|GET /one",
            f"{literal}gins|func#1",
        ),
        (
            "gin_responds",
            f"{literal}gins|func#2",
            "go.method::github.com/gin-gonic/gin.Context.JSON",
        ),
        # Two literals of one body are told apart by their place in the call.
        (
            "gin_handled_by_literal",
            "gin.route::example.com/app.gins|GET /twin",
            f"{literal}gins|func#4",
        ),
        (
            "gin_middleware_literal",
            "gin.route::example.com/app.gins|GET /twin",
            f"{literal}gins|func#3",
        ),
        (
            "echo_handled_by_literal",
            "echo.route::example.com/app.echos|GET /two",
            f"{literal}echos|func#1",
        ),
        (
            "echo_middleware_literal",
            "echo.route::example.com/app.echos|GET /two",
            f"{literal}echos|func#2",
        ),
        (
            "echo_responds",
            f"{literal}echos|func#1",
            "go.method::github.com/labstack/echo/v4.Context.JSON",
        ),
        ("nethttp_routes_to", "nethttp.route::example.com/app|/k", f"{literal}muxes|func#1"),
        # What a call of a literal returns is not the literal.
        (
            "nethttp_routes_to",
            "nethttp.route::example.com/app|/v",
            "go.func_value::example.com/app.muxes|v",
        ),
        # The literal the handler's body holds is no handler.
        ("nethttp_routes_to", "nethttp.route::example.com/app|/lit", f"{literal}muxes|func#4"),
    }


PLUGIN = """\
<?php
add_action('one', function () { return 1; }); add_action('two', static fn () => 2);
add_action('outer', function () {
  add_action('in_a', function () {}); add_action('in_b', function () {});
});
function boot() {
  add_filter('f1', function
    () { return 3; }); add_filter('f2', fn () => fn () => 4);
}
class K {
  function m() {
    return [new class { function a() { $this->b(); } function b() {} }, new class { function b() {} }];
  }
}
"""  # noqa: E501


def test_two_php_closures_or_nameless_classes_on_one_line_are_two_nodes(tmp_path: Path) -> None:
    plug = "wp-content/plugins/plug/plug.php"
    found = _edges(
        tmp_path,
        {**_settings("wordpress_basic@0.1.3", "folders: {wp_own_plugins: [plug]}\n"), plug: PLUGIN},
        "wp_runs_callback",
        "holds_closure",
        "calls",
    )
    closure = "php.closure"
    assert found == {
        ("wp_runs_callback", "wp.hook::one", f"{closure}::{plug}::closure#1"),
        ("wp_runs_callback", "wp.hook::two", f"{closure}::{plug}::closure#2"),
        ("wp_runs_callback", "wp.hook::outer", f"{closure}::{plug}::closure#3"),
        ("wp_runs_callback", "wp.hook::in_a", f"{closure}::{plug}::closure#4"),
        ("wp_runs_callback", "wp.hook::in_b", f"{closure}::{plug}::closure#5"),
        ("wp_runs_callback", "wp.hook::f1", f"{closure}::boot::closure#1"),
        ("wp_runs_callback", "wp.hook::f2", f"{closure}::boot::closure#2"),
        ("holds_closure", "php.function::boot", f"{closure}::boot::closure#1"),
        ("holds_closure", "php.function::boot", f"{closure}::boot::closure#2"),
        ("holds_closure", "php.function::boot", f"{closure}::boot::closure#3"),
        ("calls", "php.function::boot", "php.function::add_filter"),
        ("calls", "php.method::K@class#1::a", "php.method::K@class#1::b"),
    }


FASTAPI = """\
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel


class A(BaseModel):
    x: int


class B(BaseModel):
    x: int


app = FastAPI()
a = APIRouter(prefix="/a")
b = APIRouter(prefix="/b")


@a.get("/x", response_model=A)
@b.post("/x", response_model=B)
def f(): ...


@client.get("/k")
@a.delete("/k")
def k(): ...


def e1(): ...
def e2(): ...


app.add_api_route("/c", e1, methods=["GET"])
a.add_api_route("/c", e2, methods=["POST"])
app.mount("/s", other)
a.mount("/s", other)


def make():
    r = APIRouter()

    @r.get("/n")
    def inner(): ...


app.include_router(a, prefix="/v1")
app.include_router(b)
"""


def _attributes(root: Path, files: dict[str, str | bytes], space: str) -> dict[str, Any]:
    plant(root, files)
    return {
        n["id"].split("::")[1]: n["attributes"]
        for n in mapped(root)["nodes"]
        if n["id"].startswith(space)
    }


def test_one_endpoint_on_two_fastapi_routers_is_two_routes(tmp_path: Path) -> None:
    files = {**_settings("python_basic@0.1.3, fastapi_basic@0.1.1"), "main.py": FASTAPI}
    keys = ("fastapi_methods", "fastapi_full_path", "fastapi_path")
    found = _attributes(tmp_path, files, "fastapi.route::")
    assert {route: tuple(held.get(key) for key in keys) for route, held in found.items()} == {
        "main.f|a|/x": ("GET", "/v1/a/x", "/x"),
        "main.f|b|/x": ("POST", "/b/x", "/x"),
        "main.k|a|/k": ("DELETE", "/v1/a/k", "/k"),
        "main:app|/c": ("GET", "/c", "/c"),
        "main:a|/c": ("POST", "/v1/a/c", "/c"),
        "main.make.inner|r|/n": ("GET", None, "/n"),
    }
    edges = {(e["kind"], e["from"], e["to"]) for e in mapped(tmp_path)["edges"]}
    assert {e for e in edges if e[0] in ("fastapi_response_model", "fastapi_mounts")} == {
        ("fastapi_response_model", "fastapi.route::main.f|a|/x", "py.class::main.A"),
        ("fastapi_response_model", "fastapi.route::main.f|b|/x", "py.class::main.B"),
        ("fastapi_mounts", "fastapi.scaffold::main.app", "fastapi.mount::main:app|/s"),
        ("fastapi_mounts", "fastapi.scaffold::main.a", "fastapi.mount::main:a|/s"),
    }


FLASK = """\
from flask import Blueprint, Flask, url_for

app = Flask(__name__)
a = Blueprint("a", __name__)
b = Blueprint("b", __name__)


@a.route("/x", endpoint="ex")
@b.post("/x")
def f():
    return url_for("a.ex") + url_for("b.f")


def v1(): ...
def v2(): ...


app.add_url_rule("/c", view_func=v1, methods=["GET"])
a.add_url_rule("/c", "cc", v2)
"""


def test_one_view_on_two_flask_blueprints_is_two_routes(tmp_path: Path) -> None:
    files = {**_settings("python_basic@0.1.3, flask_basic@0.1.1"), "main.py": FLASK}
    found = _attributes(tmp_path, files, "flask.route::")
    assert found == {
        "main.f|a|/x": {"flask_rule": "/x"},
        "main.f|b|/x": {"flask_methods": "POST", "flask_rule": "/x"},
        "main:app|/c": {"flask_methods": "GET", "flask_rule": "/c"},
        "main:a|/c": {"flask_rule": "/c"},
    }
    edges = {(e["kind"], e["from"], e["to"]) for e in mapped(tmp_path)["edges"]}
    kinds = ("flask_routes_to", "flask_route_on", "flask_endpoint_of")
    assert {e for e in edges if e[0] in kinds} == {
        ("flask_routes_to", "flask.route::main.f|a|/x", "py::main.f"),
        ("flask_routes_to", "flask.route::main.f|b|/x", "py::main.f"),
        ("flask_routes_to", "flask.route::main:app|/c", "py::main.v1"),
        ("flask_routes_to", "flask.route::main:a|/c", "py::main.v2"),
        ("flask_route_on", "flask.route::main.f|a|/x", "flask.blueprint::a"),
        ("flask_route_on", "flask.route::main.f|b|/x", "flask.blueprint::b"),
        ("flask_route_on", "flask.route::main:app|/c", "flask.app::main.app"),
        ("flask_route_on", "flask.route::main:a|/c", "flask.blueprint::a"),
        ("flask_endpoint_of", "flask.endpoint::a.ex", "flask.route::main.f|a|/x"),
        ("flask_endpoint_of", "flask.endpoint::b.f", "flask.route::main.f|b|/x"),
    }


def test_a_migration_is_named_by_its_id_key(tmp_path: Path) -> None:
    packs = "migrate_plus_basic@0.0.4, drupal_basic@0.6.2"
    folders = "folders: {custom_module: ./m, config: ./sync}\n"
    step = "process:\n  uid:\n    plugin: migration_lookup\n    migration: {}\n"
    group = "migrate_plus.migration_group.old.yml"
    plant(
        tmp_path,
        {
            **_settings(packs, folders),
            "m/m.info.yml": "name: M\ntype: module\ncore_version_requirement: ^11\n",
            "m/migrations/d7_users.yml": "id: users\nlabel: Users\nmigration_group: site\n",
            "m/migrations/d7_pages.yml": step.format("users")
            + "id: pages\nmigration_dependencies: {required: [users]}\n",
            "m/migrations/no_id.yml": "label: None\n" + step.format("users"),
            "sync/migrate_plus.migration.tags.yml": "id: terms\n" + step.format("[users, gone]"),
            f"sync/{group}": "id: site\nlabel: Site\n",
        },
    )
    document = mapped(tmp_path)
    kinds = ("drupal.migration", "migrate_plus.migration_group")
    named = {n["id"].split("::")[1]: n["state"] for n in document["nodes"] if n["type"] in kinds}
    assert named == {
        "users": "mapped",
        "pages": "mapped",
        "terms": "mapped",
        "gone": "referenced",
        "site": "mapped",
    }
    joins = {
        (e["kind"], e["from"].split("::")[1], e["to"].split("::")[1]): e["locations"][0]["line"]
        for e in document["edges"]
        if ("migration" in e["kind"] or "group" in e["kind"]) and "plugin" not in e["kind"]
    }
    assert joins == {
        ("migration_in_module", "users", "m"): 1,
        ("migration_in_module", "pages", "m"): 1,
        ("migration_in_group", "users", "site"): 3,
        ("migration_requires", "pages", "users"): 6,
        ("migration_looks_up", "pages", "users"): 4,
        ("migration_looks_up", "terms", "users"): 5,
        ("migration_looks_up", "terms", "gone"): 5,
        ("migration_kept_in_config", "terms", "migrate_plus.migration.tags"): 1,
        ("group_kept_in_config", "site", group.removesuffix(".yml")): 1,
    }
