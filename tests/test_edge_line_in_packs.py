"""An edge sits at the line that writes the relation, when a call or a list runs over lines."""

from pathlib import Path

from test_demo_a_support import mapped, pin, plant

STORE = """<?php

namespace App;

class Store {
  public function load(): array {
    return [];
  }
}
"""
SHOP = """<?php

namespace App;

class Shop {
  /**
   * The store.
   *
   * @var Store
   */
  protected $store;

  public function __construct(private Store $other) {
  }

  public function run(Store $given): void {
    $a = $this->other
      ->load();
    $b = $given
      ->load();
  }
}
"""
SERVER = """package main

import "net/http"

func serve(handler http.Handler) *http.Server {
\treturn &http.Server{
\t\tAddr:    ":80",
\t\tHandler: handler,
\t}
}
"""


def _lines(root: Path, kind: str) -> set[int]:
    return {
        place["line"]
        for edge in mapped(root)["edges"]
        if edge["kind"] == kind
        for place in edge["locations"]
    }


def test_a_call_over_lines_sits_where_its_method_is_written(tmp_path: Path) -> None:
    plant(tmp_path, {"src/Store.php": STORE, "src/Shop.php": SHOP})
    pin(tmp_path, "php_basic@0.5.2")
    assert _lines(tmp_path, "calls") == {18, 20}
    assert _lines(tmp_path, "property_typed_as") == {9, 13}


def test_a_server_handler_sits_at_its_key(tmp_path: Path) -> None:
    plant(tmp_path, {
        "main.go": SERVER,
        ".periplus/settings.yml": "periplus_version: 0\npacks:\n  - go_basic@0.1.2\n"
        "  - nethttp_basic@0.1.1\nvalues:\n  go_module: x\n",
    })
    assert _lines(tmp_path, "nethttp_handler") == {8}


def test_a_call_on_a_repository_sits_where_its_method_is_written(tmp_path: Path) -> None:
    plant(tmp_path, {
        "src/Entity/Entry.php": "<?php\n\nnamespace App\\Entity;\n\n"
        "use App\\Repository\\EntryRepository;\nuse Doctrine\\ORM\\Mapping as ORM;\n\n"
        "#[ORM\\Entity(repositoryClass: EntryRepository::class)]\nclass Entry {}\n",
        "src/Repository/EntryRepository.php": "<?php\n\nnamespace App\\Repository;\n\n"
        "class EntryRepository {\n  public function findRead() {}\n}\n",
        "src/Reader.php": "<?php\n\nnamespace App;\n\nuse App\\Entity\\Entry;\n"
        "use Doctrine\\ORM\\EntityManagerInterface;\n\nclass Reader {\n"
        "  public function read(EntityManagerInterface $em) {\n    return $em\n"
        "      ->getRepository(Entry::class)\n      ->findRead();\n  }\n}\n",
    })
    pin(tmp_path, "php_basic@0.5.2", "symfony_basic@0.1.1")
    # Line 11 is the call of getRepository() itself.
    assert _lines(tmp_path, "calls") == {11, 12}
