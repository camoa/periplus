"""What a TypeScript import names comes from the project's own config files: an alias of
tsconfig.json ends at the project's file, a name package.json lists is a package, and any other
name stays unresolved."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

TSCONFIG = """{
  // the aliases
  "compilerOptions": {
    "baseUrl": "./",
    "paths": {
      "@icons/*": ["./res/icons/*"],
      "core": ["./res/core/index.ts"],
      "core/*": ["./res/core/*"],
      "core/deep/*": ["./res/deep/*"],
      "@two/*": ["./res/none/*", "./res/deep/*"]
      // "@old/*": ["./res/old/*"]
    }
  }
}
"""
PACKAGE = """{
  "name": "shop",
  "scripts": {"build": "tsc"},
  "dependencies": {"react": "^19.0.0", "@codemirror/state": "^6.0.0"},
  "devDependencies": {"jest": "^30.0.0"}
}
"""
MAIN = """import icon from "@icons/pen.svg";
import {a} from "core";
import {b} from "core/nodes/table";
import {c} from "core/deep/x";
import {d} from "@two/x";
import {e} from "res/deep/x";
import React from "react";
import {EditorState} from "@codemirror/state";
import {fs} from "node:fs";
import {join} from "path";
import {f} from "@old/thing";
import {g} from "left-pad/lib";
import {h} from "../deep/x.ts";
"""


def test_an_import_ends_where_the_projects_config_says(tmp_path: Path) -> None:
    plant(tmp_path, {
        "tsconfig.json": TSCONFIG,
        "package.json": PACKAGE,
        "res/icons/pen.svg": "<svg/>",
        "res/core/index.ts": "export function a() {}\n",
        "res/core/nodes/table.ts": "export function b() {}\n",
        "res/deep/x.ts": "export function c() {}\n",
        "res/app/main.ts": MAIN,
    })
    pin(tmp_path, "typescript@0.3.1")
    settings = tmp_path / ".periplus/settings.yml"
    settings.write_text(settings.read_text() + "values:\n  typescript_alias_root: res\n")
    document = mapped(tmp_path)
    main = "typescript.module::res/app/main"
    state = {n["id"]: n["state"] for n in document["nodes"]}
    found = {
        (place["line"], kind, end.partition("::")[2], state[end])
        for edge in document["edges"]
        if edge["from"] == main
        for kind, end in [(edge["kind"], edge["to"])]
        for place in edge["locations"]
    }
    assert found == {
        (1, "imports", "res/icons/pen.svg", "mapped"),
        (2, "imports", "res/core", "mapped"),
        (3, "imports", "res/core/nodes/table", "mapped"),
        (4, "imports", "res/deep/x", "mapped"),
        (5, "imports", "res/deep/x", "mapped"),
        (6, "imports", "res/deep/x", "mapped"),
        (7, "uses_package", "react", "boundary"),
        (8, "uses_package", "@codemirror/state", "boundary"),
        (9, "uses_package", "node:fs", "boundary"),
        (10, "uses_package", "node:path", "boundary"),
        (11, "imports_name", "@old/thing", "unresolved"),
        (12, "imports_name", "left-pad/lib", "unresolved"),
        (13, "imports", "res/deep/x", "mapped"),
    }


def test_the_nearest_config_that_extends_nothing_decides(tmp_path: Path) -> None:
    plant(tmp_path, {
        "tsconfig.json": '{"compilerOptions": {"paths": {"lib/*": ["./lib/*"]}}}\n',
        "lib/x.ts": "export function x() {}\n",
        "one/tsconfig.json": '{"extends": "../tsconfig.json"}\n',
        "one/a.ts": 'import {x} from "lib/x";\n',
        "two/tsconfig.json": '{"compilerOptions": {}}\n',
        "two/a.ts": 'import {x} from "lib/x";\n',
    })
    pin(tmp_path, "typescript@0.3.1")
    settings = tmp_path / ".periplus/settings.yml"
    settings.write_text(settings.read_text() + "values:\n  typescript_alias_root: res\n")
    document = mapped(tmp_path)
    assert {(kind, start, end) for kind, start, end in edges(document)} >= {
        ("imports", "typescript.module::one/a", "typescript.module::lib/x"),
        ("imports_name", "typescript.module::two/a", "typescript.imported_name::lib/x"),
    }
    assert not [e for e in edges(document, "imports") if e[1] == "typescript.module::two/a"]
