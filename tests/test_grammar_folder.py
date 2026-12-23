"""Periplus keeps the grammars it installs in a folder of its own, one ``<distribution>-<version>``
folder each, and puts a needed one on the import path when the Python environment lacks it.

The folder is ``PERIPLUS_GRAMMAR_DIR`` when set, else ``grammars`` in Periplus' user cache
directory. A grammar comes from the index at ``PERIPLUS_GRAMMAR_INDEX``, else
``https://pypi.org/pypi``, as ``<index>/<distribution>/<version>/json``; the wheel for this
interpreter is the one ``packaging.tags.sys_tags()`` ranks first, and its SHA-256 must match the
digest the index lists.

No test reaches the network. ``grammars._fetch(url)`` is the seam: each test serves a fake index
from a dictionary, and a socket guard fails any test that tries to connect. The fake grammar is a
wheel built in ``tmp_path`` whose ``language()`` returns the installed PHP grammar's language.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import io
import json
import socket
import sys
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import platformdirs
import pytest
from packaging.tags import sys_tags

from periplus import grammars
from periplus.engine.tree import _parser
from periplus.errors import HarnessError
from periplus.manifest import LoadedPack, load_manifest
from periplus.packs import parse_pack_name

DISTRIBUTION = "tree-sitter-fake"
VERSION = "1.2.3"
MODULE = "tree_sitter_fake"
MIRROR = "https://mirror.invalid/pypi"
WHEEL_NAME = f"{MODULE}-{VERSION}-py3-none-any.whl"
WHEEL_URL = f"https://files.invalid/{WHEEL_NAME}"
FOREIGN_NAME = f"{MODULE}-{VERSION}-cp27-cp27m-win32.whl"
FOREIGN_URL = f"https://files.invalid/{FOREIGN_NAME}"

INIT = """\
import tree_sitter_php


def language():
    return tree_sitter_php.language_php()
"""


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a grammar test tried to reach the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def _clean_import(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The import path and the module table as they were, once the test has imported the fake."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    yield
    sys.modules.pop(MODULE, None)
    _parser.cache_clear()


def _wheel() -> bytes:
    dist_info = f"{MODULE}-{VERSION}.dist-info"
    files = {
        f"{MODULE}/__init__.py": INIT,
        f"{dist_info}/METADATA": (
            f"Metadata-Version: 2.1\nName: {DISTRIBUTION}\nVersion: {VERSION}\n"
        ),
        f"{dist_info}/WHEEL": (
            "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        ),
    }
    record = "".join(f"{name},,\n" for name in files) + f"{dist_info}/RECORD,,\n"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in {**files, f"{dist_info}/RECORD": record}.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def _index(
    wheel: bytes, *, digest: str | None = None, files: list[tuple[str, str]] | None = None
) -> tuple[dict[str, bytes], list[str]]:
    """A fake index at ``MIRROR``: the version's JSON listing ``files`` (an sdist, a wheel for
    another platform and the pure wheel by default), and the pure wheel's bytes. Returns what the
    seam serves and the list it records each asked URL in."""
    listed = files or [
        (f"{MODULE}-{VERSION}.tar.gz", "https://files.invalid/sdist.tar.gz"),
        (FOREIGN_NAME, FOREIGN_URL),
        (WHEEL_NAME, WHEEL_URL),
    ]
    good = hashlib.sha256(wheel).hexdigest()
    urls = [
        {
            "filename": filename,
            "url": url,
            "packagetype": "sdist" if filename.endswith(".tar.gz") else "bdist_wheel",
            "digests": {"sha256": (digest or good) if url == WHEEL_URL else "0" * 64},
        }
        for filename, url in listed
    ]
    body = json.dumps({"info": {"name": DISTRIBUTION, "version": VERSION}, "urls": urls})
    served = {f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json": body.encode(), WHEEL_URL: wheel}
    return served, []


def _serve(
    monkeypatch: pytest.MonkeyPatch, served: dict[str, bytes], asked: list[str]
) -> Callable[[str], bytes]:
    def fetch(url: str) -> bytes:
        asked.append(url)
        if url not in served:
            raise AssertionError(f"the fake index has no {url}")
        return served[url]

    monkeypatch.setattr(grammars, "_fetch", fetch)
    return fetch


def _env(folder: Path) -> dict[str, str]:
    return {"PERIPLUS_GRAMMAR_DIR": str(folder), "PERIPLUS_GRAMMAR_INDEX": MIRROR}


def _pack(root: Path, name: str, grammar: str) -> LoadedPack:
    directory = root / name
    directory.mkdir()
    (directory / "pack.yaml").write_text(
        f"pack: {name.split('@')[0]}\nversion: {name.split('@')[1]}\ndepends: []\n{grammar}",
        encoding="utf-8",
    )
    parsed = parse_pack_name(directory.name)
    assert parsed is not None
    return LoadedPack(parsed, directory, str(directory), load_manifest(directory))


def test_the_folder_override_is_the_folder_itself(tmp_path: Path) -> None:
    assert grammars.grammar_folder({"PERIPLUS_GRAMMAR_DIR": str(tmp_path)}) == tmp_path


def test_without_the_override_the_folder_is_grammars_in_the_user_cache() -> None:
    cache = Path(platformdirs.user_cache_dir("periplus", appauthor=False))
    assert grammars.grammar_folder({}) == cache / "grammars"


def test_the_needed_grammars_come_from_each_grammar_block_once(tmp_path: Path) -> None:
    by_default = (
        "grammar:\n  provider: tree-sitter\n  provider_version: '0.26.0'\n"
        "  language: php\n  grammar_version: '0.24.1'\n"
    )
    named = (
        "grammar:\n  provider: tree-sitter\n  provider_version: '0.26.0'\n"
        "  language: tsx\n  grammar_version: '0.23.2'\n"
        "  distribution: tree-sitter-typescript\n  module: tree_sitter_typescript\n"
        "  function: language_tsx\n"
    )
    packs = [
        _pack(tmp_path, "one@0.0.1", by_default),
        _pack(tmp_path, "two@0.0.1", named),
        _pack(tmp_path, "three@0.0.1", ""),
        _pack(tmp_path, "four@0.0.1", by_default),
    ]
    assert sorted(grammars.needed(packs)) == [
        ("tree-sitter-php", "0.24.1"),
        ("tree-sitter-typescript", "0.23.2"),
    ]


def test_missing_is_neither_installed_at_the_pin_nor_in_the_folder(tmp_path: Path) -> None:
    (tmp_path / f"{DISTRIBUTION}-{VERSION}").mkdir()
    wanted = [
        ("tree-sitter-php", "0.24.1"),
        ("tree-sitter-php", "9.9.9"),
        (DISTRIBUTION, VERSION),
        (DISTRIBUTION, "2.0.0"),
    ]
    assert list(grammars.missing(wanted, tmp_path)) == [
        ("tree-sitter-php", "9.9.9"),
        (DISTRIBUTION, "2.0.0"),
    ]


def test_install_unpacks_the_wheel_for_this_machine_into_its_version_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel())
    _serve(monkeypatch, served, asked)
    placed = grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    assert placed == folder / f"{DISTRIBUTION}-{VERSION}"
    assert (placed / MODULE / "__init__.py").read_text(encoding="utf-8") == INIT
    assert (placed / f"{MODULE}-{VERSION}.dist-info" / "METADATA").is_file()
    assert [p.name for p in folder.iterdir()] == [placed.name]
    assert asked == [f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json", WHEEL_URL]


def test_without_the_index_override_the_index_is_pypi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel())
    served[f"https://pypi.org/pypi/{DISTRIBUTION}/{VERSION}/json"] = served.pop(
        f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json"
    )
    _serve(monkeypatch, served, asked)
    grammars.install(DISTRIBUTION, VERSION, folder, {"PERIPLUS_GRAMMAR_DIR": str(folder)})
    assert asked[0] == f"https://pypi.org/pypi/{DISTRIBUTION}/{VERSION}/json"


def test_a_wrong_digest_refuses_and_leaves_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel(), digest="f" * 64)
    _serve(monkeypatch, served, asked)
    with pytest.raises(HarnessError) as refused:
        grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    assert DISTRIBUTION in str(refused.value)
    assert "sha256" in str(refused.value).lower()
    assert not folder.exists() or list(folder.iterdir()) == []


def test_no_wheel_for_this_machine_refuses_naming_its_tags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel(), files=[(FOREIGN_NAME, FOREIGN_URL)])
    _serve(monkeypatch, served, asked)
    with pytest.raises(HarnessError) as refused:
        grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    assert DISTRIBUTION in str(refused.value)
    assert str(next(iter(sys_tags()))) in str(refused.value)
    assert asked == [f"{MIRROR}/{DISTRIBUTION}/{VERSION}/json"]
    assert not folder.exists() or list(folder.iterdir()) == []


@pytest.mark.usefixtures("_clean_import")
def test_after_install_the_module_imports_and_parses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel())
    _serve(monkeypatch, served, asked)
    placed = grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    grammars.activate([(DISTRIBUTION, VERSION)], folder)
    assert str(placed) in sys.path
    assert Path(importlib.import_module(MODULE).__file__ or "").is_relative_to(placed)
    tree = _parser(MODULE, ("language",)).parse(b"<?php class Acme {}")
    assert tree.root_node.type == "program"
    assert not tree.root_node.has_error


@pytest.mark.usefixtures("_clean_import")
def test_the_environment_copy_wins_over_the_folder(tmp_path: Path) -> None:
    copy = tmp_path / "tree-sitter-php-0.24.1"
    copy.mkdir()
    grammars.activate([("tree-sitter-php", "0.24.1")], tmp_path)
    assert str(copy) not in sys.path
    assert list(grammars.missing([("tree-sitter-php", "0.24.1")], tmp_path)) == []


@pytest.mark.parametrize("broken", ["not a zip", "unsupported compression"])
def test_a_wheel_that_cannot_be_unpacked_refuses_and_leaves_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
) -> None:
    folder = tmp_path / "grammars"
    if broken == "not a zip":
        served, asked = _index(b"not a zip")
    else:
        served, asked = _index(_wheel())

        def refuse(*args: object, **kwargs: object) -> None:
            raise NotImplementedError("That compression method is not supported")

        monkeypatch.setattr(zipfile.ZipFile, "extractall", refuse)
    _serve(monkeypatch, served, asked)
    with pytest.raises(HarnessError) as refused:
        grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    assert DISTRIBUTION in str(refused.value)
    assert list(folder.iterdir()) == []


@pytest.mark.usefixtures("_clean_import")
def test_the_folder_wins_over_another_version_in_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "environment"
    with zipfile.ZipFile(io.BytesIO(_wheel())) as archive:
        archive.extractall(other)
    info = other / f"{MODULE}-{VERSION}.dist-info"
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {DISTRIBUTION}\nVersion: 9.9.9\n", encoding="utf-8"
    )
    sys.path.append(str(other))
    folder = tmp_path / "grammars"
    served, asked = _index(_wheel())
    _serve(monkeypatch, served, asked)
    placed = grammars.install(DISTRIBUTION, VERSION, folder, _env(folder))
    grammars.activate([(DISTRIBUTION, VERSION)], folder)
    assert importlib.metadata.version(DISTRIBUTION) == VERSION
    assert Path(importlib.import_module(MODULE).__file__ or "").is_relative_to(placed)
