"""Go: which code names a struct's field, and which type the code gives where an interface stands.

A field use is typed by what the code writes for the value before the dot. That a type meets an
interface is written nowhere in Go, but a value of it given where the interface is declared is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import mapped, plant

P = "example.com/app"
FILES: dict[str, str | bytes] = {
    ".periplus/settings.yml": f"""\
periplus_version: 0
packs: [go_basic@0.1.2]
values: {{go_module: {P}}}
""",
    "conf/conf.go": """\
package conf

type Server struct{ Port int }
type Base struct{ Debug bool }
type Conf struct {
	Base
	Dir    string
	Server Server
	Other  string
}

var App Conf
var Lit = &Conf{Dir: "x"}

func Get() (*Conf, []string) { return &Conf{Other: "o"}, nil }
func (c *Conf) Set() { read(&c.Dir) }
func read(s *string) {}
func inPackage() bool { return App.Dir == "" && Lit.Other == "" }
""",
    "use/use.go": """\
package use

import "example.com/app/conf"

func param(c conf.Conf) string { return c.Dir }
func local() string {
	c, logs := conf.Get()
	_ = logs
	return c.Dir
}
func chain(c *conf.Conf) int { return c.Server.Port }
func promoted(c *conf.Conf) bool { return c.Debug }
func outside() string { return conf.App.Dir }

type other struct{ Dir string }

func hidden(c *conf.Conf, os []other) {
	for _, c := range os {
		println(c.Dir)
	}
}
func called(c *conf.Conf) { c.Set() }
""",
    "use/given.go": """\
package use

import "example.com/app/port"

type A struct{}
type B struct{}
type C struct{}
type D struct{}
type E struct{}
type F struct{}
type G struct{}
type H struct{}
type MyErr struct{}

var _ port.Port = (*A)(nil)

func make1() port.Port { return &B{} }
func (a A) make2() (port.Port, error) {
	c := &C{}
	return c, nil
}
func failing() (port.Port, error) { return nil, &MyErr{} }
func passes(p port.Port) { port.Take(1, D{}); port.Take(2, p) }
func inside() port.Port {
	f := func() any { return E{} }
	f()
	return nil
}
func declared() {
	var p port.Port = new(F)
	_ = p
}
func plain() *G { return &G{} }
func takes(p port.Port) {}
func gives() { takes(H{}) }
""",
    "port/port.go": """\
package port

type Port interface{ Open() }

func Take(n int, p Port) {}
""",
}


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root: Path = tmp_path_factory.mktemp("go")
    plant(root, FILES)
    return mapped(root)


def _ends(document: dict[str, Any], kind: str) -> set[tuple[str, str]]:
    return {
        (
            e["from"].split("::")[1].removeprefix(P + "/"),
            e["to"].split("::")[1].removeprefix(P + "/"),
        )
        for e in document["edges"]
        if e["kind"] == kind
    }


def test_a_field_named_on_a_value_whose_type_is_written_has_an_edge(
    document: dict[str, Any],
) -> None:
    """Not the c of the range, whose type no code writes, nor a method called."""
    assert _ends(document, "go_uses_field") == {
        ("conf.Conf.Set", "conf.Conf.Dir"),
        ("conf.Get", "conf.Conf.Other"),
        ("conf.Lit", "conf.Conf.Dir"),
        ("conf.inPackage", "conf.Conf.Dir"),
        ("conf.inPackage", "conf.Conf.Other"),
        ("use.param", "conf.Conf.Dir"),
        ("use.local", "conf.Conf.Dir"),
        ("use.chain", "conf.Conf.Server"),
        ("use.chain", "conf.Server.Port"),
        ("use.promoted", "conf.Base.Debug"),
        ("use.outside", "conf.Conf.Dir"),
    }


def test_a_type_given_where_an_interface_is_declared_has_an_edge_to_it(
    document: dict[str, Any],
) -> None:
    """Not the second value returned, nor what a function inside the function returns."""
    assert _ends(document, "go_given_as") == {
        ("use.A", "port.Port"),
        ("use.B", "port.Port"),
        ("use.C", "port.Port"),
        ("use.D", "port.Port"),
        ("use.F", "port.Port"),
        ("use.H", "port.Port"),
    }
