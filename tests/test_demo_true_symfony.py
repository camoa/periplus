"""A service a resource block or the framework key registers, and a parameter a file writes."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

PINS = ("php_basic@0.5.2", "yaml_basic@0.1.0", "twig_basic@0.1.0", "symfony_basic@0.1.1")


def test_a_service_and_a_parameter_the_config_writes_are_the_projects(tmp_path: Path) -> None:
    pin(tmp_path, *PINS)
    plant(
        tmp_path,
        {
            "config/services.yaml": r"""parameters:
    shop.url: 'https://shop.test'
    # not a use: '%shop.old%'
    shop.home: '%shop.url%/home'
services:
    _defaults:
        bind:
            $debug: '%kernel.debug%'
    App\:
        resource: '../src/*'
        exclude: ['../src/{Entity,Model}', '../src/Event/*Event.php']
    shop.import:
        class: App\Runner
        arguments:
            $feeds: '@App\Import\Feeds'
            $cart: '@App\Entity\Cart'
            $http: '@shop.client'
            $url: '%shop.url%'
            $gone: '%shop.gone%'
            $env: '%env(SHOP)%'
""",
            "config/framework.yaml": "framework:\n    http_client:\n        scoped_clients:\n"
            "            shop.client:\n                scope: '.*'\n",
            "src/Runner.php": "<?php\nnamespace App;\nclass Runner {}\n",
            "src/Import/Feeds.php": "<?php\nnamespace App\\Import;\nclass Feeds {}\n",
            "src/Entity/Cart.php": "<?php\nnamespace App\\Entity;\nclass Cart {}\n",
            "src/Pass.php": r"""<?php
namespace App;
use Symfony\Component\DependencyInjection\ContainerBuilder;
class Pass {
    public function process(ContainerBuilder $container): void {
        $container->setParameter('shop.url', $container->getParameter('shop.home'));
    }
    public function other(Query $query): void {
        $query->getParameter('shop.url');
    }
}
""",
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    service, parameter = "symfony.service::", "symfony.parameter::"
    ends = {(t, ids[t]["state"]) for _, _, t in edges(document, "symfony_service_argument")}
    assert ends == {
        (f"{service}App\\Import\\Feeds", "mapped"),
        (f"{service}App\\Entity\\Cart", "unresolved"),
        (f"{service}shop.client", "mapped"),
    }
    assert {t for _, _, t in edges(document, "symfony_registers")} == {
        f"{service}App\\Import\\Feeds"
    }
    states = {t: ids[t]["state"] for t in ids if t.startswith(parameter)}
    assert states == {
        f"{parameter}shop.url": "mapped",
        f"{parameter}shop.home": "mapped",
        f"{parameter}shop.gone": "unresolved",
        f"{parameter}kernel.debug": "boundary",
        f"{parameter}env(SHOP)": "unresolved",
    }
    assert {t for _, _, t in edges(document, "symfony_service_uses_parameter")} == {
        f"{parameter}shop.url",
        f"{parameter}shop.gone",
        f"{parameter}env(SHOP)",
    }
    assert {(s, t) for _, s, t in edges(document, "symfony_names_parameter")} == {
        ("php.method::App\\Pass::process", f"{parameter}shop.url"),
        ("php.method::App\\Pass::process", f"{parameter}shop.home"),
    }
