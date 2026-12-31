"""A name in a script or a Go function counts by what binds it: an import, a parameter, a local.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant

SITE: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [typescript@0.3.1, react@0.2.1, nextjs@0.2.3, drupal_next@0.1.4, drupal_basic@0.6.2]
values: {typescript_alias_root: "."}
folders: {config: ./config}
""",
    "app/api/items/route.ts": """\
export async function GET() {}
""",
    "app/x/page.tsx": """\
import React, { useMemo, useCallback, memo } from 'react'
import { helper } from '@/lib/helper'

const Card = memo(function Card() { helper(); return <b/> })
const Lab = React.memo(function Lab() { helper(); return <b/> })

export default function Page({ url }) {
  const total = useMemo(() => helper(), [])
  const save = useCallback(() => { fetch('/api/items'); fetch(url) }, [])
  return <Card/>
}
""",
    "lib/drupal.ts": """\
import { NextDrupal } from 'next-drupal'
export const drupal = new NextDrupal('x')
export async function a() { return drupal.getResource('node--article', 1) }
export async function c(api) { return api.getResource('node--other', 1) }
""",
    "lib/helper.ts": """\
import { fetch } from './own'
import { memo } from 'other-lib'

const cached = memo(function () { other() })

export function helper() {
  fetch('/api/items')
  fetch(target)
}
function other() {}
""",
    "lib/own.ts": """\
export function fetch(u) {}
""",
    "lib/use.ts": """\
import { drupal } from './drupal'
export async function b() { return drupal.getResourceCollection('node--page') }
export async function d() { return get('/jsonapi/node/event') }
""",
    "tsconfig.json": """\
{}
""",
}

SCRIPT: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [js_basic@0.0.4, twig_basic@0.1.0, drupal_basic@0.6.2, yaml_basic@0.1.0, php_basic@0.5.2, drupal_js_basic@0.3.1]
folders:
  custom_module: "modules/custom"
  config: "config"
""",  # noqa: E501
    "modules/custom/m/js/a.js": """\
function save() {}
function done() {}
(function (save, $) {
  window.X = {
    open() { save(); done(); },
    close: function () { save(1); }
  };
  window.Y = function () { save(2); };
  class Z {
    run() { save(3); }
  }
  const h = () => { save(4); };
  local = { m() { save(5); } };
  gone();
})(done, jQuery);
((other) => {
  window.W = { m() { other(); } };
})(done);
""",
    "modules/custom/m/js/a2.js": """\
(function ($, save) {
  window.Y = { open() { $('.x').hide(); once('a'); save(); } };
})(jQuery, fn);
function save() {}
""",
    "modules/custom/m/js/b.js": """\
(function (Drupal, $, attachAll) {
  Drupal.behaviors.x = {
    attach: function (context) { once('x', '.my-sel', context); attachAll(context); fetch("/api/x"); }
  };
})(Drupal, jQuery, fn);
""",  # noqa: E501
    "modules/custom/m/m.info.yml": """\
name: M
type: module
core_version_requirement: ^10
""",
}

ANONYMOUS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [go_basic@0.1.2]
values: {go_module: example.com/app}
""",
    "go.mod": """\
module example.com/app

go 1.22
""",
    "api/anon.go": """\
package api

type outer struct{}

func helper(o outer) outer { return o }

func (o outer) Marshal(conv func(outer) outer) error {
	type local outer

	made := func(x outer) outer { return x }
	helper2 := helper(o)
	return use(struct {
		A local
		B outer
	}{
		A: local(o),
		B: conv(o),
		C: made(o),
		D: helper(o),
	}, helper2)
}

func use(a any, b outer) error { return nil }
""",
}


def _edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["kind"], edge["from"], edge["to"]) for edge in document["edges"]}


def test_an_import_or_a_declaration_binds_fetch_and_react_names(tmp_path: Path) -> None:
    plant(tmp_path, SITE)
    edges = _edges(mapped(tmp_path))
    page = "typescript.callable::app/x/page"
    route = "nextjs.route_handler::/api/items"
    assert ("function_calls_route", f"{page}:Page:save", route) in edges
    helper, own = "typescript.callable::lib/helper:helper", "typescript.callable::lib/own:fetch"
    assert ("function_calls_function", helper, own) in edges
    assert not [each for each in edges if each[0] == "function_calls_route" and each[1] == helper]
    assert ("renders_component", f"{page}:Page", f"{page}:Card") in edges


def test_a_drupal_client_needs_its_import(tmp_path: Path) -> None:
    plant(tmp_path, SITE)
    resources = {end for kind, _, end in _edges(mapped(tmp_path)) if "jsonapi_resource" in kind}
    assert resources == {
        f"drupal_next.jsonapi_resource::node--{each}" for each in ("article", "page", "event")
    }


def test_a_call_of_an_outer_parameter_is_no_call_of_the_function(tmp_path: Path) -> None:
    """So is a call of a parameter with the name of a library's function, as $."""
    plant(tmp_path, SCRIPT)
    document = mapped(tmp_path)
    calls = {(start, end) for kind, start, end in _edges(document) if kind == "js_calls"}
    script = "modules/custom/m/js/a.js"
    other = "modules/custom/m/js/b.js"
    held = f"js.held_function::{script}|"
    a, a2 = f"js.function::{script}:", "modules/custom/m/js/a2.js"
    assert calls == {
        ("js.member_function::window.X.open", f"{a}done"),
        ("js.member_function::window.X.open", f"{held}save"),
        ("js.member_function::window.X.close", f"{held}save"),
        ("js.member_function::window.Y", f"{held}save"),
        ("js.member_function::window.W.m", f"{held}other"),
        (f"{a}h", f"{held}save"),
        (f"js.file::{script}", f"{held}save"),
        (f"js.file::{script}", "js.function::gone"),
        (f"drupal.js_behavior::{other}:x", "js.function::fetch"),
        (f"drupal.js_behavior::{other}:x", "js.function::once"),
        (f"drupal.js_behavior::{other}:x", f"js.held_function::{other}|attachAll"),
        ("js.member_function::window.Y.open", "js.function::once"),
        ("js.member_function::window.Y.open", f"js.held_function::{a2}|$"),
        ("js.member_function::window.Y.open", f"js.held_function::{a2}|save"),
    }
    assert f"js.function::{script}:save" in {node["id"] for node in document["nodes"]}


def test_a_conversion_to_a_local_type_in_an_anonymous_struct(tmp_path: Path) -> None:
    plant(tmp_path, ANONYMOUS)
    marshal = "go.method::example.com/app/api.outer.Marshal"
    called = {
        end
        for kind, start, end in _edges(mapped(tmp_path))
        if kind == "go_calls" and start == marshal
    }
    assert called == {
        "go.function::example.com/app/api.helper",
        "go.function::example.com/app/api.use",
    }
