"""A written use no rule could join leaves an end: a call site or an unresolved name."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import edges, mapped, pin, plant

SETTINGS = ".periplus/settings.yml"

GO_ROOT: dict[str, str] = {
    "nethttp": 'import "net/http"\n\nfunc main() { http.HandleFunc("/", nil) }\n',
    "gin": 'import "github.com/gin-gonic/gin"\n\nfunc main() { gin.Default() }\n',
    "echo": 'import "github.com/labstack/echo/v4"\n\nfunc main() { echo.New() }\n',
}


@pytest.mark.parametrize("stack", sorted(GO_ROOT))
def test_a_go_template_calls_the_functions_a_func_map_adds(stack: str, tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: f"""\
periplus_version: 0
packs: [{stack}_basic@0.1.1]
values: {{go_module: example.com/app}}
""",
            "main.go": "package main\n\n" + GO_ROOT[stack],
            "view/funcs.go": """\
package view

import (
	"html/template"
	"example.com/app/text"
)

func crop(s string) string { return s }

type set struct{ base string }

func (f set) All(crop2 string) template.FuncMap {
	return template.FuncMap{
		"crop": crop,
		"slug": text.Slug,
		"base": f.base,
		"yell": func(s string) string { return s },
		"held": crop2,
	}
}

var other = map[string]any{"notone": crop}
""",
            "text/text.go": "package text\n\nfunc Slug(s string) string { return s }\n",
            "templates/a.html": """\
{{/* crop */}}crop
{{ crop .Title }} {{ .Body | slug }} {{ if and (yell "a base b") .held }}{{ end }}
{{ range $crop := .Items }}{{ len $crop }}{{ printf "%s" `held` }}{{ end }}
{{ notone .X }}{{ crop "one-two-three" }}{{ crop "go-on" }}{{ crop `raw-word` }}
""",
        },
    )
    drawn = mapped(tmp_path)
    page, name, view = f"{stack}.template::templates/a.html", f"{stack}.template_function::", (
        "::example.com/app/view."
    )
    uses = f"{stack}_uses_template_function"
    assert edges(drawn, uses) == {
        (uses, page, f"{name}{called}") for called in ("crop", "slug", "yell", "notone")
    }
    states = {node["id"]: node["state"] for node in drawn["nodes"]}
    assert states[f"{name}notone"] == "unresolved"
    assert states[f"{name}yell"] == "mapped"
    held = f"{stack}_template_function_is"
    assert edges(drawn, held) == {
        (held, f"{name}crop", f"go.function{view}crop"),
        (held, f"{name}slug", "go.function::example.com/app/text.Slug"),
    }
    added = f"{stack}_template_function_added_by"
    assert edges(drawn, added) == {
        (added, f"{name}{key}", f"go.method{view}set.All")
        for key in ("crop", "slug", "base", "yell", "held")
    }


JINJA = "{{ x|trim }} {{ x|money }} {% if x is defined and x is online %}{% endif %} {{ foo() }}\n"
TWIG = "{{ x|raw }} {{ x|money }} {{ x|trans }} {{ foo() }}\n"


@pytest.mark.parametrize(
    ("files", "kind", "ends"),
    [
        (
            {
                SETTINGS: "periplus_version: 0\npacks: [flask_basic@0.1.1]\n",
                "app/__init__.py": "from flask import Flask\napp = Flask(__name__)\n",
                "app/templates/a.html": JINJA,
            },
            "flask_uses_template_name",
            {"flask.template_name::filter|money", "flask.template_name::test|online"},
        ),
        (
            {
                SETTINGS: "periplus_version: 0\npacks: [fastapi_basic@0.1.1]\n",
                "main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
                "templates/a.html": JINJA,
            },
            "fastapi_uses_template_name",
            {"fastapi.template_name::filter|money", "fastapi.template_name::test|online"},
        ),
        (
            {
                SETTINGS: "periplus_version: 0\npacks: [symfony_basic@0.1.1]\n",
                "src/Kernel.php": "<?php\nnamespace App;\nclass Kernel {}\n",
                "templates/a.html.twig": TWIG,
            },
            "symfony_template_calls",
            {"symfony.twig_callable::filter|money"},
        ),
    ],
    ids=["flask", "fastapi", "symfony"],
)
def test_a_filter_nothing_provides_is_unresolved(
    files: dict[str, str | bytes], kind: str, ends: set[str], tmp_path: Path
) -> None:
    plant(tmp_path, files)
    assert {end for _, _, end in edges(mapped(tmp_path), kind)} == ends


def test_python_annotations_name_every_type_they_write(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
            "shop/__init__.py": "",
            "shop/kinds.py": "Row = dict[str, int]\nclass Page: pass\nclass Shop: pass\n",
            "shop/api.py": """\
from typing import Callable, Optional
from shop import kinds
from shop.kinds import Page, Row, Shop
Own = list[int]
def one() -> Page[int]: pass
def two() -> kinds.Page[Shop]: pass
def three(*args: Shop, **kw: Page): pass
def four(rows: list[Row], own: dict[str, Own]): return Row
def five() -> Optional[Shop]: pass
def six() -> list[Page[Shop]]: pass
def seven() -> dict[str, Shop] | None: pass
def nine() -> list[Shop | None]: pass
def eight() -> Callable[[Shop, Page], int]: pass
""",
        },
    )
    kinds, api = "shop.kinds.", "py::shop.api."
    assert {(a, b) for _, a, b in edges(mapped(tmp_path), "py_uses") if a.startswith(api)} == {
        (f"{api}one", f"py.class::{kinds}Page"),
        (f"{api}two", f"py.class::{kinds}Page"),
        (f"{api}two", f"py.class::{kinds}Shop"),
        (f"{api}three", f"py.class::{kinds}Shop"),
        (f"{api}three", f"py.class::{kinds}Page"),
        (f"{api}four", f"py.variable::{kinds}Row"),
        (f"{api}four", "py.variable::shop.api.Own"),
        (f"{api}six", f"py.class::{kinds}Page"),
        (f"{api}six", f"py.class::{kinds}Shop"),
        (f"{api}seven", f"py.class::{kinds}Shop"),
        (f"{api}nine", f"py.class::{kinds}Shop"),
        (f"{api}eight", f"py.class::{kinds}Shop"),
        (f"{api}eight", f"py.class::{kinds}Page"),
        (f"{api}eight", "py::typing.Callable"),
    }


def test_a_php_call_on_a_value_of_unknown_type_keeps_its_site(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [php_basic@0.5.2]\n",
            "src/A.php": """\
<?php
namespace App;
class Label {}
#[Tag(name: new Label('x'))]
class A {
  public function run($request, $rows) {
    $request->query->get('a');
    $request?->user?->name();
    $rows['x']->label();
    $this->rows->all();
    $this->rows?->first();
    self::it()->query->get();
    self::$pool->take();
    $this->queries->pages->all();
    new Label();
  }
}
function go($x, $rows) {
  make()->save();
  make()->query->get();
  $x->field->first();
  $rows[0]?->label();
}
""",
        },
    )
    drawn = mapped(tmp_path)
    sites = {end.removeprefix("php.call_site::") for _, _, end in edges(drawn, "has_call_site")}
    assert {
        "App\\A::run::$request->query->get",
        "App\\A::run::$request?->user?->name",
        "App\\A::run::[]->label",
        "App\\A::run::$this->rows?->first",
        "App\\A::run::()->get",
        "App\\A::run::self::$pool->take",
        "App\\A::run::$this->queries->pages->all",
        "App\\go::()->save",
        "App\\go::()->get",
        "App\\go::$x->field->first",
        "App\\go::[]?->label",
    } <= sites
    label = "php.type::App\\Label"
    assert [a for _, a, b in edges(drawn, "uses_type") if b == label] == ["php.type::App\\A"]


def test_a_typescript_name_of_a_file_the_map_leaves_out_is_a_left_out_name(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: """\
periplus_version: 0
packs: [typescript@0.3.1]
values: {typescript_alias_root: js}
exclude: [js/copied/**]
""",
            "tsconfig.json": """\
{"compilerOptions": {"paths": {"core": ["./js/copied/index.ts"], "copied/*": ["./js/copied/*"]}}}
""",
            "js/copied/index.ts": "export class Editor {}\nexport function root() {}\n",
            "js/copied/list.ts": "export function item() {}\n",
            "js/a.ts": """\
import {Editor, root} from "core";
import {item} from "copied/list";
export function open(editor: Editor) {
    root();
}
item();
""",
        },
    )
    drawn = mapped(tmp_path)
    outside = "typescript.left_out_name::"
    assert {
        (kind, end)
        for kind in ("function_calls_function", "module_calls_function", "uses_type_name")
        for _, _, end in edges(drawn, kind)
    } == {
        ("function_calls_function", f"{outside}core:root"),
        ("module_calls_function", f"{outside}copied/list:item"),
        ("uses_type_name", f"{outside}core:Editor"),
    }


def test_a_typescript_type_inside_type_arguments_is_no_call(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [typescript@0.3.1]\n"
            "values: {typescript_alias_root: js}\n",
            "js/a.ts": """\
import {IValue, make} from "mobx";
const cache = new Map<number, IValue<Array<string>>>();
const held = make<Map<string, IValue<number>>>(1);
""",
        },
    )
    drawn = mapped(tmp_path)
    assert not edges(drawn, "module_calls_function")
    assert {end for _, _, end in edges(drawn, "function_calls_function")} == {
        "typescript.outside_name::mobx:make"
    }


def test_a_typescript_arrow_ends_its_head_at_its_own_arrow(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [typescript@0.3.1]\n"
            "values: {typescript_alias_root: js}\n",
            "js/a.ts": """\
import {Page} from "puppeteer";
export const call = (page: Page): Promise<string> =>
    page.wait((text: string) => !text, 1);
export const braced = (page: Page): string => page.each((one) => {
    return one;
});
export const either = (page: Page): string => page ? page.each((one) => one.go(1)) : "";
export const maker = (page: Page): ((a: string) => string) => {
    return page.go(1);
};
const curried =
    (page: Page): (() => Promise<void>) =>
    async () => {
        await call(page);
    };
""",
        },
    )
    drawn = mapped(tmp_path)
    assert {start for _, start, _ in edges(drawn, "uses_type_name")} == {
        f"typescript.callable::js/a:{name}"
        for name in ("call", "braced", "either", "maker", "curried")
    }
    assert edges(drawn, "function_calls_function") == {
        (
            "function_calls_function",
            "typescript.callable::js/a:curried",
            "typescript.callable::js/a:call",
        )
    }


def test_a_flask_render_of_a_template_no_file_has_ends_unresolved(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [flask_basic@0.1.1]\n",
            "templates/base.html": "{% extends 'gone.html' %}\n",
            "web.py": """\
from flask import Flask, render_template
app = Flask(__name__)
def home():
    return render_template("lost.html")
""",
        },
    )
    drawn = mapped(tmp_path)
    assert {end for _, _, end in edges(drawn) if end.startswith("flask.template::")} == {
        "flask.template::lost.html",
        "flask.template::gone.html",
    }


def test_a_script_template_that_starts_with_a_comment_keeps_its_name(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            SETTINGS: "periplus_version: 0\npacks: [fastapi_basic@0.1.1, js_basic@0.0.4]\n",
            "templates/worker.js": "// {{ version }}\nself.x = 1;\n",
            "web.py": """\
from fastapi.templating import Jinja2Templates
templates = Jinja2Templates(directory="templates")
def worker(request):
    return templates.TemplateResponse(request, "worker.js")
""",
        },
    )
    assert ("fastapi_renders", "py::web.worker", "fastapi.template::templates/worker.js") in edges(
        mapped(tmp_path)
    )


def test_python_a_module_variable_read_as_a_value(tmp_path: Path) -> None:
    plant(tmp_path, {
        "conf.py": "LIMIT = 3\nCOLORS = {}\n",
        "app.py": "from conf import LIMIT\n\nSIZE = 2\nDEBUG = False\nNAMES = []\n\n\n"
                  "def read(rows):\n    if DEBUG and not SIZE:\n        return rows[:LIMIT]\n"
                  "    return NAMES.index(rows)\n\n\n"
                  "def hides(SIZE):\n    return SIZE\n\n\n"
                  "class Box:\n    SIZE = 9\n    LIMIT = 1\n    WIDTH = SIZE\n    TOP = LIMIT\n",
    })
    pin(tmp_path, "python_basic@0.1.3")
    uses = {(a, b) for kind, a, b in edges(mapped(tmp_path)) if kind == "py_uses"}
    assert uses == {
        ("py::app.read", "py.variable::app.DEBUG"),
        ("py::app.read", "py.variable::app.SIZE"),
        ("py::app.read", "py.variable::app.NAMES"),
        ("py::app.read", "py.variable::conf.LIMIT"),
    }
