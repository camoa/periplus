"""A handler or middleware handed to Echo as a struct field keeps its edge at the route.

The edge ends at the type the field is declared with, at the method its type or interface declares
for s.field.Method, or, where the code writes the type out, at an unknown boundary.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

GO_MOD = """module example.com/app

go 1.22

require github.com/labstack/echo/v4 v4.12.0
"""

SERVER = """package api

import (
	"github.com/labstack/echo/v4"
	"example.com/other/store"
)

type Lister interface{ List(c echo.Context) error }

type base struct {
	shared echo.HandlerFunc
}

type Server struct {
	base
	handler echo.HandlerFunc
	written func(c echo.Context) error
	auth    echo.MiddlewareFunc
	guard   func(next echo.HandlerFunc) echo.HandlerFunc
	factory func() echo.HandlerFunc
	lister  Lister
	users   *Users
	client  *store.Client
	pair    struct{ List echo.HandlerFunc }
}

func (s *Server) index(c echo.Context) error { return nil }

type Users struct{}

func (u *Users) List(c echo.Context) error { return nil }

func NewServer() *Server { return &Server{} }

func (s *Server) Routes(e *echo.Echo) {
	e.GET("/typed", s.handler)
	e.GET("/written", s.written)
	e.GET("/shared", s.shared)
	e.GET("/called", s.factory())
	e.GET("/method", s.index, s.auth, s.guard)
	g := e.Group("/g", s.auth)
	g.Add("GET", "/add", s.written)
	e.GET("/lister", s.lister.List)
	e.GET("/users", s.users.List)
	e.GET("/client", s.client.List)
	e.GET("/pair", s.pair.List)
	e.Use(s.client.Guard)
	e.Pre(s.client.First)
	e.Use(s.auth)
	e.Use(s.guard)
	e.Pre(s.guard)
}

func Local(e *echo.Echo) {
	s := NewServer()
	e.GET("/local", s.handler)
	t := &Server{}
	e.GET("/composite", t.written)
	app := echo.New()
	app.Use(t.guard)
}

func Params(e *echo.Echo, s *Server, u *Users) {
	e.GET("/p1", s.handler)
	e.GET("/p2", u.List)
}
"""

FUNC = "github.com/labstack/echo/v4.HandlerFunc"
MIDDLEWARE = "github.com/labstack/echo/v4.MiddlewareFunc"


@pytest.fixture(scope="module")
def edges(tmp_path_factory: pytest.TempPathFactory) -> set[tuple[str, str, str]]:
    root = tmp_path_factory.mktemp("echo_fields")
    (root / ".periplus").mkdir()
    (root / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks: [go_basic@0.1.2, echo_basic@0.1.1]\n"
        "values: {go_module: example.com/app}\n"
    )
    (root / "go.mod").write_text(GO_MOD)
    (root / "api").mkdir()
    (root / "api" / "server.go").write_text(SERVER)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    assert report.map_path is not None
    document = json.loads(Path(report.map_path).read_text())
    return {
        (edge["kind"], edge["from"].rsplit(" ", 1)[-1].rsplit("|", 1)[-1], edge["to"])
        for edge in document["edges"]
    }


@pytest.mark.parametrize(
    ("path", "kind", "end"),
    [
        ("/typed", "echo_handled_by", f"go.name::{FUNC}"),
        ("/shared", "echo_handled_by", f"go.name::{FUNC}"),
        ("/local", "echo_handled_by", f"go.name::{FUNC}"),
        ("/p1", "echo_handled_by", f"go.name::{FUNC}"),
        ("/method", "echo_middleware", f"go.name::{MIDDLEWARE}"),
        ("/g", "echo_middleware", f"go.name::{MIDDLEWARE}"),
        (
            "/lister",
            "echo_handled_by_method",
            "go.interface_method::example.com/app/api.Lister.List",
        ),
        ("/users", "echo_handled_by_method", "go.method::example.com/app/api.Users.List"),
        ("/p2", "echo_handled_by_method", "go.method::example.com/app/api.Users.List"),
        ("/client", "echo_handled_by_method", "go.any_method::example.com/other/store.Client.List"),
        ("/method", "echo_handled_by_method", "go.method::example.com/app/api.Server.index"),
    ],
)
def test_a_field_ends_at_its_written_type_or_method(
    edges: set[tuple[str, str, str]], path: str, kind: str, end: str
) -> None:
    assert (kind, path, end) in edges


@pytest.mark.parametrize(
    ("path", "field"),
    [
        ("/written", "s.written"),
        ("/called", "s.factory"),
        ("/add", "s.written#2"),
        ("/pair", "s.pair.List"),
        ("/composite", "t.written"),
    ],
)
def test_a_field_whose_type_has_no_name_ends_at_an_unknown_boundary(
    edges: set[tuple[str, str, str]], path: str, field: str
) -> None:
    ends = {to for kind, route, to in edges if route == path and kind == "echo_handled_by"}
    assert [to.rsplit("|", 1)[-1] for to in ends] == [field]
    assert all(to.startswith("go.func_value::") for to in ends)
