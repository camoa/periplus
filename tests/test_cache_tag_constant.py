"""A cache tag written as a constant of the class ends at the tag the constant names."""

from pathlib import Path

from test_demo_a_support import mapped, nodes, pin, plant

CODE = r"""<?php
namespace Drupal\shop;
use Drupal\Core\Cache\Cache;
use Drupal\Core\Cache\CacheBackendInterface;
class Map {
  private const TAG = 'shop:map';
  public function __construct(protected CacheBackendInterface $cache) {}
  public function data() {
    $this->cache->set('shop.map', [], 900, [self::TAG]);
  }
  public function clear() {
    Cache::invalidateTags([self::TAG]);
  }
}
"""


def test_a_tag_in_a_class_constant(tmp_path: Path) -> None:
    base = "web/modules/custom/shop/"
    plant(tmp_path, {
        base + "shop.info.yml": "name: Shop\ntype: module\n", base + "src/Map.php": CODE,
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "twig_basic@0.1.0", "drupal_basic@0.6.2")
    document = mapped(tmp_path)
    tag = "drupal.cache_tag::shop:map"
    assert nodes(document)[tag]["state"] == "mapped"
    assert {
        (e["kind"], e["from"].rsplit("::", 1)[1], e["locations"][0]["line"])
        for e in document["edges"] if e["to"] == tag
    } == {("uses_cache_tag", "data", 9), ("invalidates_cache_tag", "clear", 12)}
