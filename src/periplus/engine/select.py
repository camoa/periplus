"""Step two: turn folder names into directories, and directories into sorted file paths."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from errno import EBADF, ELOOP, ENOENT, ENOTDIR
from pathlib import Path, PurePosixPath
from stat import S_ISDIR, S_ISLNK, S_ISREG
from typing import TYPE_CHECKING, NamedTuple

from periplus.engine.source import SHORT_FORM_FORMAT, SourceUnreadable
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.layout import PROJECT_MARKER
from periplus.manifest import LoadedPack

if TYPE_CHECKING:
    from periplus.engine.packload import RuleSet

__all__ = [
    "FileType",
    "FileTypes",
    "FolderUnresolved",
    "Listings",
    "Selection",
    "added_folders",
    "base_folders",
    "extended",
    "files_in",
    "folder_problems",
    "folder_values",
    "holds_double_star",
    "optional_folders",
    "reachable",
    "resolve_folders",
    "resolve_value",
    "select_files",
    "unknown_folder_settings",
]

_REFERENCE = re.compile(r"\{([^{}]*)\}")


class FolderUnresolved(HarnessError):
    """A folder name is unknown, cyclic, in conflict between packs, or leaves the project root."""

    code = ExitCode.FOLDER_UNRESOLVED


def resolve_folders(
    names: Sequence[str],
    packs: Sequence[LoadedPack],
    overrides: Mapping[str, str | Sequence[str]],
    listings: Listings,
    selection: Selection | None = None,
) -> dict[str, tuple[str, ...]]:
    """Each folder name as the sorted repository-relative directories it stands for.

    The value comes from the settings overrides first, then from the pack manifests, where
    ``folder_values`` settles which pack's value is used. A value is one string or a list of them,
    and the folder stands for the union of their directories. A braced name inside a value is
    another folder, each of its values in turn, a star that is a whole path segment expands to the
    sorted directories present at that level, and a ``**`` segment to the directory and every
    directory below it, links followed. A directory that does not exist is left out. A directory
    reached through a link is named under the link's path. Only the names asked for, and those
    they reference, are resolved. A ``**`` walk does not enter a folder ``selection`` skips.
    """
    _, settled = folder_values(packs)
    return {
        name: tuple(
            sorted(
                {
                    directory
                    for pattern in _patterns(name, settled, overrides, ())
                    for directory in _expand(pattern, listings, selection)
                }
            )
        )
        for name in names
    }


def resolve_value(
    value: str,
    packs: Sequence[LoadedPack],
    overrides: Mapping[str, str | Sequence[str]],
    listings: Listings,
) -> tuple[str, ...]:
    """A value written as a folder value is, as the sorted directories it stands for. Raises as
    ``resolve_folders`` does."""
    _, settled = folder_values(packs)
    combined = [""]
    for place, part in enumerate(_REFERENCE.split(value)):
        options = _patterns(part, settled, overrides, ()) if place % 2 else [part]
        combined = [done + option for done in combined for option in options]
    return tuple(sorted({d for pattern in combined for d in _expand(pattern, listings, None)}))


def base_folders(
    names: Sequence[str], packs: Sequence[LoadedPack], overrides: Mapping[str, str | Sequence[str]]
) -> tuple[tuple[str, str], ...]:
    """The folders the names reach that a person declares: each whose value, or one item of it,
    names no other folder, with its value as written, sorted. Raises ``FolderUnresolved`` as
    ``resolve_folders`` does."""
    _, settled = folder_values(packs)
    found: dict[str, str] = {}
    pending, seen = list(names), set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        _patterns(name, settled, overrides, ())
        value = overrides[name] if name in overrides else settled[name]
        items = [value] if isinstance(value, str) else list(value or ())
        if any(not _REFERENCE.search(item) for item in items):
            found[name] = ", ".join(items)
        pending.extend(ref for item in items for ref in _REFERENCE.findall(item))
    return tuple(sorted(found.items()))


def holds_double_star(
    name: str, packs: Sequence[LoadedPack], overrides: Mapping[str, str | Sequence[str]]
) -> bool:
    """Whether the folder's value, with each folder it names, holds a ``**`` segment. Raises
    ``FolderUnresolved`` as ``resolve_folders`` does."""
    _, settled = folder_values(packs)
    return any("**" in pattern.split("/") for pattern in _patterns(name, settled, overrides, ()))


def folder_problems(
    rule_set: RuleSet, packs: Sequence[LoadedPack], overrides: Mapping[str, str | Sequence[str]]
) -> tuple[Problem, ...]:
    """The first folder refusal ``periplus map`` gives before it reads a file, or ``()``.

    The folders are those map resolves: each one a supported rule reads in, and each one a path
    value is ``relative_to``. The checks read the folder values only, never a directory.
    """
    wanted = {name for rule in rule_set.rules if rule.supported for name in rule.folders}
    relative = {v.relative_to for i in rule_set.files.values() for v in i.path_values} - {""}
    try:
        deep = [name for name in sorted(relative) if holds_double_star(name, packs, overrides)]
        if deep:
            message = (
                f"the folder {deep[0]}, which a path value is relative_to, holds ** in its value"
            )
            return (Problem(ExitCode.FOLDER_UNRESOLVED, message, {"folder": deep[0]}),)
        _, settled = folder_values(packs)
        for name in sorted(wanted | relative):
            for pattern in _patterns(name, settled, overrides, ()):
                _inside(pattern)
    except FolderUnresolved as error:
        return (error.problem(),)
    return ()


def unknown_folder_settings(
    packs: Sequence[LoadedPack], overrides: Mapping[str, str | Sequence[str]]
) -> tuple[Problem, ...]:
    """A refusal for the first settings folder that no loaded pack declares, or ``()``."""
    declared, _ = folder_values(packs)
    for name in sorted(set(overrides) - set(declared)):
        message = (
            f"folder {name} under folders in the settings is not declared by any loaded rutter; "
            f"they declare: {', '.join(sorted(declared)) or 'none'}"
        )
        return (Problem(ExitCode.FOLDER_UNRESOLVED, message, {"folder": name}),)
    return ()


def reachable(pack: LoadedPack, packs: Sequence[LoadedPack]) -> set[str]:
    """The pack's own name and the names of every pack it depends on, directly or not."""
    manifests = {p.name.pack: p.manifest.document for p in packs}
    seen: set[str] = set()
    pending = [pack.name.pack]
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            depends = manifests.get(name, {}).get("depends")
            pending.extend(depends if isinstance(depends, list) else [])
    return seen


def folder_values(
    packs: Sequence[LoadedPack],
) -> tuple[dict[str, dict[tuple[str, ...], set[str]]], dict[str, tuple[str, ...] | None]]:
    """Each folder name's values with the packs that give them, and the values that are used.

    A pack's values for one folder are kept sorted, so two packs giving one set agree.

    A pack that depends, directly or not, on every pack giving the folder another value wins, so
    packs that give one value agree. When no pack wins, the givers no other giver depends on add
    their values up, sorted and each item once, if they all depend on one pack that gives the
    folder a value. The value used is ``None`` otherwise: two packs that give different values,
    neither depending on the other and with no such pack below both, conflict.
    """
    values, settled, _ = _folder_values(packs)
    return values, settled


def added_folders(
    packs: Sequence[LoadedPack], overrides: Mapping[str, str | Sequence[str]]
) -> tuple[tuple[str, tuple[tuple[str, tuple[str, ...]], ...], tuple[str, ...]], ...]:
    """Each folder whose value adds up the values of packs that do not depend on each other, as
    ``folder_values`` settles it, and that the settings do not set: the folder, each such pack
    with its value, and the value used, sorted."""
    _, settled, added = _folder_values(packs)
    return tuple(
        (name, given, settled[name] or ())
        for name, given in sorted(added.items())
        if name not in overrides
    )


def _folder_values(
    packs: Sequence[LoadedPack],
) -> tuple[
    dict[str, dict[tuple[str, ...], set[str]]],
    dict[str, tuple[str, ...] | None],
    dict[str, tuple[tuple[str, tuple[str, ...]], ...]],
]:
    """``folder_values``, and each folder whose values were added up, with each pack added and
    its value."""
    reach = {pack.name.pack: reachable(pack, packs) for pack in packs}
    values: dict[str, dict[tuple[str, ...], set[str]]] = {}
    for pack in packs:
        folders = pack.manifest.document.get("folders")
        for name, value in folders.items() if isinstance(folders, dict) else []:
            given = tuple(sorted({value} if isinstance(value, str) else set(value)))
            values.setdefault(name, {}).setdefault(given, set()).add(pack.name.pack)
    settled: dict[str, tuple[str, ...] | None] = {}
    added: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {}
    for name, seen in values.items():
        givers = {pack for owners in seen.values() for pack in owners}
        winners = {
            value
            for value, owners in seen.items()
            if any(givers - owners <= reach[owner] for owner in owners)
        }
        top = {g for g in givers if not any(g in reach[o] for o in givers - {g})}
        if len(winners) == 1:
            settled[name] = winners.pop()
        elif any(all(g in reach[t] for t in top) for g in givers - top):
            settled[name] = tuple(
                sorted({item for value, owners in seen.items() if owners & top for item in value})
            )
            added[name] = tuple(
                sorted((pack, value) for value, owners in seen.items() for pack in owners & top)
            )
        else:
            settled[name] = None
    return values, settled, added


def optional_folders(packs: Sequence[LoadedPack]) -> frozenset[str]:
    """The folder names any of the packs lists under ``optional_folders``: a repository may lack
    them, and one that finds no directory is empty, with no advice to declare it."""
    return frozenset(
        str(name)
        for pack in packs
        if isinstance(listed := pack.manifest.document.get("optional_folders"), list)
        for name in listed
    )


def _patterns(
    name: str,
    declared: Mapping[str, tuple[str, ...] | None],
    overrides: Mapping[str, str | Sequence[str]],
    stack: tuple[str, ...],
) -> list[str]:
    if name in stack:
        raise FolderUnresolved(
            f"folder {name} refers back to itself", {"folder": name, "chain": " -> ".join(stack)}
        )
    if name in overrides:
        value = overrides[name]
    elif (settled := declared.get(name)) is not None:
        value = settled
    else:
        raise FolderUnresolved(f"folder {name} is not declared", {"folder": name})
    patterns = []
    for item in [value] if isinstance(value, str) else value:
        # Split leaves text at even places and a referenced name at odd ones.
        combined = [""]
        for place, part in enumerate(_REFERENCE.split(item)):
            options = _patterns(part, declared, overrides, (*stack, name)) if place % 2 else [part]
            combined = [done + option for done in combined for option in options]
        patterns.extend(combined)
    return patterns


def _inside(pattern: str) -> str:
    """The value normalised; one that leaves the project root raises ``FolderUnresolved``."""
    normal = posixpath.normpath(pattern)
    if normal.startswith("/") or ".." in normal.split("/"):
        raise FolderUnresolved(
            f"folder value {pattern} leaves the project root", {"value": pattern}
        )
    return normal


def _expand(pattern: str, listings: Listings, selection: Selection | None) -> tuple[str, ...]:
    normal = _inside(pattern)
    found = [""]
    for segment in normal.split("/"):
        # `.` normalises to itself, and `./**` to `**`, whose root is the empty path: one spelling.
        if segment == ".":
            continue
        if segment == "**":
            found = [below for base in found for below in _below(listings, base, selection)]
        elif segment == "*":
            found = [
                path
                for base in found
                for child in sorted(listings.held(base) if listings.is_dir(base) else [])
                if listings.is_dir(path := posixpath.join(base, child.name))
            ]
        else:
            found = [posixpath.join(base, segment) for base in found]
    return tuple(sorted({path for path in found if listings.is_dir(path)}))


def _below(listings: Listings, base: str, selection: Selection | None) -> list[str]:
    """The directory and every directory below it, links followed.

    A link whose real folder is the real folder of the directory holding it, or of one of that
    directory's parents up to the filesystem root, is a loop and is not entered. Nor is a folder
    the selection skips. A folder that cannot be listed raises ``SourceUnreadable``.
    """
    found: list[str] = []
    above = {*listings.real(base).parents}
    above.update(listings.real(str(up)) for up in PurePosixPath(base).parents)
    pending: list[tuple[str, frozenset[Path]]] = [(base, frozenset(above))]
    while pending:
        path, parents = pending.pop()
        if listings.real(path) in parents or (selection is not None and selection.skips(path)):
            continue
        found.append(path)
        if listings.is_dir(path):
            inside = parents | {listings.real(path)}
            pending.extend(
                (child, inside)
                for child in (posixpath.join(path, c.name) for c in listings.held(path))
                if listings.is_dir(child)
            )
    return found


def _listing(root: Path, path: str) -> list[Path]:
    """What the folder holds; a folder that cannot be listed raises ``SourceUnreadable``."""
    try:
        return list((root / path).iterdir())
    except OSError as error:
        message = f"folder {path} cannot be read: {error.strerror or error}"
        raise SourceUnreadable(message, {"folder": path}) from error


class Listings:
    """What each folder below one project root holds, whether a path is a folder, and where it
    really is, each found once and kept: one run shares one, so the tree is walked once however
    many rules and folder patterns reach a folder. A folder that cannot be listed is not kept."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._held: dict[str, list[Path]] = {}
        self._dirs: dict[str, bool] = {}
        self._real: dict[str, Path] = {}

    def held(self, path: str) -> list[Path]:
        """What the folder holds; a folder that cannot be listed raises ``SourceUnreadable``."""
        if path not in self._held:
            self._held[path] = _listing(self.root, path)
        return self._held[path]

    def is_dir(self, path: str) -> bool:
        """Whether the path is a folder, links followed."""
        if path not in self._dirs:
            self._dirs[path] = (self.root / path).is_dir()
        return self._dirs[path]

    def real(self, path: str) -> Path:
        """Where the path really is, links resolved. A path whose links lead in a loop, or that
        cannot be resolved, raises ``SourceUnreadable``."""
        if path not in self._real:
            try:
                self._real[path] = (self.root / path).resolve()
                # From 3.13 resolve() returns a looping path as it is, so ask the system.
                try:
                    (self.root / path).stat()
                except OSError as error:
                    if error.errno == ELOOP:
                        raise RuntimeError("Symlink loop") from error
            except RuntimeError as error:
                message = f"folder {path} cannot be read: its links lead in a loop"
                raise SourceUnreadable(message, {"folder": path}) from error
            except OSError as error:
                message = f"folder {path} cannot be read: {error.strerror or error}"
                raise SourceUnreadable(message, {"folder": path}) from error
        return self._real[path]


@dataclass(frozen=True, slots=True)
class FileType:
    """One file type: its names, the endings and whole file names that claim it, its reader, one of
    ``data``, ``text`` or ``tree``, the pack that declares it, ``""`` for the settings, and whether
    it is declared under ``files.types`` rather than by the short form or the settings, and the
    data format it is read in."""

    names: frozenset[str]
    endings: frozenset[str]
    whole: frozenset[str]
    reader: str
    pack: str
    declared: bool = False
    format: str = SHORT_FORM_FORMAT


_FoundType = tuple[set[str], set[str], set[str], str, str, bool, str]


def _pack_types(pack: LoadedPack) -> list[_FoundType]:
    """The types one pack declares, the short form ``files.extensions`` first, then each of its
    ``files.types``."""
    found: list[_FoundType] = []
    document = pack.manifest.document
    files = document.get("files")
    files = files if isinstance(files, Mapping) else {}
    listed = files.get("extensions")
    if isinstance(listed, list) and listed:
        reader = "tree" if isinstance(document.get("grammar"), Mapping) else "data"
        bare = {*map(_bare, listed)}
        found.append(({*listed}, bare, set(), reader, pack.name.pack, False, ""))
    declared = files.get("types")
    for name, spec in declared.items() if isinstance(declared, Mapping) else ():
        endings = {_bare(ending) for ending in spec.get("endings", [])}
        whole = set(spec.get("names", []))
        reader, form = str(spec["reader"]), str(spec.get("format", ""))
        found.append(({name}, endings, whole, reader, pack.name.pack, True, form))
    return found


def _add_extensions(packs: Sequence[LoadedPack], found: list[_FoundType]) -> None:
    """Adds each pack's ``files.add_extensions`` to the types of the packs it extends."""
    for pack in packs:
        files = pack.manifest.document.get("files")
        if isinstance(files, Mapping):
            adds = {_bare(ending) for ending in files.get("add_extensions", [])}
            for _, endings, _, _, owner, _, _ in found:
                if owner in extended(files):
                    endings.update(adds)


def _move_endings(added: Mapping[str, str], found: list[_FoundType]) -> None:
    """Moves each ending the settings name to its type, adding a data type of that name when none
    is found."""
    for ending, name in added.items():
        for _, endings, _, _, _, _, _ in found:
            endings.discard(_bare(ending))
        target = [entry for entry in found if name in entry[0]]
        if not target:
            target = [({name}, set(), set(), "data", "", False, "")]
            found.extend(target)
        for _, endings, _, _, _, _, _ in target:
            endings.add(_bare(ending))


@dataclass(frozen=True, slots=True)
class FileTypes:
    """Every file type the loaded packs and the settings declare."""

    types: tuple[FileType, ...]

    @classmethod
    def build(cls, packs: Sequence[LoadedPack], added: Mapping[str, str]) -> FileTypes:
        """The packs' ``files.types``, and the short form ``files.extensions``: one type named by
        each listed ending and claimed by them all, read as a tree when the pack pins a grammar and
        as data otherwise.

        A pack whose ``files.extends`` names a pack adds its ``files.add_extensions`` to each type
        that pack declares. ``added`` is the settings key ``extensions``, ending to type name; the
        ending moves to that type, a type of that name read as data when no pack declares one.
        """
        found: list[_FoundType] = []
        for pack in packs:
            found.extend(_pack_types(pack))
        _add_extensions(packs, found)
        _move_endings(added, found)
        return cls(
            tuple(
                FileType(frozenset(n), frozenset(e), frozenset(w), r, p, d, f or SHORT_FORM_FORMAT)
                for n, e, w, r, p, d, f in found
            )
        )

    def named(self, name: str) -> tuple[FileType, ...]:
        """The types the name names."""
        return tuple(kind for kind in self.types if name in kind.names)

    def names_of(self, file_name: str) -> frozenset[str]:
        """The names of the types that claim a file name; empty when none does."""
        claimed = self.claim(file_name)
        return claimed[0] if claimed is not None else frozenset()

    def claim(self, file_name: str) -> tuple[frozenset[str], str] | None:
        """The names of the types that claim a file name, and its stem; ``None`` when none does.

        A whole file name claims first, and its stem is the whole name. Otherwise the longest
        ending, after a dot and with something before it, claims, and the stem is the name with
        that dot and ending removed.
        """
        whole = [kind.names for kind in self.types if file_name in kind.whole]
        if whole:
            return frozenset().union(*whole), file_name
        best = max(
            (
                ending
                for kind in self.types
                for ending in kind.endings
                if len(file_name) > len(ending) + 1 and file_name.endswith(f".{ending}")
            ),
            key=len,
            default=None,
        )
        if best is None:
            return None
        claimants = [kind.names for kind in self.types if best in kind.endings]
        return frozenset().union(*claimants), file_name[: -len(best) - 1]


def _bare(ending: str) -> str:
    return ending.removeprefix(".")


def extended(files: Mapping[str, object]) -> set[str]:
    """The packs a ``files`` block's ``extends`` names: one string, or a list of them."""
    extends = files.get("extends")
    if isinstance(extends, str):
        return {extends}
    return set(extends) if isinstance(extends, list) else set()


def _glob(pattern: str) -> re.Pattern[str]:
    """A path pattern as a regular expression: ``*`` stays in one segment, ``**`` crosses them."""
    out: list[str] = []
    rest = pattern.removeprefix("./")
    while rest:
        for token, expression in (
            ("**/", "(?:.*/)?"),
            ("**", ".*"),
            ("*", "[^/]*"),
            ("?", "[^/]"),
        ):
            if rest.startswith(token):
                out.append(expression)
                rest = rest[len(token) :]
                break
        else:
            out.append(re.escape(rest[0]))
            rest = rest[1:]
    return re.compile("".join(out))


@dataclass(frozen=True, slots=True)
class Selection:
    """Which candidate files are read: the settings' patterns and the packs' excludes, and
    under ``written`` each excluding pattern as it was written and who wrote it.

    ``extensions`` is the settings key of that name, a mapping of extension to file type. Every
    other field of patterns holds them compiled, each matched against a whole path relative to the
    project root.
    """

    extensions: Mapping[str, str]
    include: tuple[re.Pattern[str], ...]
    first_party_exclude: tuple[re.Pattern[str], ...]
    exclude: tuple[re.Pattern[str], ...]
    re_include: tuple[re.Pattern[str], ...]
    written: tuple[tuple[re.Pattern[str], str, str], ...] = ()

    @classmethod
    def build(
        cls,
        packs: Sequence[LoadedPack],
        extensions: Mapping[str, str],
        include: Sequence[str],
        first_party_exclude: Sequence[str],
        exclude: Sequence[str],
        re_include: Sequence[str],
    ) -> Selection:
        """The settings' lists plus the packs' ``files.exclude`` and ``files.add_excludes``."""
        excluded = list(exclude)
        lists = (("first_party.exclude", first_party_exclude), ("exclude", exclude))
        written = [(_glob(p), p, f"{key} in the settings") for key, globs in lists for p in globs]
        for pack in packs:
            files = pack.manifest.document.get("files")
            for key in ("exclude", "add_excludes"):
                listed = files.get(key) if isinstance(files, dict) else None
                listed = listed if isinstance(listed, list) else []
                excluded.extend(listed)
                written += [(_glob(p), p, f"rutter {pack.name.pack}") for p in listed]
        included, lent, out, back = (
            tuple(_glob(p) for p in patterns)
            for patterns in (include, first_party_exclude, excluded, re_include)
        )
        return cls(extensions, included, lent, out, back, tuple(written))

    def skips(self, folder: str) -> bool:
        """Whether every file below the folder is excluded: no ``re_include`` is set and one
        exclude pattern matches the folder followed by any name, at one level and at two."""
        probes = (f"{folder}/\0", f"{folder}/\0/\0")
        return not self.re_include and any(
            all(pattern.fullmatch(probe) for probe in probes) for pattern in self.exclude
        )

    def reads(self, path: str) -> bool:
        """Whether the file is read."""
        return (
            (not self.include or _any(self.include, path))
            and not _any(self.first_party_exclude, path)
            and (not _any(self.exclude, path) or _any(self.re_include, path))
        )

    def excluder(self, path: str) -> tuple[str | None, str]:
        """The first pattern that takes out a file the selection does not read, as it was written,
        and who wrote it; ``None`` for a file outside the folders ``first_party.include`` names."""
        if self.include and not _any(self.include, path):
            return None, "outside first_party.include in the settings"
        return next((glob, by) for pattern, glob, by in self.written if pattern.fullmatch(path))


def _any(patterns: Sequence[re.Pattern[str]], path: str) -> bool:
    return any(pattern.fullmatch(path) for pattern in patterns)


def _own(path: str) -> bool:
    """Whether the path is the project's own ``.periplus`` folder or under it, or a ``.git``
    folder at any depth or under it. No rule reads a file there, whatever the folders or the
    settings say: the map written there would otherwise be read by the next run, and version
    control's own files are not the project's code. The project's own rutters there are read by
    the pack loader."""
    return (
        path == PROJECT_MARKER or path.startswith(f"{PROJECT_MARKER}/") or ".git" in path.split("/")
    )


def _followed_mode(link: Path) -> int:
    """The mode of the file a link leads to, or 0 when it leads nowhere, as 3.11 ``Path.is_file``
    decides; any other fault raises."""
    try:
        return link.stat().st_mode
    except OSError as error:
        if error.errno in (ENOENT, ENOTDIR, EBADF, ELOOP):
            return 0
        raise


def _examined(listings: Listings, directory: str) -> list[tuple[str, bool, bool, bool]] | None:
    """Each child of the folder with whether it is a file, a folder and a link, or None when the
    folder cannot be listed or a child cannot be examined."""
    try:
        # From 3.13 is_file, is_dir and is_symlink return False on any OSError; lstat and
        # stat still raise for a child of a folder that cannot be searched.
        modes = [(child, child.lstat().st_mode) for child in listings.held(directory)]
        return [
            (
                posixpath.join(directory, child.name),
                S_ISREG(kind := _followed_mode(child) if S_ISLNK(mode) else mode),
                S_ISDIR(kind),
                S_ISLNK(mode),
            )
            for child, mode in modes
        ]
    except (SourceUnreadable, OSError):
        return None


def _take(
    children: list[tuple[str, bool, bool, bool]],
    selection: Selection,
    found: set[str],
    pending: list[str],
) -> None:
    """Adds each file to ``found`` and each folder to enter to ``pending``, outside the project's
    own folder."""
    for path, is_file, is_dir, is_link in children:
        if _own(path):
            continue
        if is_file:
            found.add(path)
        elif is_dir and not is_link and not selection.skips(path):
            pending.append(path)


def files_in(
    listings: Listings, directories: Sequence[str], selection: Selection
) -> tuple[list[str], list[str]]:
    """Every file at any depth below the directories that the selection reads, of any type, sorted,
    and the folders that could not be listed, sorted.

    A folder is listed once; a linked folder, the project's own folder, or one whose every file is
    excluded, is not entered.
    This walk only reports, so a folder it cannot list, or whose children it cannot examine, is
    recorded rather than raised, and none of its children are taken; selection
    for rules lists through ``_listing`` alone and still raises.
    """
    found: set[str] = set()
    unlisted: set[str] = set()
    pending = [d for d in directories if listings.is_dir(d) and not _own(d)]
    walked: set[str] = set()
    while pending:
        directory = pending.pop()
        if directory in walked:
            continue
        walked.add(directory)
        children = _examined(listings, directory)
        if children is None:
            unlisted.add(directory)
            continue
        _take(children, selection, found, pending)
    return sorted(path for path in found if selection.reads(path)), sorted(unlisted)


def select_files(
    listings: Listings,
    directories: Sequence[str],
    filetype: str,
    types: FileTypes,
    selection: Selection,
) -> tuple[list[str], list[str]]:
    """The candidates inside the directories, sorted: those read, then those the patterns removed.

    A candidate is a file directly inside a directory that a type of the name ``filetype`` claims,
    and never one under the project's own folder.
    """
    candidates: set[str] = set()
    for directory in directories:
        if not listings.is_dir(directory) or _own(directory):
            continue
        candidates.update(
            posixpath.join(directory, child.name)
            for child in listings.held(directory)
            if child.is_file() and filetype in types.names_of(child.name)
        )
    read = sorted(path for path in candidates if selection.reads(path))
    return read, sorted(candidates.difference(read))


def written_maps(paths: Iterable[str]) -> set[str]:
    """The paths a map ``--output`` wrote may have among these: each inputs record, and the map
    beside it."""
    records = {path for path in paths if path.endswith(".inputs.json")}
    return records | {f"{path.removesuffix('.inputs.json')}.json" for path in records}


def outside_files(
    listings: Listings, covered: Iterable[str], selection: Selection
) -> dict[str, list[str]]:
    """The files no rule's folder covers, by folder, both sorted: each file is counted at the
    topmost folder above it that holds none of the ``covered`` files, or ``.`` at the root. A file
    the settings or a pack exclude, or a ``.gitignore`` file of the project ignores, is not
    counted, nor is a map ``--output`` wrote in the project."""
    held = set(covered)
    above = {""}
    for path in held:
        while path := posixpath.dirname(path):
            above.add(path)
    found: dict[str, list[str]] = {}
    pending: list[tuple[str, str, tuple[_Ignore, ...]]] = [("", "", ())]
    while pending:
        directory, counted_at, ignores = pending.pop()
        children = _examined(listings, directory) or []
        if any(posixpath.basename(path) == ".gitignore" and file for path, file, *_ in children):
            ignores += _ignores(listings.root / directory / ".gitignore", directory)
        maps = written_maps(path for path, *_ in children)
        for path, is_file, is_dir, is_link in children:
            if _own(path) or path in held or path in maps or _ignored(path, is_dir, ignores):
                continue
            at = path if is_dir and not counted_at and path not in above else counted_at
            if is_file and selection.reads(path):
                found.setdefault(counted_at or directory or ".", []).append(path)
            elif is_dir and not is_link and not selection.skips(path):
                pending.append((path, at, ignores))
    return {folder: sorted(files) for folder, files in sorted(found.items())}


class _Ignore(NamedTuple):
    """One pattern of a ``.gitignore`` file, matched against a path of the project."""

    pattern: re.Pattern[str]
    takes_back: bool
    folders_only: bool


def _ignores(file: Path, directory: str) -> tuple[_Ignore, ...]:
    """The patterns of one ``.gitignore`` file, in order; none when it cannot be read. A pattern
    with a slash before its end starts at the file's folder, any other fits at any depth."""
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return ()
    found = []
    base = f"{re.escape(directory)}/" if directory else ""
    for line in lines:
        text = line.rstrip()
        if not text or text.startswith("#"):
            continue
        takes_back = text.startswith("!")
        text = text.removeprefix("!").removeprefix("\\")
        folders_only = text.endswith("/")
        text = text.rstrip("/")
        depth = "" if "/" in text else "(?:.*/)?"
        glob = _glob(text.removeprefix("/")).pattern
        found.append(_Ignore(re.compile(f"{base}{depth}{glob}"), takes_back, folders_only))
    return tuple(found)


def _ignored(path: str, is_dir: bool, ignores: Sequence[_Ignore]) -> bool:
    """Whether the last pattern that fits the path ignores it."""
    for pattern, takes_back, folders_only in reversed(ignores):
        if (is_dir or not folders_only) and pattern.fullmatch(path):
            return not takes_back
    return False
