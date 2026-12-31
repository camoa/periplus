"""What the bundled rutters say about a listed library name, a parameter of the same name, an
import between scripts, a call inside a template literal and a changed route group."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import edges, map_project, mapped, nodes, plant
from test_demo_a_support import pin as pin_only

from periplus.cli import main

_VALUES = {"go_basic": "go_module: app", "typescript": "typescript_alias_root: src/"}
_JS = "js_basic@0.0.4"
_TS = ("typescript@0.3.1", _JS, "js_typescript_basic@0.0.1")


def pin(root: Path, *pins: str) -> None:
    """Pin the rutters, with the settings values those of them need."""
    pin_only(root, *pins)
    values = [_VALUES[p.partition("@")[0]] for p in pins if p.partition("@")[0] in _VALUES]
    settings = root / ".periplus/settings.yml"
    lines = [settings.read_text(), "values:\n" if values else "", *(f"  {v}\n" for v in values)]
    settings.write_text("".join(lines))


def test_a_parameter_named_dollar_is_a_held_function(tmp_path: Path) -> None:
    plant(tmp_path, {"a.js": "function go($) {\n  $('x');\n}\n$('y');\n"})
    pin(tmp_path, _JS)
    found = {(n, d["state"]) for n, d in nodes(mapped(tmp_path)).items() if "$" in n}
    assert found == {
        ("js.held_function::a.js|$", "unknown_boundary"),
        ("js.function::$", "unresolved"),
    }


def test_scripts_and_modules_import_each_other(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            "src/a.js": "import './b';\nimport {q} from './dom';\n"
            "import './gone';\nimport './a.css';\n",
            "src/b.js": "/** first */\nexport class B {}\n",
            "src/dom.ts": "export {B} from './b';\nexport const q = () => 1;\n",
        },
    )
    pin(tmp_path, *_TS)
    document = mapped(tmp_path)
    assert {e for e in edges(document) if "import" in e[0]} == {
        ("script_imports_script", "js.file::src/a.js", "js.file::src/b.js"),
        ("script_imports_script", "js.file::src/a.js", "js.file::src/gone"),
        ("script_imports_module", "js.file::src/a.js", "typescript.module::src/dom"),
        ("imports_script", "typescript.module::src/dom", "js.file::src/b.js"),
    }
    assert "typescript.module::src/b" not in nodes(document)


def test_a_call_in_a_template_literal_or_after_a_spread_is_a_call(tmp_path: Path) -> None:
    text = "function pick() {}\nfunction all() {}\nfunction no() {}\n"
    text += "function go() {\n  const s = 'no()';\n"
    text += "  return [`${pick()} no() ${'no()'}`, ...all()];\n}\n"
    plant(tmp_path, {"a.js": text, "b.ts": text})
    pin(tmp_path, *_TS)
    document = mapped(tmp_path)
    assert {t for _, f, t in edges(document, "js_calls") if f.endswith(":go")} == {
        "js.function::a.js:pick",
        "js.function::a.js:all",
    }
    called = {t for _, f, t in edges(document, "function_calls_function") if f.endswith(":go")}
    assert called == {"typescript.callable::b:pick", "typescript.callable::b:all"}


def test_a_changed_route_group_reaches_its_routes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    plant(
        tmp_path,
        {
            "go.mod": "module app\n\ngo 1.22\n\nrequire github.com/gin-gonic/gin v1.10.0\n",
            "main.go": 'package main\n\nimport "github.com/gin-gonic/gin"\n\n'
            "func show(c *gin.Context) {}\n\nfunc main() {\n\tr := gin.New()\n"
            '\tapi := r.Group("/api")\n\tapi.GET("/show", show)\n}\n',
        },
    )
    pin(tmp_path, "go_basic@0.1.2", "gin_basic@0.1.1")
    found = nodes(mapped(tmp_path))
    group = next(n for n, d in found.items() if d["type"] == "gin.group")
    monkeypatch.chdir(tmp_path)
    main(["affected", group, "--map", "map.json"])
    assert "GET /show  gin.route" in capsys.readouterr().out


def test_a_response_model_in_a_list_says_so(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            "app.py": "from fastapi import FastAPI\n\napp = FastAPI()\n\n\nclass Item: pass\n\n\n"
            "@app.get('/a', response_model=list[Item])\n@app.get('/b', response_model=Item)\n"
            "def read(): pass\n",
        },
    )
    pin(tmp_path, "python_basic@0.1.3", "fastapi_basic@0.1.1")
    found = [e for e in mapped(tmp_path)["edges"] if e["kind"] == "fastapi_response_model"]
    assert {(e["from"].rsplit("|", 1)[-1], e["to"]) for e in found} == {
        ("/a", "py.class::app.Item"),
        ("/b", "py.class::app.Item"),
    }
    assert [e.get("attributes") for e in found if e["from"].endswith("/a")] == [{"in": "list"}]
    assert not any(e.get("attributes") for e in found if e["from"].endswith("/b"))


def test_a_blade_view_reads_a_constant_and_calls_a_static_method(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            "app/P.php": "<?php\nnamespace App;\nclass B {\n    const VIEW = 'v';\n"
            "    public static function all() {}\n}\nclass P extends B {}\n",
            "resources/views/a.blade.php": "@if(can(\\App\\P::VIEW)) {{ \\App\\P::all() }} "
            "{{ \\App\\P::class }} {{ 'App\\P::NO' }} App\\P::OUT @endif\n",
        },
    )
    pin_only(tmp_path, "php_basic@0.5.2", "laravel_basic@0.1.2")
    document = mapped(tmp_path)
    view = "laravel.view::a"
    assert edges(document, "view_reads_constant") == {
        ("view_reads_constant", view, "php.class_constant::App\\B::VIEW")
    }
    assert edges(document, "view_calls_method") == {
        ("view_calls_method", view, "php.method::App\\B::all")
    }


@pytest.mark.parametrize(
    ("pins", "path", "text", "names"),
    [
        (("python_basic@0.1.3", "django_basic@0.1.1"), "templates/a.html",
         "{% for t in page.tags %}{{ page.x.y|f }} {{ 'a.b' }} c.d {% endfor %}",
         {"page.tags", "page.x", "page.x.y"}),
        (("python_basic@0.1.3", "flask_basic@0.1.1"), "templates/a.html",
         "{# n.o #}{{ topic.url }} {{ loop.index }}", {"topic.url"}),
        (("php_basic@0.5.2", "symfony_basic@0.1.1"), "templates/a.html.twig",
         "{{ post.title }}", {"post.title"}),
        (("php_basic@0.5.2", "laravel_basic@0.1.2"), "resources/views/a.blade.php",
         "@if($user->can('x')) {{ $loop->last }} $no->x @endif", {"$user->can"}),
    ],
)  # fmt: skip
def test_a_member_a_template_reads_on_a_variable_is_a_skipped_row(
    tmp_path: Path, pins: tuple[str, ...], path: str, text: str, names: set[str]
) -> None:
    plant(tmp_path, {path: text + "\n"})
    pin_only(tmp_path, *pins)
    rows = [why for _, _, _, why in map_project(tmp_path)[0].skipped]
    assert {why.split("`")[1] for why in rows} == names
