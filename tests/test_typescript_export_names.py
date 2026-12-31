"""A call or a tag of an imported name ends at the function that declares it, through the exports
between."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

MAIN = """import load, {save} from './lib/load';
import {go, all, Card as Tile} from './lib';
import plain from './lib/plain';
import {own} from './lib/own.ts';
import {$deep} from './a/b/c/deep';

export function main() {
  load();
  save();
  go();
  all();
  plain();
  own();
  $deep();
  return <Tile/>;
}
"""
DEEP = "import {$run} from '../../../lib/$run';\nexport const $deep = () => {\n  $run();\n};\n"
FILES = {
    "src/main.tsx": MAIN,
    "src/lib/load.ts": "function read() {}\nfunction save() {}\nexport default read;\n"
    "export {save};\n",
    "src/lib/index.ts": "import run from './run';\nexport {run as go};\nexport * from './all';\n"
    "export {default as Card} from './Card';\n",
    "src/lib/run.ts": "export default async function start() {}\n",
    "src/lib/all.ts": "export const all = () => 1;\n",
    "src/lib/Card.tsx": "export default function Panel() {\n  return null;\n}\n",
    "src/lib/plain.ts": "export default {a: 1};\n",
    "src/a/b/c/deep.ts": DEEP,
    "src/lib/$run.ts": "export function $run() {}\n",
    "src/lib/own.ts": "export function own() {}\n",
}


def test_an_imported_name_ends_at_the_function_that_declares_it(tmp_path: Path) -> None:
    plant(tmp_path, FILES)
    pin(tmp_path, "typescript@0.3.1", "react@0.2.1")
    settings = tmp_path / ".periplus/settings.yml"
    settings.write_text(settings.read_text() + "values:\n  typescript_alias_root: src\n")
    document = mapped(tmp_path)
    main = "typescript.callable::src/main:main"
    found = {
        (place["line"], edge["kind"], edge["to"].partition("::")[2])
        for edge in document["edges"]
        if edge["from"] == main
        for place in edge["locations"]
    }
    assert found == {
        (8, "function_calls_function", "src/lib/load:read"),
        (9, "function_calls_function", "src/lib/load:save"),
        (10, "function_calls_function", "src/lib/run:start"),
        (11, "function_calls_function", "src/lib/all:all"),
        (12, "function_calls_function", "src/lib/plain:default"),
        (13, "function_calls_function", "src/lib/own:own"),
        (14, "function_calls_function", "src/a/b/c/deep:$deep"),
        (15, "renders_component", "src/lib/Card:Panel"),
    }
    state = {n["id"]: n["state"] for n in document["nodes"] if "callable" in n["id"]}
    assert [i for i, s in state.items() if s != "mapped"] == [
        "typescript.callable::src/lib/plain:default"
    ]
    assert (
        "function_calls_function",
        "typescript.callable::src/a/b/c/deep:$deep",
        "typescript.callable::src/lib/$run:$run",
    ) in edges(document, "function_calls_function")
