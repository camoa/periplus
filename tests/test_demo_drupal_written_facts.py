"""Drupal edges rest on what the code writes: no hook, key, route or class from a likeness.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_demo_a_support import mapped, plant

EXTENSION: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2, twig_tweak_basic@0.0.3, js_basic@0.0.4, drupal_js_basic@0.3.1]
folders:
  custom_module: "."
  source: "./**"
  module_root: "./**"
  js_source: "./**"
  config: "./config"
""",
    "js/a.js": """\
function f(arr, o) {
  [drupalSettings.akey, drupalSettings['two']] = arr;
  o[drupalSettings.readme] = 1;
  return [drupalSettings.listed];
}
""",
    "m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
    "m.libraries.yml": """\
good:
  js:
    js/a.js: {}
""",
    "m.module": """\
<?php
class InModule {
  function alter(&$b) { $b['#attached']['library'][] = 'm/fromclass'; }
}
function m_helper(&$b) { $b['#attached']['library'][] = 'm/fromfn'; }
""",
    "m.routing.yml": r"""m.page:
  path: /p
  defaults: {_controller: '\Drupal\m\Lib\Named::build'}
  requirements: {_access: 'TRUE'}
""",
    "src/Hook/G.php": r"""<?php
namespace Drupal\m\Hook;
use Drupal\Core\Hook\{
  Order\Order,
  Attribute\Hook,
};
class G {
  #[Hook('cron')]
  public function cron() {}
}
""",
    "src/Hook/H.php": r"""<?php
namespace Drupal\m\Hook;
use Other\Attribute\{Hook};
class H {
  #[Hook('theme')]
  public function theme() {}
}
""",
    "src/Lib/WrongFile.php": r"""<?php
namespace Drupal\m\Lib;
class Named {
  public function build() {
    return ['#attached' => ['library' => ['m/good'], 'drupalSettings' => ['akey' => 1]]];
  }
  public function anon() {
    return new class { public function inner() { return ['#attached' => ['library' => ['m/inner'], 'drupalSettings' => ['bkey' => 1]]]; } };
  }
}
""",  # noqa: E501
    "templates/thing.html.twig": """\
{{ attach_library('m/good') }}
<a href="{{ path('m.page') }}">{{ drupal_block('good_block', {a: {b: 1}}) }}</a>
{{ "path('m.quoted')" }} {{ "x" ~ path("m.second") }} {{ 'say path("m.q2")' }}
{% verbatim %}{{ path('m.verb') }} {{ attach_library('m/verb') }} {{ drupal_block('verb') }}{% endverbatim %}
{% if x %}{{ drupal_block("two") }}{% include 'other.html.twig' %}{% endif %}
<p>use path('m.prose') and include 'prose.html.twig'</p>
""",  # noqa: E501
}

HOOKS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2]
folders:
  custom_module: "modules/custom"
  config: "config"
""",
    "modules/custom/m/helper.inc": """\
<?php
function helper_form_x_alter(&$form) {}
function helper_cron() {}
""",
    "modules/custom/m/m.admin.inc": """\
<?php
function m_form_x_alter(&$form) {}
""",
    "modules/custom/m/m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
    "modules/custom/m/m.install": """\
<?php
function m_install() {}
""",
    "modules/custom/m/m.module": r"""<?php
use Drupal\Core\Hook\Attribute\LegacyHook;
use Drupal\Core\Hook\Attribute\ProceduralHookScanStop;
function m_theme() {
  return [
    'card' => ['variables' => ['link' => ['template' => 'zz'], 'nested' => ['variables' => NULL]]],
    'plain' => ['path' => 'x', 'variables' => []],
  ];
}
#[LegacyHook]
function m_cron() { m_go(); }
function m_node_insert($n) {}
class Foo { public function bar() { return ['#theme' => 'card']; } }
function m_render() { return ['#theme' => 'card']; }
function m_preprocess_node(&$variables) { $variables['node'] = other(); }
#[ProceduralHookScanStop]
function m_user_login($a) {}
function m_node_update($a) {}
""",
    "modules/custom/m/src/Ext.php": r"""<?php
namespace Drupal\m;
use Twig\Extension\AbstractExtension;
use Twig\TwigFilter;
use Twig\TwigFunction;
class Ext extends AbstractExtension {
  public function getFilters() { return [new TwigFilter('money', [$this, 'x'])]; }
  public function getFunctions() { return [new TwigFunction('money', 'a'), new TwigFunction('total', 'a'), new TwigFunction('inner', 'a')]; }
}
""",  # noqa: E501
    "modules/custom/m/src/Ext2.php": r"""<?php
namespace Drupal\m;
use Twig\Extension\AbstractExtension;
use Other\TwigFilter;
class Ext2 extends AbstractExtension {
  public function getFilters() { return [new TwigFilter('fake', [$this, 'x'])]; }
}
""",
    "modules/custom/m/src/PreHooks.php": r"""<?php
namespace Drupal\m;
use Drupal\Core\Hook\Attribute\Hook;
class PreHooks {
  #[Hook('preprocess_media__video')]
  public function pre(array &$variables): void { $variables['media'] = $this->other(); }
}
""",
    "modules/custom/m/templates/media--photo.html.twig": """\
{{ media.field_p }}
""",
    "modules/custom/m/templates/media--video.html.twig": """\
{{ media.field_v }}
""",
    "modules/custom/m/templates/node--article.html.twig": """\
{{ a | money(2) }}
{% if total(inner(3)) %}{{ b|fake }}{% endif %}
{{ node.field_x }}
{{ content.field_y }}
""",
}

DEFINITIONS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2]
folders:
  custom_module: "modules/custom"
  config: "config"
""",
    "config/m.item.a.b.yml": """\
x: 1
""",
    "config/m.item.a.c.yml": """\
x: 1
""",
    "config/m.item.q.r.yml": """\
x: 1
""",
    "config/m.other.q.r.yml": """\
x: 1
""",
    "config/m.other.q.yml": """\
x: 1
""",
    "config/m.zip.q.r.yml": """\
x: 1
""",
    "modules/custom/m/config/schema/m.schema.yml": """\
m.item.*: {type: config_object}
m.item.a.*: {type: config_object}
m.*.*.*: {type: config_object}
m.item.a.b: {type: config_object}
m.other.*.*: {type: config_object}
m.*: {type: config_object}
""",
    "modules/custom/m/m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
    "modules/custom/m/m.services.yml": r"""services:
  _defaults: {autowire: true}
  Psr\Log\LoggerInterface $acmeLogger: '@m.acme'
  Psr\Log\LoggerInterface: '@m.plain'
  m.acme:
    class: Drupal\m\Service\Acme
  m.plain:
    class: Drupal\m\Service\Acme
  m.user:
    class: Drupal\m\Service\User
    autowire: true
""",
    "modules/custom/m/migrations/foo.yml": """\
id: foo
process:
  uid:
    plugin: migration_lookup
    migration: users
    source: uid
  a:
    -
      plugin: other
      migration: nolookup
    -
      plugin: migration_lookup
      no_stub: true
      migration:
        - one
        - two
  b:
    - plugin: get
      source: x
    - plugin: migration_lookup
      migration: ['three', "four"]
    - source: x
      migration: five
      plugin: migration_lookup
""",
    "modules/custom/m/src/CardRoutes.php": r"""<?php
namespace Drupal\m;
use Drupal\Core\Entity\Routing\AdminHtmlRouteProvider;
class CardRoutes extends AdminHtmlRouteProvider {
  protected function getCollectionRoute($t) { return NULL; }
  protected function getEditFormRoute($t) { $r = parent::getEditFormRoute($t); return $r; }
}
""",
    "modules/custom/m/src/Entity/Card.php": r"""<?php
namespace Drupal\m\Entity;
use Drupal\Core\Entity\ContentEntityBase;
/**
 * @ContentEntityType(
 *   id = "card",
 *   admin_permission = "administer card",
 *   handlers = {
 *     "list_builder" = "Drupal\m\CardList",
 *     "route_provider" = {
 *       "html" = "Drupal\m\CardRoutes",
 *     },
 *   },
 *   links = {
 *     "canonical" = "/card/{card}",
 *     "add-form" = "/card/add",
 *     "edit-form" = "/card/{card}/edit",
 *     "collection" = "/cards",
 *   },
 * )
 */
class Card extends ContentEntityBase {}
""",
    "modules/custom/m/src/Form/CardForm.php": r"""<?php
namespace Drupal\m\Form;
use Drupal\Core\Entity\ContentEntityForm;
class CardForm extends ContentEntityForm {
  protected function actions(array $form, $s) { return []; }
  public function form(array $f, $s) { return $f; }
  public function save(array $f, $s) {}
}
class Card2Form extends ContentEntityForm {
  public function save(array $f, $s) {}
}
""",
    "modules/custom/m/src/Plugin/Archiver/Z.php": r"""<?php
namespace Drupal\m\Plugin\Archiver;
/**
 * @Other(id = "za")
 * @Archiver(id = "zb")
 */
class Z {}
""",
    "modules/custom/m/src/Plugin/Thing/T.php": r"""<?php
namespace Drupal\m\Plugin\Thing;
/**
 * @Other(id = "a")
 * @Thing(id = "b")
 */
class T {}
""",
    "modules/custom/m/src/Plugin/Thing/T1.php": r"""<?php
namespace Drupal\m\Plugin\Thing;
/**
 * @Thing(id = "single")
 */
class T1 {}
""",
    "modules/custom/m/src/Service/User.php": r"""<?php
namespace Drupal\m\Service;
use Psr\Log\LoggerInterface;
class User { public function __construct(private LoggerInterface $acmeLogger, LoggerInterface $other) {} }
""",  # noqa: E501
}

CODE: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2]
folders:
  custom_module: "modules/custom"
  config: "config"
""",
    "modules/custom/m/m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
    "modules/custom/m/m.module": r"""<?php
function m_entity_type_alter(array &$entity_types) {
  if ($other->has('x')) {
    $entity_types['node']->setClass(\Drupal\m\L::class);
  }
  $entity_types['user']->set('a', $entity_types['media']->foo())->setClass(\Drupal\m\L::class);
}
""",
    "modules/custom/m/m.routing.yml": """\
m.r:
  path: /r
  requirements: {_m_access: 'TRUE', _m_other: 'x', _m_block: 'TRUE'}
""",
    "modules/custom/m/m.services.yml": r"""parameters:
  m.a: 1
  m.b: 2
services:
  m.x:
    class: Drupal\m\L
    # uses %m.b%
    arguments: ['%m.a%']
  m.check:
    class: Drupal\m\L
    tags:
      - { name: access_check, applies_to: _m_access }
  m.other:
    class: Drupal\m\L
    tags:
      - { name: other_tag, applies_to: _m_other }
  m.block:
    class: Drupal\m\L
    tags:
      - name: access_check
        applies_to: _m_block
""",
    "modules/custom/m/src/Cf.php": r"""<?php
namespace Drupal\m;
use Drupal\Core\Config\{Config, ImmutableConfig, ConfigFactoryInterface};
use Drupal\Core\Entity\EntityTypeManagerInterface;
class Cf {
  protected $max;
  public function __construct(private ConfigFactoryInterface $factory, private ?Helper $helper, private readonly EntityTypeManagerInterface $etm, Helper $plain) {
    $config = $factory->get('m.settings');
    $this->max = $config->get('limits.max');
    $helper->run();
    $plain->run();
    $etm->getStorage('node');
  }
  public function a(ImmutableConfig $config, Config $c, $k) { $config->get('a.b'); $config->get($k); $c->set('x', 1); $config->set('no', 1); $c->clear("y.$k"); }
  public function b(ImmutableConfig $config) { $config = foo(); $config->get('a.b'); }
}
class Helper { public function run() {} }
""",  # noqa: E501
    "modules/custom/m/src/F.php": r"""<?php
namespace Drupal\m;
use Drupal\m\Form\{MyForm, Other};
class F {
  public function a() { return \Drupal::formBuilder()->getForm(MyForm::class); }
}
""",
    "modules/custom/m/src/Form/MyForm.php": r"""<?php
namespace Drupal\m\Form;
use Drupal\Core\Form\FormBase;
class MyForm extends FormBase { public function getFormId() { return 'my_form'; } }
""",
    "modules/custom/m/src/L.php": r"""<?php
namespace Drupal\m;
use Symfony\Component\EventDispatcher\Attribute\AsEventListener;
use Drupal\Core\Hook\Attribute\Hook;
#[AsEventListener(event: 'a.b', method: 'onA')]
#[Hook('cron', method: 'cron')]
class L {
  public function onA($e) {}
  public function cron() {}
  #[AsEventListener(event: 'c.d')]
  public function onC($e) {}
}
#[AsEventListener(event: 'x.y', method: 'onX')]
#[Hook('user_login', method: 'login')]
class L2 {
  public function onX($e) {}
  public function login($a) {}
  #[AsEventListener(event: 'z.z')]
  public function onZ($e) {}
}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/Aa.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
use Symfony\Component\Validator\Constraint;
use Vendor\Odd;
use Drupal\Core\Validation\Attribute\Constraint as P;
#[P(id: "Aa", label: "x")]
class Aa extends Constraint {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/AaValidator.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
class AaValidator {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/Bb.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
use Symfony\Component\Validator\Constraint;
use Vendor\Odd;
use Drupal\Core\Validation\Attribute\Constraint as P;
#[P(id: "Bb", label: "x")]
class Bb extends Constraint {public function validatedBy() { return $this->x; }}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/BbValidator.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
class BbValidator {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/Cc.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
use Symfony\Component\Validator\Constraint;
use Vendor\Odd;
use Drupal\Core\Validation\Attribute\Constraint as P;
#[P(id: "Cc", label: "x")]
class Cc extends Bb {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/CcValidator.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
class CcValidator {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/Dd.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
use Symfony\Component\Validator\Constraint;
use Vendor\Odd;
use Drupal\Core\Validation\Attribute\Constraint as P;
#[P(id: "Dd", label: "x")]
class Dd extends Odd {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/DdValidator.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
class DdValidator {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/Ee.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
use Symfony\Component\Validator\Constraint;
use Vendor\Odd;
use Drupal\Core\Validation\Attribute\Constraint as P;
#[P(id: "Ee", label: "x")]
class Ee extends Aa {}
""",
    "modules/custom/m/src/Plugin/Validation/Constraint/EeValidator.php": r"""<?php
namespace Drupal\m\Plugin\Validation\Constraint;
class EeValidator {}
""",
    "modules/custom/m/src/U.php": r"""<?php
namespace Drupal\m;
use Vendor\Url;
class U {
  public function a() { Url::fromRoute('m.r'); }
  public function b() { Link::createFromRoute('t', 'm.r'); }
  public function c() { \Drupal\Core\Url::fromRoute('m.r'); }
  public function d() { new Url('m.r'); }
}
""",
    "modules/custom/m/src/U3.php": r"""<?php
namespace Drupal\m;
use Drupal\Core\{Url, Link};
class U3 {
  public function a() { Url::fromRoute('m.r'); }
  public function b() { Link::createFromRoute('t', 'm.r'); }
  public function d() { new Url('m.r'); }
}
""",
}

DEPRECATED: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2, drupal_bad_code@0.1.1]
folders:
  custom_module: "."
  source: "./**"
  module_root: "./**"
  config: "./config"
""",
    "m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
    "src/A.php": r"""<?php
namespace A;
use function A\Lib\watchdog_exception;
function t($x) { return $x; }
class C {
  public function m() { t($a); watchdog_exception('x', $e); }
  public function n() { \t($a); \watchdog_exception('x', $e); }
}
""",
    "src/B.php": """\
<?php
namespace B;
class D { public function m() { t($a); watchdog_exception('x', $e); } }
""",
}

WEBFORM: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [drupal_basic@0.6.2, webform_basic@0.0.4]
folders:
  custom_module: "."
  source: "./**"
  module_root: "./**"
  config: "./config"
""",
    "config/webform.webform.contact.yml": """\
id: contact
title: Contact
elements: |-
  box:
    '#type': fieldset
    address:
      '#type': webform_custom_composite
      '#element':
        street:
          '#type': textfield
        city:
          '#type': textfield
      '#title': Address
    phone:
      '#type': tel
  mail:
    '#type': email
""",
    "m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
}


def _edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["kind"], edge["from"], edge["to"]) for edge in document["edges"]}


Edges = set[tuple[str, str, str]]


@pytest.fixture(scope="module")
def maps(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    found = {}
    for name, files in (
        ("extension", EXTENSION),
        ("hooks", HOOKS),
        ("definitions", DEFINITIONS),
        ("code", CODE),
        ("deprecated", DEPRECATED),
        ("webform", WEBFORM),
    ):
        root = tmp_path_factory.mktemp(name)
        plant(root, files)
        found[name] = mapped(root)
    return found


def _of(document: dict[str, Any], *kinds: str) -> set[tuple[str, str]]:
    return {(start, end) for kind, start, end in _edges(document) if kind in kinds}


def test_a_twig_function_counts_in_code_not_in_prose_or_verbatim(
    maps: dict[str, dict[str, Any]],
) -> None:
    template = "drupal.template::templates/thing.html.twig"
    assert _of(maps["extension"], "template_links_route") == {
        (template, "drupal.route::m.page"),
        (template, "drupal.route::m.second"),
    }
    assert _of(maps["extension"], "template_attaches_library") == {
        (template, "drupal.library::m/good")
    }
    assert _of(maps["extension"], "renders_block") == {
        (template, "drupal.plugin.block::good_block"),
        (template, "drupal.plugin.block::two"),
    }


def test_a_library_is_attached_by_the_class_around_the_call(
    maps: dict[str, dict[str, Any]],
) -> None:
    assert _of(maps["extension"], "attaches_library") == {
        ("php.function::m_helper", "drupal.library::m/fromfn"),
        ("php.method::InModule::alter", "drupal.library::m/fromclass"),
        (r"php.method::Drupal\m\Lib\Named::build", "drupal.library::m/good"),
    }


def test_a_group_use_binds_the_hook_attribute(maps: dict[str, dict[str, Any]]) -> None:
    assert _of(maps["extension"], "implements_hook") == {
        (r"php.method::Drupal\m\Hook\G::cron", "drupal.hook::cron")
    }


def test_a_function_drupal_does_not_collect_is_no_hook(maps: dict[str, dict[str, Any]]) -> None:
    """A LegacyHook, a function below ProceduralHookScanStop, and a file of no module's name."""
    hooks = {start for start, _ in _of(maps["hooks"], "implements_hook")}
    assert hooks == {
        "php.function::m_form_x_alter",
        "php.function::m_install",
        "php.function::m_node_insert",
        "php.function::m_preprocess_node",
        "php.function::m_theme",
        r"php.method::Drupal\m\PreHooks::pre",
    }


def test_an_array_inside_a_theme_hook_is_no_hook(maps: dict[str, dict[str, Any]]) -> None:
    hooks = {start for start, _ in _of(maps["hooks"], "theme_hook_template")}
    assert hooks == {"drupal.theme_hook::card", "drupal.theme_hook::plain"}


def test_a_filter_with_arguments_is_no_function(maps: dict[str, dict[str, Any]]) -> None:
    template = "drupal.template::modules/custom/m/templates/node--article.html.twig"
    assert _of(maps["hooks"], "template_uses_twig_function") == {
        (template, "twig.function::total"),
        (template, "twig.function::inner"),
    }
    # No class makes a filter named fake, so it ends unresolved.
    assert _of(maps["hooks"], "template_uses_twig_filter") == {
        (template, "twig.filter::money"),
        (template, "twig.filter::fake"),
    }


def test_a_variable_a_preprocess_sets_is_no_entity(maps: dict[str, dict[str, Any]]) -> None:
    templates = "drupal.template::modules/custom/m/templates/"
    assert _of(maps["hooks"], "accesses_field") == {
        (f"{templates}media--photo.html.twig", "drupal.config::field.storage.media.field_p"),
        (f"{templates}node--article.html.twig", "drupal.config::field.storage.node.field_y"),
    }


def test_one_schema_key_describes_a_config_name(maps: dict[str, dict[str, Any]]) -> None:
    schema = "drupal.config_schema::"
    assert _of(maps["definitions"], "schema_describes_config") == {
        (schema + key, f"drupal.config::{name}")
        for key, name in (
            ("m.*", "m.other.q"),
            ("m.*.*.*", "m.zip.q.r"),
            ("m.item.*", "m.item.q.r"),
            ("m.item.a.*", "m.item.a.c"),
            ("m.item.a.b", "m.item.a.b"),
            ("m.other.*.*", "m.other.q.r"),
        )
    }


def test_only_a_lookup_plugin_looks_up_a_migration(maps: dict[str, dict[str, Any]]) -> None:
    ends = {end for _, end in _of(maps["definitions"], "migration_looks_up")}
    names = ("users", "one", "two", "three", "four", "five")
    assert ends == {f"drupal.migration::{name}" for name in names}


def test_a_method_the_class_replaces_gives_no_inherited_edge(
    maps: dict[str, dict[str, Any]],
) -> None:
    routes = {start for start, _ in _of(maps["definitions"], "route_from_link_template")}
    assert routes == {
        f"drupal.route::entity.card.{each}" for each in ("add_form", "canonical", "edit_form")
    }
    form = r"php.type::Drupal\m\Form\Card"
    method = r"php.method::Drupal\m\Form\Card"
    assert _of(maps["definitions"], "runs_form_method") == {
        (form + "2Form", method + "2Form::save"),
        (form + "Form", method + "Form::form"),
    }


def test_autowiring_takes_the_alias_of_the_name_first(maps: dict[str, dict[str, Any]]) -> None:
    assert _of(maps["definitions"], "injects_service") == {
        ("drupal.service::m.user", r"drupal.service::Psr\Log\LoggerInterface"),
        ("drupal.service::m.user", r"drupal.service::Psr\Log\LoggerInterface $acmeLogger"),
    }


def test_two_annotations_with_no_manager_name_no_plugin(
    maps: dict[str, dict[str, Any]],
) -> None:
    plugins = {start for start, _ in _of(maps["definitions"], "plugin_class")}
    assert plugins == {"drupal.plugin_id::Archiver::zb", "drupal.plugin_id::Thing::single"}


def test_an_attribute_belongs_to_the_class_below_it(maps: dict[str, dict[str, Any]]) -> None:
    listener = r"php.method::Drupal\m\L::"
    assert _of(maps["code"], "subscribed_by") == {
        ("drupal.event::a.b", listener + "onA"),
        ("drupal.event::c.d", listener + "onC"),
    }
    hooks = _of(maps["code"], "implements_hook")
    assert (r"php.method::Drupal\m\L::cron", "drupal.hook::cron") in hooks
    assert (r"php.method::Drupal\m\L2::login", "drupal.hook::user_login") in hooks


def test_an_access_check_needs_its_tag(maps: dict[str, dict[str, Any]]) -> None:
    route = "drupal.route::m.r"
    assert _of(maps["code"], "access_checked_by_service") == {
        (route, "drupal.service::m.check"),
        (route, "drupal.service::m.block"),
    }


def test_a_parameter_in_a_comment_is_not_injected(maps: dict[str, dict[str, Any]]) -> None:
    assert _of(maps["code"], "injects_parameter") == {
        ("drupal.service::m.x", "drupal.container_parameter::m.a")
    }


def test_a_constraint_whose_parent_names_its_validator(maps: dict[str, dict[str, Any]]) -> None:
    names = {start for start, _ in _of(maps["code"], "validated_by")}
    assert names == {"drupal.plugin.constraint::Aa", "drupal.plugin.constraint::Ee"}


def test_a_setter_with_two_objects_before_it_gives_nothing(
    maps: dict[str, dict[str, Any]],
) -> None:
    altered = {end for _, end in _of(maps["code"], "alters_entity_type")}
    assert altered == {"drupal.entity_type::node"}


def test_url_and_link_count_by_the_import(maps: dict[str, dict[str, Any]]) -> None:
    methods = {start.split("::", 1)[1] for start, _ in _of(maps["code"], "links_to_route")}
    assert methods == {rf"Drupal\m\{each}" for each in ("U::c", "U3::a", "U3::b", "U3::d")}


def test_a_group_use_binds_a_form(maps: dict[str, dict[str, Any]]) -> None:
    assert _of(maps["code"], "builds_form") == {
        (r"php.method::Drupal\m\F::a", r"php.type::Drupal\m\Form\MyForm")
    }


def test_a_promoted_parameter_is_a_local_of_the_constructor(
    maps: dict[str, dict[str, Any]],
) -> None:
    document = maps["code"]
    constructor = r"php.method::Drupal\m\Cf::__construct"
    assert (constructor, "drupal.config_key::m.settings:limits.max") in _of(
        document, "reads_config_key"
    )
    assert (constructor, "drupal.entity_type::node") in _of(document, "uses_entity_type")
    calls = [each for each in document["edges"] if each["kind"] == "calls"]
    runs = [
        each
        for each in calls
        if each["from"] == constructor and each["to"] == r"php.method::Drupal\m\Helper::run"
    ]
    assert [place["line"] for each in runs for place in each["locations"]] == [10, 11]


def test_a_key_of_a_typed_config_parameter_is_an_unknown_boundary(
    maps: dict[str, dict[str, Any]],
) -> None:
    owner = r"php.method::Drupal\m\Cf::a"
    key = r"drupal.runtime_config_key::Drupal\m\Cf::a|"
    read = {pair for pair in _of(maps["code"], "reads_config_key") if pair[0] == owner}
    assert read == {(owner, key + "$config:a.b"), (owner, key + "$config:$k")}
    assert _of(maps["code"], "writes_config_key") == {
        (owner, key + "$c:x"),
        (owner, key + '$c:"y.$k"'),
    }
    states = {node["state"] for node in maps["code"]["nodes"] if node["id"].startswith(key)}
    assert states == {"unknown_boundary"}


def test_a_project_function_is_not_the_deprecated_one(maps: dict[str, dict[str, Any]]) -> None:
    marked = {
        start for start, _ in _of(maps["deprecated"], "uses_deprecated", "uses_bad_practice")
    }
    assert marked == {r"php.method::A\C::n", r"php.method::B\D::m"}


def test_a_composite_element_of_a_webform_is_one_element(
    maps: dict[str, dict[str, Any]],
) -> None:
    elements = {
        node["id"].split("::", 1)[1]
        for node in maps["webform"]["nodes"]
        if node["type"] == "webform.element"
    }
    names = ("address", "box", "mail", "phone")
    assert elements == {f"webform_submission.contact:{name}" for name in names}
