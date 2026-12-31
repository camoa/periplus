"""A template never extends its own file, and a set of URL patterns is included, not routed to."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import edges, mapped, nodes, pin, plant


@pytest.mark.parametrize("stack", ["django", "flask", "fastapi"])
def test_a_template_that_extends_its_own_name_means_another_file(
    tmp_path: Path, stack: str
) -> None:
    pin(tmp_path, "python_basic@0.1.3", f"{stack}_basic@0.1.1")
    plant(
        tmp_path,
        {
            "shop/app.py": "from flask import Flask\n\napp = Flask(__name__)\n",
            "shop/templates/kit/preview.html": "{% extends 'kit/preview.html' %}\n",
        },
    )
    document = mapped(tmp_path)
    ((_, start, end),) = edges(document, f"{stack}_extends")
    assert start == f"{stack}.template::shop/templates/kit/preview.html"
    assert end == f"{stack}.template::kit/preview.html"
    assert nodes(document)[end]["state"] == "unresolved"


def test_a_django_template_that_extends_its_own_name_reaches_the_one_other_file(
    tmp_path: Path,
) -> None:
    pin(tmp_path, "python_basic@0.1.3", "django_basic@0.1.1")
    plant(
        tmp_path,
        {
            "a/templates/base.html": "{% extends 'base.html' %}\n",
            "b/templates/base.html": "x\n",
        },
    )
    assert edges(mapped(tmp_path), "django_extends") == {
        ("django_extends", "django.template::a/templates/base.html",
         "django.template::b/templates/base.html")
    }


def test_a_view_written_as_the_urls_of_an_object_is_an_include(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3", "django_basic@0.1.1")
    plant(
        tmp_path,
        {
            "shop/__init__.py": "",
            "shop/api.py": "from kit.router import Router\n\nrouter = Router('shop')\n",
            "shop/views.py": "def urls(request):\n    pass\n",
            "shop/urls.py": """from django.contrib import admin
from django.urls import path
from kit.api import api

from . import views
from .api import router

extra = [path("a/", views.urls)]
urlpatterns = [
    path("admin/", admin.site.urls),
    path("shop/", router.urls),
    path("kit/", api.urls),
    path("extra/", (extra, "shop", "ns")),
]
""",
        },
    )
    document = mapped(tmp_path)
    here = "django.url::shop.urls:"
    assert edges(document, "django_routes_to") == {
        ("django_routes_to", f"{here}/a/", "py::shop.views.urls")
    }
    assert edges(document, "django_includes") == {
        ("django_includes", f"{here}/admin/", "py::django.contrib.admin.site.urls"),
        ("django_includes", f"{here}/shop/", "py.variable::shop.api.router"),
        ("django_includes", f"{here}/kit/", "py::kit.api.api.urls"),
        ("django_includes", f"{here}/extra/", "py.variable::shop.urls.extra"),
    }
    ids = nodes(document)
    assert ids["py::django.contrib.admin.site.urls"]["state"] == "boundary"
    assert ids["py::kit.api.api.urls"]["state"] == "unresolved"


def test_a_themed_name_several_files_have_is_decided_at_run_time(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3", "flask_basic@0.1.1")
    plant(
        tmp_path,
        {
            "shop/__init__.py": "from flask import Flask\nfrom flask_themes2 import Themes\n",
            "shop/templates/layout.html": "x\n",
            "shop/templates/nav.html": "x\n",
            "shop/themes/dark/templates/layout.html": "x\n",
            "shop/templates/page.html": "{% extends theme('layout.html') %}\n"
            "{% include theme('nav.html') %}\n{% include theme('gone.html') %}\n",
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    page = "flask.template::shop/templates/page.html"
    themed = "flask.themed_template::layout.html"
    assert edges(document, "flask_extends") == {("flask_extends", page, themed)}
    assert {
        (e["from"], place["file"])
        for e in document["edges"]
        if (e["kind"], e["to"]) == ("flask_theme_names", themed)
        for place in e["locations"]
    } == {
        (f"flask.template::{file}", file)
        for file in ("shop/templates/layout.html", "shop/themes/dark/templates/layout.html")
    }
    assert ids[themed]["state"] == "unknown_boundary"
    assert {(e, ids[e]["state"]) for _, _, e in edges(document, "flask_includes")} == {
        ("flask.template::shop/templates/nav.html", "mapped"),
        ("flask.template::gone.html", "unresolved"),
    }


def test_a_filter_a_loop_adds_from_a_list_is_the_projects(tmp_path: Path) -> None:
    pin(tmp_path, "python_basic@0.1.3", "flask_basic@0.1.1")
    plant(
        tmp_path,
        {
            "shop/__init__.py": "",
            "shop/app.py": """from flask import Flask

def can_edit(user):
    return True

def make(policy, name):
    return policy

def configure(app: Flask):
    filters = {}
    policies: list = [
        ("can_edit", can_edit),
        ("can_ban", make),
    ]
    filters.update((name, make(policy, name)) for name, policy in policies)
    app.jinja_env.filters.update(filters)

def more(app: Flask):
    pairs = [("loud", make)]
    for name, f in pairs:
        app.jinja_env.filters[name] = f
    others = [("quiet", make)]
    for title, f in others:
        app.add_template_filter(f, title)
    unused = [("never", make)]
""",
            "shop/templates/a.html": "{{ u|can_edit }}{{ u|can_ban }}{{ u|loud }}"
            "{{ u|quiet }}{{ u|never }}\n",
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    name = "flask.template_name::filter|"
    assert {(e, ids[e]["state"]) for _, _, e in edges(document, "flask_uses_template_name")} == {
        (f"{name}can_edit", "mapped"),
        (f"{name}can_ban", "mapped"),
        (f"{name}loud", "mapped"),
        (f"{name}quiet", "mapped"),
        (f"{name}never", "unresolved"),
    }
    assert edges(document, "flask_name_is") == set()


def test_a_go_template_name_several_views_define_is_chosen_at_run_time(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\n"
            "packs: [go_basic@0.1.2, nethttp_basic@0.1.1]\nvalues: {go_module: shop.test}\n",
            "go.mod": "module shop.test\n",
            "main.go": "package main\n\nfunc main() {}\n",
            "templates/layout.html": '{{template "content" .}}{{template "nav" .}}'
            '{{template "gone" .}}\n',
            "templates/a.html": '{{define "content"}}a{{end}}\n',
            "templates/b.html": '{{define "content"}}b{{end}}{{define "nav"}}n{{end}}\n',
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    at, chosen = "nethttp.template::templates/", "nethttp.chosen_template::content"
    assert {(e, ids[e]["state"]) for _, _, e in edges(document, "nethttp_includes")} == {
        (chosen, "unknown_boundary"),
        (f"{at}b.html:nav", "mapped"),
        ("nethttp.template::gone", "unresolved"),
    }
    assert edges(document, "nethttp_defines_name") == {
        ("nethttp_defines_name", f"{at}a.html:content", chosen),
        ("nethttp_defines_name", f"{at}b.html:content", chosen),
    }
    assert {
        (edge["from"], tuple(at["file"] for at in edge["locations"]))
        for edge in document["edges"]
        if edge["kind"] == "nethttp_defines_name"
    } == {
        (f"{at}a.html:content", ("templates/a.html",)),
        (f"{at}b.html:content", ("templates/b.html",)),
    }
