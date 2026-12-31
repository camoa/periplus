"""A type written anywhere is a use of it, so ``periplus affected`` on the type names who writes it.

Each stack's own rules read every place its code writes a type or a class, and end nowhere on a
name the code does not declare as one.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import edges, map_project, mapped, pin, plant, rutter


def uses(root: Path, kind: str) -> set[tuple[str, str]]:
    return {(start, end) for _, start, end in edges(mapped(root), kind)}


GO: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [go_basic@0.1.2]
values: {go_module: example.com/app}
""",
    "model/model.go": """\
package model

type Health struct{}
type User struct{}
type Store interface{ Get() *User }
type Kind string
type Page[T any] struct{ Items []T }

func Of[T any](v T) T { return v }
""",
    "api/api.go": """\
package api

import "example.com/app/model"

type API struct {
	DB    model.Store
	ByKey map[string][]*model.User
}

var known = []model.Kind{"a"}

func literal() any        { return &model.Health{} }
func result() *model.User { return nil }
func param(u ...model.User) {}
func local()              { var h model.Health; _ = h }
func assert(v any)        { _ = v.(model.Store) }
func convert(s string)    { _ = model.Kind(s) }
func generic() any        { return model.Page[model.User]{} }
func made() any           { return make([]model.Kind, 1) }
func called()             { model.Of[model.Kind]("a") }
func shadow(model struct{ User int }) int { return model.User }
func none()               {}

func held() any { return &struct { model.Health; Of []model.User }{} }
func inside() {
	type item struct{ Kind model.Kind }
	type line struct { model.Health; By *model.User; Items []item; First item }
	_ = struct{ item }{}
}
""",
}


def test_go_writes_a_type(tmp_path: Path) -> None:
    plant(tmp_path, GO)
    found = {
        (start.partition("app/api.")[2], end.partition("app/model.")[2])
        for start, end in uses(tmp_path, "go_uses_type")
        if "app/api." in start
    }
    assert found == {
        ("API", "User"), ("known", "Kind"),
        ("literal", "Health"), ("result", "User"), ("param", "User"), ("local", "Health"),
        ("assert", "Store"), ("generic", "Page"), ("generic", "User"),
        ("made", "Kind"), ("called", "Kind"),
        # A struct with no name, and a type declared inside the function, make no node.
        ("held", "Health"), ("held", "User"), ("inside", "Health"), ("inside", "User"),
        ("inside", "Kind"),
    }
    # A conversion and a field's own type have the edges they had, and a type declared inside a
    # function is no type of the package.
    document = mapped(tmp_path)
    assert not [end for _, _, end in edges(document) if end.endswith(".item")]
    at, to = "example.com/app/api.", "example.com/app/model."
    assert {
        ("go_calls", f"go.function::{at}convert", f"go.type::{to}Kind"),
        ("go_field_type", f"go.field::{at}API.DB", f"go.interface::{to}Store"),
    } <= edges(document)


PHP: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [php_basic@0.5.2]\n",
    "src/A.php": """\
<?php
namespace App;
use App\\Mail\\Sender;
use Lib\\Gone;
class Item {
  public static int $n = 0;
  public static function make(): static { return new static; }
}
class Fail extends \\Exception {}
#[\\Attribute] class Mark {}
interface Box {}
#[Mark] class Uses {
  private ?Item $item;
  function param(Item|Box $a) {}
  function ret(): ?Item { return null; }
  function caught() { try { } catch (Fail | \\LogicException $e) {} }
  function tested($a, $b) { return $a instanceof Box || $a instanceof $b; }
  function called() { Item::make(); self::none(); }
  function counted() { return Item::$n; }
  function outside(Gone $g) {}
  static function none(int $a, string $b): void {}
}
""",
}


def test_php_writes_a_class(tmp_path: Path) -> None:
    plant(tmp_path, PHP)
    found = {
        (start.partition("App\\Uses")[2], end.partition("::")[2])
        for start, end in uses(tmp_path, "uses_type")
        if "App\\Uses" in start
    }
    assert found == {
        ("", "App\\Mark"), ("", "App\\Item"),
        ("::param", "App\\Item"), ("::param", "App\\Box"), ("::ret", "App\\Item"),
        ("::caught", "App\\Fail"), ("::caught", "LogicException"), ("::tested", "App\\Box"),
        ("::called", "App\\Item"), ("::counted", "App\\Item"), ("::outside", "Lib\\Gone"),
    }


PYTHON: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
    "shop/__init__.py": "",
    "shop/models.py": "class Shop:\n    OPEN = 1\nLIMIT = 3\ndef show(): pass\n",
    "shop/views.py": """\
import os
from typing import Literal
from shop.models import LIMIT, Shop, show

class View:
    model = Shop
    limit = LIMIT

class Local: ...

def nested(a: dict[str, list[Shop]]): ...
def quoted(a: list["Shop"]): ...
def returned() -> dict[str, list[Shop]]: ...
def variable():
    x: list[Shop] = []
def tested(x): return isinstance(x, (Shop, Local))
def listed(): return [show]
def default(a=Shop): ...
def dotted(): return Shop.OPEN
def keyed(d): return d[Shop]
def missing(a: list[Gone]): ...
def outside(): run(os.environ)

def shadowed(Shop): run(Shop)
def literal(a: Literal["Shop"]) -> Literal["Shop"]: ...
class Me:
    def it(self): run(self)
def comment(): run("Shop")  # Shop
""",
}


def test_python_names_a_class_or_a_function(tmp_path: Path) -> None:
    plant(tmp_path, PYTHON)
    document = mapped(tmp_path)
    found = {
        (start.rpartition("shop.views.")[2], end.partition("::")[2])
        for _, start, end in edges(document, "py_uses")
    }
    shop = "shop.models.Shop"
    assert found == {
        *((name, shop) for name in (
            "View", "nested", "quoted", "returned", "variable", "tested", "default", "dotted",
            "keyed",
        )),
        ("tested", "shop.views.Local"), ("listed", "shop.models.show"),
        ("View", "shop.models.LIMIT"), ("dotted", "shop.models.Shop.OPEN"),
        ("missing", "shop.views.Gone"), ("outside", "os.environ"), ("literal", "typing.Literal"),
    }
    assert not edges(document, "py_returns")


#: Go's grammar writes a type as a node of its own, whatever holds it.
KIT = "pack: kit\nversion: 0.0.1\ndepends: [go_basic]\n"
WRITES = """\
node_types:
- {{name: kit.type_name, id_namespace: kit.type_name}}
edge_kinds:
- {{kind: writes_type, from: [go.function, go.package], to: kit.type_name, description: writes it}}
rules:
- rule: writes_type
  reads: file
  in: [go_source]
  match:
    {shape}
    name_child: {name}
    filetype: go
    where: [{{not_within: [{{type: type_spec, field: name, direct: true}}]}}]
  {emits}
  confidence: declared
"""
EDGE = (
    "emits: [{edge: {kind: writes_type, from: enclosing_declaration, "
    "to: {types: [kit.type_name], resolve: [prefix_with: namespace], separator: '/'}}}]"
)


DECLARES = "id: {from: declared_name}\n  emits: [{node: {type: kit.type_name}}]"


def written(
    root: Path, name: str, shape: str = "reference: type_identifier", emits: str = EDGE
) -> str:
    """Map a Go file with a rutter whose one rule reads ``name``; the first problem's message."""
    rutter(root, "kit", KIT, {"types.yaml": WRITES.format(shape=shape, name=name, emits=emits)})
    pin(root, "go_basic@0.1.2", "kit@0.0.1")
    settings = root / ".periplus/settings.yml"
    settings.write_text(settings.read_text() + "values: {go_module: example.com/app}\n")
    source = "package a\n\ntype Item struct{}\n\nfunc F(i []Item) Item { return i[0] }\n"
    plant(root, {"a/a.go": source})
    report, document = map_project(root)
    if report.problems or report.not_executed:
        return str((*report.problems, *report.not_executed)[0].message)
    found = [edge for edge in document["edges"] if edge["kind"] == "writes_type"]
    assert {edge["to"].rpartition("/")[2] for edge in found} == {"a.Item"}
    return ""


def test_the_matched_node_is_the_name(tmp_path: Path) -> None:
    assert written(tmp_path, "itself") == ""


@pytest.mark.parametrize(
    ("name", "shape", "emits", "message"),
    [
        ("[itself, name]", "reference: type_identifier", EDGE, "itself is the whole matched node"),
        ("[name, itself]", "reference: type_identifier", EDGE, "itself is the whole matched node"),
        ("itself", "declaration: type_spec", DECLARES, "itself, no field"),
    ],
)
def test_itself_is_refused_where_it_means_nothing(
    tmp_path: Path, name: str, shape: str, emits: str, message: str
) -> None:
    assert message in written(tmp_path, name, shape, emits)
