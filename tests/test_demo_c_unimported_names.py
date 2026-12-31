"""A framework class's short name counts only where the file's imports give it that class.

Each file is mapped twice: once with the framework's imports, and once under another namespace
with none, where the same short names are classes of the project. The first must give every edge
the rules make from those names, and the second must give none of them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

MODULE = Path("web/modules/custom/my_module")

CALLS = r"""<?php

namespace Drupal\my_module\@DIR@;

@USE Drupal;@
@USE Drupal\Core\Access\AccessResult;@
@USE Drupal\Core\Cache\Cache;@
@USE Drupal\Core\Cache\CacheableMetadata;@
@USE Drupal\Core\Form\ConfigTarget;@
@USE Drupal\Core\Link;@
@USE Drupal\Core\Url;@

class Caller {

  const NAME = 'my_module.constant';

  public function direct() {
    @Q@Drupal::config('my_module.settings');
    @Q@Drupal::service('my_module.helper');
    @Q@Drupal::queue('my_module_queue');
    @Q@Drupal::logger('my_module');
    @Q@Drupal::config(self::NAME);
    Url::fromRoute('my_module.page');
    Url::fromUserInput('/my/path');
    Url::fromUri('internal:/my/uri');
    new Url('my_module.new');
    Link::createFromRoute('x', 'my_module.link');
    $a = ['#config_target' => new ConfigTarget('my_module.settings', 'a')];
  }

  public function chained() {
    @Q@Drupal::currentUser()->hasPermission('use my module');
    @Q@Drupal::getContainer()->get('my_module.helper');
    @Q@Drupal::entityTypeManager()->getStorage('node');
    @Q@Drupal::entityTypeManager()->getViewBuilder('user');
    @Q@Drupal::entityTypeManager()->getDefinition('comment');
    @Q@Drupal::configFactory()->get('my_module.settings');
    @Q@Drupal::configFactory()->getEditable('my_module.settings');
    @Q@Drupal::configFactory()->listAll('my_module.type.');
    @Q@Drupal::service('queue')->get('my_module_queue');
    @Q@Drupal::moduleHandler()->invokeAll('my_module_hook');
    @Q@Drupal::moduleHandler()->alter('my_module_info');
    @Q@Drupal::service('event_dispatcher')->dispatch(new \stdClass(), 'my_module.event');
    @Q@Drupal::service('cache_tags.invalidator')->invalidateTags(['my_module_tag']);
    @Q@Drupal::service('my_module.helper')->run();
    @Q@Drupal::service(Helper::class);
  }

  public function held() {
    $manager = @Q@Drupal::entityTypeManager();
    $manager->getStorage('taxonomy_term');
    $helper = @Q@Drupal::service('my_module.helper');
    $helper->run();
    $factory = @Q@Drupal::configFactory();
    $factory->get('my_module.settings');
    $user = @Q@Drupal::currentUser();
    $user->getRoles();
    $dispatcher = @Q@Drupal::service('event_dispatcher');
    $dispatcher->dispatch(new \stdClass(), 'my_module.event');
  }

  public function runtime($x) {
    @Q@Drupal::service($x);
    @Q@Drupal::config($x);
    @Q@Drupal::entityTypeManager()->getStorage($x);
    @Q@Drupal::moduleHandler()->invokeAll($x);
    Url::fromRoute($x);
    Link::createFromRoute('x', $x);
    new Url($x);
  }

  public function tags() {
    AccessResult::allowed()->addCacheTags(['my_module_access']);
    (new CacheableMetadata())->addCacheTags(['my_module_metadata']);
    Cache::invalidateTags(['my_module_static']);
  }

}
"""

HOOKS = r"""<?php

namespace Drupal\my_module\Hook@DIR@;

@USE Drupal\Core\Hook\Attribute\Hook;@

#[Hook('cron', method: 'cron')]
#[Hook('help', 'help')]
#[Hook('install')]
class Hooks {

  public function cron() {}

  public function help() {}

  public function __invoke() {}

  #[Hook('node_insert')]
  public function insert() {}

}
"""

BLOCK = r"""<?php

namespace Drupal\my_module\Plugin\Block@DIR@;

@USE Drupal\Core\Block\Attribute\Block;@
@USE Drupal\Core\StringTranslation\TranslatableMarkup;@

#[Block(id: 'my_block@DIR@', admin_label: new TranslatableMarkup('My block'))]
class MyBlock {}
"""

ENTITY = r"""<?php

namespace Drupal\my_module\Entity@DIR@;

@USE Drupal\Core\Entity\Attribute\ConfigEntityType;@

#[ConfigEntityType(id: 'my_type@DIR@', config_prefix: 'type')]
class MyType {}
"""

ROUTES = r"""<?php

namespace Drupal\my_module\Routing@DIR@;

@USE Drupal\Core\Routing\RouteSubscriberBase;@

class Routes extends RouteSubscriberBase {

  protected function alterRoutes($collection) {}

}
"""

PROVIDER = r"""<?php

namespace Drupal\my_module@NS@;

@USE Drupal\Core\DependencyInjection\ContainerBuilder;@

class MyModuleServiceProvider {

  public function alter(ContainerBuilder $container) {
    $container->removeDefinition('my_module.gone');
  }

}
"""

AUTOWIRED = r"""<?php

namespace Drupal\my_module\@DIR@;

@USE Symfony\Component\DependencyInjection\Attribute\Autowire;@

class Wired {

  public function __construct(
    #[Autowire(service: 'my_module.helper')]
    protected $text,
    #[Autowire(service: Helper::class)]
    protected Helper $constant,
  ) {}

}
"""

HELPER = r"""<?php

namespace Drupal\my_module\Core;

class Helper {

  public function run() {}

}
"""

SERVICES = r"""services:
  my_module.helper:
    class: Drupal\my_module\Core\Helper
"""

# A function's file declares no namespace, so its Drupal is core's and its Url no class of core's.
FUNCTIONS = r"""<?php

function my_module_calls($x) {
  Drupal::config('my_module.settings');
  Drupal::entityTypeManager()->getStorage('node');
  Drupal::moduleHandler()->invokeAll($x);
  Drupal::service('event_dispatcher')->dispatch(new \stdClass(), 'my_module.event');
  Url::fromRoute('my_module.page');
  Url::fromRoute($x);
  new Url($x);
}
"""

FILES = {
    "src/%/Caller.php": CALLS,
    "src/Hook%/Hooks.php": HOOKS,
    "src/Plugin/Block%/MyBlock.php": BLOCK,
    "src/Entity%/MyType.php": ENTITY,
    "src/Routing%/Routes.php": ROUTES,
    "src/%/Wired.php": AUTOWIRED,
}


def _twin(text: str, imported: bool, folder: str) -> str:
    lines = [
        line[5:-1].join(("use ", "")) if line.startswith("@USE ") else line
        for line in text.splitlines()
        if imported or not line.startswith("@USE ")
    ]
    written = "\n".join(lines) + "\n"
    return (
        written.replace("@Q@", "\\" if imported else "")
        .replace("@DIR@", folder)
        .replace("@NS@", "" if imported else "\\Other")
    )


def _run(root: Path, packs: str, files: dict[str, str]) -> dict[str, Any]:
    (root / ".periplus").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text(f"periplus_version: 0\npacks: [{packs}]\n")
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    assert report.map_path is not None
    document: dict[str, Any] = json.loads(Path(report.map_path).read_text())
    return document


def _map(root: Path, imported: bool) -> dict[str, Any]:
    files = {"src/Core/Helper.php": HELPER, "my_module.services.yml": SERVICES}
    files["my_module.info.yml"] = "name: My module\ntype: module\n"
    files["my_module.module"] = FUNCTIONS
    for name, text in FILES.items():
        folder = "Core" if name.startswith("src/%") else ""
        files[name.replace("%", folder)] = _twin(text, imported, folder)
    place = "" if imported else "Other/"
    files[f"src/{place}MyModuleServiceProvider.php"] = _twin(PROVIDER, imported, "")
    return _run(
        root,
        "drupal_basic@0.6.2, drupal_more@0.1.3",
        {str(MODULE / n): x for n, x in files.items()},
    )


@pytest.fixture(scope="module")
def maps(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    root = tmp_path_factory.mktemp("unimported_names")
    return _map(root / "imported", True), _map(root / "bare", False)


FROM_NAMES = {
    ("alters_routes", "Routes"),
    ("autowire_names_service", "$constant"),
    ("autowire_names_service", "$text"),
    ("checks_permission", "chained"),
    ("config_name_prefix", "my_type"),
    ("edits_config_object", "chained"),
    ("entity_type_of_class", "MyType"),
    ("implements_hook", "__invoke"),
    ("implements_hook", "cron"),
    ("implements_hook", "help"),
    ("implements_hook", "insert"),
    ("invalidates_cache_tag", "chained"),
    ("invalidates_cache_tag", "tags"),
    ("invokes_hook", "chained"),
    ("links_to_path", "direct"),
    ("links_to_route", "direct"),
    ("lists_config_prefix", "chained"),
    ("plugin_class", "my_block"),
    ("reads_config_object", "chained"),
    ("reads_config_object", "direct"),
    ("reads_config_object", "held"),
    ("removes_service", "alter"),
    ("targets_config_key", "direct"),
    ("uses_cache_tag", "tags"),
    ("uses_entity_type", "chained"),
    ("uses_entity_type", "held"),
    ("uses_queue", "chained"),
    ("uses_queue", "direct"),
    ("uses_service", "chained"),
    ("uses_service", "direct"),
    ("uses_service", "held"),
}


def _short(document: dict[str, Any]) -> set[tuple[str, str]]:
    return {
        (edge["kind"], edge["from"].rsplit("::", 1)[-1].rsplit("\\", 1)[-1])
        for edge in document["edges"]
    }


def _sites(document: dict[str, Any], holder: str) -> set[str]:
    prefix = f"php.call_site::{holder}::"
    return {
        node["id"].removeprefix(prefix)
        for node in document["nodes"]
        if node["id"].startswith(prefix)
    }


def test_an_imported_name_gives_every_edge(maps: tuple[dict[str, Any], dict[str, Any]]) -> None:
    assert _short(maps[0]) >= FROM_NAMES


def test_the_project_class_of_the_same_name_gives_none(
    maps: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    kinds = {kind for kind, _ in FROM_NAMES}
    left = {edge for edge in _short(maps[1]) if edge[0] in kinds}
    assert left == {
        ("reads_config_object", "my_module_calls"),
        ("uses_entity_type", "my_module_calls"),
        ("uses_service", "my_module_calls"),
    }


def _caller_edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {
        (edge["kind"], edge["from"].replace("::Drupal::", "::\\Drupal::"), edge["to"])
        for edge in document["edges"]
        if "\\Core\\Caller::" in edge["from"] and "call_site::" not in edge["to"]
    }


def test_an_imported_drupal_with_no_backslash_reads_the_same(
    maps: tuple[dict[str, Any], dict[str, Any]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(FILES, "src/%/Caller.php", CALLS.replace("@Q@", ""))
    assert _caller_edges(_map(tmp_path, True)) == _caller_edges(maps[0])


def test_a_run_time_name_marks_only_the_framework_call(
    maps: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    holder = "Drupal\\my_module\\Core\\Caller::runtime"
    marks = {
        "Link::createFromRoute",
        "Url::fromRoute",
        "\\Drupal::config",
        "\\Drupal::entityTypeManager()->getStorage(runtime)",
        "\\Drupal::moduleHandler()->invokeAll(runtime)",
        "\\Drupal::service",
        "new Url(runtime)",
    }
    assert marks <= _sites(maps[0], holder)
    assert _sites(maps[1], holder) == {"()->getStorage", "()->invokeAll"}


def test_a_file_with_no_namespace_calls_core_drupal_and_no_url_of_core(
    maps: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    for document in maps:
        assert {
            "Drupal::moduleHandler()->invokeAll(runtime)",
            "Drupal::service('event_dispatcher')->dispatch",
            "()->dispatch",
            "()->getStorage",
            "()->invokeAll",
        } == _sites(document, "my_module_calls")
        edges = {edge["kind"] for edge in document["edges"] if "my_module_calls" in edge["from"]}
        assert "links_to_route" not in edges


# One file of each other rutter, the names its rules read, and the edges and nodes only the
# imports may give. `@USE` lines are written in the imported twin alone.
OTHERS: dict[str, tuple[str, dict[str, str], set[str]]] = {
    "symfony": (
        "symfony_basic@0.1.1",
        {
            "src/Controller/Home.php": r"""<?php

namespace App\Controller;

@USE Symfony\Component\Routing\Attribute\Route;@

class Home {

  #[Route('/home', name: 'home')]
  public function index() {}

}
""",
            "src/Command/Go.php": r"""<?php

namespace App\Command;

@USE Symfony\Component\Console\Attribute\AsCommand;@

#[AsCommand(name: 'app:go')]
class Go {}
""",
        },
        {"symfony.route", "symfony.command"},
    ),
    "laravel": (
        "laravel_basic@0.1.2",
        {
            "routes/web.php": r"""<?php

namespace App\Routes;

@USE Illuminate\Support\Facades\Route;@

Route::get('/home', [\App\Http\Controllers\Home::class, 'index'])->name('home');
""",
            "database/migrations/2026_01_01_000000_make_posts.php": r"""<?php

namespace App\Tables;

@USE Illuminate\Support\Facades\Schema;@

class MakePosts {

  public function up() { Schema::create('posts', function ($table) {}); }

}
""",
        },
        {"laravel.route", "laravel.table"},
    ),
    "drush": (
        "drupal_basic@0.6.2, drush_basic@0.1.3",
        {
            "web/modules/custom/my_module/my_module.info.yml": "name: My\ntype: module\n",
            "web/modules/custom/my_module/src/Drush/Commands/My.php": r"""<?php

namespace Drupal\my_module\Drush\Commands;

@USE Drush\Attributes as CLI;@

class My {

  #[CLI\Hook(type: HookManager::POST_COMMAND_HOOK, target: 'my:go')]
  public function after() {}

}
""",
        },
        {"hooks_command"},
    ),
    "salesforce": (
        "drupal_basic@0.6.2, webform_basic@0.0.4, salesforce_basic@0.0.5",
        {
            "web/modules/custom/my_module/my_module.info.yml": "name: My\ntype: module\n",
            "web/modules/custom/my_module/src/EventSubscriber/My.php": r"""<?php

namespace Drupal\my_module\EventSubscriber;

@USE Drupal\salesforce\Event\SalesforceEvents;@

class My {

  public static function getSubscribedEvents(): array {
    return [SalesforceEvents::PULL_QUERY => 'onPull'];
  }

  public function onPull() {}

}
""",
        },
        {"subscribes_to_salesforce_event"},
    ),
    "bad_code": (
        "drupal_basic@0.6.2, php_bad_code@0.1.1, drupal_bad_code@0.1.1",
        {
            "web/modules/custom/my_module/my_module.info.yml": "name: My\ntype: module\n",
            "web/modules/custom/my_module/my_module.services.yml": (
                "services:\n  my_module.my: {class: Drupal\\my_module\\My}\n"
            ),
            "web/modules/custom/my_module/src/My.php": r"""<?php

namespace Drupal\my_module;

@USE Drupal;@
@USE ZipArchive;@

class My {

  public static function create(\Psr\Container\ContainerInterface $c) {
    return new static();
  }

  public function run() {
    Drupal::service('my_module.my');
    return ZipArchive::FL_RECOMPRESS;
  }

}
""",
        },
        {"php_uses_deprecated", "uses_bad_practice"},
    ),
    "flask": (
        "python_basic@0.1.3, flask_basic@0.1.1",
        {
            "shop/__init__.py": "",
            "shop/web.py": """@USE from flask import Blueprint, Flask@

app = Flask(__name__)
pages = Blueprint("pages", __name__)


@app.route("/a")
def one():
    return ""


@pages.route("/b")
def two():
    return ""


app.add_url_rule("/c", view_func=two)
""",
        },
        {"flask.app", "flask.blueprint", "flask.route", "flask_routes_to"},
    ),
    "fastapi": (
        "python_basic@0.1.3, fastapi_basic@0.1.1",
        {
            "shop/__init__.py": "",
            "shop/web.py": """@USE from fastapi import APIRouter, Depends, FastAPI@

app = FastAPI()
router = APIRouter()


def session():
    return 1


@router.get("/x")
def read(db=Depends(session)):
    return db


def write():
    return None


app.add_api_route("/y", write)
app.mount("/static", None)
""",
        },
        {"fastapi.app", "fastapi.router", "fastapi.route", "fastapi.mount", "fastapi_depends_on"},
    ),
    "django": (
        "python_basic@0.1.3, django_basic@0.1.1",
        {
            "shop/__init__.py": "",
            "shop/views.py": "def home(request):\n    return None\n",
            "shop/urls.py": """from shop import views
@USE from django.urls import path@

urlpatterns = [path("home/", views.home, name="home")]
""",
        },
        {"django.url_pattern"},
    ),
}


def _other(text: str, imported: bool) -> str:
    return "\n".join(
        (line[5:-1] if " import " in line else f"use {line[5:-1]}")
        if line.startswith("@USE ")
        else line
        for line in text.splitlines()
        if imported or not line.startswith("@USE ")
    )


@pytest.mark.parametrize("stack", sorted(OTHERS))
def test_the_other_rutters_read_a_name_through_the_imports(tmp_path: Path, stack: str) -> None:
    packs, files, only_imported = OTHERS[stack]
    if stack not in ("flask", "fastapi", "django"):
        packs = f"php_basic@0.5.2, {packs}"
    found = []
    for imported in (True, False):
        twin = {name: _other(text, imported) for name, text in files.items()}
        document = _run(tmp_path / str(imported), packs, twin)
        mapped = {node["type"] for node in document["nodes"] if node["locations"]}
        found.append((mapped | {edge["kind"] for edge in document["edges"]}) & only_imported)
    assert found == [only_imported, set()]
