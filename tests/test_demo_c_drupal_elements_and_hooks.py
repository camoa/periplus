"""Render elements, element callbacks, template key paths and script hooks, on one planted module.

Comments, plain text, table definitions and built selectors that name no such thing sit beside each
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

GAUGE = r"""<?php

namespace Drupal\my_module\Element;

use Drupal\Core\Render\Attribute\RenderElement;
use Drupal\Core\Render\Element\RenderElementBase;

#[RenderElement('my_gauge')]
class Gauge extends RenderElementBase {

  public function getInfo() {
    return [
      '#pre_render' => [[static::class, 'preRender'], self::class . '::late'],
      '#lazy_builder' => [static::class . '::lazy', []],
      '#access_callback' => static::class . "::access",
      '#value_callback' => static::class . $suffix,
    ];
  }

  public static function preRender($e) {
    $e['child']['#type'] = 'container';
    $e['a'] = ['#type' => 'my_gauge', 'type' => 'not_an_element'];
    $e['b'] = ["#type" => 'x', '#type' => $e['kind']];
    $e['c'] = ['#type' => 'my_old_input'];
    $e['d'] = ['#type' => 'paragraphs_thing'];
    $e['e'] = ['#type' => $wide ? 'table' : 'details'];
    if ($e['#type'] === 'not_compared') {
      $e['f']['#type'] = self::KIND;
    }
    // $e['g'] = ['#type' => 'not_commented'];
    $t = "'#type' => 'not_text'";
    return $e;
  }

  public static function late($e) {}
  public static function lazy() {}
  public static function access() {}

}
"""

OLD_INPUT = r"""<?php

namespace Drupal\my_module\Element;

use Drupal\Core\Render\Element\FormElementBase;

/**
 * An older input.
 *
 * @FormElement("my_old_input")
 */
class OldInput extends FormElementBase {

  public function getInfo() {
    return ['#input' => TRUE];
  }

}
"""

NAMED = r"""<?php

namespace Drupal\my_module\Element;

use Drupal\Core\Render\Attribute\FormElement;
use Drupal\Core\Render\Element\FormElementBase;

#[FormElement(id: 'my_named')]
class Named extends FormElementBase {

  public function getInfo() {
    return ['#input' => TRUE];
  }

}
"""

CALLBACKS = r"""<?php

namespace Drupal\my_module;

use Drupal\my_module\Element\Gauge;
use Drupal\my_module\Element\Gauge as Meter;

class Callbacks extends Page {

  public function build($suffix, $kind) {
    $type = 'details';
    $a['x'] = ["#type" => "fieldset", "#pre_render" => [Gauge::class . '::late']];
    $a["y"]["#type"] = $type;
    $a['z'] = ['#type' => $kind];
    $a['z']['#process'][] = Meter::class . "::lazy";
    $a['z']['#after_build'][] = \Drupal\my_module\Element\Gauge::class . '::gone';
    $a['z']['#value_callback'] = Gauge::class . $suffix;
    $a['z']['#access_callback'] = parent::class . '::late';
    return $a;
  }

}
"""

INSTALL = """<?php

function my_module_schema() {
  return ['my_table' => ['fields' => ['id' => ['type' => 'not_a_schema']]]];
}

function my_module_page() {
  $f['x']['#type'] = 'details';
  $f['y'] = [
    '#type' => 'fieldset',
  ];
  BaseFieldDefinition::create('string')->setSettings(['type' => 'not_a_field']);
  return $f;
}

function my_module_variable_page($kind) {
  $f['x']['#type'] = $kind;
  return array_map(function ($x) use ($kind) {
    return ['#type' => $kind, 'y' => fn() => ['#type' => 'link']];
  }, []);
}
"""

THEME = r"""<?php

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

CARD = """{# {{ data.not_in_comment }} #}
<div id="my-card" data-shop data-state="open" data-uid="{{ data.uid }}" class="x">
{{ data.limit_alert }} {{ data['quoted']['deep'] }}
{{ 'See data.not_in_text now'|t }} {{ "x" ~ data.after_text ~ 'y' }}
{% if data.a.b and not flag.x %}{{ attributes.addClass('a').x }}{% endif %}
{% for row in data.rows %}
  {{ row.label }} {{ loop.index }} {{ data.inside }}
  {% for row in row.children %}{{ row.name }}{% endfor %}
  {% for k, cell in row.cells %}{{ cell.value }} {{ k.x }}{% endfor %}
{% endfor %}
{% for item in data.items|sort %}{{ item.filtered }}{% endfor %}
{% set p = data.payload %}
{{ p.quota.pct }}
{% for q in p.list %}{{ q.z }}{% endfor %}
{% include 'x/other.html.twig' with {a: data.handed} %}
{{ data.rows[0].skipped }} {{ data.list|length }} {{ data.x ? 'data.not_text' : "b" }}
{% macro m(data) %}{{ data.of_macro }}{% endmacro %}
{% verbatim %}{{ data.not_verbatim }}{% endverbatim %}
<p>data.not_html</p>
{{ data.rows|filter(s => s.arrow and flag.y)|length }}
{{ data.rows|sort((a, b) => a.first <=> b.second)|length }}
{% for more in data.more|map(m => m.mapped) %}{% endfor %}
</div>
"""

HOOKS_TWIG = """{# <a id="not_comment" data-not-comment> #}
<p>the data-not-text attribute id=not_quoted</p>
<div id="total" data-cart data-state="open" data-uid="{{ uid }}">
  <input id="field-{{ uid }}" data-last{% if x %} hidden{% endif %} data-dyn{{ y }}>
  <b class="#not-class">{% if a > 1 %}x{% endif %}</b><i id='single'></i>
</div>
"""

SCRIPT = r"""(function ($, Drupal, once) {
  const top = document.getElementById('total');
  function find(root) {
    root.querySelector('[data-cart]');
    root?.querySelectorAll(".x [data-state='open'], #total #single");
    $('#total').on('click', '[data-last]', () => { $('#deep'); });
    $(`[data-uid=${root.id}]`);
    $('#not-joined-' + root.id);
    $(`#not-literal-${root.id} [data-cart]`);
    $('<div id="x" data-not-built="1">');
    $('a[href="#not-href"]').find('.not-class');
    // $('#not-commented')
    list.push('#not-selector');
    $('#esc\\:not');
    $('[data-state="' + root.id + '"]');
    $('#' + root.id);
    root.matches(root.wanted);
    $(root).closest(root.wanted);
    document.getElementById(`${root.id}-x`);
    once('x', `[data-state=is-${root.id}]`, root);
    $(root);
    $('<b id="not-' + root.id + '">');
  }
  Drupal.behaviors.shop = {
    attach(context) {
      once('shop', '[data-cart]', context).forEach((el) => el.closest('[data-nobody=yes]'));
    },
  };
})(jQuery, Drupal, once);
"""

FILES = {
    "my_module.info.yml": INFO,
    "src/Element/Gauge.php": GAUGE,
    "src/Element/OldInput.php": OLD_INPUT,
    "src/Element/Named.php": NAMED,
    "src/Callbacks.php": CALLBACKS,
    "my_module.install": INSTALL,
    "my_module.module": THEME,
    "templates/my-card.html.twig": CARD,
    "templates/my-hooks.html.twig": HOOKS_TWIG,
    "js/hooks.js": SCRIPT,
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
        "periplus_version: 0\npacks:\n  - drupal_basic@0.6.2\n  - drupal_js_basic@0.3.1\n"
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


def test_a_project_element_is_mapped_with_its_class_and_a_core_one_is_a_boundary(
    mapped: dict[str, Any],
) -> None:
    states = _states(mapped, "drupal.render_element")
    assert states == {
        "my_gauge": "mapped",
        "my_old_input": "mapped",
        "my_named": "mapped",
        "container": "boundary",
        "details": "boundary",
        "fieldset": "boundary",
        "link": "boundary",
        "paragraphs_thing": "unresolved",
        "x": "unresolved",
    }
    classes = {
        (e["from"], e["to"].rsplit("\\", 1)[1])
        for e in mapped["edges"]
        if e["kind"] == "plugin_class"
    }
    assert classes == {
        ("drupal.plugin.element::my_gauge", "Gauge"),
        ("drupal.plugin.element::my_old_input", "OldInput"),
        ("drupal.plugin.element::my_named", "Named"),
    }


def test_each_type_key_gives_one_edge_at_its_line(mapped: dict[str, Any]) -> None:
    owner = "Drupal\\my_module\\Element\\Gauge::preRender"
    assert {
        (end.split("plugin.element::")[-1].replace(owner, ""), line)
        for end, line in _edges(mapped, "uses_render_element", "Gauge::preRender")
    } == _at(
        GAUGE,
        ("container", "'container'"),
        ("my_gauge", "'not_an_element'"),
        ("x", '"#type" => \'x\''),
        ("|$e['kind']", "$e['kind']"),
        ("my_old_input", "'my_old_input'"),
        ("paragraphs_thing", "'paragraphs_thing'"),
        ("|$wide ? 'table' : 'details'", "$wide ?"),
        ("|self::KIND", "self::KIND"),
    )
    assert _edges(mapped, "uses_render_element", "::my_module_page") == _at(
        INSTALL, ("details", "'details'"), ("fieldset", "'fieldset'")
    )
    assert _edges(mapped, "uses_render_element", "::my_module_variable_page") == _at(
        INSTALL,
        ("my_module_variable_page|$kind", "['#type'] = $kind"),
        ("my_module_variable_page|$kind", "'#type' => $kind"),
        ("link", "'link'"),
    )
    assert set(_states(mapped, "drupal.runtime_render_element").values()) == {"unknown_boundary"}


def test_a_type_key_of_a_table_or_a_field_builds_no_element(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_render_element", "::my_module_schema") == set()
    assert "not_a" not in json.dumps(_states(mapped, "drupal.render_element"))


def test_a_callback_on_the_current_class_ends_at_its_method(mapped: dict[str, Any]) -> None:
    ends = {
        (end.rsplit("::", 1)[1], line)
        for end, line in _edges(mapped, "registers_element_callback", "Gauge::getInfo")
    }
    assert ends == _at(
        GAUGE,
        ("preRender", "'#pre_render'"),
        ("late", "'#pre_render'"),
        ("lazy", "'#lazy_builder'"),
        ("access", "'#access_callback'"),
        ("class.$suffix", "'#value_callback'"),
    )


def test_a_callback_on_a_written_class_ends_at_its_method(mapped: dict[str, Any]) -> None:
    gauge, build = "Drupal\\my_module\\Element\\Gauge", "Drupal\\my_module\\Callbacks::build"
    assert _edges(mapped, "registers_element_callback", "Callbacks::build") == _at(
        CALLBACKS,
        (f"{gauge}::late", '"#pre_render"'),
        (f"{gauge}::lazy", "'#process'"),
        (f"{gauge}::gone", "'#after_build'"),
        (f"{build}::#value_callback|Gauge::class.$suffix", "'#value_callback'"),
        (f"{build}::#access_callback|parent::class.'::late'", "'#access_callback'"),
    )
    states = {n["id"]: n["state"] for n in mapped["nodes"]}
    assert states[f"php.method::{gauge}::gone"] == "unresolved"


def test_a_type_key_in_double_quotes_and_one_in_a_variable_are_read(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "uses_render_element", "Callbacks::build") == _at(
        CALLBACKS,
        ("fieldset", '"fieldset"'),
        ("details", '["#type"] = $type'),
        ("Drupal\\my_module\\Callbacks::build|$kind", "$kind]"),
    )


def test_a_template_key_is_the_path_as_far_as_the_template_writes_it(
    mapped: dict[str, Any],
) -> None:
    keys = _edges(mapped, "template_reads_key", "/my-card.html.twig")
    assert {(end.split("|", 1)[1], line) for end, line in keys} == _at(
        CARD,
        ("data.uid", "data-uid"),
        ("data.limit_alert", "data.limit_alert"),
        ("data.quoted.deep", "['quoted']"),
        ("data.after_text", "data.after_text"),
        ("data.a.b", "data.a.b"),
        ("flag.x", "data.a.b"),
        ("data.rows", "row in data.rows"),
        ("data.rows[].label", "row.label"),
        ("data.inside", "row.label"),
        ("data.rows[].children", "row.children"),
        ("data.rows[].children[].name", "row.children"),
        ("data.rows[].cells", "row.cells"),
        ("data.rows[].cells[].value", "row.cells"),
        ("for k.x", "row.cells"),
        ("data.items", "data.items"),
        ("for item.filtered", "data.items"),
        ("data.payload", "data.payload"),
        ("p.quota.pct", "p.quota.pct"),
        ("p.list", "p.list"),
        ("p.list[].z", "p.list"),
        ("data.handed", "data.handed"),
        ("data.rows", "data.rows[0]"),
        ("data.list", "data.rows[0]"),
        ("data.x", "data.rows[0]"),
        ("data.rows", "s.arrow"),
        ("for s.arrow", "s.arrow"),
        ("flag.y", "s.arrow"),
        ("data.rows", "a.first"),
        ("for a.first", "a.first"),
        ("for b.second", "a.first"),
        ("data.more", "m.mapped"),
        ("for m.mapped", "m.mapped"),
    )


def test_a_template_key_joins_the_variable_it_starts_at(mapped: dict[str, Any]) -> None:
    joined = {
        e["from"].split("|", 1)[1]: e["to"].split("::", 1)[1]
        for e in mapped["edges"]
        if e["kind"] == "key_of_template_variable"
    }
    assert joined["data.limit_alert"] == joined["data.rows[].cells[].value"] == "my_card.data"
    assert joined["flag.x"] == "my_card.flag"
    card = f"{MODULE}/templates/my-card.html.twig"
    assert joined["p.quota.pct"] == joined["p.list[].z"] == f"{card}|p"
    assert not [key for key in joined if key.startswith("for ")]


def test_a_template_writes_only_its_literal_ids_and_data_attributes(
    mapped: dict[str, Any],
) -> None:
    assert _edges(mapped, "writes_script_hook", "/my-hooks.html.twig") == _at(
        HOOKS_TWIG,
        ("#total", 'id="total"'),
        ("[data-cart]", 'id="total"'),
        ("[data-state]", 'id="total"'),
        ("[data-state=open]", 'id="total"'),
        ("[data-uid]", 'id="total"'),
        ("[data-last]", "data-last"),
        ("#single", "'single'"),
    )


def test_a_literal_selector_joins_the_script_to_the_hook(mapped: dict[str, Any]) -> None:
    assert _edges(mapped, "selects_script_hook", "hooks.js:find") == _at(
        SCRIPT,
        ("[data-cart]", "root.querySelector("),
        ("[data-state=open]", "querySelectorAll"),
        ("#total", "querySelectorAll"),
        ("#single", "querySelectorAll"),
        ("#total", "[data-last]"),
        ("[data-last]", "[data-last]"),
        ("#deep", "[data-last]"),
        ("[data-uid]", "[data-uid="),
        ("#not-joined-", "#not-joined-"),
        ("#not-literal-", "#not-literal-"),
        ("[data-cart]", "#not-literal-"),
        ("[data-state]", "[data-state=\"'"),
        ("[data-state=is-", "is-$"),
    )
    assert _edges(mapped, "selects_script_hook", "hooks.js") == _at(
        SCRIPT, ("#total", "getElementById('total')")
    )
    assert _edges(mapped, "selects_script_hook", "hooks.js:shop") == _at(
        SCRIPT, ("[data-cart]", "once('shop'"), ("[data-nobody=yes]", "once('shop'")
    )


def test_a_selector_with_no_written_start_is_an_unknown_boundary(mapped: dict[str, Any]) -> None:
    script = f"{MODULE}/js/hooks.js"
    assert _edges(mapped, "selects_runtime_script_hook", "hooks.js") == _at(
        SCRIPT,
        (f"{script}|$('#' + root.id)", "$('#' +"),
        (f"{script}|root.matches(root.wanted)", "root.matches"),
        (f"{script}|document.getElementById(`${{root.id}}-x`)", "}-x`"),
    )
    assert set(_states(mapped, "drupal.runtime_script_hook").values()) == {"unknown_boundary"}


def test_a_hook_no_template_writes_ends_unresolved(mapped: dict[str, Any]) -> None:
    states = _states(mapped, "drupal.script_hook")
    assert {k for k, v in states.items() if v == "unresolved"} == {"#deep", "[data-nobody=yes]"}
    assert "not" not in json.dumps(list(states))
    assert "writes_script_hook" in mapped["cause_to_kinds"]
    assert "selects_script_hook" in mapped["cause_from_kinds"]
