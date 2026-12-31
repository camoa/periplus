"""A Go handler held in a struct field keeps its edge, and a package counts by its import path.

A struct field ends at its declared type, at the method that type declares, or at an unknown
boundary. gin, echo and http mean the framework only where the file imports the framework under
that name.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import mapped, plant

GIN: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [go_basic@0.1.2, gin_basic@0.1.1]
values: {go_module: example.com/app}
""",
    "api/alias.go": """\
package api

import (
	g "github.com/gin-gonic/gin"
	web "net/http"
	m "github.com/gin-contrib/cors"
)

type Form struct{}

func Aliased() {
	r := g.Default()
	r.Use(g.Logger(), m.Default())
	r.GET("/aliased", show)
	r.Handle(web.MethodPost, "/posted", show)
	r.GET("/lit", func(c *g.Context) { c.JSON(200, nil) })
	Mount(r)
}
func Mount(r *g.Engine) { r.GET("/mounted", show) }
func show(c *g.Context) {
	var f Form
	c.ShouldBindJSON(&f)
	c.HTML(200, "a.html", nil)
}

func Twice() {
	r := g.New()
	{
		v := r.Group("/a")
		v.GET("/x", func(c *g.Context) {}, func(c *g.Context) { c.JSON(200, nil) })
	}
	{
		v := r.Group("/b")
		v.GET("/x", nil)
	}
	w := r.Group("/w/")
	w.GET("/y", nil)
	w.GET("", nil)
	u := w.Group("")
	u.GET("/z", nil)
}
""",
    "api/nil.go": """\
package api

import "github.com/gin-gonic/gin"

func Nils(e *gin.Engine) {
	e.GET("/nil", nil)
	e.GET("/nilmw", nil, show)
	e.Use(nil)
	e.Group("/g", nil)
}
""",
    "api/other.go": """\
package api

import (
	"example.com/other/gin"
	"example.com/other/http"
	real "github.com/gin-gonic/gin"
)

func Other() {
	r := gin.New()
	r.GET("/other", showOther)
	q := real.New()
	q.Handle(http.MethodGet, "/badconst", showOther)
	q.Use(gin.Logger())
}
func MountOther(r *gin.Engine) { r.GET("/othermount", showOther) }
func showOther(c *gin.Context) {
	var f Form
	c.ShouldBindJSON(&f)
	c.JSON(200, f)
	c.HTML(200, "b.html", nil)
}
""",
    "api/server.go": """\
package api

import (
	"github.com/gin-gonic/gin"
	"example.com/other/store"
)

type Lister interface{ List(c *gin.Context) }

type base struct {
	shared gin.HandlerFunc
}

type Server struct {
	base
	handler gin.HandlerFunc
	written func(c *gin.Context)
	auth    gin.HandlerFunc
	guard   func(c *gin.Context)
	factory func() gin.HandlerFunc
	lister  Lister
	users   *Users
	client  *store.Client
	pair    struct{ List gin.HandlerFunc }
}

func (s *Server) index(c *gin.Context) {}

type Users struct{}

func (u *Users) List(c *gin.Context) {}

func NewServer() *Server { return &Server{} }

func (s *Server) Routes(e *gin.Engine) {
	e.GET("/typed", s.handler)
	e.GET("/written", s.written)
	e.GET("/shared", s.shared)
	e.GET("/called", s.factory())
	e.GET("/method", s.auth, s.guard, s.index)
	g := e.Group("/g", s.auth)
	g.Handle("GET", "/add", s.written)
	e.GET("/lister", s.lister.List)
	e.GET("/users", s.users.List)
	e.GET("/client", s.client.List)
	e.GET("/pair", s.pair.List)
	e.Use(s.client.Guard)
	e.Use(s.auth)
	e.Use(s.guard)
}

func Local(e *gin.Engine) {
	s := NewServer()
	e.GET("/local", s.handler)
	t := &Server{}
	e.GET("/composite", t.written)
	app := gin.New()
	app.Use(t.guard)
}

func Params(e *gin.Engine, s *Server, u *Users) {
	e.GET("/p1", s.handler)
	e.GET("/p2", u.List)
}
""",
    "go.mod": """\
module example.com/app

go 1.22
""",
}

NETHTTP: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [go_basic@0.1.2, nethttp_basic@0.1.1]
values: {go_module: example.com/app}
""",
    "api/alias.go": """\
package api

import web "net/http"

func Aliased() {
	m := web.NewServeMux()
	m.HandleFunc("/aliased", page)
	web.HandleFunc("/default", page)
	web.Get("http://example.com/a")
	web.ListenAndServe(":81", m)
	srv := &web.Server{Addr: ":82", Handler: m}
	_ = srv
}
func page(w web.ResponseWriter, r *web.Request) {}
func aliasMw(h web.Handler) web.Handler         { return h }
""",
    "api/nil.go": """\
package api

import "net/http"

func Nils() {
	m := http.NewServeMux()
	m.Handle("/nil", nil)
	http.HandleFunc("/nil2", nil)
	http.ListenAndServe(":9", nil)
}
""",
    "api/other.go": """\
package api

import "example.com/other/http"

type Fake struct{}

func (f Fake) ServeHTTP(w http.ResponseWriter, r *http.Request) {}

func Other() {
	m := http.NewServeMux()
	m.HandleFunc("/other", page)
	http.HandleFunc("/otherdefault", page)
	http.Get("http://example.com/other")
	http.ListenAndServe(":83", m)
	srv := &http.Server{Addr: ":84", Handler: m}
	_ = srv
}
func otherMw(h http.Handler) http.Handler { return h }
""",
    "api/param.go": """\
package api

import "net/http"

func Take(h func(http.ResponseWriter, *http.Request), g http.Handler) {
	http.HandleFunc("/param", h)
	http.Handle("/paramg", g)
}
""",
    "api/server.go": """\
package api

import (
	"net/http"

	"example.com/other/store"
)

type Lister interface {
	List(w http.ResponseWriter, r *http.Request)
}

type base struct{ shared http.Handler }

type Server struct {
	base
	handler http.Handler
	written func(http.ResponseWriter, *http.Request)
	lister  Lister
	users   *Users
	client  *store.Client
	mux     *http.ServeMux
}

type Users struct{}

func (u *Users) List(w http.ResponseWriter, r *http.Request)      {}
func (u *Users) ServeHTTP(w http.ResponseWriter, r *http.Request) {}
func (s *Server) index(w http.ResponseWriter, r *http.Request)    {}

func NewServer() *Server { return &Server{} }

func logging(next http.Handler) http.Handler               { return next }
func with(n int) func(http.Handler) http.Handler           { return nil }
func (s *Server) auth(next http.HandlerFunc) http.HandlerFunc { return next }

func (s *Server) Routes() {
	mux := http.NewServeMux()
	mux.Handle("/typed", s.handler)
	mux.HandleFunc("/written", s.written)
	mux.Handle("/shared", s.shared)
	mux.HandleFunc("/index", s.index)
	mux.HandleFunc("/lister", s.lister.List)
	mux.HandleFunc("/users", s.users.List)
	mux.Handle("/client", http.HandlerFunc(s.client.List))
	http.ListenAndServe(":80", s.handler)
}

func Local() {
	s := NewServer()
	http.Handle("/local", s.handler)
	t := &Server{}
	http.HandleFunc("/composite", t.written)
}
""",
    "go.mod": """\
module example.com/app

go 1.22
""",
}

ECHO: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [go_basic@0.1.2, echo_basic@0.1.1]
values: {go_module: example.com/app}
""",
    "api/alias.go": """\
package api

import (
	"html/template"
	e4 "github.com/labstack/echo/v4"
	web "net/http"
	mw "github.com/labstack/echo/v4/middleware"
)

type Form struct{}

func Aliased() {
	r := e4.New()
	r.Use(mw.Logger())
	r.Renderer = &View{t: template.Must(template.New("page").ParseGlob("views/*.html"))}
	r.GET("/aliased", show)
	r.Add(web.MethodPost, "/posted", show)
	r.Add(e4.GET, "/const", show)
	r.GET("/lit", func(c e4.Context) error { f := Form{}; c.Bind(&f); return c.JSON(200, nil) })
	Mount(r)
}
func Mount(r *e4.Echo) { r.GET("/mounted", show) }
func show(c e4.Context) error {
	var f Form
	c.Bind(&f)
	c.Set("user", 1)
	c.Param("id")
	e4.BindBody(c, &f)
	return c.Render(200, "a.html", nil)
}
""",
    "api/nil.go": """\
package api

import "github.com/labstack/echo/v4"

func Nils(e *echo.Echo) {
	e.GET("/nil", nil)
	e.GET("/nilmw", show, nil)
	e.Use(nil)
	e.Group("/g", nil)
}
""",
    "api/other.go": """\
package api

import (
	"example.com/other/echo"
	"example.com/other/http"
	real "github.com/labstack/echo/v4"
)

func Other() {
	r := echo.New()
	r.GET("/other", showOther)
	q := real.New()
	q.Add(http.MethodGet, "/badconst", showOther)
	q.Add(echo.GET, "/badecho", showOther)
}
func MountOther(r *echo.Echo) { r.GET("/othermount", showOther) }
func showOther(c echo.Context) error {
	var f Other2
	c.Bind(&f)
	c.Set("otherkey", 1)
	c.QueryParam("otherq")
	echo.BindBody(c, &f)
	return c.Render(200, "b.html", nil)
}
""",
    "go.mod": """\
module example.com/app

go 1.22
""",
}


def _edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["kind"], edge["from"], edge["to"]) for edge in document["edges"]}


@pytest.fixture(scope="module")
def maps(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    found = {}
    for name, files in (("gin", GIN), ("nethttp", NETHTTP), ("echo", ECHO)):
        root = tmp_path_factory.mktemp(name)
        plant(root, files)
        found[name] = mapped(root)
    return found


def _routes(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {
        (kind, start.rsplit(" ", 1)[-1].rsplit("|", 1)[-1], end)
        for kind, start, end in _edges(document)
    }


API = "example.com/app/api"


@pytest.mark.parametrize(
    ("pack", "path", "kind", "end"),
    [
        ("gin", "/typed", "gin_handled_by", "go.name::github.com/gin-gonic/gin.HandlerFunc"),
        ("gin", "/shared", "gin_handled_by", "go.name::github.com/gin-gonic/gin.HandlerFunc"),
        ("gin", "/method", "gin_middleware", "go.name::github.com/gin-gonic/gin.HandlerFunc"),
        ("gin", "/lister", "gin_handled_by_method", f"go.interface_method::{API}.Lister.List"),
        ("gin", "/users", "gin_handled_by_method", f"go.method::{API}.Users.List"),
        (
            "gin",
            "/client",
            "gin_handled_by_method",
            "go.any_method::example.com/other/store.Client.List",
        ),
        (
            "gin",
            "/written",
            "gin_handled_by",
            f"go.func_value::{API}.Server.Routes|s.written",
        ),
        ("gin", "/method", "gin_middleware", f"go.func_value::{API}.Server.Routes|s.guard"),
        ("nethttp", "/typed", "nethttp_routes_to", "go.name::net/http.Handler"),
        ("nethttp", "/lister", "nethttp_routes_to", f"go.interface_method::{API}.Lister.List"),
        ("nethttp", "/users", "nethttp_routes_to", f"go.method::{API}.Users.List"),
        (
            "nethttp",
            "/written",
            "nethttp_routes_to",
            f"go.func_value::{API}.Server.Routes|s.written",
        ),
        ("nethttp", "/param", "nethttp_routes_to", f"go.func_value::{API}.Take|h"),
    ],
)
def test_a_field_ends_at_its_written_type_or_method(
    maps: dict[str, dict[str, Any]], pack: str, path: str, kind: str, end: str
) -> None:
    assert (kind, path, end) in _routes(maps[pack])


@pytest.mark.parametrize("pack", ["gin", "echo", "nethttp"])
def test_an_alias_of_the_framework_counts(maps: dict[str, dict[str, Any]], pack: str) -> None:
    ends = {end for _, path, end in _routes(maps[pack]) if path == "/aliased"}
    assert ends & {f"go.function::{API}.show", f"go.function::{API}.page"}


@pytest.mark.parametrize("pack", ["gin", "echo", "nethttp"])
def test_another_package_of_that_name_does_not(maps: dict[str, dict[str, Any]], pack: str) -> None:
    made = [node["id"] for node in maps[pack]["nodes"] if not node["id"].startswith("go.")]
    for path in ("/other", "/othermount", "/otherdefault", "/badconst", "/badecho"):
        assert not [each for each in made if each.endswith(path)], path
    assert not [each for each in made if "b.html" in each or "otherkey" in each]


@pytest.mark.parametrize("pack", ["gin", "echo", "nethttp"])
def test_nil_is_no_handler(maps: dict[str, dict[str, Any]], pack: str) -> None:
    assert not [node["id"] for node in maps[pack]["nodes"] if node["id"].endswith(".nil")]


UNDECLARED = """\
package a

import (
	. "fmt"
	"net/http"
	"net/http/pprof"
	"time"
)

func take(f func() time.Time) {}

func routes() {
	withAuth := func(h http.HandlerFunc) http.HandlerFunc { return h }
	mux := http.NewServeMux()
	mux.HandleFunc("/auth", withAuth(show))
	mux.HandleFunc("/cmd", pprof.Cmdline)
	Println("x")
	take(time.Now)
	time.Now()
}
func show(w http.ResponseWriter, r *http.Request) {}
"""


def test_a_name_no_file_declares_joins_only_where_the_code_writes_it(tmp_path: Path) -> None:
    settings = "periplus_version: 0\npacks: [nethttp_basic@0.1.1, go_basic@0.1.2]\n"
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": settings + "values: {go_module: example.com/app}\n",
            "a.go": UNDECLARED,
        },
    )
    document = mapped(tmp_path)
    names = {n["id"] for n in document["nodes"] if n["id"].startswith("go.name::")}
    assert not {name for name in names if "example.com/app" in name}
    edges = {(kind, end) for kind, _, end in _edges(document)}
    assert ("nethttp_routes_to", "go.function::net/http/pprof.Cmdline") in edges
    assert ("go_references", "go.function::time.Now") in edges
    assert ("go_calls", "go.function::fmt.Println") in edges


TWINS = """\
package a

import (
	"net/http"
	"time"

	"example.com/app/other"
	"github.com/gin-gonic/gin"
)

var clock = time.Now

func routes(mw gin.HandlerFunc) {
	r := gin.New()
	r.GET("/two", func(c *gin.Context) {}, func(c *gin.Context) {})
	r.GET("/three", func(c *gin.Context) {}, func(*gin.Context) { nil() }, func(c *gin.Context) {})
	r.GET("/named", func(c *gin.Context) {}, func(c *gin.Context) {}, mw)
}

func values(time struct{ Now func() }) {
	take(http.StatusOK, other.Fn, other.K, other.V, other.S{}, other.Gone, other.hidden)
	take(time.Now)
	client := http.DefaultClient
	take(client.Do)
}

func take(a ...any) {}
"""

OTHER = """\
package other

type S struct{}

const K = "k"

var V = 1

func Fn() {}
"""


@pytest.fixture(scope="module")
def twins(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("twins")
    settings = "periplus_version: 0\npacks: [gin_basic@0.1.1, go_basic@0.1.2]\n"
    plant(
        root,
        {
            ".periplus/settings.yml": settings + "values: {go_module: example.com/app}\n",
            "a.go": TWINS,
            "other/o.go": OTHER,
        },
    )
    return mapped(root)


def _numbers(document: dict[str, Any], kind: str) -> dict[str, list[int]]:
    """The numbers of the function literals each route has by a kind, by the route's path."""
    found: dict[str, list[int]] = {}
    for edge in document["edges"]:
        if edge["kind"] == kind:
            path = edge["from"].rsplit(" ", 1)[1]
            found.setdefault(path, []).append(int(edge["to"].rsplit("#", 1)[1]))
    return {path: sorted(numbers) for path, numbers in found.items()}


def test_the_last_of_two_literals_of_one_body_is_the_handler(twins: dict[str, Any]) -> None:
    handled = _numbers(twins, "gin_handled_by_literal")
    before = _numbers(twins, "gin_middleware_literal")
    assert {path: len(numbers) for path, numbers in handled.items()} == {"/two": 1, "/three": 1}
    assert {path: len(numbers) for path, numbers in before.items()} == {
        "/two": 1,
        "/three": 2,
        "/named": 2,
    }
    for path, (handler,) in handled.items():
        assert handler > max(before[path])


def test_an_exported_name_of_an_outside_package_used_as_a_value_is_referenced(
    twins: dict[str, Any],
) -> None:
    edges = {
        (e["from"].rsplit(".", 1)[1], e["to"])
        for e in twins["edges"]
        if e["kind"] == "go_references"
    }
    assert edges == {
        ("clock", "go.function::time.Now"),
        ("values", "go.const::net/http.StatusOK"),
        ("values", "go.var::net/http.DefaultClient"),
        ("values", "go.function::example.com/app/other.Fn"),
        ("values", "go.name::example.com/app/other.Gone"),
    }
    states = {n["id"]: n["state"] for n in twins["nodes"]}
    assert states["go.function::time.Now"] == "boundary"
