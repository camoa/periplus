"""A name a script's code binds is no function of the script and no global; a listed name is one."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

SCRIPT = """import { pick } from './dom.js';

function resolve() {}
let send;
send = function () {};

export function run(action, items) {
  const notify = items.notify;
  let a, late;
  action();
  notify();
  late();
  items.map((resolve) => { resolve(); notify(); });
  resolve();
  send();
  pick();
  calculateAge();
  scrollTo(0, 0);
}

function show(scrollTo) {
  const hook = { open() { scrollTo(); } };
  return hook;
}

function other() {
  notify();
  return JSON.stringify(new Uint8Array(new FormData()).length + new Chart());
}
"""


def test_a_name_the_code_binds_ends_at_a_held_function(tmp_path: Path) -> None:
    pin(tmp_path, "js_basic@0.0.4")
    plant(tmp_path, {"src/app.js": SCRIPT, "src/dom.js": "export function pick() {}\n"})
    document = mapped(tmp_path)
    ids = nodes(document)
    run = "js.function::src/app.js:run"
    found = {(e, ids[e]["state"]) for _, start, e in edges(document, "js_calls") if start == run}
    assert found == {
        ("js.held_function::src/app.js|action", "unknown_boundary"),
        ("js.held_function::src/app.js|notify", "unknown_boundary"),
        ("js.held_function::src/app.js|late", "unknown_boundary"),
        ("js.held_function::src/app.js|resolve", "unknown_boundary"),
        ("js.function::src/app.js:resolve", "mapped"),
        ("js.function::src/app.js:send", "mapped"),
        ("js.function::src/dom.js:pick", "mapped"),
        ("js.function::calculateAge", "unresolved"),
        ("js.function::scrollTo", "boundary"),
    }
    lines = {
        e["to"]: [p["line"] for p in e["locations"]]
        for e in document["edges"]
        if e["kind"] == "js_calls" and e["from"] == run
    }
    assert lines["js.held_function::src/app.js|resolve"] == [13]
    assert lines["js.function::src/app.js:resolve"] == [14]
    assert lines["js.held_function::src/app.js|notify"] == [11, 13]
    rest = {
        (s.rpartition(":")[2], e, ids[e]["state"])
        for kind in ("js_calls", "js_uses_class")
        for _, s, e in edges(document, kind)
        if s != run
    }
    assert rest == {
        ("show", "js.held_function::src/app.js|scrollTo", "unknown_boundary"),
        ("other", "js.function::notify", "unresolved"),
        ("other", "js.member_function::JSON.stringify", "boundary"),
        ("other", "js.function::Uint8Array", "boundary"),
        ("other", "js.function::FormData", "boundary"),
        ("other", "js.class::Chart", "unresolved"),
    }


def test_a_listed_object_the_script_declares_is_the_scripts(tmp_path: Path) -> None:
    pin(tmp_path, "js_basic@0.0.4")
    plant(
        tmp_path,
        {
            "own.js": "class Response { static json() {} }\nResponse.json();\nconsole.log(1);\n",
            "arg.js": "function f(console) { console.log(1); }\n",
        },
    )
    assert edges(mapped(tmp_path), "js_calls") == {
        ("js_calls", "js.file::own.js", "js.member_function::console.log")
    }


def test_an_optional_call_of_a_name_the_code_binds_ends_there(tmp_path: Path) -> None:
    pin(tmp_path, "js_basic@0.0.4")
    source = "function run(done) {\n  const send = done.send;\n  send?.();\n  done?.(1);\n}\n"
    plant(tmp_path, {"src/app.js": source})
    assert {e for _, _, e in edges(mapped(tmp_path), "js_calls")} == {
        "js.held_function::src/app.js|send",
        "js.held_function::src/app.js|done",
    }


def test_a_quote_in_a_regex_literal_does_not_end_the_function_around_it(tmp_path: Path) -> None:
    pin(tmp_path, "js_basic@0.0.4")
    script = (
        "var Read = function (pick) {\n"
        "  var words = text.replace(/['\";{]/g, '');\n"
        "  function bare() { return /[\"{]/.test(words); }\n"
        "  return { open: function () { pick(words); } };\n"
        "};\n"
    )
    plant(tmp_path, {"src/read.js": script})
    ends = {e for _, _, e in edges(mapped(tmp_path), "js_calls")}
    assert "js.held_function::src/read.js|pick" in ends
    assert "js.function::pick" not in ends
