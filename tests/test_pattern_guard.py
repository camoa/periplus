"""One match of a rutter's pattern that runs past the time limit stops the map with exit 36,
naming the rutter, the rule, the pattern's key and the file; the limit never changes a map that
is written."""

from __future__ import annotations

import signal
import sys
import time
from pathlib import Path

import pytest
from test_demo_a_support import plant, rutter

from periplus.errors import ExitCode
from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: guardpack
version: 0.0.1
depends: []
folders:
  src: ./src/**
files:
  types:
    txt:
      endings: [txt]
      reader: text
{spans}"""

SPANS = """\
      spans:
      - {name: runaway, open: '(?:a+)+$', balance: ['{', '}']}
"""

RULE = """\
node_types:
- {{name: guardpack.word, id_namespace: guardpack.word}}
rules:
- rule: {name}
  reads: file
  in: [src]
  match: {{file: '*', filetype: txt, text: '{text}'}}
  id: {{from: {{capture: name}}}}
  emits: [{{node: {{type: guardpack.word}}}}]
  confidence: declared
"""

# Each run of letters before a ! makes the second branch try 2**n ways and never match; the first
# branch matches the word after each run, so one search covers one run.
RUNAWAY = "z(?<name>\\w+)|(?:a+)+$"
HEALTHY = "word (?<name>\\w+)"


def _project(root: Path, text: str, body: str, limit: str | None, *, span: bool = False) -> None:
    rutter(
        root,
        "guardpack",
        MANIFEST.format(spans=SPANS if span else ""),
        {"words.yaml": RULE.format(name="slow" if text == RUNAWAY else "word", text=text)},
    )
    settings = "periplus_version: 0\npacks:\n  - guardpack@0.0.1\n"
    if limit is not None:
        settings += f"pattern_time_limit: {limit}\n"
    plant(root, {".periplus/settings.yml": settings, "src/one.txt": body})


def _map(root: Path, output: str = "map.json") -> MapReport:
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "_config")},
        dependencies=check_runtime_dependencies(),
        output=Path(output),
    )


def test_a_runaway_match_stops_the_map_and_names_rutter_rule_key_and_file(
    tmp_path: Path,
) -> None:
    # Unguarded, 40 letters take hours.
    _project(tmp_path, RUNAWAY, "word hi\n" + "a" * 40 + "!\nzed\n", "0.2")
    started = time.monotonic()
    report = _map(tmp_path)
    assert time.monotonic() - started < 10
    assert report.exit_code == ExitCode.PATTERN_TOO_SLOW == 36
    [problem] = report.problems
    assert "rule slow of rutter guardpack" in problem.message
    assert "match.text" in problem.message
    assert "src/one.txt" in problem.message
    assert "pattern_time_limit" in problem.message
    assert problem.detail["key"] == "match.text"
    assert problem.detail["file"] == "src/one.txt"
    assert not (tmp_path / "map.json").exists()
    assert report.map_path is None
    assert sys.getprofile() is None
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)


def test_a_runaway_span_opening_is_named_by_its_key(tmp_path: Path) -> None:
    _project(tmp_path, HEALTHY, "word hi\n" + "a" * 40 + "!\n", "0.2", span=True)
    report = _map(tmp_path)
    assert report.exit_code == ExitCode.PATTERN_TOO_SLOW
    [problem] = report.problems
    assert "span runaway of rutter guardpack" in problem.message
    assert problem.detail["key"] == "spans.open"
    assert not (tmp_path / "map.json").exists()


def test_many_short_matches_that_together_pass_the_limit_do_not_stop_the_map(
    tmp_path: Path,
) -> None:
    # Each search ends at the next word, so no single match runs long; all of them together do.
    # One search takes about a hundredth of the limit, so a loaded machine cannot stretch it past.
    body = "".join("a" * 15 + "!\nzed\n" for _ in range(500))
    _project(tmp_path, RUNAWAY, body, "0.2")
    started = time.monotonic()
    report = _map(tmp_path)
    assert time.monotonic() - started > 0.3, "the fixture no longer passes the limit in total"
    assert report.exit_code == 0, report.problems


def test_a_healthy_pattern_on_a_large_file_passes_with_the_default(tmp_path: Path) -> None:
    # One search tries each word of 20,000 lines before it finds the one at the end.
    body = "".join(f"line {i} and some more text on it, (a, b)\n" for i in range(20000))
    _project(tmp_path, "(?<name>\\w+)!", body + "end!\n", None)
    report = _map(tmp_path)
    assert report.exit_code == 0, report.problems
    assert report.nodes == 1


def test_a_limit_of_zero_turns_the_guard_off(tmp_path: Path) -> None:
    body = "word hi\n" + "a" * 23 + "!\nzed\n"
    _project(tmp_path, RUNAWAY, body, "0.05")
    assert _map(tmp_path, "on.json").exit_code == ExitCode.PATTERN_TOO_SLOW
    _project(tmp_path, RUNAWAY, body, "0")
    report = _map(tmp_path, "off.json")
    assert report.exit_code == 0, report.problems
    assert '"guardpack.word::ed"' in (tmp_path / "off.json").read_text()


def test_the_guard_never_changes_a_map_that_is_written(tmp_path: Path) -> None:
    body = "".join(f"word w{i}\n" for i in range(2000))
    _project(tmp_path, HEALTHY, body, "0")
    off = _map(tmp_path, "off.json")
    _project(tmp_path, HEALTHY, body, None)
    on = _map(tmp_path, "on.json")
    assert off.exit_code == on.exit_code == 0
    assert (tmp_path / "off.json").read_bytes() == (tmp_path / "on.json").read_bytes()


def test_a_limit_the_timer_cannot_hold_is_dropped_and_the_map_runs(tmp_path: Path) -> None:
    # Each step outlasts slow_after, so the timer is armed with the limit's tick.
    body = "".join(f"word w{i}\n" for i in range(200))
    for limit in (".inf", ".nan", "1e300"):
        _project(tmp_path, HEALTHY, body, limit)
        report = run(
            start=tmp_path,
            env={"PERIPLUS_CONFIG_DIR": str(tmp_path / "_config")},
            dependencies=check_runtime_dependencies(),
            output=Path("map.json"),
            slow_after=0.000001,
        )
        assert report.exit_code == 0, (limit, report.problems)


# A rutter that reads PHP as a tree and collects its constants, so each file's path values are
# read before any rule runs; its one path value runs away on a file named by a run of letters.
TREE_MANIFEST = """\
pack: guardtree
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
  constant_access:
    node: class_constant_access_expression
    scope: [name, qualified_name, relative_scope]
    name: [name]
    enclosing: [self, static]
  constant_declaration:
    node: const_element
    name: [name]
    value: [string, encapsed_string]
folders:
  code: ./src
files:
  types:
    php:
      endings: [php]
      reader: tree
      path_values:
        slow: {pattern: '(?:a+)+$', template: 'x'}
identity:
  qualified_name: {parts: [namespace, declared_name], separator: "\\\\"}
  namespace: {declaration: namespace_definition, name_child: name}
  written_names: [name, qualified_name, namespace_name]
"""

TREE_RULES = """\
node_types:
- {name: guardtree.class, id_namespace: guardtree.class}
rules:
- rule: class
  reads: file
  in: [code]
  match:
    {declaration: class_declaration, name_child: name, body_child: declaration_list, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: guardtree.class}}]
  confidence: declared
"""

# 24 letters take about a second unguarded, so a run the guard never watched still ends.
RUNAWAY_FILE = "src/b" + "a" * 24 + "!.php"


@pytest.mark.parametrize("files", [(RUNAWAY_FILE,), ("src/a.php", RUNAWAY_FILE)])
def test_a_runaway_path_value_is_named_on_its_own_file(
    tmp_path: Path, files: tuple[str, ...]
) -> None:
    rutter(tmp_path, "guardtree", TREE_MANIFEST, {"rules.yaml": TREE_RULES})
    settings = "periplus_version: 0\npacks:\n  - guardtree@0.0.1\npattern_time_limit: 0.05\n"
    plant(tmp_path, {".periplus/settings.yml": settings})
    plant(tmp_path, {file: "<?php\nclass A {}\n" for file in files})
    report = _map(tmp_path)
    assert report.exit_code == ExitCode.PATTERN_TOO_SLOW, report.problems
    [problem] = report.problems
    assert problem.detail["key"] == "path_values.pattern"
    assert problem.detail["file"] == RUNAWAY_FILE


def test_the_guard_counts_the_processor_time_of_the_run_not_the_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A frozen processor clock stands for a run whose time passes while it does not run, as on a
    # loaded or suspended machine; 24 letters end in about a second unguarded.
    monkeypatch.setattr("periplus.engine.slow.time.process_time", lambda: 0.0)
    _project(tmp_path, RUNAWAY, "word hi\n" + "a" * 24 + "!\nzed\n", "0.05")
    report = _map(tmp_path)
    assert report.exit_code == 0, report.problems


MAP_RULES = """\
edge_kinds:
- {{kind: self, from: guardpack.word, to: guardpack.word}}
rules:
- rule: look
  reads: map
  match:
    node_type: guardpack.word
    where: [{{id_matches: '(?:a+)+$'}}]
  emits: [{emits}]
  confidence: inferred
"""


@pytest.mark.parametrize(
    "emits", ["{edge: {kind: self, from: this_node, to: this_node}}", "{withhold: this_node}"]
)
def test_a_runaway_id_matches_in_a_map_or_withhold_rule_stops_the_map(
    tmp_path: Path, emits: str
) -> None:
    # The id ends in a letter other than a, so each start of the search fails the long way; 24
    # letters take about a second unguarded.
    _project(tmp_path, HEALTHY, "word " + "a" * 24 + "b\n", "0.05")
    plant(
        tmp_path,
        {".periplus/packs/guardpack@0.0.1/rules/look.yaml": MAP_RULES.format(emits=emits)},
    )
    report = _map(tmp_path)
    assert report.exit_code == ExitCode.PATTERN_TOO_SLOW, report.problems
    [problem] = report.problems
    assert "rule look of rutter guardpack" in problem.message
    assert problem.detail["key"] == "id_matches"
