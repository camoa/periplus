"""TypeScript, JSX and JavaScript leave no call, tag or type without an end.

A name ends at what the file declares or imports, at the package its import names, or at an
unknown boundary when a variable holds it.
"""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, plant

TS: dict[str, str | bytes] = {
    ".periplus/settings.yml": (
        "periplus_version: 0\npacks: [react@0.2.1]\nvalues: {typescript_alias_root: src}\n"
    ),
    "tsconfig.json": '{"compilerOptions":{"paths":{"~lib/*":["./src/lib/*"]}}}\n',
    "package.json": '{"dependencies":{"react":"1","router":"1","mobx":"1"}}\n',
    "src/lib/types.ts": """\
export interface Item { id: number; kind: Kind }
export enum Kind { A, B }
export type Pair<T> = {left: T; item: Item};
export class Store extends Base<Item> {
    items: Item[] = [];
    load(): Item { return build(Kind.A); }
}
export const build = (k: Kind): Item => ({id: 1, kind: k});
export default Store;
""",
    "src/lib/again.ts": "export {Item as Thing} from './types';\nexport * from './types';\n",
    "src/Card.tsx": """\
import React from 'react';
import {Route, Menu} from 'router';
import {observer} from 'mobx';
import type {Thing} from '@/lib/again';
import Store, {Kind, build} from './lib/types';
import {Pair as P} from '~lib/types';
import * as all from './lib/types';

export const Card = observer(({item}: {item: Thing}) => {
    const x = build(Kind.B);
    return <Route path="a"><Menu.Item/><Row/><div/></Route>;
});
function Row(props: P<Store>) { const Icon = props.icon; all.build(1); return <Icon/>; }
class Panel extends React.Component { render() { return <Card item={this.x}/>; } }
export default observer(Row);
const s = new Store();
s.load();
root.render(<Panel/>);
""",
    "src/App.mts": "import R, {Card} from './Card';\nexport const App = () => <R><Card/></R>;\n",
    "src/old.cts": "import types = require('./lib/types');\n",
}


def short(document: dict[str, object], *kinds: str) -> set[tuple[str, str]]:
    """Each edge's ends without their namespaces and folders."""

    def end(name: str) -> str:
        return name.partition("::")[2].removeprefix("src/").removeprefix("lib/")

    return {(end(start), end(to)) for kind in kinds for _, start, to in edges(document, kind)}


def test_a_tag_ends_at_what_its_name_binds(tmp_path: Path) -> None:
    plant(tmp_path, TS)
    document = mapped(tmp_path)
    assert short(document, "renders_component", "module_renders_component") == {
        ("Card:Card", "router:Route"), ("Card:Card", "router:Menu.Item"), ("Card:Card", "Card:Row"),
        ("Card:Row", "Card|Icon"), ("Card:Panel", "Card:Card"), ("Card", "Card:Panel"),
        ("App:App", "Card:Row"), ("App:App", "Card:Card"),
    }
    found = nodes(document)
    assert found["react.held_component::src/Card|Icon"]["state"] == "unknown_boundary"
    assert found["typescript.outside_name::router:Route"]["state"] == "boundary"
    assert found["typescript.callable::src/Card:Card"]["type"] == "typescript.const"


def test_a_call_ends_at_what_its_name_binds(tmp_path: Path) -> None:
    plant(tmp_path, TS)
    document = mapped(tmp_path)
    assert short(document, "function_calls_function") == {
        ("Card:Card", "mobx:observer"), ("Card:Card", "types:build"), ("Card:Row", "types:build"),
    }
    assert short(document, "module_calls_function") == {
        ("Card", "mobx:observer"), ("types:Store", "types:build"),
    }
    assert ("old", "types") in short(document, "imports")


def test_a_type_written_anywhere_is_a_use(tmp_path: Path) -> None:
    plant(tmp_path, TS)
    assert short(mapped(tmp_path), "uses_type_name") == {
        ("types:Item", "types:Kind"), ("types:Pair", "types:Item"), ("types:Store", "types:Item"),
        ("types:Store", "types:Kind"), ("types:build", "types:Kind"), ("types:build", "types:Item"),
        ("Card:Card", "types:Item"), ("Card:Card", "types:Kind"), ("Card:Row", "types:Pair"),
        ("Card:Row", "types:Store"), ("Card", "types:Store"),
        ("Card:Panel", "react:default.Component"),
    }


JS: dict[str, str | bytes] = {
    ".periplus/settings.yml": "periplus_version: 0\npacks: [js_basic@0.0.4]\n",
    "src/a.js": """\
import {Shop, Lost} from './shop';
import Real from './shop.js';
import {Vue} from 'vue';
const {pick, load: run} = require('./dom');
const dom = require('./dom.js');
class Own extends Shop {}
function f(x, K) {
  new Shop(); new Vue(); new Date(); new Event('x'); new Lost(); new Real(); new K();
  if (x instanceof Own) { return Shop.LIMIT; }
  pick(); run(); dom.zip();
}
""",
    "src/shop.js": "export class Shop {}\nclass Real {}\nexport default Real;\n",
    "src/dom.js": """\
function pick() {}
function go() {}
function zip() {}
module.exports = {pick, load: go};
exports.zip = zip;
""",
}


def test_a_script_writes_a_class_and_a_require(tmp_path: Path) -> None:
    plant(tmp_path, JS)
    document = mapped(tmp_path)
    assert short(document, "js_uses_class") == {
        ("a.js", "shop.js:Shop"), ("a.js:f", "shop.js:Shop"), ("a.js:f", "shop.js:Real"),
        ("a.js:f", "shop.js:Lost"), ("a.js:f", "vue:Vue"), ("a.js:f", "Date"),
        ("a.js:f", "Event"), ("a.js:f", "a.js:K"), ("a.js:f", "a.js:Own"),
    }
    found = nodes(document)
    assert found["js.class::src/a.js:K"]["state"] == "unknown_boundary"
    assert found["js.function::Event"]["state"] == "boundary"
    assert {to for start, to in short(document, "js_calls") if start == "a.js:f"} == {
        "dom.js:pick", "dom.js:go", "dom.js:zip",
    }


BRIDGE: dict[str, str | bytes] = {
    ".periplus/settings.yml": (
        "periplus_version: 0\npacks: [js_typescript_basic@0.0.1]\n"
        "values: {typescript_alias_root: src}\n"
    ),
    "src/dom.ts": """\
export function pick(a: string) {}
function inner() {}
export {inner as outer};
export default pick;
""",
    "src/util.mts": "export const wait = debounce(() => 1);\n",
    "src/b.js": "export function b() {}\n",
    "src/a.js": """\
import run, {pick, outer, gone} from './dom.ts';
import * as dom from './dom';
import {wait} from './util';
import {b} from './b.js';
import {c} from './nowhere.ts';
function go() { pick(); outer(); run(); gone(); dom.pick(); wait(); b(); c(); }
""",
}


def test_a_script_calls_a_typescript_function(tmp_path: Path) -> None:
    plant(tmp_path, BRIDGE)
    document = mapped(tmp_path)
    assert short(document, "js_calls_typescript") == {
        ("a.js:go", "dom:pick"), ("a.js:go", "dom:inner"), ("a.js:go", "dom:gone"),
        ("a.js:go", "util:wait"),
    }
    assert short(document, "js_calls") == {("a.js:go", "b.js:b"), ("a.js:go", "nowhere.ts:c")}
