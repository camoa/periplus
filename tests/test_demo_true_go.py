"""A Go name ends at what the file's import path binds, and a set's key is the type it names."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, plant

GO = "periplus_version: 0\npacks: [go_basic@0.1.2]\nvalues: {go_module: shop.test}\n"


def test_a_package_name_no_import_path_binds_is_not_the_standard_librarys(
    tmp_path: Path,
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": GO,
            "go.mod": "module shop.test\n",
            "main.go": """package main

import (
	"time"

	"example.com/plugin-api"
	"shop.test/lib"
)

type P struct {
	h plugin.Plugin
	t time.Time
	plugin.Base
}

type K plugin.Kind

func (p *P) Run() {
	p.h.Send()
	p.t.Unix()
}
""",
            "lib/a.go": """package lib

import "plugin"
import gt "time"

type L struct {
	p plugin.Plugin
	w gt.Time
}
""",
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    unbound = "go.unbound_name::shop.test|plugin"
    assert {(s, t, ids[t]["state"]) for _, s, t in edges(document, "go_field_type")} == {
        ("go.field::shop.test.P.h", f"{unbound}.Plugin", "unresolved"),
        ("go.field::shop.test.P.t", "go.name::time.Time", "boundary"),
        ("go.field::shop.test/lib.L.p", "go.name::plugin.Plugin", "boundary"),
        ("go.field::shop.test/lib.L.w", "go.name::time.Time", "boundary"),
    }
    assert {t for _, _, t in edges(document, "go_embeds")} == {f"{unbound}.Base"}
    assert {t for _, _, t in edges(document, "go_underlying")} == {f"{unbound}.Kind"}


def test_the_key_of_a_set_is_no_type_when_it_is_a_type_parameter(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": GO,
            "go.mod": "module shop.test\n",
            "main.go": """package main

type T int

func uniq[T comparable](s []T) []T {
	m := make(map[T]struct{}, 2)
	return s
}

func plain() {
	m := make(map[T]struct{}, 2)
}
""",
        },
    )
    assert edges(mapped(tmp_path), "go_uses_type") == {
        ("go_uses_type", "go.function::shop.test.plain", "go.type::shop.test.T")
    }


def test_a_package_variable_or_constant_read_as_a_value_is_a_use_of_it(
    tmp_path: Path,
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": GO,
            "go.mod": "module shop.test\n",
            "a/a.go": """package a

const Max = 3
const Two = Max + 1
var App = 1
var Table = map[string]int{Name: Max}
const Name = "x"
var Port = 9

type C struct{ Port int }

func F(x int) int {
	c := C{Port: x}
	App = Max
	if x == Two { return c.Port }
	switch x {
	case Max:
	}
	return g(App)
}

func H(App int) int { return App }
""",
            "b/b.go": """package b

import "shop.test/a"
import z "shop.test/a"

type T struct{}

func (t *T) M() int {
	n := a.App.X
	n.Do(z.Max)
	return a.App
}

func N(a T) { _ = a.App }
var Q = a.Max
var h = func() { println(a.Table) }
""",
        },
    )
    document = mapped(tmp_path)
    ends = {(s.split("shop.test/")[1], t) for _, s, t in edges(document, "go_uses_value")}
    var, const = "go.var::shop.test/a.", "go.const::shop.test/a."
    assert ends == {
        ("a.Two", f"{const}Max"),
        ("a.Table", f"{const}Name"),
        ("a.Table", f"{const}Max"),
        ("a.F", f"{var}App"),
        ("a.F", f"{const}Max"),
        ("a.F", f"{const}Two"),
        ("b.T.M", f"{var}App"),
        ("b.T.M", f"{const}Max"),
        ("b.Q", f"{const}Max"),
        ("b.h", f"{var}Table"),
    }


def test_a_chained_call_is_the_method_of_the_result_type_the_project_writes(
    tmp_path: Path,
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": GO,
            "go.mod": "module shop.test\n",
            "a/a.go": """package a

import "net/http"

type B struct{ Base }
type Base struct{}
type I interface{ Next() *B }
type S struct{ b *B }

func New(x int) *B { return nil }
func (b *B) With(s string, f func()) *B { return b }
func (b *Base) Raw() *http.Request { return nil }
func (b *B) Any() I { return nil }
func (b *B) Write() {}

func (b *B) Own() {
	b.With("a", nil).Write()
}

func F(s *S) {
	New(g(1)).
		With("x(", func() { h(1) }).
		Any().
		Next().
		Write()
	s.b.With("", nil).Write()
	New(1).Raw().Context().Done()
}

func (s *S) G() {
	s.b.With("", nil).Write()
}
""",
            "b/b.go": """package b

import "shop.test/a"

func M() {
	a.New(1).Write()
	c := a.New(2)
	c.With("", nil).Write()
}
""",
        },
    )
    document = mapped(tmp_path)
    ends = {
        (s.split("shop.test/")[1], t.split("::")[1].replace("shop.test/", ""))
        for _, s, t in edges(document, "go_calls")
    }
    assert ends == {
        ("a.B.Own", "a.B.With"),
        ("a.B.Own", "a.B.Write"),
        ("a.F", "a.New"),
        ("a.F", "a.g"),
        ("a.F", "a.h"),
        ("a.F", "a.B.With"),
        ("a.F", "a.B.Any"),
        ("a.F", "a.I.Next"),
        ("a.F", "a.B.Write"),
        ("a.F", "a.Base.Raw"),
        ("a.F", "net/http.Request.Context"),
        ("a.S.G", "a.B.With"),
        ("a.S.G", "a.B.Write"),
        ("b.M", "a.New"),
        ("b.M", "a.B.Write"),
        ("b.M", "a.B.With"),
    }


def test_the_name_a_type_parameter_declares_is_no_use_of_a_value(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": GO,
            "go.mod": "module shop.test\n",
            "main.go": """package main

var Limit = 1

type Stack[Limit any] struct{ items []Limit }

func Keep[Limit any](v Limit) {}

func Read() int { return Limit }
""",
        },
    )
    assert {(s, t) for _, s, t in edges(mapped(tmp_path), "go_uses_value")} == {
        ("go.function::shop.test.Read", "go.var::shop.test.Limit")
    }
