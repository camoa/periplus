#!/usr/bin/env bash
# The bundled webform_basic pack, pinned beside drupal_basic@0.6.2. A handler class in the module's
# src/Plugin/WebformHandler folder with a WebformHandler annotation makes the plugin named by its
# id, joined to its class by plugin_class. An annotation whose id is not quoted text makes no
# plugin and is listed under skipped, and the same annotation on a class outside that folder makes
# nothing. A webform's config file makes the bundle webform_submission.<id> with its label read
# from the key title, a configured_by edge to its config file and a bundle_of edge to the entity
# type webform_submission, which no file declares and so stays referenced. Each handler the
# webform runs gives a webform_uses_handler edge to its plugin; the Webform module's own email
# handler stays referenced.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

site="$work/site"
module="$site/web/modules/custom/mymodule"
handlers="$module/src/Plugin/WebformHandler"
mkdir -p "$site/.periplus" "$site/config/sync" "$handlers" "$module/src/Other"
printf 'name: My module\ntype: module\ncore_version_requirement: ^10\n' >"$module/mymodule.info.yml"
printf 'id: my_type\ntitle: My form\nelements: ""\nhandlers:\n  mine:\n    id: my_handler\n  email:\n    id: email\n' \
    >"$site/config/sync/webform.webform.my_type.yml"
cat >"$handlers/MyHandler.php" <<'EOF'
<?php

namespace Drupal\mymodule\Plugin\WebformHandler;

use Drupal\webform\Plugin\WebformHandlerBase;

/**
 * @WebformHandler(
 *   id = "my_handler",
 *   label = @Translation("My handler"),
 * )
 */
class MyHandler extends WebformHandlerBase {
}
EOF
cat >"$handlers/ComputedHandler.php" <<'EOF'
<?php

namespace Drupal\mymodule\Plugin\WebformHandler;

use Drupal\webform\Plugin\WebformHandlerBase;

/**
 * @WebformHandler(
 *   id = self::ID,
 *   label = @Translation("Computed"),
 * )
 */
class ComputedHandler extends WebformHandlerBase {
  const ID = 'computed';
}
EOF
cat >"$module/src/Other/NotAHandler.php" <<'EOF'
<?php

namespace Drupal\mymodule\Other;

/**
 * @WebformHandler(
 *   id = "outside",
 * )
 */
class NotAHandler {
}
EOF
printf 'periplus_version: 0\npacks:\n  - drupal_basic@0.6.2\n  - webform_basic@0.0.4\n' \
    >"$site/.periplus/settings.yml"

(cd "$site" && "$PERIPLUS" map --output "$work/one.json" --format json >"$work/one-report.json")

python3 - "$work" "$site" <<'PY'
import json
import os
import sys

work, site = sys.argv[1], sys.argv[2]
src = "web/modules/custom/mymodule/src"
my_handler = f"{src}/Plugin/WebformHandler/MyHandler.php"
computed = f"{src}/Plugin/WebformHandler/ComputedHandler.php"
outside = f"{src}/Other/NotAHandler.php"
config = "config/sync/webform.webform.my_type.yml"


def load(name):
    return json.load(open(os.path.join(work, name)))


def line(path, text):
    written = open(os.path.join(site, path)).read().splitlines()
    return next(n for n, found in enumerate(written, 1) if found.strip().lstrip("* ") == text)


document, report = load("one.json"), load("one-report.json")
assert report["problems"] == [] and report["not_executed"] == [], report

nodes = {n["id"]: (n["state"], n.get("attributes", {}).get("label")) for n in document["nodes"]}
assert nodes == {
    "drupal.bundle::webform_submission.my_type": ("mapped", "My form"),
    "drupal.config::webform.webform.my_type": ("mapped", None),
    "drupal.entity_type::webform": ("referenced", None),
    "drupal.entity_type::webform_submission": ("referenced", None),
    "drupal.form_id::webform_submission_my_type_add_form": ("mapped", None),
    "drupal.module::mymodule": ("mapped", None),
    "drupal.config_owner_name::webform": ("unresolved", None),
    "drupal.plugin.webform_handler::email": ("referenced", None),
    "drupal.plugin.webform_handler::my_handler": ("mapped", None),
    # The plugin's type, named by webform_basic's rows in drupal_basic's annotation tables.
    "drupal.plugin_type::Drupal\\webform\\Annotation\\WebformHandler": ("referenced", None),
    # php_basic maps ComputedHandler's constant ID, though the annotation's id is not text.
    "php.class_constant::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler::ID": (
        "mapped",
        None,
    ),
    "php.type::Drupal\\mymodule\\Other\\NotAHandler": ("mapped", None),
    "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler": ("mapped", None),
    "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\MyHandler": ("mapped", None),
    "php.type::Drupal\\webform\\Plugin\\WebformHandlerBase": ("unresolved", None),
    "drupal.url_path::/webform/my_type": ("mapped", None),
}, nodes
kinds = {n["id"]: n["type"] for n in document["nodes"]}
assert kinds["drupal.plugin.webform_handler::my_handler"] == "drupal.webform_handler", kinds

base = "php.type::Drupal\\webform\\Plugin\\WebformHandlerBase"
edges = sorted(
    (e["kind"], e["from"], e["to"], [(loc["file"], loc["line"]) for loc in e["locations"]])
    for e in document["edges"]
)
assert edges == sorted([
    ("bundle_of", "drupal.bundle::webform_submission.my_type",
     "drupal.entity_type::webform_submission", [(config, 1)]),
    ("configured_by", "drupal.bundle::webform_submission.my_type",
     "drupal.config::webform.webform.my_type", [(config, 1)]),
    ("config_owner_unidentified", "drupal.config::webform.webform.my_type",
     "drupal.config_owner_name::webform", [(config, 1)]),
    ("webform_uses_handler", "drupal.bundle::webform_submission.my_type",
     "drupal.plugin.webform_handler::my_handler", [(config, line(config, "id: my_handler"))]),
    ("webform_uses_handler", "drupal.bundle::webform_submission.my_type",
     "drupal.plugin.webform_handler::email", [(config, line(config, "id: email"))]),
    ("plugin_class", "drupal.plugin.webform_handler::my_handler",
     "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\MyHandler",
     [(my_handler, line(my_handler, "@WebformHandler("))]),
    # drupal_basic now types an annotation plugin below its manager's folder; ComputedHandler,
    # whose id is not quoted text, gets none.
    ("plugin_of_type", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\MyHandler",
     "drupal.plugin_type::Drupal\\webform\\Annotation\\WebformHandler",
     [(my_handler, line(my_handler, 'id = "my_handler",'))]),
    ("declares_constant", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler",
     "php.class_constant::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler::ID",
     [(computed, line(computed, "const ID = 'computed';"))]),
    ("inherits", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\MyHandler", base,
     [(my_handler, line(my_handler, "class MyHandler extends WebformHandlerBase {"))]),
    ("inherits", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler", base,
     [(computed, line(computed, "class ComputedHandler extends WebformHandlerBase {"))]),
    ("class_in_module", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\MyHandler",
     "drupal.module::mymodule",
     [(my_handler, line(my_handler, "class MyHandler extends WebformHandlerBase {"))]),
    ("class_in_module", "php.type::Drupal\\mymodule\\Plugin\\WebformHandler\\ComputedHandler",
     "drupal.module::mymodule",
     [(computed, line(computed, "class ComputedHandler extends WebformHandlerBase {"))]),
    ("class_in_module", "php.type::Drupal\\mymodule\\Other\\NotAHandler",
     "drupal.module::mymodule", [(outside, line(outside, "class NotAHandler {"))]),
    ("plugin_in_module", "drupal.plugin.webform_handler::my_handler", "drupal.module::mymodule",
     [(my_handler, line(my_handler, "@WebformHandler("))]),
    ("instance_of_entity_type", "drupal.config::webform.webform.my_type",
     "drupal.entity_type::webform", [(config, 1)]),
    ("path_shows_webform", "drupal.url_path::/webform/my_type",
     "drupal.config::webform.webform.my_type", [(config, 1)]),
    ("submission_form_of_webform", "drupal.form_id::webform_submission_my_type_add_form",
     "drupal.bundle::webform_submission.my_type", [(config, 1)]),
]), edges

skipped = sorted((row["file"], row["line"], row["rule"], row["reason"]) for row in report["skipped"])
assert skipped == [
    (computed, line(computed, "@WebformHandler("), "webform_handler_from_annotation",
     "key id is not quoted text"),
], skipped
PY
echo "webform pack ok"
