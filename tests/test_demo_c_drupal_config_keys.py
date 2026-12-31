"""Drupal configuration keys, declared, defaulted, read and written, on one planted module.

A schema declares simple configuration beside a config entity, a wildcard and a data type; an
install file writes keys in each YAML form, with keys the schema lacks; a form, services and a
.module file read and write keys in each written form. Calls that look like key reads and are not
sit beside each form. The module is mapped once and each test reads one part of it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

MODULE = Path("web/modules/custom/shop")

SCHEMA = """shop.settings:
  type: config_object
  label: 'Shop settings'
  mapping:
    limits:
      type: mapping
      label: Limits
      mapping:
        max:
          type: integer
          label: 'Max'
        # A comment between keys.
        min:
          label: 'Min'
          type: integer
    enabled:
      type: boolean
    api_key:
      type: string
    allowed:
      type: sequence
      sequence:
        type: string
    rates:
      type: sequence
      sequence:
        type: mapping
        mapping:
          amount:
            type: float
    help:
      type: text
    url:
      type: uri
    nothing:
      type: string
    'quoted:key':
      type: integer
    named:
      type: shop.named_type
shop.named_type:
  type: mapping
  mapping:
    inner:
      type: string
shop.item.*:
  type: config_entity
  mapping:
    weight:
      type: integer
shop.wild.*:
  type: config_object
  mapping:
    w:
      type: string
"""
INSTALL = """limits:
  max: 10
  min: -1
enabled: true
api_key: 'secret-token'
allowed:
  - a
  - b
rates:
  - amount: 1.5
help: |
  key: not a key
  text
note: "x: y"
langcode: en
_core:
  default_config_hash: abc
extra:
  nested: 'yes'  # a comment
'quoted:key': 3
empty: ''
nothing: null
listed: []
named:
  inner: 'deep'
url: http://example.com/#top
"""
FORM = r"""<?php

namespace Drupal\shop\Form;

use Drupal\Core\Form\ConfigFormBase;
use Drupal\Core\Form\ConfigTarget;
use Drupal\Core\Form\FormStateInterface;

class SettingsForm extends ConfigFormBase {

  protected function getEditableConfigNames() {
    return ['shop.settings'];
  }

  public function getFormId() {
    return 'shop_settings';
  }

  public function buildForm(array $form, FormStateInterface $form_state) {
    $form['max'] = ['#type' => 'number', '#config_target' => 'shop.settings:limits.max'];
    $form['min'] = [
      '#type' => 'number',
      '#config_target' => new ConfigTarget('shop.settings', 'limits.min'),
    ];
    $form['enabled'] = [
      '#type' => 'checkbox',
      '#default_value' => $this->config('shop.settings')->get('enabled'),
    ];
    // $this->config('shop.settings')->get('not_a_key_comment');
    $text = "\$this->config('shop.settings')->get('not_a_key_string')";
    $form_state->get('not_a_key_form_state');
    return parent::buildForm($form, $form_state);
  }

  public function submitForm(array &$form, FormStateInterface $form_state) {
    $this->config('shop.settings')
      ->set('enabled', $form_state->getValue('enabled'))
      ->set('api_key', $form_state->getValue('api_key'))
      ->save();
    $this->config('shop.settings')->clear('limits.' . $form_state->getValue('which'))->save();
  }

}
"""
MANAGER = r"""<?php

namespace Drupal\shop;

use Drupal\Core\Config\ConfigFactoryInterface;
use Drupal\Core\Entity\EntityTypeManagerInterface;

class ShopManager {

  public function __construct(
    protected ConfigFactoryInterface $configFactory,
    protected EntityTypeManagerInterface $entityTypeManager,
    protected $container,
  ) {}

  public function limits() {
    $max = $this->configFactory->get('shop.settings')->get('limits.max');
    $config = $this->configFactory->getEditable('shop.settings');
    $min = $config->get('limits.min');
    $config->set('limits.max', 5)->set('limits.typo', 1)->save();
    $key = 'enabled';
    $v = $config->get($key);
    $w = $config->get("limits.$key");
    $node = $this->entityTypeManager->getStorage('node')->load(1);
    $node->get('not_a_key_entity_field');
    $this->container->get('not_a_key.service');
    $other = \Drupal::config('shop.settings');
    $other = \Drupal::config('system.site');
    $other->get('not_a_key_two_values');
    $named_config->get('not_a_key_by_name');
    $fn = function () use ($config) {
      return $config->get('not_a_key_closure');
    };
    \Drupal::config('system.site')->get('name');
    return [$max, $min, $v, $w, $fn];
  }

  public function viaDrupal() {
    return [
      \Drupal::config('shop.settings')->get('allowed'),
      \Drupal::configFactory()->get('shop.settings')->get('rates'),
      \Drupal::config('shop.settings')->get($this->which),
    ];
  }

  public function param($config) {
    return $config->get('not_a_key_parameter');
  }

}
"""
HOLDER = r"""<?php

namespace Drupal\shop;

use Drupal\Core\Config\Config;
use Drupal\Core\Config\ConfigFactoryInterface;

class ShopHolder implements ShopKeys {

  const NAME = 'shop.settings';
  const KEY = 'limits.min';

  protected $config;
  protected $twice;

  protected ConfigFactoryInterface $factory;

  public function __construct(ConfigFactoryInterface $config_factory, protected $loose) {
    $this->factory = $config_factory;
    $this->config = $config_factory->getEditable('shop.settings');
    $this->twice = $config_factory->get('shop.settings');
  }

  public function other() {
    $this->twice = $this->factory->get('system.site');
  }

  public function read(Config $given) {
    $a = $this->config->get('help');
    $b = $this->factory->get(self::NAME)->get(self::KEY);
    $c = $this->factory->get(ShopHolder::NAME)->get('url');
    $d = $this->twice->get('not_a_key_property_with_two_values');
    $e = $this->loose->get('shop.settings')->get('not_a_key_untyped');
    $f = $given->get('of_an_unnamed_object');
    $g = \Drupal::state()->get('not_a_key_state');
    $h = Drupal::config('shop.settings')->get('not_a_key_unimported_drupal');
    $i = $this->config->get(static::ALLOWED);
    $j = $this->config->get(ShopKeys::RATES);
    return [$a, $b, $c, $d, $e, $f, $g, $h, $i, $j];
  }

  public function write() {
    $this->config->set(self::KEY, 2)->clear('quoted:key')->save();
    $this->factory->get('shop.settings')->set('not_a_key_immutable', 1);
  }

}
"""
PROCEDURAL = r"""<?php

function shop_cron() {
  $config = \Drupal::configFactory()->getEditable('shop.settings');
  if ($config->get('enabled')) {
    $config->set('limits.min', 0)->save();
  }
  \Drupal::service('config.factory')->getEditable('shop.settings')->clear('api_key')->save();
  $immutable = \Drupal::config('shop.settings');
  $immutable->set('not_a_key_immutable', FALSE);
  $prefix = \Drupal::config('shop.settings')->get('limits.' . $immutable->get('which'));
}

function shop_runtime($key) {
  $value = \Drupal::config('shop.settings')->get($key);
  \Drupal::configFactory()->getEditable('shop.settings')->set($key, 1)->save();
  return $value;
}
"""
KEYS = r"""<?php

namespace Drupal\shop;

interface ShopKeys {
  const ALLOWED = 'allowed';
  const RATES = 'rates';
}
"""
FILES = {
    "shop.info.yml": "name: Shop\ntype: module\ncore_version_requirement: ^10\n",
    "config/schema/shop.schema.yml": SCHEMA,
    "config/install/shop.settings.yml": INSTALL,
    "config/install/shop.item.one.yml": "id: one\nweight: 2\n",
    "config/optional/shop.wild.a.yml": "w: x\n",
    "src/Form/SettingsForm.php": FORM,
    "src/ShopManager.php": MANAGER,
    "src/ShopHolder.php": HOLDER,
    "src/ShopKeys.php": KEYS,
    "shop.module": PROCEDURAL,
}

KEY = "drupal.config_key::shop.settings:"
FORM_CLASS = r"php.method::Drupal\shop\Form\SettingsForm::"
MANAGER_CLASS = r"php.method::Drupal\shop\ShopManager::"
HOLDER_CLASS = r"php.method::Drupal\shop\ShopHolder::"
RUNTIME = "drupal.runtime_config_key::"


def _line(source: str, text: str) -> int:
    """The line of the one source line that holds the text."""
    [line] = [n for n, found in enumerate(source.splitlines(), 1) if text in found]
    return line


@pytest.fixture(scope="module")
def mapped(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], MapReport]:
    root = tmp_path_factory.mktemp("drupal_config_keys")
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


def _keys(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {n["id"]: n for n in document["nodes"] if n["type"] == "drupal.config_key"}


def _edges(document: dict[str, Any], kind: str) -> set[tuple[str, str, int]]:
    return {
        (e["from"], e["to"], location["line"])
        for e in document["edges"]
        if e["kind"] == kind
        for location in e["locations"]
    }


def test_a_config_object_schema_declares_its_nested_keys_with_their_types(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    """Only below a config_object key's mappings: not a config entity, a wildcard, a top-level
    data type, a sequence's entries, or a comment."""
    declared = {
        e["to"]: e["locations"][0]["line"]
        for e in mapped[0]["edges"]
        if e["kind"] == "schema_declares_key"
    }
    keys = _keys(mapped[0])
    assert {k: keys[k]["attributes"]["schema_type"] for k in declared} == {
        KEY + "limits": "mapping",
        KEY + "limits.max": "integer",
        KEY + "limits.min": "integer",
        KEY + "enabled": "boolean",
        KEY + "api_key": "string",
        KEY + "allowed": "sequence",
        KEY + "rates": "sequence",
        KEY + "help": "text",
        KEY + "url": "uri",
        KEY + "nothing": "string",
        KEY + "quoted:key": "integer",
        KEY + "named": "shop.named_type",
    }
    assert declared[KEY + "limits.min"] == _line(SCHEMA, "min:")


def test_an_install_file_gives_a_declared_key_the_value_written_on_its_line(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    """Every name is kept, a secret's too, with no value; a list, a mapping, null and a block give
    no value, and a key the schema does not declare is no key."""
    keys = _keys(mapped[0])
    mapped_keys = {k: n for k, n in keys.items() if n["state"] == "mapped"}
    assert {k: n["attributes"].get("default_value") for k, n in mapped_keys.items()} == {
        KEY + "limits": None,
        KEY + "limits.max": "10",
        KEY + "limits.min": "-1",
        KEY + "enabled": "true",
        KEY + "api_key": None,
        KEY + "allowed": None,
        KEY + "rates": None,
        KEY + "help": None,
        KEY + "nothing": None,
        KEY + "named": None,
        KEY + "quoted:key": None,
        KEY + "url": "http://example.com/#top",
    }
    files = {(Path(loc["file"]).name, loc["line"]) for loc in keys[KEY + "url"]["locations"]}
    assert files == {
        ("shop.settings.yml", _line(INSTALL, "url:")),
        ("shop.schema.yml", _line(SCHEMA, "url:")),
    }


def test_each_written_read_gives_one_edge_at_its_line(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    def man(text: str) -> int:
        return _line(MANAGER, text)

    limits, via = MANAGER_CLASS + "limits", MANAGER_CLASS + "viaDrupal"
    held = HOLDER_CLASS + "read"
    assert _edges(mapped[0], "reads_config_key") == {
        (FORM_CLASS + "buildForm", KEY + "enabled", _line(FORM, "'#default_value'")),
        (limits, KEY + "limits.max", man("$max =")),
        (limits, KEY + "limits.min", man("$min =")),
        # The one value $key has in that method.
        (limits, KEY + "enabled", man("$v =")),
        (limits, "drupal.config_key_prefix::shop.settings:limits.", man("$w =")),
        (limits, "drupal.config_key::system.site:name", man("get('name')")),
        (via, KEY + "allowed", man("get('allowed')")),
        (via, KEY + "rates", man("get('rates')")),
        (via, RUNTIME + via[12:] + "|shop.settings:$this->which", man("$this->which")),
        (held, KEY + "help", _line(HOLDER, "$a =")),
        (held, KEY + "limits.min", _line(HOLDER, "$b =")),
        (held, KEY + "url", _line(HOLDER, "$c =")),
        (held, KEY + "allowed", _line(HOLDER, "$i =")),
        (held, KEY + "rates", _line(HOLDER, "$j =")),
        (held, RUNTIME + held[12:] + "|$given:of_an_unnamed_object", _line(HOLDER, "$f =")),
        ("php.function::shop_cron", KEY + "enabled", _line(PROCEDURAL, "get('enabled')")),
        ("php.function::shop_cron", KEY + "which", _line(PROCEDURAL, "$prefix =")),
        (
            "php.function::shop_cron",
            "drupal.config_key_prefix::shop.settings:limits.",
            _line(PROCEDURAL, "$prefix ="),
        ),
        (
            "php.function::shop_runtime",
            RUNTIME + "shop_runtime|shop.settings:$key",
            _line(PROCEDURAL, "$value ="),
        ),
    }


def test_each_write_on_an_editable_object_gives_one_edge_at_its_line(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    """Each edge of a chain sits at its own key. A set() on \\Drupal::config() or on get() of the
    factory, which Drupal returns immutable, is no write."""
    limits, submit = MANAGER_CLASS + "limits", FORM_CLASS + "submitForm"
    held = HOLDER_CLASS + "write"
    assert _edges(mapped[0], "writes_config_key") == {
        (submit, KEY + "enabled", _line(FORM, "->set('enabled'")),
        (submit, KEY + "api_key", _line(FORM, "->set('api_key'")),
        (held, KEY + "limits.min", _line(HOLDER, "->clear('quoted:key')")),
        (held, KEY + "quoted:key", _line(HOLDER, "->clear('quoted:key')")),
        (submit, "drupal.config_key_prefix::shop.settings:limits.", _line(FORM, "->clear(")),
        (limits, KEY + "limits.max", _line(MANAGER, "'limits.typo'")),
        (limits, KEY + "limits.typo", _line(MANAGER, "'limits.typo'")),
        ("php.function::shop_cron", KEY + "limits.min", _line(PROCEDURAL, "'limits.min'")),
        ("php.function::shop_cron", KEY + "api_key", _line(PROCEDURAL, "clear('api_key')")),
        (
            "php.function::shop_runtime",
            RUNTIME + "shop_runtime|shop.settings:$key",
            _line(PROCEDURAL, "->set($key"),
        ),
    }


def test_a_config_target_joins_the_form_method_to_its_key(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    build = FORM_CLASS + "buildForm"
    assert _edges(mapped[0], "targets_config_key") == {
        (build, KEY + "limits.max", _line(FORM, "'shop.settings:limits.max'")),
        (build, KEY + "limits.min", _line(FORM, "new ConfigTarget")),
    }


def test_no_other_get_and_no_config_entity_gives_a_key(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    """An entity, a form state, a container, the state service, a comment, a string, a parameter, a
    variable or property with two values, an object known only by its name, an untyped factory,
    Drupal written with no import in a namespace, a variable in a closure, and the keys of a config
    entity's or a wildcard's install file."""
    ids = {n["id"] for n in mapped[0]["nodes"]} | {
        end for e in mapped[0]["edges"] for end in (e["from"], e["to"])
    }
    assert [i for i in ids if "not_a_key" in i and "config_key" in i] == []
    entities = ("drupal.config_key::shop.item", "drupal.config_key::shop.wild")
    assert [i for i in ids if i.startswith(entities)] == []


def test_a_key_nothing_declares_ends_unresolved_and_a_variable_at_an_unknown_boundary(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    states = {n["id"]: n["state"] for n in mapped[0]["nodes"]}
    assert states[KEY + "limits.max"] == "mapped"
    assert states[KEY + "limits.typo"] == "unresolved"
    assert states["drupal.config_key::system.site:name"] == "unresolved"
    assert {s for i, s in states.items() if i.startswith(RUNTIME)} == {"unknown_boundary"}
    assert ("drupal.config_key::shop.settings:limits", "drupal.config::shop.settings") in {
        (e["from"], e["to"]) for e in mapped[0]["edges"] if e["kind"] == "config_key_of"
    }


def test_a_change_to_a_key_sets_off_its_readers_and_its_writers_set_it_off(
    mapped: tuple[dict[str, Any], MapReport],
) -> None:
    assert "reads_config_key" in mapped[0]["cause_from_kinds"]
    assert "writes_config_key" in mapped[0]["cause_to_kinds"]
    assert "targets_config_key" in mapped[0]["cause_from_kinds"]
    assert "config_key_of" in mapped[0]["grouping_kinds"]
