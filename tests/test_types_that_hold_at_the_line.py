"""What python_basic and php_basic say about a name at one line: the type that holds there, a name
written without a call, a reserved type word, and a name inside a listed or a required package."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import edges, mapped, nodes, pin, plant

SHOP = (
    "class A:\n    lim = 1\n    def m(self): pass\n\n\n"
    "class B:\n    lim = 2\n    def m(self): pass\n"
)


def _python(root: Path, body: str, more: dict[str, str] | None = None) -> dict[str, Any]:
    plant(root, {"shop.py": SHOP, "use.py": "from shop import A, B\n\n\n" + body, **(more or {})})
    pin(root, "python_basic@0.1.3")
    return mapped(root)


def _at(document: dict[str, Any], kind: str) -> set[tuple[int, str]]:
    return {
        (place["line"], edge["to"])
        for edge in document["edges"]
        if edge["kind"] == kind
        for place in edge["locations"]
        if place["file"].startswith("use.")
    }


def test_a_parameter_has_its_annotation_until_it_is_given_another_value(tmp_path: Path) -> None:
    document = _python(tmp_path, "def f(x: A, y):\n    x.m()\n    x = y\n    x.m()\n    x.lim\n")
    assert _at(document, "py_calls") == {(5, "py::shop.A.m")}
    assert _at(document, "py_reads_attribute") == set()


def test_an_isinstance_test_says_the_class_where_it_holds(tmp_path: Path) -> None:
    document = _python(
        tmp_path,
        "def f(x: A):\n    if isinstance(x, B):\n        x.m()\n        x.lim\n    x.m()\n"
        "    if not isinstance(x, B):\n        return\n    x.m()\n",
    )
    calls = {(n, t) for n, t in _at(document, "py_calls") if "builtins" not in t}
    assert calls == {(6, "py::shop.B.m"), (8, "py::shop.A.m"), (11, "py::shop.B.m")}
    assert _at(document, "py_reads_attribute") == {(7, "py.variable::shop.B.lim")}


def test_a_name_given_two_classes_is_neither(tmp_path: Path) -> None:
    document = _python(
        tmp_path,
        "v = A()\nv = B()\nv.m()\n\n\nclass C:\n    def a(self):\n        self.q = A()\n"
        "    def b(self):\n        self.q = B()\n        self.q.m()\n",
    )
    assert _at(document, "py_calls") == set()


def test_a_call_inside_brackets_is_a_call_and_no_plain_use(tmp_path: Path) -> None:
    document = _python(
        tmp_path,
        "import random\n\n\ndef f(rows):\n    return rows[random.randint(1, 2)]\n\n\n"
        "def g(rows):\n    return rows[A]\n",
    )
    assert _at(document, "py_calls") == {(8, "py::random.randint")}
    assert _at(document, "py_uses") == {(12, "py.class::shop.A")}


def test_a_class_or_a_method_written_as_a_value_is_a_use(tmp_path: Path) -> None:
    document = _python(
        tmp_path,
        "class C:\n    def go(self): pass\n    alias = go\n    def f(self, t):\n"
        "        if t is A:\n            return self.go\n        for q in (B,): print(q)\n",
    )
    assert _at(document, "py_uses") >= {
        (6, "py::use.C.go"),
        (8, "py.class::shop.A"),
        (9, "py::use.C.go"),
        (10, "py.class::shop.B"),
    }


def test_a_name_inside_a_listed_module_or_a_required_package_is_a_boundary(tmp_path: Path) -> None:
    document = _python(
        tmp_path,
        "import PIL.Image\nimport flask_login\nimport subprocess\nimport absent\n\n\n"
        "def f():\n    subprocess.STARTUPINFO()\n    flask_login.current()\n"
        "    PIL.Image.open('a')\n    absent.go()\n",
        {
            "pyproject.toml": '[project]\nname = "x"\ndependencies = [\n  "Flask-Login>=1",\n'
            '  "pillow",\n]\n'
        },
    )
    found = nodes(document)
    states = {t: found[t]["state"] for _, t in _at(document, "py_calls")}
    assert states == {
        "py::subprocess.STARTUPINFO": "boundary",
        "py::flask_login.current": "boundary",
        "py::PIL.Image.open": "boundary",
        "py::absent.go": "unresolved",
    }


PHP = """<?php
namespace App;
trait A { public function m() {} }
trait B { public function m() {} }
class C {
  use A, B { A::m insteadof B; A::m as protected n; }
  public function go(self $c, string|array|NULL $x, ?SELF $d): Null|string {
    $c->go2(); $d->go2(); $this->n();
  }
  public function go2() {}
}
"""


def test_reserved_type_words_name_no_class_and_self_is_the_class(tmp_path: Path) -> None:
    plant(tmp_path, {"use.php": PHP})
    pin(tmp_path, "php_basic@0.5.2")
    document = mapped(tmp_path)
    assert not [t for t in nodes(document) if t.lower().endswith(("\\null", "\\self", "\\array"))]
    assert _at(document, "uses_type") == set()
    calls = {(n, t) for n, t in _at(document, "calls")}
    assert calls == {(8, "php.method::App\\C::go2"), (8, "php.method::App\\C::n")}


def test_a_trait_adaptation_reads_no_constant(tmp_path: Path) -> None:
    plant(tmp_path, {"use.php": PHP})
    pin(tmp_path, "php_basic@0.5.2")
    document = mapped(tmp_path)
    assert _at(document, "reads_constant_of") == _at(document, "reads_constant") == set()
    adapted = ("excludes_trait_member", "aliases_method")
    kinds = {(kind, end) for kind, _, end in edges(document) if kind in adapted}
    assert kinds == {
        ("excludes_trait_member", "php.type::App\\B"),
        ("aliases_method", "php.method::App\\A::m"),
    }


def _pin_with(root: Path, pack: str, value: str) -> None:
    settings = f"periplus_version: 0\npacks: [{pack}]\nvalues: {{{value}}}\n"
    plant(root, {".periplus/settings.yml": settings})


def test_a_go_name_is_outside_where_go_mod_requires_its_module(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            "go.mod": "module ex.com/app\n\nrequire (\n\tex.com/kit v1.0.0\n)\n"
            "require ex.com/one v1.0.0\n",
            "main.go": 'package main\n\nimport (\n\t"ex.com/kit/sub"\n\t"ex.com/kitten"\n'
            '\t"ex.com/one"\n)\n\n'
            "func main() {\n\tsub.Do()\n\tkitten.Do()\n\tone.Do()\n}\n",
        },
    )
    _pin_with(tmp_path, "go_basic@0.1.2", "go_module: ex.com/app")
    states = {key: node["state"] for key, node in nodes(mapped(tmp_path)).items()}
    assert states["go.name::ex.com/kit/sub.Do"] == "boundary"
    assert states["go.name::ex.com/one.Do"] == states["go.package::ex.com/one"] == "boundary"
    assert states["go.name::ex.com/kitten.Do"] == "unresolved"


def test_a_name_of_a_package_package_json_lists_is_outside(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            "package.json": '{"dependencies": {"kit": "^1", "own": "workspace:*"}}\n',
            "src/a.ts": "import {cut} from 'kit/hand';\nimport {bend} from 'other';\n"
            "import {own} from 'own';\nimport {join} from 'path';\n"
            "export function run() { cut(); bend(); own(); join(); }\n",
        },
    )
    _pin_with(tmp_path, "typescript@0.3.1", "typescript_alias_root: src/")
    states = {key: node["state"] for key, node in nodes(mapped(tmp_path)).items()}
    ends = {key.split("::")[1]: s for key, s in states.items() if "outside_name" in key}
    assert ends == {
        "kit/hand:cut": "boundary",
        "other:bend": "unresolved",
        "own:own": "unresolved",
        "path:join": "boundary",
    }


def test_a_comprehension_s_own_name_is_not_the_parameter(tmp_path: Path) -> None:
    """``x`` in ``[x.go() for x in rows]`` is a row, and after the brackets it is the parameter."""
    body = "def f(x: A, rows):\n    names = [x.m() for x in rows]\n    x.m()\n    return names\n"
    assert _at(_python(tmp_path, body), "py_calls") == {(6, "py::shop.A.m")}


def test_a_requirements_file_is_read_at_the_root_and_below(tmp_path: Path) -> None:
    more = {
        "requirements.txt": "requests==2\n",
        "app/requirements-dev.txt": "aiohttp\n",
        "requirements/base.txt": "celery>=5\n",
        "app/requirements/prod.txt": "redis\n",
        "notes/base.txt": "stray\n",
    }
    document = _python(
        tmp_path,
        "import requests, aiohttp, celery, redis, stray\n\n\ndef f():\n    requests.get()\n"
        "    aiohttp.get()\n    celery.get()\n    redis.get()\n    stray.get()\n",
        more,
    )
    states = {n["id"]: n["state"] for n in document["nodes"]}
    for name in ("requests", "aiohttp", "celery", "redis"):
        assert states[f"py::{name}.get"] == "boundary", name
    assert states["py::stray.get"] == "unresolved"


def test_a_var_without_its_leading_backslash_leaves_the_assigned_type(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2")
    php = (
        "<?php\nnamespace App\\Web;\n\nuse App\\Mail\\Post;\n\nclass Desk {\n"
        "  /** @var {written} */\n  protected $post;\n"
        "  public function __construct(Post $post) { $this->post = $post; }\n"
        "  public function go() { $this->post->send(); }\n}\n"
    )
    plant(
        tmp_path,
        {
            "src/Post.php": "<?php\nnamespace App\\Mail;\n"
            "class Post { public function send() {} }\n",
            "src/Desk.php": php.replace("{written}", "App\\Mail\\Post"),
            "src/Late.php": php.replace("Desk", "Late").replace("{written}", "\\App\\Other"),
        },
    )
    calls = {(start, to) for _, start, to in edges(mapped(tmp_path), "calls")}
    assert ("php.method::App\\Web\\Desk::go", "php.method::App\\Mail\\Post::send") in calls
    assert ("php.method::App\\Web\\Late::go", "php.method::App\\Mail\\Post::send") not in calls
