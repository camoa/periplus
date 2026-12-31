"""A call of an imported name ends at what the import names, and not at a name of the calling
script."""

from pathlib import Path

from test_demo_a_support import mapped, pin, plant

CONFIG = """import {getPlugin as getDrawio, handle} from './plugin.js';
import run, {helper} from './run';
import * as dom from '../dom/index.js';
import {css} from '@codemirror/lang-css';
import {pick} from './pick.ts';
import Sortable from 'sortablejs';

export function build() {
  getDrawio();
  handle();
  run();
  helper();
  dom.show();
  dom.absent();
  css();
  pick();
  Sortable();
  const names = [];
  names.map(handle => handle());
}
"""
FILES = {
    "js/app/config.js": CONFIG,
    "js/app/plugin.js": "import {close} from './run';\nfunction getPlugin() {}\n"
    "export {getPlugin};\nexport {close as handle};\n",
    "js/app/run.mjs": "export default function start() {}\nexport function close() {}\n"
    "export {helper} from './helper.js';\n",
    "js/app/helper.js": "export const helper = () => 1;\n",
    "js/dom/index.js": "export * from './show.js';\n",
    "js/dom/show.js": "export function show() {}\n",
}


def test_a_call_of_an_imported_name_ends_at_the_declaration(tmp_path: Path) -> None:
    plant(tmp_path, FILES)
    pin(tmp_path, "js_basic@0.0.4")
    document = mapped(tmp_path)
    state = {n["id"]: n["state"] for n in document["nodes"]}
    build = "js.function::js/app/config.js:build"
    found = {
        (place["line"], edge["to"].partition("::")[2], state[edge["to"]])
        for edge in document["edges"]
        if edge["from"] == build and edge["kind"] == "js_calls"
        for place in edge["locations"]
    }
    assert found == {
        (9, "js/app/plugin.js:getPlugin", "mapped"),
        (10, "js/app/run.mjs:close", "mapped"),
        (11, "js/app/run.mjs:start", "mapped"),
        (12, "js/app/helper.js:helper", "mapped"),
        (13, "js/dom/show.js:show", "mapped"),
        (14, "js/dom/index.js:absent", "unresolved"),
        (15, "@codemirror/lang-css:css", "unresolved"),
        (16, "js/app/pick.ts:pick", "unresolved"),
        (17, "sortablejs:default", "unresolved"),
    }
    assert "js.function::js/app/config.js:handle" not in state
