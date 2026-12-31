"""A controller written as a service id ends at the service, not at a method of a class."""

from pathlib import Path

from test_demo_a_support import mapped, nodes, pin, plant

ROUTES = r"""
doc:
    path: /doc
    defaults: { _controller: outside.controller.swagger }
own:
    path: /own
    controller: app.show
own_method:
    path: /own/m
    controller: app.show::page
invoked:
    path: /i
    controller: App\Controller\Home
method:
    path: /m
    controller: App\Controller\Home::index
"""


def test_a_service_id_is_no_class_method(tmp_path: Path) -> None:
    plant(tmp_path, {
        "config/routes.yaml": ROUTES,
        "config/services.yaml": "services:\n  app.show:\n    class: App\\Show\n",
        "templates/a.html.twig": "{{ render(controller('app.show::page')) }}\n"
        "{{ render(controller('App\\\\Controller\\\\Home::index')) }}\n",
        "src/Controller/Home.php": "<?php\nnamespace App\\Controller;\nclass Home {\n"
        "  public function __invoke() {}\n  public function index() {}\n}\n",
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "symfony_basic@0.1.1")
    document = mapped(tmp_path)
    home = "php.method::App\\Controller\\Home::"
    assert {
        (e["from"].split("::")[1], e["to"])
        for e in document["edges"] if e["kind"].startswith("symfony_handled_by")
    } == {
        ("doc", "symfony.service::outside.controller.swagger"),
        ("own", "symfony.service::app.show"),
        ("own_method", "symfony.service::app.show"),
        ("invoked", home + "__invoke"),
        ("method", home + "index"),
    }
    assert {e["to"] for e in document["edges"] if e["kind"].startswith("symfony_embeds")} == {
        "symfony.service::app.show", home + "index"
    }
    states = {i: n["state"] for i, n in nodes(document).items()}
    assert states["symfony.service::outside.controller.swagger"] == "unresolved"
    assert states["symfony.service::app.show"] == "mapped"
