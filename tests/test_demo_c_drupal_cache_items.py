"""Drupal cache items, lifetimes, keys, dependencies and Views data tags, on one planted module.

Calls that look like cache calls and are not, and arrays that are no '#cache' array, sit beside each
form. The module is mapped once and each test reads one part of it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

MODULE = Path("web/modules/custom/my_module")

INFO = "name: My module\ntype: module\ncore_version_requirement: ^10\n"

RATES = r"""<?php

namespace Drupal\my_module\Service;

use Drupal\Core\Cache\Cache;
use Drupal\Core\Cache\CacheBackendInterface;
use Drupal\Core\Config\ConfigFactoryInterface;
use Symfony\Component\DependencyInjection\ContainerInterface;

class Rates {

  const CID = 'my_module:constant';

  const BUILT = 'my_module:' . 'built';

  protected $assigned;

  protected $given;

  protected $untyped;

  public function __construct(
    protected readonly CacheBackendInterface $cache,
    CacheBackendInterface $backend,
    protected ConfigFactoryInterface $configFactory,
    protected ContainerInterface $container,
  ) {
    $this->assigned = $backend;
    $this->given = \Drupal::service('cache.data');
  }

  public function write($cid, $loose) {
    $this->cache->set('my_module:typed', $data);
    $this->assigned->set('my_module:assigned', ['a' => foo(1, 2)], 5,
      ['my_module_item', "my_module_item:$u", $tag]);
    $this->given->set('my_module:given', $data);
    \Drupal::cache()->set('my_module:static', $data, Cache::PERMANENT, array('my_module_old_item'));
    \Drupal::cache('render')->set('my_module:bin:' . $cid, $data);
    \Drupal::service('cache.discovery')->set(self::CID, $data);
    $this->container->get('cache.menu')->set($cid, $data);
    $this->cache->set(static::BUILT, $data);
    $this->cache->setMultiple([
      'my_module:many' => ['data' => 'not_a_cache_item'],
      $cid => ['data' => 1],
    ]);
    $loose->set('not_a_cache_item', 1);
    $this->untyped->set('not_a_cache_item_untyped', 1, 2, ['not_a_tag_untyped']);
    $this->configFactory->getEditable('my_module.settings')->set('not_a_cache_item_config', 1);
    // $this->cache->set('not_a_cache_item_comment', 1);
    $text = "\Drupal::cache()->set('not_a_cache_item_string', 1)";
  }

  public function read(CacheBackendInterface $cache, $cid, array $ids) {
    $local = \Drupal::cache('data');
    $local->get('my_module:static');
    $cache->get('my_module:typed');
    $cache->get("my_module:bin:$cid");
    $this->cache->get(self::CID);
    $this->cache->get($cid);
    $this->cache->get(sprintf('cache.data'));
    $cache->getMultiple($ids);
    $twice = \Drupal::cache('data');
    $twice = $other;
    $twice->get('not_a_cache_item_twice');
    $this->configFactory->get('not_a_cache_item.settings');
  }

  public function tags($tags) {
    $this->cache->set('my_module:a', $data, Cache::PERMANENT, $tags);
    $this->cache->set(
      $this->key('b', ['c' => 1]),
      // Don't keep it long.
      ['not_a_tag_data', fn($x) => ['not_a_tag_deep']],
      time() + 60,
      ['config:my_module.settings', 'node_list', 'node:' . $id, $this->tag('not_a_tag_call')],
    );
    \Drupal::service('cache.data')->set("k:$id", [1, 2], time(), ["user:$id"]);
    $loose->set('x', 1, 2, ['not_a_tag_loose']);
    $loose->set('x', 1, 2, $tags_loose);
  }

  public function clear() {
    $this->cache->delete('my_module:typed');
    $this->cache->invalidate('my_module:nobody');
    \Drupal::cache()->deleteMultiple(['my_module:static', 'my_module:bin:' . $x]);
    $this->cache->invalidateMultiple([$this->key('a'), Cache::PERMANENT]);
    $this->cache->deleteAll();
  }

}
"""

LOCAL = r"""<?php

namespace Drupal\my_module\Service;

use Drupal\Core\Cache\CacheBackendInterface;
use Drupal\Core\Config\ConfigFactoryInterface;
use Drupal\Core\Entity\EntityTypeManagerInterface;
use Drupal\Core\Url;
use Symfony\Component\DependencyInjection\ContainerInterface;
use Symfony\Contracts\EventDispatcher\EventDispatcherInterface;

class Local {

  const CID = 'my_module:local_constant';

  public function __construct(
    protected CacheBackendInterface $cache,
    protected ConfigFactoryInterface $configFactory,
    protected EntityTypeManagerInterface $etm,
    protected EventDispatcherInterface $dispatcher,
  ) {}

  public function once($event) {
    $cid = 'my_module:local';
    $this->cache->set($cid, 1);
    $own = self::CID;
    $this->cache->set($own, 1);
    $tag = 'my_module_local_tag';
    $build["#cache"]["tags"][] = $tag;
    $name = 'my_module.local';
    $config = $this->configFactory->getEditable($name);
    $key = 'a.b';
    $config->set($key, 1);
    $type = 'node';
    $this->etm->getStorage($type);
    $route = 'my_module.local_route';
    Url::fromRoute($route);
    $service = 'my_module.local_service';
    \Drupal::service($service);
    $fired = 'my_module.fired';
    $this->dispatcher->dispatch($event, $fired);
  }

  public function unknown($given, array $list) {
    $two = 'not_a_cache_item_one';
    $two = 'not_a_cache_item_two';
    $this->cache->get($two);
    $this->cache->get($given);
    $built = 'not_a_cache_item' . $given;
    $this->cache->get($built);
    $looped = 'not_a_cache_item_loop';
    foreach ($list as $looped) {
      $this->cache->get($looped);
    }
    $changed = 'not_a_cache_item_ref';
    preg_match('/x/', $given, $changed);
    $this->cache->get($changed);
    \Drupal::service($given);
  }

  public function container(ContainerInterface $container, $loose) {
    $container->get('cache.data')->set('my_module:c1', 1, 5, ['my_module_in_place']);
    $local = $container->get('cache.data');
    $local->set('my_module:c2', 1, 5, ['my_module_local_bin']);
    $loose->get('cache.data')->set('not_a_cache_item_loose', 1, 5, ['not_a_tag_container']);
  }

}
"""

BUILD = r"""<?php

namespace Drupal\my_module;

use Drupal\Core\Access\AccessResult;
use Drupal\Core\Cache\Cache;
use Drupal\Core\Cache\CacheableMetadata;
use Drupal\my_module\Other;

class Build {

  const TTL = 5;

  public function arrays($id, $loose) {
    $build = [
      '#cache' => [
        'max-age' => 600,
        'keys' => ['shop', 'top'],
        'tags' => ['max-age' => 1],
        'inner' => ['max-age' => 999, 'keys' => ['not_a_key']],
      ],
      'max-age' => 998,
    ];
    $build['a']['#cache'] = ['keys' => ['shop', $id], 'max-age' => Cache::PERMANENT];
    $build['#cache']['max-age'] = 0;
    $build['#cache']['max-age'] = -1;
    $build['b']["#cache"]['keys'] = ['shop', 'by:' . $id];
    $build['c']['#cache']['keys'] = $id;
    $build['d']['#cache']['keys'] = [$id, 'late'];
    $build['e'] = ['#cache' => ['max-age' => self::TTL]];
    $build['f']['#cache']['keys'][] = 'added';
    // $build['#cache']['max-age'] = 997;
    $text = "['#cache' => ['max-age' => 996]]";
    $other['max-age'] = 995;
    return $build;
  }

  public function calls(CacheableMetadata $metadata, $loose, $age) {
    $metadata->setCacheMaxAge(60);
    $metadata->mergeCacheMaxAge($age);
    $metadata?->setCacheMaxAge(61);
    $loose->setCacheMaxAge(994);
    return AccessResult::allowed()->cachePerUser()->setCacheMaxAge(62);
  }

  public function otherConstant() {
    return ['#cache' => ['max-age' => Other::PERMANENT]];
  }

}
"""

BAD_KEYS = r"""<?php

namespace Drupal\my_module;

class BadKeys {

  public function build($k) {
    $build = ['#cache' => ['max_age' => 0, 'tags' => ['a'], 'contexts' => ['user'],
      'max-age' => 1]];
    $build['known']['#cache'] = ['keys' => ['x'], 'bin' => 'render'];
    $build['a']['#cache'] = ['tag' => ['b'], 'tags' => ['wrong' => 'c']];
    $build['b']['#cache']['max_age'] = 3600;
    $build['c']['#cache']['max-age'] = 3600;
    $build['d']['#cache'][$k] = 1;
    $build['e'] = ['cache' => ['max_age' => 5]];
    return $build;
  }

}
"""

CHECK = r"""<?php

namespace Drupal\my_module\Access;

use Drupal\Core\Access\AccessResult;
use Drupal\Core\Cache\CacheableMetadata;
use Drupal\Core\Entity\EntityInterface;
use Drupal\Core\Form\ConfigFormBase;
use Drupal\node\Entity\Node;
use Drupal\node\NodeInterface;

class Check extends ConfigFormBase {

  public function access(NodeInterface $node, EntityInterface $entity, $loose) {
    $config = $this->config('my_module.settings');
    $term = \Drupal::entityTypeManager()->getStorage('taxonomy_term')->load(1);
    $loaded = Node::load(1);
    $metadata = new CacheableMetadata();
    $metadata->addCacheableDependency($config);
    $metadata->addCacheableDependency(\Drupal::config('system.site'));
    $metadata->addCacheableDependency($term);
    $metadata->addCacheableDependency($loaded);
    $metadata->addCacheableDependency($entity);
    $loose->addCacheableDependency($node);
    $other->addCacheableDependency($config);
    return AccessResult::allowed()
      ->addCacheableDependency($node);
  }

}
"""

HOOKS = r"""<?php

namespace Drupal\my_module\Hook;

use Drupal\Core\Hook\Attribute\Hook;

class Hooks {

  #[Hook('views_data')]
  public function viewsData(): array {
    return ['c' => ['table' => ['base' => ['cache_tags' => ['my_module_views_method']]]]];
  }

  public function other() {
    return ['cache_tags' => ['not_a_tag_other']];
  }

}
"""

PROCEDURAL = r"""<?php

function my_module_warm() {
  \Drupal::cache()->set('my_module:procedural', 1);
  $cache = \Drupal::cache('data');
  $cache->get('my_module:procedural');
}

function my_module_badkey() {
  $build = ['#cache' => ['max_age' => 0]];
  $build['#cache']['max_age'] = 1;
  return $build;
}

function my_module_theme() {
  return ['my_card' => ['variables' => ['data' => NULL, 'flag' => NULL]]];
}
"""

VIEWS = """<?php

function my_module_views_data() {
  $data['a']['table']['base'] = [
    'cache_tags' => ['my_module_views', 'my_module_views:' . $x, $tags],
  ];
  $data['b']['table']['base']['cache_tags'] = ['my_module_views_assigned'];
  return $data;
}

function my_module_other() {
  return ['cache_tags' => ['not_a_tag_elsewhere']];
}
"""

FILES = {
    "my_module.info.yml": INFO,
    "src/Service/Rates.php": RATES,
    "src/Service/Local.php": LOCAL,
    "src/Build.php": BUILD,
    "src/BadKeys.php": BAD_KEYS,
    "src/Access/Check.php": CHECK,
    "src/Hook/Hooks.php": HOOKS,
    "my_module.module": PROCEDURAL,
    "my_module.views.inc": VIEWS,
}


def _line(source: str, text: str) -> int:
    lines = [n for n, line in enumerate(source.splitlines(), 1) if text in line]
    assert len(lines) == 1, (text, lines)
    return lines[0]


@pytest.fixture(scope="module")
def mapped(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("project")
    (root / ".periplus").mkdir()
    (root / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - drupal_basic@0.6.2\n  - drupal_bad_code@0.1.1\n"
    )
    for name, text in FILES.items():
        path = root / MODULE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    report: MapReport = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )
    assert report.problems == () and report.not_executed == (), report
    assert report.map_path is not None
    document: dict[str, Any] = json.loads(Path(report.map_path).read_text())
    return document


def _edges(document: dict[str, Any], kind: str, start: str) -> set[tuple[str, int]]:
    """The far end's id without its namespace, and the line, of each edge of a kind from a thing."""
    return {
        (e["to"].split("::", 1)[1], location["line"])
        for e in document["edges"]
        if e["kind"] == kind and e["from"].endswith(start)
        for location in e["locations"]
    }


def _states(document: dict[str, Any], node_type: str) -> dict[str, str]:
    return {
        n["id"].split("::", 1)[1]: n["state"] for n in document["nodes"] if n["type"] == node_type
    }


def _at(source: str, *expected: tuple[str, str]) -> set[tuple[str, int]]:
    return {(end, _line(source, text)) for end, text in expected}


RATES_CLASS = "Drupal\\my_module\\Service\\Rates"


def test_each_write_on_a_cache_backend_gives_one_edge_at_its_line(mapped: dict[str, Any]) -> None:
    write = f"{RATES_CLASS}::write"
    assert _edges(mapped, "writes_cache_item", "Rates::write") == _at(
        RATES,
        ("my_module:typed", "->set('my_module:typed'"),
        ("my_module:assigned", "'my_module:assigned'"),
        ("my_module:given", "'my_module:given'"),
        ("my_module:static", "->set('my_module:static'"),
        ("my_module:bin:", "->set('my_module:bin:'"),
        ("my_module:constant", "set(self::CID"),
        (f"{write}|$cid", "'cache.menu'"),
        (f"{write}|static::BUILT", "static::BUILT"),
        ("my_module:many", "'my_module:many'"),
        (f"{write}|$cid", "$cid => ["),
    )
    assert _edges(mapped, "writes_cache_item", "::my_module_warm") == _at(
        PROCEDURAL, ("my_module:procedural", "\\Drupal::cache()->set(")
    )


def test_each_read_and_each_delete_gives_one_edge_at_its_line(mapped: dict[str, Any]) -> None:
    read, clear = f"{RATES_CLASS}::read", f"{RATES_CLASS}::clear"
    assert _edges(mapped, "reads_cache_item", "Rates::read") == _at(
        RATES,
        ("my_module:static", "$local->get("),
        ("my_module:typed", "->get('my_module:typed'"),
        ("my_module:bin:", '"my_module:bin:$cid"'),
        ("my_module:constant", "get(self::CID"),
        (f"{read}|$cid", "->get($cid)"),
        (f"{read}|sprintf('cache.data')", "sprintf("),
        (f"{read}|$ids", "getMultiple($ids)"),
    )
    assert _edges(mapped, "reads_cache_item", "::my_module_warm") == _at(
        PROCEDURAL, ("my_module:procedural", "$cache->get(")
    )
    assert _edges(mapped, "deletes_cache_item", "Rates::clear") == _at(
        RATES,
        ("my_module:typed", "->delete("),
        ("my_module:nobody", "->invalidate("),
        ("my_module:static", "deleteMultiple"),
        ("my_module:bin:", "deleteMultiple"),
        (f"{clear}|$this->key('…')", "invalidateMultiple"),
        (f"{clear}|Cache::PERMANENT", "invalidateMultiple"),
    )


def test_no_other_get_or_set_names_a_cache_item(mapped: dict[str, Any]) -> None:
    ids = [n["id"] for n in mapped["nodes"] if "cache_item" in n["type"]]
    assert ids and not [i for i in ids if "not_a_cache_item" in i]


def test_an_item_no_code_writes_is_unresolved_and_the_backend_is_as_written(
    mapped: dict[str, Any],
) -> None:
    states = _states(mapped, "drupal.cache_item")
    assert [i for i, state in states.items() if state != "mapped"] == ["my_module:nobody"]
    assert states["my_module:nobody"] == "unresolved"
    assert set(_states(mapped, "drupal.runtime_cache_item").values()) == {"unknown_boundary"}
    backends = {
        e["to"].split("::", 1)[1]: e["attributes"]["backend"]
        for e in mapped["edges"]
        if e["kind"] == "writes_cache_item"
    }
    assert backends["my_module:typed"] == "$this->cache"
    assert backends["my_module:given"] == "\\Drupal::service('cache.data')"
    assert backends["my_module:bin:"] == "\\Drupal::cache('render')"


def test_the_tags_given_to_a_cache_backend_are_added_tags(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_cache_tag", "Rates::write") == _at(
        RATES,
        ("my_module_item", "'my_module_item'"),
        ("my_module_item:", "'my_module_item'"),
        (f"{RATES_CLASS}::write|$tag", "'my_module_item'"),
        ("my_module_old_item", "'my_module_old_item'"),
    )
    assert _edges(mapped, "uses_cache_tag", "Rates::tags") == _at(
        RATES,
        (f"{RATES_CLASS}::tags|$tags", "Cache::PERMANENT, $tags"),
        ("config:my_module.settings", "'config:my_module.settings'"),
        ("node_list", "'config:my_module.settings'"),
        ("node:", "'config:my_module.settings'"),
        ("user:", '"user:$id"'),
    )


def test_a_variable_with_one_written_value_is_that_value(mapped: dict[str, Any]) -> None:
    for kind, expected in {
        "writes_cache_item": [
            ("my_module:local", "set($cid"),
            ("my_module:local_constant", "set($own"),
        ],
        "uses_cache_tag": [("my_module_local_tag", '["tags"][] = $tag')],
        "edits_config_object": [("my_module.local", "getEditable($name)")],
        "writes_config_key": [("my_module.local:a.b", "set($key")],
        "uses_entity_type": [("node", "getStorage($type)")],
        "links_to_route": [("my_module.local_route", "fromRoute($route)")],
        "uses_service": [("my_module.local_service", "service($service)")],
    }.items():
        assert _edges(mapped, kind, "Local::once") == _at(LOCAL, *expected), kind
    assert "drupal.event::my_module.fired" in {
        e["from"]
        for e in mapped["edges"]
        if e["kind"] == "dispatched_by" and e["to"].endswith("Local::once")
    }
    assert not [
        n["id"]
        for n in mapped["nodes"]
        if n["state"] == "unknown_boundary" and "Local::once" in n["id"]
    ]


def test_a_variable_with_another_value_stays_an_unknown_boundary(mapped: dict[str, Any]) -> None:
    owner = "Drupal\\my_module\\Service\\Local::unknown"
    assert _edges(mapped, "reads_cache_item", "Local::unknown") == _at(
        LOCAL,
        (f"{owner}|$two", "get($two)"),
        (f"{owner}|$given", "cache->get($given)"),
        (f"{owner}|$built", "get($built)"),
        (f"{owner}|$looped", "get($looped)"),
        (f"{owner}|$changed", "get($changed)"),
    )
    marks = [
        n for n in mapped["nodes"] if n["type"] == "php.call_site" and "Local::unknown" in n["id"]
    ]
    assert [n["id"] for n in marks if (n.get("attributes") or {}).get("resolution") == "runtime"]


def test_the_tags_of_a_bin_a_container_gives_are_read(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_cache_tag", "Local::container") == _at(
        LOCAL,
        ("my_module_in_place", "'my_module_in_place'"),
        ("my_module_local_bin", "'my_module_local_bin'"),
    )


def test_only_views_data_gives_views_cache_tags(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_cache_tag", "::my_module_views_data") == _at(
        VIEWS,
        ("my_module_views", "'my_module_views',"),
        ("my_module_views:", "'my_module_views',"),
        ("my_module_views_data|$tags", "'my_module_views',"),
        ("my_module_views_assigned", "'my_module_views_assigned'"),
    )
    assert _edges(mapped, "uses_cache_tag", "Hooks::viewsData") == _at(
        HOOKS, ("my_module_views_method", "'my_module_views_method'")
    )
    assert "not_a_tag" not in json.dumps(
        [n["id"] for n in mapped["nodes"] if n["type"].endswith(("cache_tag", "cache_tag_prefix"))]
    )


def test_a_lifetime_ends_at_its_value(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "sets_cache_max_age", "Build::arrays") == _at(
        BUILD,
        ("600", "=> 600"),
        ("permanent", "=> Cache::PERMANENT"),
        ("0", "= 0;"),
        ("permanent", "= -1;"),
        ("Drupal\\my_module\\Build::arrays|self::TTL", "self::TTL"),
    )
    assert _edges(mapped, "sets_cache_max_age", "Build::calls") == _at(
        BUILD,
        ("60", "(60)"),
        ("Drupal\\my_module\\Build::calls|$age", "($age)"),
        ("61", "(61)"),
        ("62", "(62)"),
    )
    assert _edges(mapped, "sets_cache_max_age", "Build::otherConstant") == _at(
        BUILD, ("Drupal\\my_module\\Build::otherConstant|Other::PERMANENT", "Other::PERMANENT")
    )


def test_render_cache_keys_are_joined_as_far_as_they_are_text(mapped: dict[str, Any]) -> None:
    owner = "Drupal\\my_module\\Build::arrays"
    assert _edges(mapped, "sets_render_cache_keys", "Build::arrays") == _at(
        BUILD,
        ("shop:top", "['shop', 'top']"),
        ("shop:", "['shop', $id]"),
        ("shop:by:", "'by:'"),
        (f"{owner}|$id", "['keys'] = $id"),
        (f"{owner}|[$id, 'late']", "'late'"),
    )


def test_a_cacheable_dependency_ends_at_what_the_code_states(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_cacheability_of", "Check::access") == _at(
        CHECK,
        ("my_module.settings", "$metadata->addCacheableDependency($config)"),
        ("system.site", "'system.site'"),
        ("taxonomy_term", "addCacheableDependency($term)"),
        ("node", "addCacheableDependency($loaded)"),
        ("node", "      ->addCacheableDependency($node)"),
    )


def test_a_key_core_does_not_read_in_a_cache_array_is_bad_practice(mapped: dict[str, Any]) -> None:
    pattern = "unknown key in a #cache array"
    assert _edges(mapped, "uses_bad_practice", "BadKeys::build") == _at(
        BAD_KEYS,
        (pattern, "'max_age' => 0"),
        (pattern, "'tag' => ['b']"),
        (pattern, "['max_age'] = 3600"),
    )
    assert _edges(mapped, "uses_bad_practice", "::my_module_badkey") == _at(
        PROCEDURAL, (pattern, "'max_age' => 0"), (pattern, "['max_age'] = 1")
    )


def test_a_write_of_an_item_sets_off_its_readers(mapped: dict[str, Any]) -> None:
    to, starts = mapped["cause_to_kinds"], mapped["cause_from_kinds"]
    assert {"writes_cache_item", "deletes_cache_item"} <= set(to)
    assert {"reads_cache_item", "uses_cacheability_of"} <= set(starts)
