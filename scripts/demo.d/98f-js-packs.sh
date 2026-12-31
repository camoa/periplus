#!/usr/bin/env bash
# The bundled JavaScript packs, js_basic and drupal_js_basic, pinned beside drupal_basic@0.6.2.
# A module holds a libraries file, a script with two named functions and four behaviors, a
# controller and a template. The functions are js.function nodes named by script path and name.
# Each behavior is a node; the one whose attach calls the other's attach has an attaches_behavior
# edge to it and a js_calls edge to it, and its read of drupalSettings.mymoduleColor is a reads_setting edge. Two behaviors
# are assigned an arrow function and a function expression; the arrow one's read of
# drupalSettings.k is a reads_setting edge from it. The controller
# attaches a library by assignment and by array, each an attaches_library edge from its method,
# and attaches the setting, a provides_setting edge. The template's attach_library() is a
# template_attaches_library edge.
# The grammar is a dependency of periplus-map. With another version installed, periplus map stops
# with a problem naming the pin, and this check fails.
set -euo pipefail

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

site="$work/site"
module="$site/web/modules/custom/mymodule"
mkdir -p "$site/.periplus" "$module/js" "$module/src/Controller" "$module/templates"
printf 'name: My module\ntype: module\ncore_version_requirement: ^10\n' >"$module/mymodule.info.yml"
printf 'widget:\n  js:\n    js/widget.js: {}\n' >"$module/mymodule.libraries.yml"
cat >"$module/js/widget.js" <<'EOF'
(function (Drupal, drupalSettings) {
  function format(value) {
    return value;
  }

  const shout = (value) => value.toUpperCase();

  Drupal.behaviors.mymoduleWidget = {
    attach(context) {
      const color = drupalSettings.mymoduleColor;
      Drupal.behaviors.mymoduleOther.attach(context);
    },
  };

  Drupal.behaviors.mymoduleOther = {
    attach() {},
  };

  Drupal.behaviors.mymoduleArrow = (context) => {
    const k = drupalSettings.k;
  };

  Drupal.behaviors.mymoduleFunc = function (context) {};
})(Drupal, drupalSettings);
EOF
cat >"$module/src/Controller/WidgetController.php" <<'EOF'
<?php

namespace Drupal\mymodule\Controller;

final class WidgetController {

  public function page(): array {
    $build['#attached']['library'][] = 'mymodule/widget';
    $build['#attached']['drupalSettings']['mymoduleColor'] = 'red';
    return $build;
  }

  public function card(): array {
    return [
      '#attached' => ['library' => ['mymodule/card']],
    ];
  }

}
EOF
printf "<div>{{ attach_library('mymodule/widget') }}</div>\n" \
    >"$module/templates/mymodule-widget.html.twig"
printf 'periplus_version: 0\npacks:\n  - drupal_basic@0.6.2\n  - drupal_js_basic@0.3.1\n' \
    >"$site/.periplus/settings.yml"

(cd "$site" && "$PERIPLUS" map --output "$work/one.json" --format json >"$work/one-report.json")

python3 - "$work" "$module" <<'PY'
import json
import os
import sys

work, module = sys.argv[1], sys.argv[2]
folder = "web/modules/custom/mymodule"
script, php = f"{folder}/js/widget.js", f"{folder}/src/Controller/WidgetController.php"
template = f"{folder}/templates/mymodule-widget.html.twig"
controller = "php.type::Drupal\\mymodule\\Controller\\WidgetController"
method = "php.method::Drupal\\mymodule\\Controller\\WidgetController::"
behavior = "drupal.js_behavior::web/modules/custom/mymodule/js/widget.js:"
widget, other = behavior + "mymoduleWidget", behavior + "mymoduleOther"
setting = "drupal.js_setting::mymoduleColor"
arrow, func = behavior + "mymoduleArrow", behavior + "mymoduleFunc"


def load(name):
    return json.load(open(os.path.join(work, name)))


def line(path, text):
    written = open(os.path.join(module, path.removeprefix(folder + "/"))).read().splitlines()
    return next(n for n, found in enumerate(written, 1) if found.strip() == text)


document, report = load("one.json"), load("one-report.json")
assert report["problems"] == [] and report["not_executed"] == [], report
# js_basic's function_call leaves the wrapping IIFE, a function called where it is written, without
# a row. The member calls value.toUpperCase() and Drupal.behaviors.mymoduleOther.attach(context)
# are member_call's, and leave no row.
assert report["skipped"] == [], report["skipped"]

nodes = {n["id"]: (n["type"], n["state"]) for n in document["nodes"]}
assert nodes == {
    f"js.function::{script}:format": ("js.function", "mapped"),
    f"js.function::{script}:shout": ("js.function", "mapped"),
    f"js.file::{script}": ("js.file", "mapped"),
    widget: ("drupal.js_behavior", "mapped"),
    other: ("drupal.js_behavior", "mapped"),
    arrow: ("drupal.js_behavior", "mapped"),
    func: ("drupal.js_behavior", "mapped"),
    setting: ("drupal.js_setting", "mapped"),
    "drupal.js_setting::k": ("drupal.js_setting", "referenced"),
    "drupal.library::mymodule/widget": ("drupal.library", "mapped"),
    "drupal.library::mymodule/card": ("drupal.library", "referenced"),
    "drupal.module::mymodule": ("drupal.module", "mapped"),
    f"drupal.template::{template}": ("drupal.template", "mapped"),
    controller: ("php.class", "mapped"),
    method + "page": ("php.method", "mapped"),
    method + "card": ("php.method", "mapped"),
}, nodes

edges = sorted(
    (e["kind"], e["from"], e["to"], [(loc["file"], loc["line"]) for loc in e["locations"]])
    for e in document["edges"]
)
assert edges == sorted([
    ("library_includes_script", "drupal.library::mymodule/widget", f"js.file::{script}", [(f"{folder}/mymodule.libraries.yml", 3)]),
    ("script_declares_function", f"js.file::{script}", f"js.function::{script}:format",
     [(script, 2)]),
    ("script_declares_function", f"js.file::{script}", f"js.function::{script}:shout",
     [(script, 6)]),
    # The edge cites the line of the call, not the behavior that holds it.
    ("js_calls", widget, other,
     [(script, line(script, "Drupal.behaviors.mymoduleOther.attach(context);"))]),
    ("script_declares_behavior", f"js.file::{script}", widget, [(script, line(script, "Drupal.behaviors.mymoduleWidget = {"))]),
    ("script_declares_behavior", f"js.file::{script}", other, [(script, line(script, "Drupal.behaviors.mymoduleOther = {"))]),
    ("script_declares_behavior", f"js.file::{script}", arrow, [(script, line(script, "Drupal.behaviors.mymoduleArrow = (context) => {"))]),
    ("script_declares_behavior", f"js.file::{script}", func, [(script, line(script, "Drupal.behaviors.mymoduleFunc = function (context) {};"))]),
    ("reads_setting", arrow, "drupal.js_setting::k",
     [(script, line(script, "const k = drupalSettings.k;"))]),
    ("attaches_behavior", widget, other,
     [(script, line(script, "Drupal.behaviors.mymoduleOther.attach(context);"))]),
    ("reads_setting", widget, setting,
     [(script, line(script, "const color = drupalSettings.mymoduleColor;"))]),
    ("attaches_library", method + "page", "drupal.library::mymodule/widget",
     [(php, line(php, "$build['#attached']['library'][] = 'mymodule/widget';"))]),
    ("attaches_library", method + "card", "drupal.library::mymodule/card",
     [(php, line(php, "'#attached' => ['library' => ['mymodule/card']],"))]),
    ("provides_setting", controller, setting,
     [(php, line(php, "$build['#attached']['drupalSettings']['mymoduleColor'] = 'red';"))]),
    ("template_attaches_library", f"drupal.template::{template}",
     "drupal.library::mymodule/widget", [(template, 1)]),
    ("contains", controller, method + "page",
     [(php, line(php, "public function page(): array {"))]),
    ("contains", controller, method + "card",
     [(php, line(php, "public function card(): array {"))]),
    ("class_in_module", controller, "drupal.module::mymodule",
     [(php, line(php, "final class WidgetController {"))]),
    ("library_in_module", "drupal.library::mymodule/widget", "drupal.module::mymodule",
     [(f"{folder}/mymodule.libraries.yml", 1)]),
    ("template_in_module", f"drupal.template::{template}", "drupal.module::mymodule",
     [(template, 1)]),
    ("script_in_module", f"js.file::{script}", "drupal.module::mymodule", [(script, 1)]),
    # A function declared inside the wrapper's block belongs to the module, as a top-level one does.
    ("js_function_in_module", f"js.function::{script}:format", "drupal.module::mymodule",
     [(script, 2)]),
    ("js_function_in_module", f"js.function::{script}:shout", "drupal.module::mymodule",
     [(script, 6)]),
    ("behavior_in_module", widget, "drupal.module::mymodule",
     [(script, line(script, "Drupal.behaviors.mymoduleWidget = {"))]),
    ("behavior_in_module", other, "drupal.module::mymodule",
     [(script, line(script, "Drupal.behaviors.mymoduleOther = {"))]),
    ("behavior_in_module", arrow, "drupal.module::mymodule",
     [(script, line(script, "Drupal.behaviors.mymoduleArrow = (context) => {"))]),
    ("behavior_in_module", func, "drupal.module::mymodule",
     [(script, line(script, "Drupal.behaviors.mymoduleFunc = function (context) {};"))]),
]), edges
PY
echo "js packs ok"
