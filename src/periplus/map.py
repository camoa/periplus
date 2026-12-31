"""``periplus map``: extract the map of a project and write it.

The shape follows ``validate`` and ``spec``: frozen records, an ``exit_code`` property, and a
``RENDERERS`` table keyed by ``--format``'s two choices. All extraction lives in the
``periplus.engine`` package. This module links settings, packs, the engine and the write.

It names no stack. Every folder, type and rule comes from a loaded pack.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import sys
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from functools import cache
from itertools import chain
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

import periplus
from periplus.engine.check import checked
from periplus.engine.emit import EdgeIllegal, LeftOut, TypeCollision, build_document, render
from periplus.engine.packload import RuleSet
from periplus.engine.rules import (
    PATTERN_KEYS,
    FoundEdge,
    MapPass,
    ReadEarly,
    WithheldWalks,
    file_rule_matches,
    last_words,
    rules_without_files,
    run_file_rules,
    run_map_rules,
    withhold_found,
)
from periplus.engine.select import (
    FileTypes,
    Listings,
    Selection,
    added_folders,
    base_folders,
    files_in,
    folder_problems,
    optional_folders,
    outside_files,
    resolve_folders,
    unknown_folder_settings,
    written_maps,
)
from periplus.engine.slow import (
    DEFAULT_PATTERN_TIME_LIMIT,
    DEFAULT_SLOW_AFTER,
    PatternTooSlow,
    SlowWatch,
)
from periplus.engine.source import read_file
from periplus.engine.taken_over import ends_taken_over
from periplus.engine.written import without_copied_values, written
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.grammars import provide
from periplus.layout import PROJECT_MARKER, SETTINGS_FILENAME
from periplus.manifest import LoadedPack, resolve_pack_order
from periplus.mapshared import _DEFAULT_MAP as _DEFAULT_MAP
from periplus.mapshared import MAP_SCHEMA as MAP_SCHEMA
from periplus.mapshared import _section as _section
from periplus.mapshared import first_error
from periplus.mapshared import short_digest as short_digest
from periplus.navigate.mapfile import MapIndex, sheet_folder_problem
from periplus.navigate.mapfile import inputs_path as inputs_path
from periplus.navigate.names import Names
from periplus.navigate.nesting import Places
from periplus.packs import folder_digest
from periplus.preflight import DependencyStatus
from periplus.report import _escape, _json_problem, _json_value, amount, error_line
from periplus.resolution import ResolutionReport, folder_overrides, resolve, settings_values
from periplus.settings import ResolvedSettings, SettingsSource
from periplus.sheets import (
    cover_and_sheets,
    delete_stale,
    leftovers,
    listed_sheets,
    replace_file,
    sheet_files,
    splits,
    write_split,
)
from periplus.validate import _schema

__all__ = [
    "RENDERERS",
    "MapReport",
    "Prepared",
    "inputs_of",
    "inputs_path",
    "prepare",
    "render_json",
    "render_text",
    "run",
    "short_digest",
    "write_document",
]


def write_document(
    document: Mapping[str, Any], target: Path, unit_types: Sequence[str] | None = None
) -> tuple[Problem, ...]:
    """Check ``document`` against the map schema and write it, making the missing folders of
    ``target``'s path; the problems found, if any.

    Given ``unit_types``, a document with two or more units is written as a cover at ``target``
    and sheets beside it, the cover last, and then each ``.json`` file under the sheets folder
    that this write does not hold is deleted, listed by the replaced cover or not. Without
    ``unit_types``, only the sheets the replaced cover listed are. Written as one file over a
    cover, those files are deleted first, so a write cut short leaves a cover every read refuses.
    The folders left empty go, and when the write splits or replaces a cover, so do the temporary
    sheet files under the sheets folder.
    """
    invalid = first_error(Draft202012Validator(_schema(MAP_SCHEMA)).iter_errors(document))
    if invalid is not None:
        message = f"the map does not match its schema: {invalid.message}"
        return (Problem(ExitCode.MAP_INVALID, message, {}),)
    stale = listed_sheets(target)
    if unit_types is not None:
        stale |= sheet_files(target.parent)
    split = unit_types is not None and splits(document, unit_types)
    try:
        if split or stale:
            stale |= leftovers(target.parent)
        if split:
            cover, sheets = cover_and_sheets(document, unit_types or ())
            write_split(target, cover, sheets)
            delete_stale(target.parent, stale - set(sheets))
        else:
            delete_stale(target.parent, stale)
            replace_file(target, render(document).encode("utf-8"))
    except OSError as error:
        blocked = next((p for p in target.parents if p.exists() and not p.is_dir()), None)
        reason = f"{blocked} is not a folder" if blocked else error.strerror or error
        message = f"the map cannot be written to {target}: {reason}"
        return (Problem(ExitCode.OUTPUT_UNWRITABLE, message, {"path": str(target)}),)
    return ()


def inputs_of(prepared: Prepared, files: Mapping[str, bool]) -> dict[str, Any]:
    """What a map is built from: each file a rule matches, the effective settings, each loaded
    rutter's files and the tool version, each as a digest, and the settings file used; every path
    relative to the project.

    ``files`` holds each file a rule matches and whether a rule reads its content. A file read is
    hashed as its bytes are, line ends included, because a tree rule reads the raw bytes; a file
    matched by its path alone is ``not read``. A file that cannot be read raises
    ``SourceUnreadable``, as it does when a rule reads it.
    ``pack_paths`` is left out of the settings: it says where rutters are found, which differs
    between machines, and each rutter's own files are recorded.
    """
    found: dict[str, str] = {}
    for file in sorted(files):
        if not files[file]:
            found[file] = "not read"
            continue
        found[file] = short_digest(read_file(prepared.root / file, file))
    return {
        "files": found,
        "generated_by": f"periplus {periplus.__version__}",
        "packs": {
            f"{pack.name.pack}@{pack.name.version}": folder_digest(pack.directory)[:16]
            for pack in prepared.packs
        },
        "periplus_inputs_version": 0,
        "settings": settings_digest(prepared.settings),
        "settings_file": prepared.settings_file,
    }


def settings_digest(resolved: ResolvedSettings) -> str:
    """The digest of the effective settings an inputs record holds, ``pack_paths`` left out."""
    settings = {}
    for field in fields(resolved):
        value = getattr(resolved, field.name)
        if field.name == "pack_paths" or value is None:
            continue
        settings[field.name] = (
            {name: _json_value(entry.value) for name, entry in value.items()}
            if isinstance(value, Mapping)
            else _json_value(value.value)
        )
    return short_digest(json.dumps(settings, sort_keys=True).encode("utf-8"))


#: A skipped row that says the map has no edge for a written name, the name in back quotes.
_NO_EDGE = re.compile(r".*`(?P<written>[^`]+)`.* the map has no\s?edge", re.DOTALL)
_AFTER = re.compile(r"\W+$")
#: What a name is written on, before its last word: ``a.b.``, ``$a->`` or ``A::``, or nothing.
_BEFORE = r"(?<![\w$])((?:[\w$]+(?:\(\))?(?:\??\.|\??->|::))*\$?)"
#: A written name that ends in a word: what ``f()`` or ``$a['k']`` gives has no name of its own.
_ENDS_IN_NAME = re.compile(r"(\w+)$")


def _unjoined(why: str) -> str | None:
    """The last word of the name a skipped row says the map has no edge for."""
    said = _NO_EDGE.fullmatch(why)
    last = _ENDS_IN_NAME.search(said["written"]) if said else None
    return last[1] if last else None


def _skipped_names(skipped: Iterable[tuple[str, int, str, str]]) -> dict[str, dict[str, int]]:
    """By the last word of each name a skipped row has no edge for, how many rows of each file."""
    names: dict[str, dict[str, int]] = {}
    for file, _, _, why in skipped:
        if last := _unjoined(why):
            files = names.setdefault(last, {})
            files[file] = files.get(file, 0) + 1
    return names


def _joined_elsewhere(
    skipped: Sequence[tuple[str, int, str, str]],
    edges: Iterable[tuple[str, int, Collection[str], str]],
    line_of: Callable[[str, int], str],
) -> list[tuple[str, int, str, str]]:
    """The skipped rows but those that say the map has no edge for a name another rule joined.
    Each edge gives its file and line, the last words of the names it was written as, and its end.
    A name of one word goes when an edge at its line has that word. One written on a receiver,
    ``a.Close``, may stand beside another's ``Close``: it goes when one edge was written so, or
    when the line writes no more names of that last word than it has such ends."""
    ends: dict[tuple[str, int, str], dict[str, Collection[str]]] = {}
    for file, line, words, end in edges:
        for word in words:
            ends.setdefault((file, line, word), {})[end] = words
    left = []
    for row in skipped:
        file, line, _, why = row
        last = _unjoined(why)
        found = ends.get((file, line, last), {}) if last else {}
        if last and found:
            of = re.search(rf"(\w+)\W+{re.escape(last)}`", why)
            written = f"{of[1]}.{last}" if of else last
            names = set(re.findall(rf"{_BEFORE}{re.escape(last)}(?!\w)", line_of(file, line)))
            if (
                of is None
                or any(written in words for words in found.values())
                or len(names) <= len(found)
            ):
                continue
        left.append(row)
    return left


def _written_as(
    document: Mapping[str, Any], found: Iterable[FoundEdge]
) -> Iterator[tuple[str, int, Collection[str], str]]:
    """Each place of each edge the map writes, with the ``last_words`` of its end, and, where a map
    rule made it from another name, such as the local name of an import, that name's."""
    read: dict[tuple[str, str, int, str], set[str]] = {}
    for edge in found:
        if edge.read_as:
            at = (edge.kind, edge.file, edge.line, edge.target.partition("::")[2])
            read.setdefault(at, set()).update(edge.read_as)
    for edge in document["edges"]:
        own = last_words(_AFTER.sub("", edge["to"].split("#")[0]))
        for place in edge["locations"]:
            at = (edge["kind"], place["file"], place["line"], edge["to"].partition("::")[2])
            words = read.get(at, set())
            yield place["file"], place["line"], words | {*own}, edge["to"]


def _line_reader(root: Path) -> Callable[[str, int], str]:
    """A function that gives a line of a project file, each file read once; empty for none."""

    @cache
    def lines(file: str) -> list[str]:
        try:
            return (root / file).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []

    return lambda file, line: "".join(lines(file)[line - 1 : line])


def write_inputs(
    target: Path,
    prepared: Prepared,
    skipped: Collection[tuple[str, int, str, str]],
    not_read: Sequence[str] = (),
) -> tuple[Problem, ...]:
    """Write the inputs record of the map written at ``target`` beside it, with the digest of the
    map's own bytes, how many matches of each file the run ``skipped``, those that say the map has
    no edge for a name by its last word, the files the run did not read and the project folder from
    the map's; the problem, if it cannot be written or an input cannot be read."""
    record = inputs_path(target)
    try:
        files = file_rule_matches(
            prepared.listings,
            prepared.rule_set,
            prepared.packs,
            prepared.folders,
            prepared.selection,
        )
        written = {
            **inputs_of(prepared, files),
            "map": short_digest(target.read_bytes()),
            "skipped": Counter(row[0] for row in skipped),
            "skipped_names": _skipped_names(skipped),
            "not_read": list(not_read),
            "root": os.path.relpath(prepared.root, target.parent).replace(os.sep, "/"),
        }
        record.write_text(
            json.dumps(written, sort_keys=True, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        message = f"the inputs record cannot be written to {record}: {error.strerror or error}"
        return (Problem(ExitCode.OUTPUT_UNWRITABLE, message, {"path": str(record)}),)
    except HarnessError as error:
        return (error.problem(),)
    return ()


@dataclass(frozen=True, slots=True)
class MapReport:
    """One ``map`` run. ``map_path`` is ``None`` when nothing was written."""

    map_path: str | None
    nodes: int
    edges: int
    packs: tuple[tuple[str, str], ...]
    executed: tuple[tuple[str, str, int], ...]
    not_executed: tuple[tuple[str, str, str], ...]
    problems: tuple[Problem, ...]
    opened: tuple[str, ...] = ()
    differing: tuple[tuple[str, str], ...] = ()
    selected: int = 0
    excluded: int = 0
    #: Each pattern that took files out, who wrote it and how many files, the most first; a file
    #: counts for the first pattern that takes it.
    excluded_by: tuple[tuple[str | None, str, int], ...] = ()
    parse_errors: tuple[str, ...] = ()
    skipped: tuple[tuple[str, int, str, str], ...] = ()
    #: The files below the rules' folders, after excludes, that no executed rule selected.
    unread: tuple[str, ...] = ()
    #: The folders below the rules' folders that the unread walk could not list.
    unlisted: tuple[str, ...] = ()
    #: The files outside every rule's folder, by the topmost folder no rule covers, and how many.
    outside: tuple[tuple[str, int], ...] = ()
    #: Each pass of the map rules, the last one adding nothing; empty when no map rule runs.
    map_passes: tuple[MapPass, ...] = ()
    #: The nodes and the edges of an internal type the written map leaves out.
    internal: LeftOut = LeftOut()
    #: Each boundary node and the number of edges into it, most first, then by id.
    boundaries: tuple[tuple[str, int], ...] = ()
    #: Each unknown boundary node as the pack whose rule set the mark and the reason.
    unknown: tuple[tuple[str, str], ...] = ()
    #: Each node of conflicting types and its candidates, by id.
    conflicts: tuple[tuple[str, tuple[str, ...]], ...] = ()
    #: Each pinned pack whose file rules selected no file, with each base folder its rules reach:
    #: the folder, its value as written, and the number of directories it resolved to.
    empty_packs: tuple[tuple[str, tuple[tuple[str, str, int], ...]], ...] = ()
    #: Each folder whose value adds up the values of packs that do not depend on each other: the
    #: folder, each such pack with its value, and the value used.
    added_folders: tuple[
        tuple[str, tuple[tuple[str, tuple[str, ...]], ...], tuple[str, ...]], ...
    ] = ()
    #: Each data rule, by pack and rule, that made no node, edge or attribute in the whole run and
    #: listed no skipped row, though a fire reached values that its edges' own filters removed.
    made_nothing: tuple[tuple[str, str], ...] = ()
    #: Each file rule, by pack and rule, whose file pattern can select none of the files its
    #: folders hold of its type and ending, with the pattern and the reason; each is also among
    #: the rules that fired zero times.
    no_file: tuple[tuple[str, str, str, str], ...] = ()
    #: Each fact on which a map rule's result on the finished map differs from what it stated: the
    #: pack, the rule, the file, the line, the fact, whether the map holds it, and the reason.
    read_early: tuple[ReadEarly, ...] = ()
    #: Each map rule that fired zero times while its walks named nodes a withhold rule took out:
    #: the pack, the rule, the number of such walks, the first such node and the withhold rule.
    withheld_walks: tuple[WithheldWalks, ...] = ()
    #: Each unresolved or referenced id that a mapped id of its type equals once the marks at
    #: either end of its name are dropped: the id, the mapped id, the rule that made the end and
    #: the id's state.
    near_misses: tuple[tuple[str, str, str, str], ...] = ()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems, or ``OK`` when there were none."""
        return min((problem.code for problem in self.problems), default=ExitCode.OK)

    @property
    def idle(self) -> tuple[tuple[str, str], ...]:
        """The executed rules that fired zero times."""
        return tuple((pack, rule) for pack, rule, fires in self.executed if fires == 0)


@dataclass(frozen=True, slots=True)
class Prepared:
    """A project made ready for its rules: everything ``map`` works out before it reads a file.

    ``folders`` holds each folder name the rules read in, and each a path value is relative to,
    as its directories; ``wanted`` the names the rules read in. ``listings`` is the run's one
    walk of the tree.
    """

    root: Path
    settings_path: Path
    settings: ResolvedSettings
    pinned: frozenset[str]
    packs: tuple[LoadedPack, ...]
    rule_set: RuleSet
    overrides: Mapping[str, str | Sequence[str]]
    selection: Selection
    listings: Listings
    folders: Mapping[str, tuple[str, ...]]
    wanted: tuple[str, ...]
    #: The rutters pinned as ``<name>@latest``, by name.
    latest: frozenset[str] = frozenset()

    @property
    def settings_file(self) -> str:
        """The settings file used, as a path from the project root, as the map's header names it."""
        return Path(os.path.relpath(self.settings_path, self.root)).as_posix()


def _resolution_problems(
    resolution: ResolutionReport, project: SettingsSource | None
) -> list[Problem]:
    """The problems the resolution carries, or ``NO_SETTINGS`` when it carries none and found no
    project settings file."""
    problems = list(resolution.problems)
    if not problems and (project is None or resolution.settings is None):
        problems.append(
            Problem(
                ExitCode.NO_SETTINGS,
                f"no {PROJECT_MARKER}/{SETTINGS_FILENAME} found for this project",
                {},
            )
        )
    return problems


def _recorded_settings(
    settings: ResolvedSettings, resolution: ResolutionReport
) -> ResolvedSettings:
    """The settings with each pack pin replaced by the version it resolved to."""
    if settings.packs is not None:
        # The record holds the version each pin resolved to, so `@latest` and the exact pin it
        # resolves to give one record.
        entries = tuple(match.entry for match in resolution.packs)
        settings = replace(settings, packs=replace(settings.packs, value=entries))
    return settings


def _selection(packs: tuple[LoadedPack, ...], settings: ResolvedSettings) -> Selection:
    """The file selection the packs and the settings' extensions, first-party folders,
    exclusions and re-inclusions make."""
    first_party = settings.first_party.value if settings.first_party else None
    return Selection.build(
        packs,
        {name: setting.value for name, setting in settings.extensions.items()},
        first_party.include if first_party else (),
        first_party.exclude if first_party else (),
        settings.exclude.value if settings.exclude else (),
        settings.re_include.value if settings.re_include else (),
    )


def _excluded_by(
    removed: Iterable[str], selection: Selection
) -> tuple[tuple[str | None, str, int], ...]:
    """Each pattern that took out a file of ``removed``, who wrote it, and how many it took."""
    counted = Counter(selection.excluder(path) for path in removed)
    rows = ((glob, by, files) for (glob, by), files in counted.items())
    return tuple(sorted(rows, key=lambda row: (-row[2], row[0] or "", row[1])))


def prepare(
    start: Path,
    env: Mapping[str, str],
    dependencies: tuple[DependencyStatus, ...],
    settings_path: Path | None = None,
    install: bool = False,
) -> Prepared | tuple[Problem, ...]:
    """Resolve the project, load and check its rules, and find the folders they read; or the
    problems that stop ``map`` before it reads a file.

    With ``install``, a grammar the packs pin and nothing holds is installed first, one line on
    standard error each. The command line passes it off for ``--no-install`` and for
    ``PERIPLUS_NO_INSTALL``.

    A problem the resolution already carries comes first. A project with no settings file is
    ``NO_SETTINGS``. A pack that fails its schema does not hide the problems of the packs that do
    not depend on it.
    """
    resolution = resolve(
        start=start, env=env, dependencies=dependencies, settings_path=settings_path
    )
    project = next(
        (s for s in resolution.settings_sources if s.kind == "project" and s.status == "used"),
        None,
    )
    problems = _resolution_problems(resolution, project)
    if problems or project is None or resolution.settings is None:
        return tuple(problems)
    if not resolution.packs:
        message = (
            f"no rutter is pinned: list one under packs in {PROJECT_MARKER}/{SETTINGS_FILENAME}; "
            "periplus status shows the bundled rutters"
        )
        return (Problem(ExitCode.MAP_INVALID, message, {"setting": "packs"}),)

    packs, pack_problems = resolve_pack_order(resolution.packs, resolution.candidates)
    if pack_problems:
        return pack_problems
    root = project.root
    values, origins = settings_values(resolution.settings)
    provide(packs, env, sys.stderr, installing=install)
    rule_set, refused = checked(packs, values, origins)
    if rule_set is None or refused:
        return tuple(refused)
    wanted = sorted({name for rule in rule_set.rules if rule.supported for name in rule.folders})
    # A path value relative to a folder needs its directories; the unread walk stays on rules.
    relative = {v.relative_to for i in rule_set.files.values() for v in i.path_values}
    overrides = folder_overrides(resolution.settings)
    settings = _recorded_settings(resolution.settings, resolution)
    selection = _selection(packs, settings)
    folder_refused = unknown_folder_settings(packs, overrides) or folder_problems(
        rule_set, packs, overrides
    )
    if folder_refused:
        return folder_refused
    listings = Listings(root)
    try:
        folders = resolve_folders(
            sorted({*wanted, *relative} - {""}), packs, overrides, listings, selection
        )
    except HarnessError as error:
        return (error.problem(),)
    return Prepared(
        root,
        project.path,
        settings,
        frozenset(matched.name.pack for matched in resolution.packs),
        packs,
        rule_set,
        overrides,
        selection,
        listings,
        folders,
        tuple(wanted),
        frozenset(m.name.pack for m in resolution.packs if m.pin != m.entry),
    )


def run(
    start: Path,
    env: Mapping[str, str],
    dependencies: tuple[DependencyStatus, ...],
    settings_path: Path | None = None,
    output: Path | None = None,
    slow_after: float = DEFAULT_SLOW_AFTER,
    install: bool = False,
) -> MapReport:
    """Resolve the project, run its rules, validate the document and write it, with the inputs
    record beside it.

    A problem ``prepare`` finds ends the run with its code before any file is selected. Nothing is
    written on any failure before the map is; a record that cannot be written is a problem of a
    written map. A rule or span that runs longer than ``slow_after`` seconds on one file
    is named on standard error, and never in the report. ``install`` is ``prepare``'s.
    """
    refused = None if output is None else sheet_folder_problem("--output", start / output)
    if refused is not None:
        return _failed([refused])
    prepared = prepare(start, env, dependencies, settings_path, install)
    if not isinstance(prepared, Prepared):
        return _failed(prepared)
    root, packs, rule_set, settings = (
        prepared.root,
        prepared.packs,
        prepared.rule_set,
        prepared.settings,
    )
    overrides, selection, folders = prepared.overrides, prepared.selection, prepared.folders
    try:
        limit = settings.pattern_time_limit
        seconds = DEFAULT_PATTERN_TIME_LIMIT if limit is None else limit.value
        with SlowWatch(slow_after, seconds, PATTERN_KEYS) as watch:
            found = run_file_rules(prepared.listings, rule_set, packs, folders, selection, watch)
        found_nodes, found_edges, fires, opened, read, removed, broken, skipped, filtered = found
        found_nodes = without_copied_values(
            found_nodes, rule_set.attributes, rule_set.withheld_words
        )
        listings, pinned = prepared.listings, prepared.pinned
        empty = _empty_packs(listings, rule_set, packs, pinned, folders, read, overrides, selection)
        added = added_folders(packs, overrides)
        directories = sorted({path for name in prepared.wanted for path in folders[name]})
        listed, unlisted = files_in(listings, directories, selection)
        beyond = outside_files(listings, [*listed, *read], selection)
        outside = tuple((folder, len(files)) for folder, files in beyond.items())
        unread = sorted(set(listed) - read - written_maps(listed))
        not_read = sorted({*unread, *removed, *chain.from_iterable(beyond.values())})
        if not read:
            message = (
                "no file was selected, so no map was written and any existing map was left as it "
                "was: every pinned rutter looked only in folders that hold none of its files; "
                f"declare where the code is under folders in {PROJECT_MARKER}/{SETTINGS_FILENAME}"
            )
            return replace(
                _failed([Problem(ExitCode.NOTHING_SELECTED, message, {"setting": "folders"})]),
                packs=tuple(sorted((p.name.pack, p.name.version) for p in packs)),
                excluded=len(removed),
                excluded_by=_excluded_by(removed, selection),
                unread=tuple(unread),
                unlisted=tuple(unlisted),
                outside=outside,
                empty_packs=empty,
                added_folders=added,
            )
        made = {(n.pack, n.rule) for n in found_nodes} | {(e.pack, e.rule) for e in found_edges}
        with SlowWatch(slow_after, seconds, PATTERN_KEYS) as watch:
            found_nodes, found_edges, withheld, taken = withhold_found(
                rule_set, found_nodes, found_edges, watch
            )
            known = {node.id for node in found_nodes}
            found_edges = ends_taken_over(found_edges, found_edges, known, rule_set.types)
            map_nodes, map_edges, map_fires, map_passes, unread_by_map, read_early, walks = (
                run_map_rules(rule_set, found_nodes, found_edges, withheld=taken, watch=watch)
            )
        known.update(node.id for node in map_nodes)
        map_edges = ends_taken_over(map_edges, [*found_edges, *map_edges], known, rule_set.types)
        fires.update(withheld)
        skipped.extend(unread_by_map)
        fires.update(map_fires)
        made |= {(n.pack, n.rule) for n in map_nodes} | {(e.pack, e.rule) for e in map_edges}
        listing = {row[2] for row in skipped}
        made_nothing = tuple(
            sorted(key for key in filtered if key not in made and key[1] not in listing)
        )
        map_nodes = without_copied_values(map_nodes, rule_set.attributes, rule_set.withheld_words)
        document, left_out = build_document(
            *written([*found_nodes, *map_nodes], [*found_edges, *map_edges], rule_set),
            rule_set.types,
            rule_set.edge_kinds,
            packs,
            periplus.__version__,
            prepared.settings_file,
            boundary=rule_set.boundary,
            skipped=skipped,
            supporting=_supporting_paths(packs, settings),
            attributes=rule_set.attributes,
        )
    except PatternTooSlow as error:
        return _failed([_too_slow(error)])
    except (EdgeIllegal, TypeCollision) as error:
        return _failed(error.problems)
    except HarnessError as error:
        return _failed([error.problem()])
    declared = {info.id_namespace for info in rule_set.types.values() if info.id_namespace}
    undeclared = sorted(
        node["id"] for node in document["nodes"] if node["id"].partition("::")[0] not in declared
    )
    if undeclared:
        more = f", and {len(undeclared) - 1} more" if len(undeclared) > 1 else ""
        message = (
            "the built map holds an id whose namespace no loaded rutter declares "
            f"(UNDECLARED_ID_NAMESPACE): {undeclared[0]}{more}"
        )
        detail = {"problem": "UNDECLARED_ID_NAMESPACE", "id": undeclared[0]}
        return _failed([Problem(ExitCode.MAP_INVALID, message, detail)])
    whole = MapIndex(document)
    document["part_types"] = Places(whole, Names(whole)).part_types()
    target = start / output if output is not None else root / PROJECT_MARKER / _DEFAULT_MAP
    unwritten = write_document(document, target, None if output else rule_set.units)
    if unwritten:
        return _failed(unwritten)
    skipped = _joined_elsewhere(
        skipped,
        _written_as(document, map_edges),
        _line_reader(root),
    )
    unrecorded = write_inputs(target, prepared, skipped, not_read)
    return MapReport(
        map_path=str(target),
        nodes=len(document["nodes"]),
        edges=len(document["edges"]),
        packs=tuple(sorted((p.name.pack, p.name.version) for p in packs)),
        executed=tuple(sorted((pack, rule, count) for (pack, rule), count in fires.items())),
        not_executed=tuple(
            sorted(
                (rule.pack, rule.name, rule.reason) for rule in rule_set.rules if not rule.supported
            )
        ),
        problems=unrecorded,
        opened=tuple(opened),
        differing=_differing(document),
        selected=len(read),
        excluded=len(removed),
        excluded_by=_excluded_by(removed, selection),
        parse_errors=tuple(broken),
        skipped=tuple(sorted(skipped)),
        unread=tuple(unread),
        unlisted=tuple(unlisted),
        outside=outside,
        map_passes=tuple(map_passes),
        made_nothing=made_nothing,
        read_early=tuple(read_early),
        withheld_walks=tuple(walks),
        no_file=rules_without_files(
            listings,
            rule_set,
            packs,
            folders,
            selection,
            {(pack, rule) for (pack, rule), count in fires.items() if count == 0},
        ),
        internal=left_out,
        boundaries=_boundaries(document),
        unknown=_unknown(document),
        near_misses=_near_misses(document),
        conflicts=tuple(
            (n["id"], tuple(n["attributes"]["type_conflict"]))
            for n in document["nodes"]
            if "type_conflict" in n.get("attributes", {})
        ),
        empty_packs=empty,
        added_folders=added,
    )


def _empty_packs(
    listings: Listings,
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
    pinned: frozenset[str],
    folders: Mapping[str, tuple[str, ...]],
    read: set[str],
    overrides: Mapping[str, str | Sequence[str]],
    selection: Selection,
) -> tuple[tuple[str, tuple[tuple[str, str, int], ...]], ...]:
    """Each pinned pack with file rules none of whose rules selected a file, with the base folders
    those rules reach. A file is a rule's when it sits directly in one of the rule's directories
    and a type of the rule's file type claims it, as ``select_files`` decides. An optional folder
    that finds no directory is left out of the row, and a pack left with none is not listed."""
    types = FileTypes.build(packs, selection.extensions)
    optional = optional_folders(packs)
    found = []
    for pack in sorted(pinned):
        rules = [r for r in rule_set.rules if r.pack == pack and r.supported and not r.matches_type]
        wanted = {(d, r.filetype) for r in rules for name in r.folders for d in folders[name]}
        if not rules or any(
            (posixpath.dirname(file), filetype) in wanted
            for file in read
            for filetype in types.names_of(posixpath.basename(file))
        ):
            continue
        bases = base_folders(sorted({n for rule in rules for n in rule.folders}), packs, overrides)
        resolved = resolve_folders(
            [name for name, _ in bases], packs, overrides, listings, selection
        )
        listed = tuple(
            (name, value, len(resolved[name]))
            for name, value in bases
            if resolved[name] or name not in optional
        )
        if listed:
            found.append((pack, listed))
    return tuple(found)


def _boundaries(document: Mapping[str, Any]) -> tuple[tuple[str, int], ...]:
    """Each boundary node and the number of edges into it, most first, then by id."""
    into = Counter(str(edge["to"]) for edge in document["edges"])
    found = [(n["id"], into[n["id"]]) for n in document["nodes"] if n["state"] == "boundary"]
    return tuple(sorted(found, key=lambda row: (-row[1], row[0])))


#: Why a node is an unknown boundary, as the report words it.
_NO_RULE = "no rule says what it is"
_RUN_TIME = "chosen when the code runs"


def _unknown(document: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Each unknown boundary node as its marking pack and reason, sorted. A run-time call site's
    pack is the first that set its ``resolution``; another node's is its detail's rule's."""
    found = []
    for node in document["nodes"]:
        if node["state"] != "unknown_boundary":
            continue
        if "unresolved_detail" in node:
            found.append((node["unresolved_detail"]["rule"].partition("/")[0], _NO_RULE))
        else:
            packs = sorted(p["pack"] for p in node["provenance"] if "resolution" in p["sets"])
            found.append((packs[0], _RUN_TIME))
    return tuple(sorted(found))


#: The marks at the start of a name, such as a leading backslash.
_LEAD_MARKS = re.compile(r"^\W+")


def _without_end_marks(name: str) -> str:
    """The name without the marks at its start and at its end. The end is found as the start of
    the reversed name, which stays linear on a long run of marks."""
    name = _LEAD_MARKS.sub("", name)
    trailing = _LEAD_MARKS.match(name[::-1])
    return name[: len(name) - trailing.end()] if trailing else name


def _near_misses(document: Mapping[str, Any]) -> tuple[tuple[str, str, str, str], ...]:
    """Each unresolved or referenced id that equals a mapped id of its type once the marks at
    either end of the part after ``::`` are dropped, with that id, the rule in its detail or else
    in its first provenance row, and its state, sorted."""
    mapped = {(n["type"], n["id"]) for n in document["nodes"] if n["state"] == "mapped"}
    found = []
    for node in document["nodes"]:
        if node["state"] not in ("unresolved", "referenced"):
            continue
        namespace, separator, name = node["id"].partition("::")
        trimmed = f"{namespace}{separator}{_without_end_marks(name)}"
        if trimmed != node["id"] and (node["type"], trimmed) in mapped:
            first = node["provenance"][0]
            rule = node.get("unresolved_detail", {}).get("rule", f"{first['pack']}/{first['rule']}")
            found.append((node["id"], trimmed, rule, node["state"]))
    return tuple(sorted(found))


def _counted(rows: Sequence[str]) -> str:
    """Each distinct row and how many times it occurs, by row."""
    return ", ".join(f"{_escape(row)} {n}" for row, n in sorted(Counter(rows).items()))


def _differing(document: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Each node id and attribute name whose value is written with ``differs``."""
    return tuple(
        sorted(
            (node["id"], name)
            for node in document["nodes"]
            for name, value in node.get("attributes", {}).items()
            if isinstance(value, dict) and set(value) == {"differs"}
        )
    )


def _failed(problems: Sequence[Problem]) -> MapReport:
    return MapReport(
        None, 0, 0, (), (), (), tuple(sorted(problems, key=lambda p: (p.code, p.message)))
    )


def _empty_pack_advice(pack: str, bases: Sequence[tuple[str, str, int]]) -> str:
    """What to do about a pack that selected no file: a missing folder may be declared elsewhere;
    when every folder was found, the pack simply reads nothing they hold."""
    if all(n for _, _, n in bases):
        holds = "it holds" if len(bases) == 1 else "they hold"
        return f"; {holds} no file the rules of {_escape(pack)} read"
    return (
        "; if the code is elsewhere, declare the folder under folders in "
        f"{PROJECT_MARKER}/{SETTINGS_FILENAME}"
    )


#: Where a read-early fact is, by whether the map holds it.
_WHERE_HELD = {
    True: "in the map, not on the finished map",
    False: "on the finished map, not in the map",
}


def _opening_lines(report: MapReport) -> list[str]:
    """The report's first sections: packs that selected no file and folders whose values add up,
    each only when there are some, then the map."""
    lines: list[str] = []
    if report.empty_packs:
        lines += _section(
            "Rutters that selected no file",
            [
                f"{_escape(pack)}: "
                + "; ".join(
                    f"{_escape(name)} = {_escape(value)}, "
                    + (f"{n} folder{'' if n == 1 else 's'} found" if n else "no such folder")
                    for name, value, n in bases
                )
                + _empty_pack_advice(pack, bases)
                for pack, bases in report.empty_packs
            ],
        )
    if report.added_folders:
        lines += _section(
            "Folders whose values rutters that do not depend on each other add up",
            [
                f"{_escape(name)}: "
                + "; ".join(f"{_escape(p)} gives {_escape(', '.join(v))}" for p, v in given)
                + f"; used {_escape(', '.join(used))}"
                for name, given, used in report.added_folders
            ],
        )
    lines += _section(
        "Map",
        [
            f"{'path':<8}{_escape(report.map_path or 'not written')}",
            f"{'nodes':<8}{report.nodes}",
            f"{'edges':<8}{report.edges}",
            *(
                [
                    f"internal: {amount(report.internal.nodes, 'node')} and "
                    f"{amount(report.internal.edges, 'edge')} left out"
                ]
                if report.internal.nodes or report.internal.edges
                else []
            ),
        ],
    )
    return lines


def _boundary_lines(report: MapReport) -> list[str]:
    """The sections on boundaries, unknown boundaries and type conflicts."""
    lines: list[str] = []
    shown_boundaries = [f"{_escape(node)} {n}" for node, n in report.boundaries[:10]]
    if len(report.boundaries) > 10:
        shown_boundaries.append(
            f"and {len(report.boundaries) - 10} more; the JSON report lists them all"
        )
    lines += _section("Boundaries", [f"total {len(report.boundaries)}", *shown_boundaries])
    lines += _section(
        "Unknown boundaries",
        [
            f"total {len(report.unknown)}",
            *(
                [
                    f"by rutter: {_counted([p for p, _ in report.unknown])}",
                    f"by reason: {_counted([r for _, r in report.unknown])}",
                ]
                if report.unknown
                else []
            ),
        ],
    )
    shown_conflicts = [f"{_escape(n)}: {_escape('; '.join(c))}" for n, c in report.conflicts[:10]]
    if len(report.conflicts) > 10:
        shown_conflicts.append(
            f"and {len(report.conflicts) - 10} more; the JSON report lists them all"
        )
    lines += _section(
        "Type conflicts",
        [
            f"total {len(report.conflicts)}",
            f"edges left out {report.internal.unclear_edges}",
            *shown_conflicts,
        ],
    )
    return lines


def render_text(report: MapReport) -> str:
    """The report as lines a person reads. Every outside string goes through ``_escape``. Packs
    that selected no file come first, and only when there are some."""
    lines = ["periplus map"]
    lines += _opening_lines(report)
    lines += _boundary_lines(report)
    lines += _section(
        "Files",
        [
            f"{'selected':<10}{report.selected}",
            f"{'excluded':<10}{report.excluded}",
            f"{'unread':<10}{len(report.unread)}",
            f"{'unlisted':<10}{len(report.unlisted)}",
            f"{'outside':<10}{sum(files for _, files in report.outside)}",
        ],
    )
    lines += _section(
        "Files excluded, by the pattern that took them out",
        [
            f"{_escape(by)} {files}" if glob is None else f"{_escape(glob)} {files}, {_escape(by)}"
            for glob, by, files in report.excluded_by
        ],
    )
    endings = Counter(
        posixpath.splitext(posixpath.basename(path))[1].lstrip(".") for path in report.unread
    )
    lines += _section(
        "Files no rule read, by ending",
        [
            f"{_escape(ending or 'none')} {count}"
            for ending, count in sorted(endings.items(), key=lambda item: (-item[1], item[0]))
        ],
    )
    shown = [_escape(path) for path in report.unread[:20]]
    if len(report.unread) > 20:
        shown.append(f"and {len(report.unread) - 20} more; the JSON report lists them all")
    lines += _section("Files no rule read", shown)
    listed = [_escape(path) for path in report.unlisted[:20]]
    if len(report.unlisted) > 20:
        listed.append(f"and {len(report.unlisted) - 20} more; the JSON report lists them all")
    lines += _section("Folders that could not be listed", listed)
    lines += _section(
        "Files outside every rutter's folders, by folder",
        [f"{_escape(folder)} {files}" for folder, files in report.outside],
    )
    lines += _section("Files that did not parse cleanly", [_escape(f) for f in report.parse_errors])
    lines += _section("Rutters", [f"{_escape(p)} {_escape(v)}" for p, v in report.packs])
    lines += _section(
        "Rules executed",
        [f"{_escape(p)} {_escape(r)} fired {n}" for p, r, n in report.executed],
    )
    lines += _section(
        "Rules that fired zero times", [f"{_escape(p)} {_escape(r)}" for p, r in report.idle]
    )
    lines += _section(
        "Rules whose file pattern selected no file",
        [
            f"{_escape(p)} {_escape(r)} '{_escape(g)}': {_escape(why)}"
            for p, r, g, why in report.no_file
        ],
    )
    lines += _section(
        "Rules that fired zero times and walked to nodes a withhold rule took out",
        [
            f"{_escape(p)} {_escape(r)}: {n} {'walk' if n == 1 else 'walks'} named such a node, "
            f"as {_escape(node)}, which {_escape(by)} took out"
            for p, r, n, node, by in report.withheld_walks
        ],
    )
    lines += _section(
        "Rules that fired and made nothing",
        [f"{_escape(p)} {_escape(r)}" for p, r in report.made_nothing],
    )
    lines += _section(
        "Map rule passes",
        [
            f"pass {n}: "
            + (", ".join(f"{_escape(p)} {_escape(r)} fired {k}" for p, r, k in rows) or "none")
            for n, rows in report.map_passes
        ],
    )
    lines += _section(
        "Map rules that read the map before it was finished",
        [
            f"{_escape(p)} {_escape(r)} {_escape(f)}:{n} {_WHERE_HELD[held]}: "
            f"{_escape(fact)}: {_escape(why)}"
            for p, r, f, n, fact, held, why in report.read_early
        ],
    )
    if report.near_misses:
        lines += _section(
            "Ids a mapped id matches without the marks at the ends of the name",
            [
                f"{_escape(rule)}: {_escape(node)} is {state}; the map holds {_escape(mapped)}"
                for node, mapped, rule, state in report.near_misses
            ],
        )
    lines += _section(
        "Rules not executed",
        [f"{_escape(p)} {_escape(r)} {_escape(why)}" for p, r, why in report.not_executed],
    )
    lines += _section(
        "Matches skipped",
        [f"{_escape(f)}:{n} {_escape(r)} {_escape(why)}" for f, n, r, why in report.skipped],
    )
    lines += _section(
        "Attributes that differ between files",
        [f"{_escape(node)} {_escape(name)}" for node, name in report.differing],
    )
    lines += _section(
        "Problems",
        [error_line(p) for p in report.problems],
    )
    return "\n".join(lines) + "\n"


def render_json(report: MapReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    payload = {
        "map": report.map_path,
        "nodes": report.nodes,
        "edges": report.edges,
        "internal": {"nodes": report.internal.nodes, "edges": report.internal.edges},
        "packs": [{"pack": p, "version": v} for p, v in report.packs],
        "executed": [{"pack": p, "rule": r, "fires": n} for p, r, n in report.executed],
        "zero_fires": [{"pack": p, "rule": r} for p, r in report.idle],
        "made_nothing": [{"pack": p, "rule": r} for p, r in report.made_nothing],
        "no_file": [
            {"pack": p, "rule": r, "pattern": g, "reason": why} for p, r, g, why in report.no_file
        ],
        "read_early": [
            {
                "pack": p,
                "rule": r,
                "file": f,
                "line": n,
                "fact": fact,
                "in_map": held,
                "reason": why,
            }
            for p, r, f, n, fact, held, why in report.read_early
        ],
        "withheld_walks": [
            {"pack": p, "rule": r, "walks": n, "node": node, "withheld_by": by}
            for p, r, n, node, by in report.withheld_walks
        ],
        "not_executed": [
            {"pack": p, "rule": r, "reason": why} for p, r, why in report.not_executed
        ],
        "near_misses": [
            {"id": i, "state": s, "mapped": m, "rule": r} for i, m, r, s in report.near_misses
        ],
        "opened": list(report.opened),
        "parse_errors": list(report.parse_errors),
        "skipped": [
            {"file": f, "line": n, "rule": r, "reason": why} for f, n, r, why in report.skipped
        ],
        "differing": [{"node": n, "attribute": a} for n, a in report.differing],
        "selected": report.selected,
        "excluded": report.excluded,
        "excluded_by": [
            {"pattern": glob, "by": by, "files": files} for glob, by, files in report.excluded_by
        ],
        "unread": list(report.unread),
        "unlisted": list(report.unlisted),
        "outside": [{"folder": folder, "files": files} for folder, files in report.outside],
        "map_passes": [
            {"pass": n, "fired": [{"pack": p, "rule": r, "fires": k} for p, r, k in rows]}
            for n, rows in report.map_passes
        ],
        "boundaries": {
            "total": len(report.boundaries),
            "by_node": [{"node": node, "edges": n} for node, n in report.boundaries],
        },
        "unknown_boundaries": {
            "total": len(report.unknown),
            "by_pack": dict(Counter(p for p, _ in report.unknown)),
            "by_reason": dict(Counter(r for _, r in report.unknown)),
        },
        "type_conflicts": {
            "total": len(report.conflicts),
            "edges_left_out": report.internal.unclear_edges,
            "by_node": [{"node": n, "candidates": list(c)} for n, c in report.conflicts],
        },
        "problems": [_json_problem(p) for p in report.problems],
        "added_folders": [
            {
                "folder": name,
                "given": [{"pack": p, "value": list(v)} for p, v in given],
                "used": list(used),
            }
            for name, given, used in report.added_folders
        ],
        "empty_packs": [
            {
                "pack": pack,
                "folders": [{"folder": f, "value": v, "found": n} for f, v, n in bases],
            }
            for pack, bases in report.empty_packs
        ],
    }
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


#: The formats ``map --format`` offers. ``cli.build_parser`` writes the same two names as a
#: literal because ``cli`` may not import this module; a test asserts the two agree.
RENDERERS: Mapping[str, Callable[[MapReport], str]] = {
    "text": render_text,
    "json": render_json,
}


def _too_slow(error: PatternTooSlow) -> Problem:
    """The problem of one match that ran past the pattern time limit."""
    message = (
        f"{error.what} on {error.file}: one match of its pattern {error.key} ran past the limit "
        f"of {error.limit:g} s of processor time, so the map stopped and nothing was written. "
        "Parts of a pattern that can match the same text under a repeat, as in (?:a+)+$ or "
        "(?:a|aa)*b, are the usual cause: see 'Patterns that cannot run away' in "
        "docs/rutter-author-guide-text.md. "
        f"Rewrite the pattern, or raise pattern_time_limit in {PROJECT_MARKER}/{SETTINGS_FILENAME}"
        " (0 turns it off)"
    )
    detail = {"step": error.what, "file": error.file, "key": error.key, "limit": error.limit}
    return Problem(ExitCode.PATTERN_TOO_SLOW, message, detail)


def _supporting_paths(packs: Sequence[LoadedPack], settings: ResolvedSettings) -> list[str]:
    """The packs' ``files.supporting`` patterns, unless the settings set ``supporting_from_packs``
    to false, and the settings' ``supporting``."""
    found: list[str] = []
    keep = settings.supporting_from_packs is None or settings.supporting_from_packs.value
    for pack in packs if keep else ():
        files = pack.manifest.document.get("files")
        listed = files.get("supporting") if isinstance(files, dict) else None
        found += [p for p in listed if isinstance(p, str)] if isinstance(listed, list) else []
    return found + list(settings.supporting.value if settings.supporting else ())
