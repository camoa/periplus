"""When Periplus installs the grammars a project's rutters pin.

``periplus map`` and ``periplus validate`` install a missing grammar before the grammar check, one
line on standard error each; ``--no-install`` or ``PERIPLUS_NO_INSTALL=1`` turns that off, and
then the check stops the run at exit 28 naming ``periplus grammars install``. That command installs
every grammar the pins need. ``periplus init`` and ``periplus update`` install the grammars of the
pins they write, and ``periplus status`` lists each grammar with its version and where it is.

No test reaches the network: ``grammars._fetch`` serves a fake index from a dictionary, and a socket
guard fails any test that tries to connect. The fake grammar is the wheel ``test_grammar_folder``
builds, whose ``language()`` returns the installed PHP grammar's language, so a rutter pinning it
parses PHP. The grammar folder and the user config folder are in ``tmp_path``.
"""

from __future__ import annotations

import json
import socket
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_demo_b_support import plant
from test_grammar_folder import DISTRIBUTION, MIRROR, MODULE, VERSION, WHEEL_URL, _index, _wheel

from periplus import grammars
from periplus.cli import main
from periplus.engine.tree import _parser
from periplus.errors import ExitCode

COMMAND = "periplus grammars install"


def _manifest(version: str = "0.0.1") -> str:
    return f"""\
pack: acme_script
version: {version}
depends: []
detect:
  any_of:
    - path: "*.acme"
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: acme_script
  grammar_version: "{VERSION}"
  distribution: {DISTRIBUTION}
  module: {MODULE}
  function: language
folders:
  source: ./src/**
files:
  types:
    acme: {{endings: [php], reader: tree}}
identity:
  qualified_name: {{parts: [namespace, declared_name], separator: "\\\\"}}
  namespace: {{declaration: namespace_definition, name_child: name}}
  written_names: [name, qualified_name, namespace_name]
"""


RULES = """\
node_types:
- {name: acme.class, id_namespace: acme.class}
rules:
- rule: class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, filetype: acme}
  id: {from: qualified_name}
  emits: [{node: {type: acme.class}}]
  confidence: declared
"""


def _rutter(directory: Path, version: str = "0.0.1") -> None:
    plant(directory, {"pack.yaml": _manifest(version), "rules/classes.yaml": RULES})


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a grammar test tried to reach the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(autouse=True)
def _clean_import(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The import path and the module table as they were, once a run has imported the fake."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    yield
    sys.modules.pop(MODULE, None)
    _parser.cache_clear()


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The grammar folder, the fake index and an empty user config folder, all in ``tmp_path``."""
    grammar_folder = tmp_path / "grammars"
    config = tmp_path / "userconf"
    config.mkdir()
    monkeypatch.setenv("PERIPLUS_GRAMMAR_DIR", str(grammar_folder))
    monkeypatch.setenv("PERIPLUS_GRAMMAR_INDEX", MIRROR)
    monkeypatch.setenv("PERIPLUS_CONFIG_DIR", str(config))
    monkeypatch.delenv("PERIPLUS_NO_INSTALL", raising=False)
    return grammar_folder


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each URL the fake index was asked for, in order."""
    served, urls = _index(_wheel())

    def fetch(url: str) -> bytes:
        urls.append(url)
        if url not in served:
            raise AssertionError(f"the fake index has no {url}")
        return served[url]

    monkeypatch.setattr(grammars, "_fetch", fetch)
    return urls


def _project(root: Path, *pins: str) -> Path:
    """A project pinning ``pins`` (acme_script@0.0.1 by default), holding acme_script in its own
    packs folder and one PHP class."""
    listing = "".join(f"  - {pin}\n" for pin in pins or ("acme_script@0.0.1",))
    plant(
        root,
        {
            ".periplus/settings.yml": f"periplus_version: 0\npacks:\n{listing}",
            "src/shop/Cart.php": "<?php\nnamespace Shop;\n\nclass Cart {}\n",
        },
    )
    _rutter(root / ".periplus/packs/acme_script@0.0.1")
    return root


def _forget_the_grammar() -> None:
    """As a new process starts: the fake module unloaded and no grammar folder on the path."""
    sys.modules.pop(MODULE, None)
    _parser.cache_clear()
    sys.path[:] = [entry for entry in sys.path if f"{DISTRIBUTION}-" not in entry]


def _placed(grammar_folder: Path) -> Path:
    return grammar_folder / f"{DISTRIBUTION}-{VERSION}"


def test_map_installs_a_missing_grammar_and_maps_as_when_it_was_present(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    first = _project(tmp_path / "first")
    monkeypatch.chdir(first)
    assert main(["map"]) == ExitCode.OK
    err = capsys.readouterr().err
    assert _placed(folder).is_dir()
    assert asked == [f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json", WHEEL_URL]
    installs = [line for line in err.splitlines() if DISTRIBUTION in line]
    assert len(installs) == 1 and VERSION in installs[0], err

    _forget_the_grammar()
    second = _project(tmp_path / "second")
    monkeypatch.chdir(second)
    assert main(["map"]) == ExitCode.OK
    assert DISTRIBUTION not in capsys.readouterr().err
    assert len(asked) == 2, "a grammar in the folder is installed again"
    written = (first / ".periplus/map.json").read_bytes()
    assert written == (second / ".periplus/map.json").read_bytes()
    assert b"acme.class::Shop\\\\Cart" in written


def test_the_install_line_stays_out_of_the_json_report(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_project(tmp_path / "project"))
    assert main(["map", "--format", "json"]) == ExitCode.OK
    captured = capsys.readouterr()
    json.loads(captured.out)
    assert DISTRIBUTION not in captured.out
    assert DISTRIBUTION in captured.err


def test_validate_installs_a_missing_grammar(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_project(tmp_path / "project"))
    code = main(["validate", "acme_script"])
    captured = capsys.readouterr()
    assert code == ExitCode.OK, captured.out
    assert _placed(folder).is_dir()
    assert DISTRIBUTION in captured.err


@pytest.mark.parametrize("command", ["map", "validate"])
@pytest.mark.parametrize("off", ["flag", "variable"])
def test_with_install_off_a_missing_grammar_is_exit_28_naming_the_command(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    off: str,
) -> None:
    monkeypatch.chdir(_project(tmp_path / "project"))
    argv = [command] + (["acme_script"] if command == "validate" else [])
    if off == "flag":
        argv.append("--no-install")
    else:
        monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    assert main(argv) == ExitCode.GRAMMAR_MISMATCH
    captured = capsys.readouterr()
    said = [line for line in (captured.out + captured.err).splitlines() if DISTRIBUTION in line]
    assert any(COMMAND in line for line in said), captured
    assert asked == []
    assert not folder.exists()


def test_grammars_install_installs_each_missing_grammar_and_names_its_version_and_source(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_project(tmp_path / "project"))
    assert main(["grammars", "install"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert _placed(folder).is_dir()
    named = [line for line in out.splitlines() if DISTRIBUTION in line]
    assert len(named) == 1, out
    assert VERSION in named[0] and (MIRROR in named[0] or WHEEL_URL in named[0]), out


def test_grammars_install_says_all_are_present_and_fetches_nothing(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    grammars.install(DISTRIBUTION, VERSION, folder, {"PERIPLUS_GRAMMAR_INDEX": MIRROR})
    asked.clear()
    monkeypatch.chdir(_project(tmp_path / "project"))
    assert main(["grammars", "install"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert asked == []
    assert "present" in out, out


def test_grammars_install_exits_non_zero_when_an_install_fails(
    tmp_path: Path,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    served, _ = _index(_wheel(), digest="f" * 64)
    monkeypatch.setattr(grammars, "_fetch", lambda url: served[url])
    monkeypatch.chdir(_project(tmp_path / "project"))
    assert main(["grammars", "install"]) == ExitCode.GRAMMAR_MISMATCH
    captured = capsys.readouterr()
    assert DISTRIBUTION in captured.out + captured.err
    assert not _placed(folder).exists()


def test_init_installs_the_grammars_of_the_pins_it_writes(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _rutter(tmp_path / "userconf/packs/acme_script@0.0.1")
    root = tmp_path / "project"
    plant(root, {"shop.acme": ""})
    monkeypatch.chdir(root)
    assert main(["init"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "acme_script@0.0.1" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")
    assert _placed(folder).is_dir()
    assert any(DISTRIBUTION in line and VERSION in line for line in out.splitlines()), out


def test_init_installs_nothing_when_the_variable_turns_it_off(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _rutter(tmp_path / "userconf/packs/acme_script@0.0.1")
    root = tmp_path / "project"
    plant(root, {"shop.acme": ""})
    monkeypatch.chdir(root)
    monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    main(["init"])
    assert "acme_script@0.0.1" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")
    assert asked == []
    assert not folder.exists()


def _stale_pin(tmp_path: Path) -> Path:
    """A project pinning acme_script@0.0.1 while the user config folder ships only 0.0.2."""
    root = tmp_path / "project"
    plant(root, {".periplus/settings.yml": "packs:\n  - acme_script@0.0.1\n"})
    (root / ".periplus/packs").mkdir()
    _rutter(tmp_path / "userconf/packs/acme_script@0.0.2", "0.0.2")
    return root


def test_update_installs_the_grammars_of_the_pins_it_writes(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _stale_pin(tmp_path)
    monkeypatch.chdir(root)
    assert main(["update"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "acme_script@0.0.2" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")
    assert _placed(folder).is_dir()
    assert any(DISTRIBUTION in line and VERSION in line for line in out.splitlines()), out


@pytest.mark.parametrize("off", ["flag", "variable"])
def test_update_installs_nothing_with_install_off(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    off: str,
) -> None:
    root = _stale_pin(tmp_path)
    monkeypatch.chdir(root)
    argv = ["update"]
    if off == "flag":
        argv.append("--no-install")
    else:
        monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    assert main(argv) == ExitCode.OK
    assert "acme_script@0.0.2" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")
    assert asked == []
    assert not folder.exists()


def _grammar_entries(document: Any) -> dict[str, dict[str, Any]]:
    """Each object anywhere in the status document that names a ``distribution`` and says whether
    it is ``present``, by distribution; a problem's detail names one too, and says no such thing."""
    found: dict[str, dict[str, Any]] = {}
    pending = [document]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if isinstance(value.get("distribution"), str) and "present" in value:
                found[value["distribution"]] = value
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return found


def _says(line: str, *words: str) -> bool:
    return all(word in line for word in words)


def test_status_lists_each_grammar_with_its_version_and_where_it_is(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """php_basic's grammar is in the Python environment; the fake one is missing, then in the
    grammar folder."""
    monkeypatch.chdir(_project(tmp_path / "project", "acme_script@0.0.1", "php_basic@0.5.1"))

    main(["status"])
    lines = capsys.readouterr().out.splitlines()
    assert any(_says(line, DISTRIBUTION, VERSION, "missing") for line in lines), lines
    assert any(_says(line, "tree-sitter-php", "0.24.1", "present", "environment") for line in lines)

    main(["status", "--format", "json"])
    entries = _grammar_entries(json.loads(capsys.readouterr().out))
    assert entries[DISTRIBUTION]["version"] == VERSION
    assert entries[DISTRIBUTION]["present"] is False
    assert entries["tree-sitter-php"]["version"] == "0.24.1"
    assert entries["tree-sitter-php"]["present"] is True

    grammars.install(DISTRIBUTION, VERSION, folder, {"PERIPLUS_GRAMMAR_INDEX": MIRROR})
    main(["status"])
    lines = capsys.readouterr().out.splitlines()
    assert any(_says(line, DISTRIBUTION, VERSION, "present", str(folder)) for line in lines), lines
    assert not any(_says(line, DISTRIBUTION, "missing") for line in lines), lines

    main(["status", "--format", "json"])
    assert _grammar_entries(json.loads(capsys.readouterr().out))[DISTRIBUTION]["present"] is True
    assert asked == [f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json", WHEEL_URL]


@pytest.mark.parametrize("command", ["map", "validate", "status"])
def test_a_grammar_block_without_its_version_is_refused_by_the_schema_check(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    root = _project(tmp_path / "project")
    manifest = root / ".periplus/packs/acme_script@0.0.1/pack.yaml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace(f'  grammar_version: "{VERSION}"\n', ""), encoding="utf-8")
    monkeypatch.chdir(root)
    argv = [command] + (["acme_script"] if command == "validate" else [])
    assert main(argv) == ExitCode.SCHEMA_INVALID
    assert "grammar_version" in capsys.readouterr().out
    assert asked == []


def _failing_index(monkeypatch: pytest.MonkeyPatch) -> None:
    served, _ = _index(_wheel(), digest="f" * 64)
    monkeypatch.setattr(grammars, "_fetch", lambda url: served[url])


def test_update_exits_28_when_the_install_fails(
    tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _failing_index(monkeypatch)
    root = _stale_pin(tmp_path)
    monkeypatch.chdir(root)
    assert main(["update"]) == ExitCode.GRAMMAR_MISMATCH
    assert "acme_script@0.0.2" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")


def test_init_exits_28_when_the_install_fails(
    tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _failing_index(monkeypatch)
    _rutter(tmp_path / "userconf/packs/acme_script@0.0.1")
    root = tmp_path / "project"
    plant(root, {"shop.acme": ""})
    monkeypatch.chdir(root)
    assert main(["init"]) == ExitCode.GRAMMAR_MISMATCH
    assert "acme_script@0.0.1" in (root / ".periplus/settings.yml").read_text(encoding="utf-8")


def test_update_that_moves_no_pin_installs_nothing(
    tmp_path: Path, folder: Path, asked: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(_project(tmp_path / "project"))
    assert main(["update"]) == ExitCode.OK
    assert asked == []
    assert not folder.exists()


def test_update_with_installs_off_reports_the_missing_grammar_of_its_own_rutter(
    tmp_path: Path,
    folder: Path,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``periplus map`` would not install the grammar either, so update says it is missing."""
    monkeypatch.chdir(_project(tmp_path / "project"))
    monkeypatch.setenv("PERIPLUS_NO_INSTALL", "1")
    capsys.readouterr()
    assert main(["update"]) == ExitCode.GRAMMAR_MISMATCH
    assert DISTRIBUTION in capsys.readouterr().out
    assert asked == []
