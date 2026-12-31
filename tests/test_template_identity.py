"""Two template files of one name are two nodes, and a name reaches the file the code gives it."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

FLASK = {
    "shop/__init__.py": "",
    "shop/app.py": "from flask import Flask, render_template\n\napp = Flask(__name__)\n\n\n"
    "@app.route('/')\ndef home():\n    return render_template('layout.html')\n\n\n"
    "@app.route('/a')\ndef about():\n    return render_template('about.html')\n",
    "shop/templates/layout.html": "{# A note. #}\n<p>x</p>\n",
    "shop/templates/about.html": "{% extends 'layout.html' %}\n{% include 'nav.html' %}\n",
    "shop/themes/dark/templates/layout.html": "{% extends 'layout.html' %}\n",
    "shop/themes/dark/templates/nav.html": "<nav></nav>\n",
    "shop/themes/light/templates/nav.html": "<nav></nav>\n",
}


def test_a_flask_theme_and_the_application_keep_their_own_layout(tmp_path: Path) -> None:
    plant(tmp_path, FLASK)
    pin(tmp_path, "python_basic@0.1.3", "flask_basic@0.1.1")
    document = mapped(tmp_path)
    layout = "flask.template::shop/templates/layout.html"
    dark = "flask.template::shop/themes/dark/templates/layout.html"
    ids = nodes(document)
    assert ids[layout]["state"] == ids[dark]["state"] == "mapped"
    assert edges(document, "flask_extends") == {
        ("flask_extends", dark, layout),
        ("flask_extends", "flask.template::shop/templates/about.html", layout),
    }
    assert ("flask_renders", "py::shop.app.home", layout) in edges(document)
    (_, _, nav), = edges(document, "flask_includes")
    assert (nav, ids[nav]["state"]) == ("flask.template::nav.html", "unresolved")


def test_an_application_in_a_package_or_at_the_top_reads_the_folder_beside_it(
    tmp_path: Path,
) -> None:
    for app, root in (("web/__init__.py", "web/"), ("main.py", "")):
        project = tmp_path / (root or "top")
        plant(project, {
            app: "from flask import Flask, render_template\n\napp = Flask(__name__)\n\n\n"
            "def home():\n    return render_template('base.html')\n",
            f"{root}templates/base.html": "x\n",
            "themes/dark/templates/base.html": "x\n",
        })
        pin(project, "python_basic@0.1.3", "flask_basic@0.1.1")
        (_, _, end), = edges(mapped(project), "flask_renders")
        assert end == f"flask.template::{root}templates/base.html"


def test_two_files_of_one_name_leave_a_django_or_fastapi_name_unresolved(tmp_path: Path) -> None:
    files = {
        "a/templates/base.html": "x\n",
        "b/templates/base.html": "x\n",
        "a/templates/one.html": "{% extends 'base.html' %}\n{% include 'two.html' %}\n",
        "b/templates/two.html": "{# A note. #}\nx\n",
    }
    views = {
        "django": "from django.shortcuts import render\n\n\ndef two(request):\n"
        "    return render(request, 'two.html')\n\n\ndef base(request):\n"
        "    return render(request, 'base.html')\n",
        "fastapi": "from fastapi.templating import Jinja2Templates\n\n"
        "templates = Jinja2Templates(directory='a')\n\n\ndef two(request):\n"
        "    return templates.TemplateResponse(request, 'two.html')\n\n\ndef base(request):\n"
        "    return templates.TemplateResponse(request, 'base.html')\n",
    }
    for stack, code in views.items():
        project = tmp_path / stack
        plant(project, {**files, "views.py": code})
        pin(project, "python_basic@0.1.3", f"{stack}_basic@0.1.1")
        document = mapped(project)
        t = f"{stack}.template::"
        assert edges(document, f"{stack}_extends") == {
            (f"{stack}_extends", t + "a/templates/one.html", t + "base.html")
        }
        assert edges(document, f"{stack}_includes_template") == {
            (f"{stack}_includes_template", t + "a/templates/one.html", t + "b/templates/two.html")
        }
        assert edges(document, f"{stack}_renders") == {
            (f"{stack}_renders", "py::views.two", t + "b/templates/two.html"),
            (f"{stack}_renders", "py::views.base", t + "base.html"),
        }
        assert nodes(document)[t + "base.html"]["state"] == "unresolved"


def test_two_go_templates_of_one_name_are_two_nodes(tmp_path: Path) -> None:
    files = {
        "a/templates/base.html": '{{define "title"}}A{{end}}\n{{template "title"}}\n'
        '{{template "one.html"}}\n',
        "b/templates/base.html": '{{define "title"}}B{{end}}\n',
        "a/templates/one.html": '{{define "one.html"}}x{{end}}\n',
    }
    call = {
        "nethttp": ("\t\"html/template\"\n\t\"net/http\"\n",
                    "func F(w http.ResponseWriter, t *template.Template) {\n"
                    '\tt.ExecuteTemplate(w, "one.html", nil)\n'
                    '\tt.ExecuteTemplate(w, "base.html", nil)\n}\n'),
        "gin": ('\t"github.com/gin-gonic/gin"\n',
                'func F(c *gin.Context) {\n\tc.HTML(200, "one.html", nil)\n'
                '\tc.HTML(200, "base.html", nil)\n}\n'),
        "echo": ('\t"github.com/labstack/echo/v4"\n',
                 'func F(c echo.Context) error {\n\tc.Render(200, "one.html", nil)\n'
                 '\treturn c.Render(200, "base.html", nil)\n}\n'),
    }
    for stack, (imports, code) in call.items():
        project = tmp_path / stack
        plant(project, {
            **files,
            "go.mod": "module example.com/shop\n\ngo 1.22\n",
            "main.go": f"package main\n\nimport (\n{imports})\n\n{code}",
        })
        plant(project, {
            ".periplus/settings.yml": "periplus_version: 0\npacks:\n  - go_basic@0.1.2\n"
            f"  - {stack}_basic@0.1.1\nvalues: {{go_module: example.com/shop}}\n"
        })
        document = mapped(project)
        t = f"{stack}.template::"
        found = {
            i for i, n in nodes(document).items() if i.startswith(t) and n["state"] == "mapped"
        }
        assert found == {
            t + "a/templates/base.html", t + "a/templates/base.html:title",
            t + "b/templates/base.html", t + "b/templates/base.html:title",
            t + "a/templates/one.html",
        }
        assert {end for _, _, end in edges(document, f"{stack}_renders")} == {
            t + "a/templates/one.html",
            "nethttp.chosen_template::base.html" if stack == "nethttp" else t + "base.html",
        }
        if stack != "gin":
            assert {end for _, _, end in edges(document, f"{stack}_includes")} == {
                "nethttp.chosen_template::title" if stack == "nethttp" else t + "title",
                t + "a/templates/one.html",
            }


def test_no_attribute_or_edge_says_what_the_flask_code_does_not_write(tmp_path: Path) -> None:
    plant(tmp_path, {
        "app.py": "from flask import Blueprint\n\nbp = Blueprint('main', __name__)\n\n\n"
        "@bp.route('/a')\ndef a():\n    return ''\n\n\ndef b():\n    return ''\n"
    })
    pin(tmp_path, "python_basic@0.1.3", "flask_basic@0.1.1")
    document = mapped(tmp_path)
    assert not [
        i for i, n in nodes(document).items() if "flask_routed" in n.get("attributes", {})
    ]
    assert not [e for e in document["edges"] if e["to"].endswith("::GET")]


def test_a_django_tag_library_that_starts_with_a_docstring_joins_its_module(tmp_path: Path) -> None:
    plant(tmp_path, {
        "shop/__init__.py": "",
        "shop/templatetags/__init__.py": "",
        "shop/templatetags/price.py": '"""Tags."""\n\nfrom django import template\n\n'
        "register = template.Library()\n",
    })
    pin(tmp_path, "python_basic@0.1.3", "django_basic@0.1.1")
    assert edges(mapped(tmp_path), "django_library_in") == {
        ("django_library_in", "django.tag_library::price", "py::shop.templatetags.price")
    }
