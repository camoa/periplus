"""Drupal cache tags, added and invalidated, on one planted module.

A block adds tags in each written form, a value object returns them, a service invalidates them on
each kind of receiver, and a .module file does both in plain functions. Texts that look like tags
and are not sit beside each form. The module is mapped once and each test reads one part of it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

MODULE = Path("web/modules/custom/my_module")

BLOCK = r"""<?php

namespace Drupal\my_module\Plugin\Block;

use Drupal\Core\Block\BlockBase;
use Drupal\Core\Cache\Cache;
use Drupal\Core\Cache\CacheableMetadata;

class TagBlock extends BlockBase {

  public function build() {
    $build = [
      '#markup' => 'x',
      '#cache' => [
        'contexts' => ['user.roles', 'not_a_tag_context'],
        'tags' => ['config:my_module.settings', "node_list", 'node:' . $this->id, "user:$u", $x],
        'keys' => ['not_a_tag_key'],
      ],
      'child' => ['tags' => ['not_a_tag_child']],
    ];
    // $build['#cache']['tags'][] = 'not_a_tag_comment';
    /* 'tags' => ['not_a_tag_block_comment'] */
    $text = "'#cache' => ['tags' => ['not_a_tag_string']]";
    $doc = <<<EOT
    '#cache' => ['tags' => ['not_a_tag_heredoc']]
    EOT;
    $build['#cache']['tags'][] = 'my_module_appended';
    $build['inner']['#cache']['tags'] = ['my_module_assigned', 'my_module_part:' . $i];
    $build['#cache']['tags'] = $entity->getCacheTags();
    $metadata = new CacheableMetadata();
    $metadata->addCacheTags(['my_module_added', array_map(fn($i) => 'not_a_tag_fn', $ids)]);
    $metadata->setCacheTags(['taxonomy_term_list:tags']);
    $metadata->addCacheTags($more_tags);
    $metadata?->addCacheTags(['my_module_nullsafe']);
    $maybe->addCacheTags(['not_a_tag_untyped']);
    $metadata->addCacheTags(array('my_module_old_add'));
    $build['old'] = array('#cache' => array('tags' => array('my_module_old')));
    $build['listed'] = ['#cache' => ['tags' => ['my_module_listed', t('not_a_tag_in_call')]]];
    $metadata->addCacheTags(['not_a_tag_key' => 'not_a_tag_value']);
    $metadata->addCacheContexts(['not_a_tag_in_contexts']);
    $metadata->addCacheTags(explode(',', 'not_a_tag_explode'));
    return $build;
  }

  public function getCacheTags() {
    return Cache::mergeTags(
      parent::getCacheTags(),
      ['my_module_merged', 'node_list:article'],
      array_merge(['not_a_tag_nested'], $x),
      $data['not_a_tag_subscript'] ?? [],
    );
  }

  public function getCacheContexts() {
    return ['not_a_tag_context_body'];
  }

}
"""
VALUE = r"""<?php

namespace Drupal\my_module;

class TagValue {

  public function getCacheTags() {
    $unused = function () {
      return ['not_a_tag_in_closure'];
    };
    return ['my_module_value', 'nonsense_type:5'];
  }

}
"""
CLEARER = r"""<?php

namespace Drupal\my_module\Service;

use Drupal\Core\Cache\Cache;
use Drupal\Core\Cache\CacheTagsInvalidatorInterface;

class Clearer {

  protected $assigned;

  protected $untyped;

  public function __construct(
    protected readonly CacheTagsInvalidatorInterface $cacheTagsInvalidator,
    CacheTagsInvalidatorInterface $assigned_invalidator,
  ) {
    $this->assigned = $assigned_invalidator;
  }

  public function clearStatic() {
    Cache::invalidateTags(['my_module_added', 'config:my_module.settings']);
    \Drupal\Core\Cache\Cache::invalidateTags(['my_module_full']);
    Cache::invalidateTags($cache_ids);
  }

  public function clearService() {
    \Drupal::service('cache_tags.invalidator')->invalidateTags(['my_module_merged']);
    \Drupal::service(
      'cache_tags.invalidator'
    )->invalidateTags([
      'my_module_multiline',
    ]);
  }

  public function clearTyped(CacheTagsInvalidatorInterface $invalidator, $loose) {
    $this->cacheTagsInvalidator->invalidateTags(['my_module_value', 'my_module_part:' . $u]);
    $this->assigned->invalidateTags(['my_module_assigned']);
    $invalidator->invalidateTags(['my_module_appended']);
    $loose->invalidateTags(['not_a_tag_loose']);
    $this->untyped->invalidateTags(['not_a_tag_untyped']);
    $this->cacheTagsInvalidator->invalidateTags($typed_tags);
  }

}
"""
OTHER_CACHE = r"""<?php

namespace Drupal\my_module\Service;

use Drupal\my_module\Cache;

class OtherClearer {

  public function clear() {
    Cache::invalidateTags(['not_a_tag_other_cache']);
  }

}
"""
ALIASED = r"""<?php

namespace Drupal\my_module\Service;

use Drupal\Core\Cache\Cache as CoreCache;
use Drupal\my_module\Foo;

class AliasedClearer {

  public function clear() {
    CoreCache::invalidateTags(['my_module_aliased']);
  }

  public function tags() {
    return CoreCache::mergeTags($y, ['my_module_alias_merged']);
  }

  public function mixed() {
    CoreCache::invalidateTags(['not_a_tag_mixed']);
    Foo::invalidateTags(['not_a_tag_foo']);
  }

}
"""
PROCEDURAL = r"""<?php

use Drupal\Core\Cache\Cache;

function my_module_preprocess_page(&$variables) {
  $variables['#cache']['tags'][] = 'my_module_procedural';
  $variables['#cache'] = ['tags' => ['my_module_hashed'], 'contexts' => ['not_a_tag_ctx']];
  $variables['page'] = ['#cache' => ['tags' => $page_tags]];
}

function my_module_clear() {
  Cache::invalidateTags(['my_module_procedural', 'user_list']);
}
"""
FILES = {
    "my_module.info.yml": "name: My module\ntype: module\ncore_version_requirement: ^10\n",
    "config/install/my_module.settings.yml": "limit: 5\n",
    "src/Plugin/Block/TagBlock.php": BLOCK,
    "src/TagValue.php": VALUE,
    "src/Service/Clearer.php": CLEARER,
    "src/Service/OtherClearer.php": OTHER_CACHE,
    "src/Service/AliasedClearer.php": ALIASED,
    "my_module.module": PROCEDURAL,
}

BUILD = r"php.method::Drupal\my_module\Plugin\Block\TagBlock::build"
BLOCK_TAGS = r"php.method::Drupal\my_module\Plugin\Block\TagBlock::getCacheTags"
VALUE_TAGS = r"php.method::Drupal\my_module\TagValue::getCacheTags"
CLEAR = r"php.method::Drupal\my_module\Service\Clearer::"
PREPROCESS = "php.function::my_module_preprocess_page"
CLEAR_FUNCTION = "php.function::my_module_clear"
ALIAS = r"php.method::Drupal\my_module\Service\AliasedClearer::"
ALIAS_RUNTIME = r"drupal.runtime_cache_tag::Drupal\my_module\Service\AliasedClearer::"


def _line(source: str, text: str) -> int:
    """The line of the one source line that holds the text."""
    [line] = [n for n, found in enumerate(source.splitlines(), 1) if text in found]
    return line


@pytest.fixture(scope="module")
def mapped(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], MapReport]:
    root = tmp_path_factory.mktemp("drupal_cache_tags")
    (root / ".periplus").mkdir()
    (root / ".periplus" / "settings.yml").write_text(
        "periplus_version: 0\npacks:\n  - drupal_basic@0.6.2\n"
    )
    for name, text in FILES.items():
        path = root / MODULE / name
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
    return json.loads(Path(report.map_path).read_text()), report


def _edges(document: dict[str, Any], kind: str) -> set[tuple[str, str, int]]:
    return {
        (e["from"], e["to"], location["line"])
        for e in document["edges"]
        if e["kind"] == kind
        for location in e["locations"]
    }


def test_each_written_form_of_an_added_tag_gives_one_edge_at_its_line(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    block = _line(BLOCK, "'tags' => ['config:")
    merged = _line(BLOCK, "['my_module_merged'")
    assigned = _line(BLOCK, "['inner']")
    value = _line(VALUE, "return ['my_module_value'")
    runtime = r"drupal.runtime_cache_tag::Drupal\my_module\Plugin\Block\TagBlock::build|"
    assert _edges(mapped[0], "uses_cache_tag") == {
        (BUILD, "drupal.cache_tag::config:my_module.settings", block),
        (BUILD, "drupal.cache_tag::node_list", block),
        (BUILD, "drupal.cache_tag_prefix::node:", block),
        (BUILD, "drupal.cache_tag_prefix::user:", block),
        (BUILD, runtime + "$x", block),
        (BUILD, "drupal.cache_tag::my_module_appended", _line(BLOCK, "'my_module_appended'")),
        (BUILD, "drupal.cache_tag::my_module_assigned", assigned),
        (BUILD, "drupal.cache_tag_prefix::my_module_part:", assigned),
        (BUILD, "drupal.cache_tag::my_module_added", _line(BLOCK, "'my_module_added'")),
        (BUILD, "drupal.cache_tag::taxonomy_term_list:tags", _line(BLOCK, "setCacheTags")),
        (BUILD, runtime + "$more_tags", _line(BLOCK, "addCacheTags($more_tags)")),
        (BUILD, "drupal.cache_tag::my_module_nullsafe", _line(BLOCK, "?->addCacheTags")),
        (BUILD, "drupal.cache_tag::my_module_old_add", _line(BLOCK, "my_module_old_add")),
        (BUILD, "drupal.cache_tag::my_module_old", _line(BLOCK, "'my_module_old')")),
        (BUILD, "drupal.cache_tag::my_module_listed", _line(BLOCK, "my_module_listed")),
        (ALIAS + "tags", "drupal.cache_tag::my_module_alias_merged", _line(ALIASED, "mergeTags")),
        (ALIAS + "tags", ALIAS_RUNTIME + "tags|$y", _line(ALIASED, "mergeTags")),
        (BLOCK_TAGS, "drupal.cache_tag::my_module_merged", merged),
        (BLOCK_TAGS, "drupal.cache_tag::node_list:article", merged),
        (VALUE_TAGS, "drupal.cache_tag::my_module_value", value),
        (VALUE_TAGS, "drupal.cache_tag::nonsense_type:5", value),
        (PREPROCESS, "drupal.cache_tag::my_module_procedural", _line(PROCEDURAL, "[] = 'my_mo")),
        (PREPROCESS, "drupal.cache_tag::my_module_hashed", _line(PROCEDURAL, "my_module_hashed")),
        (
            PREPROCESS,
            "drupal.runtime_cache_tag::my_module_preprocess_page|$page_tags",
            _line(PROCEDURAL, "$page_tags"),
        ),
    }


def test_a_text_outside_a_tag_list_makes_no_tag(mapped: tuple[dict[str, Any], MapReport]) -> None:
    """A context, another key, a comment, a string, a heredoc, a closure, a call nested in an
    argument or in a tags list, a subscript, a call on an object nothing types, and an alias
    beside a class of the same method name outside core."""
    ids = {n["id"] for n in mapped[0]["nodes"]} | {
        end for e in mapped[0]["edges"] for end in (e["from"], e["to"])
    }
    assert [i for i in ids if "not_a_tag" in i and "cache_tag" in i] == []
    tags = {n["id"] for n in mapped[0]["nodes"] if n["type"].startswith("drupal.cache_tag")}
    assert "drupal.cache_tag::user.roles" not in tags
    assert "drupal.cache_tag::#cache" not in tags


def test_each_known_receiver_of_an_invalidation_gives_one_edge_at_its_line(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    def clr(text: str) -> int:
        return _line(CLEARER, text)

    static, typed = CLEAR + "clearStatic", CLEAR + "clearTyped"
    service = CLEAR + "clearService"
    runtime = r"drupal.runtime_cache_tag::Drupal\my_module\Service\Clearer::"
    procedural = _line(PROCEDURAL, "'user_list'")
    assert _edges(mapped[0], "invalidates_cache_tag") == {
        (static, "drupal.cache_tag::my_module_added", clr("'my_module_added'")),
        (static, "drupal.cache_tag::config:my_module.settings", clr("'my_module_added'")),
        (static, "drupal.cache_tag::my_module_full", clr("'my_module_full'")),
        (static, runtime + "clearStatic|$cache_ids", clr("$cache_ids")),
        (service, "drupal.cache_tag::my_module_merged", clr("'my_module_merged'")),
        (service, "drupal.cache_tag::my_module_multiline", clr("'my_module_multiline'")),
        (typed, "drupal.cache_tag::my_module_value", clr("'my_module_value'")),
        (typed, "drupal.cache_tag_prefix::my_module_part:", clr("'my_module_value'")),
        (typed, "drupal.cache_tag::my_module_assigned", clr("'my_module_assigned'")),
        (typed, "drupal.cache_tag::my_module_appended", clr("'my_module_appended'")),
        (typed, runtime + "clearTyped|$typed_tags", clr("$typed_tags")),
        (ALIAS + "clear", "drupal.cache_tag::my_module_aliased", _line(ALIASED, "_aliased'")),
        (CLEAR_FUNCTION, "drupal.cache_tag::my_module_procedural", procedural),
        (CLEAR_FUNCTION, "drupal.cache_tag::user_list", procedural),
    }


def test_a_tag_no_code_adds_ends_unresolved_and_a_variable_at_an_unknown_boundary(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    states = {n["id"]: n["state"] for n in mapped[0]["nodes"]}
    assert states["drupal.cache_tag::my_module_added"] == "mapped"
    assert states["drupal.cache_tag_prefix::my_module_part:"] == "mapped"
    assert states["drupal.cache_tag::my_module_full"] == "unresolved"
    assert states["drupal.cache_tag::user_list"] == "unresolved"
    assert {s for i, s in states.items() if i.startswith("drupal.runtime_cache_tag::")} == {
        "unknown_boundary"
    }


def test_a_config_tag_and_an_entity_tag_join_to_what_drupal_invalidates_them_for(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    joins = {
        (e["kind"], e["from"], e["to"])
        for e in mapped[0]["edges"]
        if e["kind"] in ("cache_tag_for_config", "cache_tag_for_entity_type")
    }
    entity, config = "cache_tag_for_entity_type", "cache_tag_for_config"
    tag, prefix = "drupal.cache_tag::", "drupal.cache_tag_prefix::"
    assert joins == {
        (config, tag + "config:my_module.settings", "drupal.config::my_module.settings"),
        (entity, tag + "node_list", "drupal.entity_type::node"),
        (entity, tag + "node_list:article", "drupal.entity_type::node"),
        (entity, tag + "taxonomy_term_list:tags", "drupal.entity_type::taxonomy_term"),
        (entity, prefix + "node:", "drupal.entity_type::node"),
        (entity, prefix + "user:", "drupal.entity_type::user"),
    }


def test_an_invalidation_sets_off_the_code_that_adds_the_tag(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    assert "uses_cache_tag" in mapped[0]["cause_from_kinds"]
    assert "invalidates_cache_tag" in mapped[0]["cause_to_kinds"]
    assert "cache_tag_for_config" in mapped[0]["cause_from_kinds"]
