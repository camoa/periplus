"""The folder of grammars Periplus installs itself, one ``<distribution>-<version>`` folder each.

A grammar comes from the index as the wheel built for this interpreter and platform, checked
against the SHA-256 the index lists for that file, and unpacked into its version's folder. The
folder goes on the import path only when the Python environment lacks the pinned version, so a
grammar installed with ``pip`` keeps working as before.

``_fetch`` is the seam the tests replace; nothing else here reaches the network. The commands
call ``provide`` and ``install_pinned``: ``map``, ``validate``, ``init`` and ``update`` install a
missing grammar unless ``PERIPLUS_NO_INSTALL`` or ``--no-install`` turns that off, and
``periplus grammars install`` always does.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TextIO

import platformdirs
from packaging.tags import sys_tags
from packaging.utils import InvalidWheelFilename, parse_wheel_filename

from periplus.engine.tree import named_grammar
from periplus.errors import ExitCode, HarnessError
from periplus.manifest import LoadedPack, resolve_pack_order
from periplus.preflight import DependencyStatus
from periplus.report import error_line
from periplus.resolution import resolve
from periplus.upgrade import TIMEOUT_SECONDS

__all__ = [
    "GRAMMAR_DIR_VARIABLE",
    "GRAMMAR_INDEX_VARIABLE",
    "NO_INSTALL_VARIABLE",
    "GrammarNotInstalled",
    "Presence",
    "activate",
    "automatic",
    "grammar_folder",
    "install",
    "install_pinned",
    "missing",
    "needed",
    "presence",
    "provide",
]

GRAMMAR_DIR_VARIABLE = "PERIPLUS_GRAMMAR_DIR"
GRAMMAR_INDEX_VARIABLE = "PERIPLUS_GRAMMAR_INDEX"
NO_INSTALL_VARIABLE = "PERIPLUS_NO_INSTALL"
PYPI_INDEX = "https://pypi.org/pypi"


class GrammarNotInstalled(HarnessError):
    """A grammar could not be installed: the index could not be read, it lists no wheel for this
    machine, or the wheel's SHA-256 is not the one it lists. The grammar stays missing."""

    code = ExitCode.GRAMMAR_MISMATCH


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        body: bytes = response.read()
    return body


def grammar_folder(env: Mapping[str, str]) -> Path:
    """``PERIPLUS_GRAMMAR_DIR`` in ``env`` when set, else ``grammars`` in Periplus' user cache
    directory. ``appauthor=False`` for the reason ``settings.user_config_dir`` gives."""
    override = env.get(GRAMMAR_DIR_VARIABLE)
    if override:
        return Path(override)
    return Path(platformdirs.user_cache_dir("periplus", appauthor=False)) / "grammars"


def needed(packs: Sequence[LoadedPack]) -> list[tuple[str, str]]:
    """The ``(distribution, version)`` each pack's ``grammar`` block pins, once each, in the
    order the packs first name them. A block that lacks a key the pin is read from is skipped,
    so the schema check that follows refuses it."""
    wanted: dict[tuple[str, str], None] = {}
    for pack in packs:
        grammar = pack.manifest.document.get("grammar")
        if isinstance(grammar, Mapping) and {"provider", "language", "grammar_version"} <= set(
            grammar
        ):
            pin = (str(named_grammar(grammar)["distribution"]), str(grammar["grammar_version"]))
            wanted[pin] = None
    return list(wanted)


def _index(env: Mapping[str, str]) -> str:
    return env.get(GRAMMAR_INDEX_VARIABLE) or PYPI_INDEX


def automatic(env: Mapping[str, str]) -> bool:
    """Whether a command may install a missing grammar by itself: not when ``PERIPLUS_NO_INSTALL``
    in ``env`` is set to anything but ``0``."""
    return env.get(NO_INSTALL_VARIABLE, "") in ("", "0")


def _installed(distribution: str, pinned: str) -> bool:
    try:
        return version(distribution) == pinned
    except PackageNotFoundError:
        return False


def missing(wanted: Iterable[tuple[str, str]], folder: Path) -> list[tuple[str, str]]:
    """Each pin neither installed in the Python environment at its version nor in ``folder``."""
    return [
        (distribution, pinned)
        for distribution, pinned in wanted
        if not _installed(distribution, pinned)
        and not (folder / f"{distribution}-{pinned}").is_dir()
    ]


def activate(wanted: Iterable[tuple[str, str]], folder: Path) -> None:
    """Put the folder of each pin the Python environment lacks at the front of the import path,
    so it wins over another version the environment holds."""
    for distribution, pinned in wanted:
        placed = folder / f"{distribution}-{pinned}"
        if not _installed(distribution, pinned) and placed.is_dir() and str(placed) not in sys.path:
            sys.path.insert(0, str(placed))


def _best_wheel(files: Sequence[Mapping[str, object]]) -> Mapping[str, object] | None:
    """The listed wheel whose tags rank first for this interpreter, or None."""
    rank = {tag: position for position, tag in enumerate(sys_tags())}
    best: tuple[int, Mapping[str, object]] | None = None
    for entry in files:
        try:
            tags = parse_wheel_filename(str(entry.get("filename", "")))[3]
        except InvalidWheelFilename:
            continue
        ranked = [rank[tag] for tag in tags if tag in rank]
        if ranked and (best is None or min(ranked) < best[0]):
            best = (min(ranked), entry)
    return best[1] if best else None


def install(distribution: str, pinned: str, folder: Path, env: Mapping[str, str]) -> Path:
    """Install the pinned grammar from the index into ``folder/<distribution>-<pinned>``.

    The index is ``PERIPLUS_GRAMMAR_INDEX`` in ``env``, else PyPI. The wheel is unpacked into a
    temporary folder beside the target and renamed into place, so a half-written version folder
    never exists. Raises ``GrammarNotInstalled`` and leaves nothing behind when it cannot.
    """
    index = _index(env)
    named = f"{distribution} {pinned}"
    try:
        listing = json.loads(_fetch(f"{index.rstrip('/')}/{distribution}/{pinned}/json"))
        files = listing.get("urls", []) if isinstance(listing, dict) else []
        chosen = _best_wheel(files)
        if chosen is None:
            raise GrammarNotInstalled(
                f"{named} has no wheel for this machine; its best platform tag is "
                f"{next(iter(sys_tags()))}",
                {"distribution": distribution, "pinned": pinned},
            )
        wheel = _fetch(str(chosen["url"]))
    except (OSError, ValueError, KeyError) as error:
        raise GrammarNotInstalled(
            f"{named} could not be read from {index}: {error}",
            {"distribution": distribution, "pinned": pinned, "index": index},
        ) from error
    digests = chosen.get("digests")
    listed = digests.get("sha256") if isinstance(digests, dict) else None
    found = hashlib.sha256(wheel).hexdigest()
    if found != listed:
        raise GrammarNotInstalled(
            f"{named}: the sha256 of {chosen.get('filename')} is {found}, and the index lists "
            f"{listed}",
            {"distribution": distribution, "pinned": pinned, "found": found, "listed": listed},
        )
    target = folder / f"{distribution}-{pinned}"
    folder.mkdir(parents=True, exist_ok=True)
    unpacking = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=folder))
    try:
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            archive.extractall(unpacking)
        unpacking.rename(target)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as error:
        shutil.rmtree(unpacking, ignore_errors=True)
        if target.is_dir():
            return target
        raise GrammarNotInstalled(
            f"{named} could not be unpacked into {folder}: {error}",
            {"distribution": distribution, "pinned": pinned, "folder": str(folder)},
        ) from error
    return target


@dataclass(frozen=True, slots=True)
class Presence:
    """One grammar a project needs: ``where`` is ``environment``, its folder, or None when it is
    missing."""

    distribution: str
    version: str
    where: str | None


def presence(wanted: Iterable[tuple[str, str]], folder: Path) -> tuple[Presence, ...]:
    """Where each pin is found, read before ``activate`` puts a folder on the import path, since
    the environment then also lists the folder's copy."""
    found: list[Presence] = []
    for distribution, pinned in wanted:
        found.append(Presence(distribution, pinned, _where(distribution, pinned, folder)))
    return tuple(found)


def _where(distribution: str, pinned: str, folder: Path) -> str | None:
    """``environment`` when the Python environment holds the pin, else its folder when that
    exists, else ``None``."""
    if _installed(distribution, pinned):
        return "environment"
    placed = folder / f"{distribution}-{pinned}"
    return str(placed) if placed.is_dir() else None


def provide(
    packs: Sequence[LoadedPack], env: Mapping[str, str], stream: TextIO, *, installing: bool
) -> ExitCode:
    """With ``installing``, install each missing grammar of ``packs``, one line on ``stream``
    each; then ``activate`` them all. ``GRAMMAR_MISMATCH`` when one could not be installed, named
    on ``stream``, else ``OK``."""
    folder = grammar_folder(env)
    wanted = needed(packs)
    code = ExitCode.OK
    for distribution, pinned in missing(wanted, folder) if installing else ():
        try:
            placed = install(distribution, pinned, folder, env)
        except GrammarNotInstalled as error:
            print(f"periplus: {error}", file=stream)
            code = ExitCode.GRAMMAR_MISMATCH
            continue
        print(
            f"periplus: installed the grammar {distribution} {pinned} from {_index(env)} "
            f"into {placed}",
            file=stream,
        )
    activate(wanted, folder)
    return code


def install_pinned(
    start: Path,
    env: Mapping[str, str],
    dependencies: tuple[DependencyStatus, ...],
    stream: TextIO,
) -> int:
    """Install every grammar the pins of the project at ``start`` need, writing each install, or
    that all are present, to ``stream``. A problem that keeps the pins from loading is written
    there too, and its code is the result."""
    resolution = resolve(start=start, env=env, dependencies=dependencies)
    problems = resolution.problems
    packs: tuple[LoadedPack, ...] = ()
    if not problems:
        packs, problems = resolve_pack_order(resolution.packs, resolution.candidates)
    for problem in problems:
        print(error_line(problem), file=stream)
    if problems:
        return min(problem.code for problem in problems)
    if not missing(needed(packs), grammar_folder(env)):
        print("periplus: every grammar the pinned rutters need is present", file=stream)
    return provide(packs, env, stream, installing=True)
