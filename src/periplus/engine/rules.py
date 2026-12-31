"""Step three: run the supported rules over the selected files and count each fire."""

from __future__ import annotations

import posixpath
import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence, Set
from contextlib import contextmanager
from dataclasses import dataclass, replace
from dataclasses import field as _field
from fnmatch import fnmatchcase
from functools import cache, partial
from itertools import chain, islice, pairwise, product
from types import CodeType
from typing import Any

from tree_sitter import Node

from periplus.engine.flow import flow_values
from periplus.engine.packload import (
    FIRE_COLUMN,
    FIRE_INDEX,
    FIRE_LINE,
    ITSELF,
    PLACEHOLDER,
    TEXT,
    Condition,
    EdgeSpec,
    FieldStep,
    FileInfo,
    HasKey,
    IdMatches,
    InTable,
    IsMapping,
    KeyEquals,
    Rule,
    RuleSet,
    Section,
    Value,
    _reads_imports,
    namespace_of,
    namespaces,
    part_name,
)
from periplus.engine.pattern import compile_pattern, compile_unfilled, filled_pattern, value_names
from periplus.engine.pattern import reshape as _reshape
from periplus.engine.select import FileTypes, Listings, Selection, select_files
from periplus.engine.slow import SlowWatch
from periplus.engine.source import (
    DATA_READERS,
    SHORT_FORM_FORMAT,
    Entry,
    Hit,
    load_text,
    plain,
    read_file,
    resolve_path,
    split_item,
)
from periplus.engine.tree import (
    AnnotationSyntax,
    Grammar,
    ParsedFile,
    argument_of,
    column_of,
    line_of,
    literal_of,
    parse_file,
    resolve_name,
    text_of,
)
from periplus.manifest import LoadedPack

__all__ = [
    "FoundEdge",
    "FoundNode",
    "MapPass",
    "PATTERN_KEYS",
    "ReadEarly",
    "WithheldWalks",
    "Skipped",
    "file_rule_matches",
    "rules_without_files",
    "run_file_rules",
    "run_map_rules",
    "withhold_found",
]

#: One match that made nothing because its id argument is missing or not a text literal: the file,
#: the line of the attribute or annotation, the rule and the reason.
Skipped = tuple[str, int, str, str]

#: One entry of a group of an annotation body: its key, ``None`` when it is not key = value; its
#: value's text, ``None`` when that is not read; its key's line; and whether its value is a group.
GroupEntry = tuple[str | None, str | None, int, bool]

#: The groups of an annotation body, as ``_groups`` reads them: the entries of each by its key
#: path, and where reading stopped, as the paths of the groups open there and the line.
Groups = tuple[
    dict[tuple[str, ...], list[GroupEntry]],
    tuple[tuple[tuple[str, ...], ...], int] | None,
]

#: One span of a text file: its name, its start and end offsets, and its opening's captures.
Span = tuple[str, int, int, dict[str, str]]

#: One pass of the map rules: its number from 1, and each rule that added something in it, as its
#: pack, its name and its fires in that pass.
MapPass = tuple[int, tuple[tuple[str, str, int], ...]]

#: One fact a map rule's result on the finished map does not agree with: the rule's pack and name,
#: the fact's file and line, the fact, whether the map holds it, and the reason.
ReadEarly = tuple[str, str, str, int, str, bool, str]

#: A map rule that fired zero times while its walks named nodes a withhold rule took out: its pack
#: and name, the number of such walks, the first such node, and the rule that took it out.
WithheldWalks = tuple[str, str, int, str, str]


@dataclass(frozen=True, slots=True)
class FoundNode:
    """One node one rule found in one file, before nodes are merged on id.

    ``attributes`` holds the name, the plain value and the line of each attribute the rule read.
    ``attribute_only`` marks a map rule's write on a node other rules found: it adds its attributes
    and its provenance row, and no type, location or id.
    """

    id: str
    type: str
    file: str
    line: int
    pack: str
    rule: str
    confidence: str
    attributes: tuple[tuple[str, Any, int], ...] = ()
    attribute_only: bool = False


@dataclass(frozen=True, slots=True)
class FoundEdge:
    """One edge one rule found in one file, before edges are merged on kind, from and to."""

    kind: str
    source: str
    target: str
    file: str
    line: int
    pack: str
    rule: str
    confidence: str
    #: The type the target has when no rule finds it; ``""`` for the kind's to types.
    target_type: str = ""
    #: The type the source has when no rule finds it; ``""`` for the kind's from types.
    source_type: str = ""
    #: The end that takes a mark when no rule maps it, ``source`` or ``target``, and the name it
    #: searched for, without its namespace.
    on_miss: str = ""
    searched_for: str = ""
    #: The mark: the end's ``on_miss`` value, ``unresolved`` or ``unknown_boundary``, or ``""``.
    miss: str = ""
    #: The end's ``boundary``: the into node's id and type, and the edge kind to it.
    into: tuple[str, str, str] | None = None
    #: The ids the composed end may take, one per candidate type in order; the first a rule maps
    #: wins, else the one at ``miss_at``. Empty for an end of one type.
    candidates: tuple[str, ...] = ()
    miss_at: int = 0
    #: The composed end's candidate types, in the order tried; empty when the spec lists none.
    types_tried: tuple[str, ...] = ()
    #: The ends, ``source`` or ``target``, written ``{declared: <type>}``: when no rule finds such
    #: an end, it takes its named type alone, not the kind's.
    declared_ends: tuple[str, ...] = ()
    #: The name and the value of each attribute the rule wrote on the edge at this place.
    attributes: tuple[tuple[str, Any], ...] = ()
    #: The line of the match that made the edge, by which a withhold rule takes it out, when the
    #: end's name is written on another line; else 0.
    fired_at: int = 0
    #: The ``last_words`` of the names a map rule's walk read to make the edge, such as the local
    #: name of an import, but for those the edge's own ends hold. They tell no edge from another.
    read_as: tuple[str, ...] = _field(default=(), compare=False)


@dataclass(slots=True)
class _FileRun:
    """What one run of the file rules holds: its inputs, what it found, and each file's text,
    tree, data, path values, sections, spans and searches, read once."""

    listings: Listings
    rule_set: RuleSet
    packs: Sequence[LoadedPack]
    folders: Mapping[str, tuple[str, ...]]
    watch: SlowWatch
    file_types: FileTypes
    picking: tuple[Any, ...]
    nodes: list[FoundNode] = _field(default_factory=list)
    edges: list[FoundEdge] = _field(default_factory=list)
    skipped: list[Skipped] = _field(default_factory=list)
    filtered: set[tuple[str, str]] = _field(default_factory=set)
    contents: dict[str, dict[str, Entry]] = _field(default_factory=dict)
    trees: dict[str, ParsedFile] = _field(default_factory=dict)
    texts: dict[str, str] = _field(default_factory=dict)
    paths: dict[tuple[str, str], dict[str, str]] = _field(default_factory=dict)
    sections: dict[tuple[str, str], list[tuple[str, int, int]]] = _field(default_factory=dict)
    # Each file's spans by name, and its text, by its type and the names of the sections read as
    # spaces.
    spans: dict[tuple[tuple[str, str], frozenset[str]], dict[str, list[Span]]] = _field(
        default_factory=dict
    )
    blanked: dict[tuple[tuple[str, str], frozenset[str]], str] = _field(default_factory=dict)
    matched: dict[tuple[tuple[str, str], str, int, tuple[str, ...]], list[re.Match[str]]] = _field(
        default_factory=dict
    )
    bound: dict[str, list[tuple[int, str, str]]] = _field(default_factory=dict)
    selected: dict[tuple[str, str], set[str]] = _field(default_factory=dict)
    constants: dict[tuple[str, str], str] = _field(default_factory=dict)
    # The reference rule whose enclosing rules were last worked out, with them.
    enclosing: tuple[Rule, list[tuple[Rule, bool]]] | None = None


def _paths_of(run: _FileRun, file: str, filetype: str, info: FileInfo) -> dict[str, str]:
    """The settings values and the file's path values for its type, worked out once."""
    own = (file, filetype)
    if own not in run.paths:
        given = _path_values(file, info, run.rule_set, run.folders)
        run.paths[own] = {**run.rule_set.values, **given}
    return run.paths[own]


def _parse_constants(
    run: _FileRun,
    rule: Rule,
    grammar: Grammar,
    info: FileInfo,
    holders: Mapping[str, tuple[Rule, ...]],
    file: str,
) -> None:
    """Parse the file, when it is not parsed yet, and collect the constants it declares."""
    if (file, rule.filetype) not in run.paths or file not in run.trees:
        run.watch.begin(f"the parse of file type {rule.filetype}", file)
    paths = _paths_of(run, file, rule.filetype, info)
    if file not in run.trees:
        source = read_file(run.listings.root / file, file)
        run.trees[file] = parse_file(source, grammar, paths, run.constants)
        _collect(run.trees[file], grammar, holders, run.rule_set, run.constants)


def _collect_constants(run: _FileRun) -> None:
    """Parse every file a tree rule reads and collect its constants before any rule runs, so a
    constant declared in a file read after its use is found."""
    rule_set = run.rule_set
    for rule in rule_set.rules:
        grammar = rule_set.grammars.get(rule.filetype)
        tree_rule = rule.declaration or rule.attribute or rule.annotation or rule.reference
        if not (rule.supported and rule.text is None and tree_rule and grammar):
            continue
        if not grammar.constant_declaration:
            continue
        info = rule_set.files.get(rule.filetype, FileInfo())
        everyone = frozenset(p.name.pack for p in run.packs)
        holders = _holder_rules(rule_set, rule.filetype, everyone)
        for file, _, _ in _matches(run.listings, rule, *run.picking):
            _parse_constants(run, rule, grammar, info, holders, file)
    run.watch.end()


def _file_text_rule(
    run: _FileRun,
    rule: Rule,
    pattern: re.Pattern[str],
    info: FileInfo,
    file: str,
    stem: str,
    timed: str,
) -> int:
    """Run a text rule on one file; the number of fires."""
    own, watch = (file, rule.filetype), run.watch
    if file not in run.texts:
        run.texts[file] = load_text(run.listings.root / file, file)
    if own not in run.sections:
        watch.begin(f"the sections of file type {rule.filetype}", file)
        run.sections[own] = _sections(run.texts[file], info.sections)
        watch.begin(timed, file)
    # A rule that reads comments finds the spans written in them too.
    names = info.blank.difference(rule.reads_sections)
    text = _blanked_text(run, own, names)
    if (own, names) not in run.spans:
        begins = partial(_span_begins, watch, file)
        run.spans[(own, names)] = _spans(text, info.spans, run.sections[own], begins)
        watch.begin(timed, file)
    # Rules that share a pattern, as anchored rules do, search the file once.
    searched = (own, pattern.pattern, pattern.flags, rule.reads_sections)
    if searched not in run.matched:
        found = _outside(pattern, text, run.sections[own], rule.reads_sections)
        run.matched[searched] = list(found)
    stemmed = {**run.paths[own], "file_stem": stem}
    read_from = (text, stemmed, run.sections[own], run.spans[(own, names)])
    made = (run.nodes, run.edges, run.bound.setdefault(file, []), run.skipped)
    return _texts(rule, run.matched[searched], run.rule_set, file, read_from, *made)


def _blanked_text(run: _FileRun, own: tuple[str, str], names: frozenset[str]) -> str:
    """The file's text with each character of a section in ``names`` as a space, line breaks
    kept, so every offset and line stays; worked out once per file, type and set of names."""
    text = run.texts[own[0]]
    if not any(name in names for name, _, _ in run.sections[own]):
        return text
    if (own, names) not in run.blanked:
        parts, at = [], 0
        for name, begin, end in run.sections[own]:
            if name in names:
                parts += [text[at:begin], _NOT_A_BREAK.sub(" ", text[begin:end])]
                at = end
        run.blanked[(own, names)] = "".join([*parts, text[at:]])
    return run.blanked[(own, names)]


def _reference_scope(
    run: _FileRun, rule: Rule
) -> tuple[Mapping[tuple[str, str], set[str]], list[tuple[Rule, bool]]]:
    """The files each declaration rule reads, and the rules that may enclose a reference of the
    rule, each worked out once."""
    if run.enclosing is None:
        for other in run.rule_set.rules:
            if other.supported and other.declaration:
                hits = _matches(run.listings, other, *run.picking)
                run.selected[(other.pack, other.name)] = {found[0] for found in hits}
    if run.enclosing is None or run.enclosing[0] is not rule:
        run.enclosing = (rule, _enclosers(rule, run.rule_set, run.packs))
    return run.selected, run.enclosing[1]


def _file_tree_rule(run: _FileRun, rule: Rule, file: str, within: frozenset[str]) -> int:
    """Run a tree rule on one file, parsed once; the number of fires."""
    rule_set = run.rule_set
    grammar = rule_set.grammars[rule.filetype]
    if file not in run.trees:
        source = read_file(run.listings.root / file, file)
        paths = run.paths[(file, rule.filetype)]
        run.trees[file] = parse_file(source, grammar, paths, run.constants)
    parsed = run.trees[file]
    if rule.reference:
        selected, enclosing = _reference_scope(run, rule)
        found_in = (selected, enclosing, run.edges, run.skipped)
        return _references(rule, rule_set, grammar, file, parsed, run.packs, *found_in)
    tree = (grammar, file, parsed, within)
    found = (run.nodes, run.edges, run.skipped)
    if rule.annotation:
        return _annotations(rule, rule_set, *tree, *found)
    if rule.attribute:
        return _attributes(rule, rule_set, *tree, *found)
    return _declarations(rule, rule_set, *tree, run.nodes, run.edges, run.skipped)


def _data_of(run: _FileRun, rule: Rule, file: str) -> dict[str, Entry]:
    """The file's content as data, read once, when the rule reads content; else nothing."""
    reads = rule.where or rule.attributes or rule.edges or rule.id_key
    if not (reads or rule.each is not None):
        return {}
    if file not in run.contents:
        named = run.file_types.named(rule.filetype)
        form = min((k.format for k in named if k.reader == "data"), default=None)
        reader = DATA_READERS[form or SHORT_FORM_FORMAT]
        run.contents[file] = reader(run.listings.root / file, file)
    return run.contents[file]


def _entry_fires(rule: Rule, scope: Any, name: str, mapping: Any) -> bool:
    """Whether every ``where`` condition of a data rule holds for the entry."""
    if not all(_holds(scope, name, mapping, c) for c in rule.where if not isinstance(c, InTable)):
        return False
    return not (rule.where and _captured(rule.where, name, {}) is None)


def _entry_values(
    rule: Rule, paths: Mapping[str, str], stem: str, key: str | None, line: int
) -> dict[str, str]:
    """The names a data rule's fire may name: the path values, the file stem, the line, the
    entry's key, and each value the rule declares."""
    values = {**paths, "file_stem": stem, FIRE_LINE: str(line)}
    values.update({} if key is None else {"key": key})
    for value in rule.values:
        given = _value(value, values)
        if given is not None:
            values[value.name] = given
    return values


def _file_data_rule(run: _FileRun, rule: Rule, file: str, stem: str) -> int:
    """Run a data rule on one file; the number of fires."""
    paths = run.paths[(file, rule.filetype)]
    fired = 0
    for key, line, scope, mapping in _entries(rule.each, _data_of(run, rule, file)):
        if not _entry_fires(rule, scope, key or stem, mapping):
            continue
        fired += 1
        values = _entry_values(rule, paths, stem, key, line)
        named = values
        if rule.id_key:
            hits = resolve_path(scope, rule.id_key)
            text = _text(hits[0].value) if hits else None
            if not text:
                run.skipped.append((file, line, rule.name, f"no id: {_empty_key(rule.id_key)}"))
                continue
            named = {**values, "value": text}
        node_id = _fill(rule.id_template, named)
        # Only the entry's own empty key is a row: an empty value is a filter.
        empty = key == "" and "key" in PLACEHOLDER.findall(rule.id_template or "")
        if empty:
            run.skipped.append((file, line, rule.name, "no id: the entry's own key is empty"))
        if node_id is None or empty:
            continue
        node_id = _reshape(node_id, rule.normalize, values=values)
        lists = (run.nodes, run.edges, run.skipped)
        if _found(rule, run.rule_set, file, node_id, (key, line), scope, *lists, values):
            run.filtered.add((rule.pack, rule.name))
    return fired


def _unfilled_rows(
    rule: Rule, unfilled: Sequence[tuple[str, list[str], int]], fired: int
) -> Iterator[Skipped]:
    """A row for each pattern that does not compile once filled, on each file the rule fired on:
    a step runs only where the rule fires, so a file it fired nothing on lists no row."""
    ends = [start for _, _, start in unfilled[1:]] + [fired] if unfilled else []
    for (file, patterns, start), end in zip(unfilled, ends, strict=True):
        if end > start:
            yield from ((file, 1, rule.name, _UNFILLED.format(p)) for p in patterns)


def run_file_rules(
    listings: Listings,
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
    folders: Mapping[str, tuple[str, ...]],
    selection: Selection,
    watch: SlowWatch,
) -> tuple[
    list[FoundNode],
    list[FoundEdge],
    dict[tuple[str, str], int],
    list[str],
    set[str],
    set[str],
    list[str],
    list[Skipped],
    set[tuple[str, str]],
]:
    """Run every supported rule; return the nodes, the edges, each rule's fires and files read.

    Then the candidate files the selection read and the ones it removed, the files read as a parse
    tree whose tree holds an error, the skipped matches, sorted, and last each data rule, by pack
    and name, with a fire whose edges' own filters removed every value they reached. A rule that
    holds ``declaration``, ``attribute`` or ``annotation`` reads the tree, and a file is parsed
    once.

    A fire is one matched file, or one entry under the rule's ``each``, that meets the rule's
    ``where``; a binding rule's fire is one binding it gives. Binding rules run first, so a file's
    bindings are whole before any rule resolves a name with them. The file's stem is its name with
    the claimed ending removed, and the glob is matched against that stem. A whole-file node sits
    at line 1 and an entry's node at its key's line. A file is read once, and only for a rule that
    needs content. A rule reads the path values, sections and spans of its own file type, so two
    types of different readers that claim one file each keep their own.

    A fire of a rule other than a binding rule that makes no node and no edge is listed in the
    skipped matches as ``fired and emitted nothing``, unless it listed an edge that lacks a value
    or every source it names is absent.

    ``watch`` times each rule on each file, and a file's sections and each of its spans apart.
    """
    read: set[str] = set()
    removed: set[str] = set()
    file_types = FileTypes.build(packs, selection.extensions)
    picked: dict[_PickKey, _Picked] = {}
    picking = (file_types, folders, selection, read, removed, picked)
    run = _FileRun(listings, rule_set, packs, folders, watch, file_types, picking)
    _collect_constants(run)
    fires: dict[tuple[str, str], int] = {}
    for rule in sorted(rule_set.rules, key=lambda one: not one.bindings):
        if not rule.supported or rule.matches_type:
            continue
        fired = 0
        info = rule_set.files.get(rule.filetype, FileInfo())
        # Each file's patterns that do not compile once filled, and the fires before the file.
        unfilled: list[tuple[str, list[str], int]] = []
        within = _within(rule.pack, packs)
        timed = f"rule {rule.name} of rutter {rule.pack}"
        for file, stem, _ in _matches(listings, rule, *picking):
            watch.begin(timed, file)
            paths = _paths_of(run, file, rule.filetype, info)
            unfilled.append((file, _uncompiled(rule, rule_set, info, paths), fired))
            if rule.text is not None:
                fired += _file_text_rule(run, rule, rule.text, info, file, stem, timed)
            elif rule.declaration or rule.attribute or rule.annotation or rule.reference:
                fired += _file_tree_rule(run, rule, file, within)
            else:
                fired += _file_data_rule(run, rule, file, stem)
        watch.end()
        run.skipped.extend(_unfilled_rows(rule, unfilled, fired))
        fires[(rule.pack, rule.name)] = fired
    broken = sorted(file for file, parsed in run.trees.items() if parsed.broken)
    opened = sorted({*run.contents, *run.trees, *run.texts})
    found = (run.nodes, run.edges, fires, opened, read, removed, broken)
    return *found, sorted(run.skipped), run.filtered


@dataclass(slots=True)
class _MapRun:
    """What one run of the map rules holds: what the file rules found, and what the passes made
    and noted so far."""

    rule_set: RuleSet
    nodes: Sequence[FoundNode]
    ends: list[FoundEdge]
    known: set[str]
    # Only the file rules' values: a value a map rule wrote, read back, could grow every pass.
    held: _EdgeValues
    seed: frozenset[str]
    withheld: Mapping[str, str] | None
    watch: SlowWatch | None
    fires: dict[tuple[str, str], int]
    made_nodes: list[FoundNode] = _field(default_factory=list)
    made_edges: list[FoundEdge] = _field(default_factory=list)
    seen: set[_Record] = _field(default_factory=set)
    passes: list[MapPass] = _field(default_factory=list)
    # The start of each id a map rule may make, and each rule, matched id and unknown id with
    # such a start its walk named: no other can turn out to be a made node.
    makes: tuple[str, ...] = ()
    missed: set[tuple[str, str, str]] = _field(default_factory=set)
    # Each rule's pack and name, matched id, and the withheld id its follow named.
    hits: set[tuple[str, str, str, str]] = _field(default_factory=set)
    # Each rule, matched id, and the id a prefixes walk without every stopped at, or passed over.
    crossed: set[tuple[str, str, bool, str]] = _field(default_factory=set)
    skips: set[Skipped] = _field(default_factory=set)
    # Each record a pass made, with that pass and the id its rule matched; each rule's last pass.
    made_in: dict[_Record, tuple[int, str]] = _field(default_factory=dict)
    # The names a walk read to an edge that an earlier walk had made.
    also_read_as: dict[FoundEdge, set[str]] = _field(default_factory=dict)
    ran: dict[tuple[str, str], int] = _field(default_factory=dict)
    # What each rule gave from each id it matched, new or not, on its last walk from it.
    gave: dict[tuple[str, str], dict[str, list[_Record]]] = _field(default_factory=dict)
    # The kinds of edge the rules of the passes make, the only ones a pass can change, and each
    # key of such a kind in ``out``, or of an unknown id, with the rules and ids whose walk looked
    # it up.
    changing: frozenset[str] = frozenset()
    readers: dict[tuple[str, str, str], set[tuple[tuple[str, str], str]]] = _field(
        default_factory=dict
    )


@dataclass(slots=True)
class _PassIndex:
    """The map as one pass reads it, as of the pass start: the types and places of each id, the
    ids map rules made that no file rule found, the ids an edge step reaches, the places of each
    edge a step walks, and the ids of each matched type, filled as rules ask."""

    typed: dict[str, set[str]]
    places: dict[str, set[tuple[str, int]]]
    unread: frozenset[str]
    out: dict[tuple[str, str, str], set[str]]
    walked: dict[tuple[str, str, str], set[tuple[str, int]]]
    by_type: dict[str, set[str]]
    candidates: dict[str, list[str]]


def _map_rules(rule_set: RuleSet) -> tuple[list[Rule], list[Rule]]:
    """The supported map rules that withhold nothing, and those of them that only mark: they
    emit no node and no edge, or set ``resolution``."""
    rules = [
        rule
        for rule in rule_set.rules
        if rule.supported and rule.matches_type and not rule.withholds
    ]
    marking = [
        rule
        for rule in rules
        if not (rule.edges or rule.node_type)
        or any(name == "resolution" for name, _ in rule.templates)
    ]
    return rules, marking


def _index_edge(
    run: _MapRun,
    edge: FoundEdge,
    out: dict[tuple[str, str, str], set[str]],
    walked: dict[tuple[str, str, str], set[tuple[str, int]]],
    made: bool,
) -> tuple[tuple[str, str, str], ...]:
    """Add an edge between two ids a walk reads to the index of one pass, with its attributes when
    a map rule ``made`` it; the keys of ``out`` it sits under, none for another edge."""
    if edge.source not in run.known or edge.target not in run.known:
        return ()
    keys = ("edge", edge.kind, edge.source), ("incoming_edge", edge.kind, edge.target)
    out.setdefault(keys[0], set()).add(edge.target)
    out.setdefault(keys[1], set()).add(edge.source)
    ends = (edge.kind, edge.source, edge.target)
    walked.setdefault(ends, set()).add((edge.file, edge.line))
    if made and edge.attributes:
        run.held.made.setdefault(ends, []).append(_attribute_texts(edge))
    return keys


def _pass_index(run: _MapRun) -> _PassIndex:
    """Index the map for one pass."""
    known = run.known
    typed: dict[str, set[str]] = {}
    places: dict[str, set[tuple[str, int]]] = {}
    for node in (*run.nodes, *run.made_nodes):
        if node.id in known and not node.attribute_only:
            typed.setdefault(node.id, set()).add(node.type)
            places.setdefault(node.id, set()).add((node.file, node.line))
    found = set(typed)
    # The ids map rules made that no file rule found: a walk stops there, as it reads none.
    unread = run.seed | (frozenset(node.id for node in run.made_nodes) - known)
    out: dict[tuple[str, str, str], set[str]] = {}
    # The places of each edge a step walks, by kind, from and to, for a place step.
    walked: dict[tuple[str, str, str], set[tuple[str, int]]] = {}
    for edge in run.ends:
        _index_edge(run, edge, out, walked, made=False)
    run.held.made.clear()
    for edge in run.made_edges:
        _index_edge(run, _landed_end(edge, found), out, walked, made=True)
    by_type: dict[str, set[str]] = {}
    for node_id, names in typed.items():
        for name in names:
            by_type.setdefault(name, set()).add(node_id)
    return _PassIndex(typed, places, unread, out, walked, by_type, {})


def _map_node(
    run: _MapRun,
    index: _PassIndex,
    rule: Rule,
    node_id: str,
    out: Mapping[tuple[str, str, str], set[str]],
    given: dict[str, list[_Record]],
    added: list[_Record],
) -> int:
    """Run a map rule on one id it matches, reading the edges in ``out``; how many of its walks
    made a new record."""
    given.pop(node_id, None)
    values = _captured(rule.where, node_id, dict(run.rule_set.values))
    if values is None:
        return 0
    walk: set[tuple[bool, str]] = set()
    more = (run.known, out, None, run.held, index.unread, walk)
    if any(_follow(chain, node_id, dict(values), *more) for chain in rule.unless):
        run.crossed.update((rule.name, node_id, *step) for step in walk)
        return 0
    misses: set[str] = set()
    followed = _follow(
        rule.follow, node_id, values, run.known, out, misses, run.held, index.unread, walk
    )
    run.missed.update((rule.name, node_id, m) for m in misses if m.startswith(run.makes))
    withheld = run.withheld
    if withheld and misses:
        run.hits.update(
            (rule.pack, rule.name, node_id, miss)
            for miss in misses
            if miss in withheld and withheld[miss] not in rule.yields_to
        )
    count = 0
    for reached, captured, placed in followed:
        if any(_follow(chain, reached, dict(captured), *more) for chain in rule.unless_matched):
            continue
        made = [
            record
            for place in sorted(_placed_at(placed, node_id, index.places, index.walked, run.held))
            for record in _made(
                rule, run.rule_set, node_id, reached, captured, place, index.typed, run.skips
            )
        ]
        if made:
            given.setdefault(node_id, []).extend(made)
        new = [record for record in made if record not in run.seen]
        for record in made if len(new) < len(made) else ():
            if isinstance(record, FoundEdge) and record.read_as and record in run.seen:
                run.also_read_as.setdefault(record, set()).update(record.read_as)
        run.seen.update(new)
        added.extend(new)
        run.made_in.update((record, (len(run.passes) + 1, node_id)) for record in new)
        count += bool(new)
    if walk:
        run.crossed.update((rule.name, node_id, *step) for step in walk)
    return count


def _candidates_of(run: _MapRun, index: _PassIndex, rule: Rule) -> list[str]:
    """The ids of the rule's type and the types below it, in id order."""
    if rule.matches_type not in index.candidates:
        by_type = index.by_type
        allowed = (t for t in by_type if _allows(run.rule_set, t, (rule.matches_type,)))
        ids = set[str]().union(*(by_type[t] for t in allowed))
        index.candidates[rule.matches_type] = sorted(ids)
    return index.candidates[rule.matches_type]


def _starting(run: _MapRun, index: _PassIndex, rule: Rule, ids: list[str]) -> list[str]:
    """The ids whose walk can reach anything: when the rule's first step takes an edge, those the
    map holds such an edge at. An id left out is a reader of that edge, if a pass may make one."""
    name, kind = rule.follow[0] if rule.follow else ("", "")
    # A prefixes step in an unless chain notes the ids it passes, so that chain must run.
    if name not in ("edge", "incoming_edge") or _reads_unread(rule):
        return ids
    if kind in run.changing:
        reader = (rule.pack, rule.name)
        for node_id in ids:
            if (name, kind, node_id) not in index.out:
                run.readers.setdefault((name, kind, node_id), set()).add((reader, node_id))
    return [node_id for node_id in ids if (name, kind, node_id) in index.out]


def _map_rule(
    run: _MapRun,
    index: _PassIndex,
    rule: Rule,
    added: list[_Record],
    changed: Mapping[tuple[str, str], set[str]] | None,
) -> int:
    """Run a map rule on each id it matches, in id order; how many of its walks made a new record.
    ``changed`` holds, for each rule, the ids whose walk read an edge the pass before made: from
    any other id the walk would give what it gave, so it does not run. ``None`` runs them all."""
    key = (rule.pack, rule.name)
    run.ran[key] = len(run.passes) + 1
    if changed is None:
        ids = _candidates_of(run, index, rule)
        run.gave[key] = {}
    else:
        ids = sorted(changed.get(key, ()))
    if not ids:
        return 0
    if run.watch is not None:
        run.watch.begin(f"rule {rule.name} of rutter {rule.pack}", _ON_THE_MAP)
    given = run.gave[key]
    ids = _starting(run, index, rule, ids)
    if not _kinds_named(rule) & run.changing and not _reads_unread(rule):
        return sum(_map_node(run, index, rule, one, index.out, given, added) for one in ids)
    count = 0
    for node_id in ids:
        read: set[tuple[str, str, str]] = set()
        out = _Watched(index.out, read, run.changing)
        count += _map_node(run, index, rule, node_id, out, given, added)
        for looked in read:
            run.readers.setdefault(looked, set()).add((key, node_id))
    return count


def _changed_by(
    run: _MapRun, index: _PassIndex, added: Sequence[_Record]
) -> dict[tuple[str, str], set[str]] | None:
    """Put what a pass made into its index, and give, for each rule, the ids whose walk may read
    it: those that looked one of its edges up, and those ``_read_nodes`` gives; ``None`` when that
    gives ``None``, so that the next pass indexes the map again and runs every rule on every id. A
    node of an id no file rule found is read by a ``prefixes`` step alone, which stops there, so
    the ids whose walk passed over it are given too."""
    changed = _read_nodes(run, index, added)
    if changed is None:
        return None
    found = index.typed.keys()
    fresh = _fresh_ids(run, index, added)
    index.unread |= fresh
    for node_id in fresh:
        for rule, reader in run.readers.get(_unknown_key(node_id), ()):
            changed.setdefault(rule, set()).add(reader)
    for record in added:
        if isinstance(record, FoundNode):
            continue
        edge = _landed_end(record, found)
        for key in _index_edge(run, edge, index.out, index.walked, made=True):
            for rule, node_id in run.readers.get(key, ()):
                changed.setdefault(rule, set()).add(node_id)
    return changed


def _map_pass(
    run: _MapRun,
    index: _PassIndex,
    active: Sequence[Rule],
    changed: Mapping[tuple[str, str], set[str]] | None,
) -> list[_Record]:
    """Run one pass of the rules, on the ids ``changed`` holds for each or on all of them, and
    note it; the records it made that no pass made before."""
    added: list[_Record] = []
    fired: list[tuple[str, str, int]] = []
    for rule in active:
        count = _map_rule(run, index, rule, added, changed)
        if count:
            fired.append((rule.pack, rule.name, count))
            run.fires[(rule.pack, rule.name)] += count
    run.passes.append((len(run.passes) + 1, tuple(fired)))
    run.made_nodes.extend(record for record in added if isinstance(record, FoundNode))
    run.made_edges.extend(record for record in added if isinstance(record, FoundEdge))
    return added


def _read_nodes(
    run: _MapRun, index: _PassIndex, added: Sequence[_Record]
) -> dict[tuple[str, str], set[str]] | None:
    """Put each new type and place of a found id a pass made into its index, and give, for each
    rule, the ids whose walk reads one: a walk reads the types and places of the id it starts from,
    and an attribute write on the id it reached reads that id's types. ``None`` when a type is the
    first of an id an earlier edge may land on, since that edge can move to it."""
    typed, places = index.typed, index.places
    touched: set[str] = set()
    first: set[str] = set()
    retyped = False
    for r in added:
        if not isinstance(r, FoundNode) or r.attribute_only or r.id not in run.known:
            continue
        if r.type not in typed.get(r.id, ()):
            if r.id not in typed:
                first.add(r.id)
            retyped = True
            typed.setdefault(r.id, set()).add(r.type)
            index.by_type.setdefault(r.type, set()).add(r.id)
        elif (r.file, r.line) in places.get(r.id, ()):
            continue
        places.setdefault(r.id, set()).add((r.file, r.line))
        touched.add(r.id)
    if not touched:
        return {}
    before = len(run.made_edges) - sum(isinstance(r, FoundEdge) for r in added)
    if first and any(not first.isdisjoint(e.candidates) for e in run.made_edges[:before]):
        return None
    if retyped:
        index.candidates.clear()
    changed: dict[tuple[str, str], set[str]] = {}
    for rule in run.rule_set.rules:
        key = (rule.pack, rule.name)
        if key not in run.gave:
            continue
        ids = _candidates_of(run, index, rule)
        if retyped and any(target == "matched_node" for _, _, target in rule.writes):
            changed[key] = set(ids)
        elif reads := touched.intersection(ids):
            changed[key] = reads
    return changed


def _fresh_ids(run: _MapRun, index: _PassIndex, added: Sequence[_Record]) -> frozenset[str]:
    """The ids of the nodes the pass made that no file rule found and the pass did not know of."""
    made = {r.id for r in added if isinstance(r, FoundNode) and not r.attribute_only}
    return frozenset(made - run.known - index.unread)


def _unknown_key(node_id: str) -> tuple[str, str, str]:
    """The key of ``readers`` for the walks a ``prefixes`` step of which named the unknown id."""
    return "prefixes", "", node_id


def _reads_unread(rule: Rule) -> bool:
    """Whether a step of the rule stops at an id a map rule made: a ``prefixes`` step, at any
    depth."""
    return any(name == "prefixes" for name, _ in _steps_of(rule))


def _map_result(
    run: _MapRun,
    places: Mapping[str, set[tuple[str, int]]],
    rules: Sequence[Rule],
    made_ids: frozenset[str],
    ended: _Gave | None,
) -> tuple[
    list[FoundNode],
    list[FoundEdge],
    dict[tuple[str, str], int],
    list[MapPass],
    list[Skipped],
    list[ReadEarly],
    list[WithheldWalks],
]:
    """What ``run_map_rules`` returns once the passes are over."""
    rule_set, known, seed = run.rule_set, run.known, run.seed
    if run.watch is not None:
        run.watch.begin("the rows of the map rules", _ON_THE_MAP)
    # A seed this run did not make again exists only while the walk's own edge did.
    gone = seed - made_ids
    depends = {
        (file, line, name, _DEPENDS.format(to))
        for name, start, stopped, to in run.crossed
        if stopped and to in gone
        for file, line in places[start]
    }
    nodes = known | made_ids
    short = {name for name, _, miss in run.missed if miss not in known}
    asked = {spec.kind for rule in rules if rule.name in short for spec in rule.edges}
    joined = {
        (edge.kind, frozenset((edge.source, edge.target)))
        for found in (*run.ends, *run.made_edges)
        if found.kind in asked
        for edge in [_landed_end(found, nodes)]
    }
    unread = _unread(rules, rule_set, run.made_nodes, known, run.missed, places, joined)
    early: list[ReadEarly] = []
    if run.made_in:
        finished = _Finished(run.nodes, run.ends, run.made_nodes, run.made_edges, known)
        early, taken = _read_early(
            rules,
            rule_set,
            finished,
            run.held,
            seed | (made_ids - known),
            run.made_in,
            run.ran,
            ended,
        )
        run.made_edges = [edge for edge in run.made_edges if edge not in taken]
    if run.also_read_as:
        run.made_edges = [
            replace(edge, read_as=tuple(sorted({*edge.read_as, *run.also_read_as[edge]})))
            if edge in run.also_read_as
            else edge
            for edge in run.made_edges
        ]
    return (
        run.made_nodes,
        run.made_edges,
        run.fires,
        run.passes,
        sorted({*unread, *run.skips, *depends}),
        early,
        _walks_to_withheld(run.hits, run.fires, run.withheld or {}),
    )


def run_map_rules(
    rule_set: RuleSet,
    nodes: Sequence[FoundNode],
    edges: Sequence[FoundEdge],
    seed: frozenset[str] = frozenset(),
    withheld: Mapping[str, str] | None = None,
    watch: SlowWatch | None = None,
) -> tuple[
    list[FoundNode],
    list[FoundEdge],
    dict[tuple[str, str], int],
    list[MapPass],
    list[Skipped],
    list[ReadEarly],
    list[WithheldWalks],
]:
    """Run every supported map rule over what the file rules found, in passes, until a pass adds
    nothing; return the nodes and edges the map rules made, each map rule's fires, the passes,
    a skipped row for each rule that would start from, or follow a ``node`` step to, a node a
    map rule made with an id no file rule found, and for each attribute write whose target no rule
    found or has a type its declaration's ``on`` does not reach, and the rows ``_read_early``
    gives.

    A pass reads the map as it stood when the pass began, rules in load order and nodes in id
    order, so a rule reads what another made only in a later pass. The ids a map rule reads are
    fixed by the file rules: each node they found and each end of their edges, an end with
    candidate ids on the first a rule found. A rule matches such a node that a rule found of its
    ``node_type`` or a type below it; it reads an edge whose two ends are such ids, and never an end
    a map rule composed that is no such id. So the records the passes can make are finite and the
    last pass adds none.

    A fire is one matched node that each ``where`` pattern fits and from which no ``unless`` chain
    reaches a node, with one node its ``follow`` reaches, that makes a node or edge record no pass
    made before. A fire makes one record at each location of the matched node, only at those an
    edge its walk took from or to that node is written at when there are any, or, when a ``place``
    step placed its result, at each location of the edge that step walked. An ``unless`` chain
    reads the pass's map too, so an edge a later pass makes does not take back an earlier fire,
    but for an edge to an end no file rule found or named: no walk reads one, so it goes when the
    finished map refuses it.
    An ``unless_matched`` chain runs from the node ``follow`` reached, with its captures, and when
    it reaches a node that one result makes nothing. An ``edge_attribute`` step reads the values
    the file rules wrote on an edge, never a map rule's, so its values are finite too.

    A rule that marks its node ``resolution`` runs only in one last pass, after a pass of the
    others added nothing, and reads the map as it stood then: a mark is never taken back, so it
    must not be made before a pass that would resolve the place. One pass, not passes, because
    such rules may read each other's nodes where a file rule found the same id. A rule that emits
    only attributes runs in that pass too: no rule reads a node attribute, so nothing waits on it,
    and its ``unless`` chains see every edge the passes made.

    A walk stops at an id a map rule made that no file rule found, the ids in ``seed`` among them.
    When a ``prefixes`` walk without ``every`` passed over such an id, before the pass that made
    it, to a farther node, the passes run again with those ids in ``seed``. A seed id that run does
    not make again gives a skipped row at each place a walk stopped at it.

    ``withheld`` holds each id a withhold rule took out, with that rule as ``<pack>/<rule>``. For
    each rule that fired zero times and whose ``follow`` named such an id, which no rule found
    anywhere else, the last list holds the rule, the number of walks that named one, the first such
    id and the withhold rule that took it out; an id a rule the map rule's ``yields_to`` names took
    out counts for none.

    ``watch`` times each rule in each pass, on ``the map``.
    """
    rules, marking = _map_rules(rule_set)
    if not rules:
        return [], [], {}, [], [], [], []
    active, last = [rule for rule in rules if rule not in marking], False
    found = {node.id for node in nodes}
    ends = [_landed_end(edge, found) for edge in edges]
    known = found | {end for edge in ends for end in (edge.source, edge.target)}
    run = _MapRun(
        rule_set=rule_set,
        nodes=nodes,
        ends=ends,
        known=known,
        held=_edge_values_of(ends),
        seed=seed,
        withheld=withheld,
        watch=watch,
        changing=frozenset(spec.kind for rule in active for spec in rule.edges),
        makes=tuple(
            {f"{namespace_of(rule_set.types, r.node_type)}::" for r in rules if r.node_type}
        ),
        fires={(rule.pack, rule.name): 0 for rule in rules},
    )
    changed: dict[tuple[str, str], set[str]] | None = None
    index = _pass_index(run)
    while True:
        added = _map_pass(run, index, active, changed)
        if added and not last:
            changed = _changed_by(run, index, added)
            if changed is None:
                index = _pass_index(run)
            continue
        # A pass that added nothing read the finished map; the last pass read it too, but for what
        # it made itself.
        if marking and not last:
            active, last, changed = marking, True, None
            continue
        # The rows of a stopped or missed walk sit at the places the walk read.
        read = {r.id: set(index.places.get(r.id, ())) for r in added if isinstance(r, FoundNode)}
        places = {**index.places, **read}
        redo = _changed_by(run, index, added)
        ended = None if redo is None else (run.gave, redo)
        made_ids = frozenset(node.id for node in run.made_nodes)
        passed = {to for _, _, stopped, to in run.crossed if not stopped}
        late = (made_ids - known - seed) & passed
        if late:
            return run_map_rules(rule_set, nodes, edges, seed | late, withheld, watch)
        # The finished map is indexed anew below: let go of what only the passes read.
        del index
        run.readers.clear()
        return _map_result(run, places, rules, made_ids, ended)


def _withhold_node(
    rule: Rule,
    rule_set: RuleSet,
    node_id: str,
    known: set[str],
    out: dict[tuple[str, str, str], set[str]],
    held: _EdgeValues,
    at: set[tuple[str, int]],
    taken: set[tuple[str, str, int]],
    by: dict[str, str],
) -> int:
    """Run a withhold rule from one matched node, adding what it takes out to ``taken`` and the
    first taker of each id to ``by``; return the number of results that took out something new.
    """
    values = _captured(rule.where, node_id, dict(rule_set.values))
    if values is None or any(
        _follow(chain, node_id, dict(values), known, out, None, held) for chain in rule.unless
    ):
        return 0
    count = 0
    followed = _follow(rule.follow, node_id, values, known, out, None, held)
    for reached, captured, _ in followed:
        if any(
            _follow(chain, reached, dict(captured), known, out, None, held)
            for chain in rule.unless_matched
        ):
            continue
        named = node_id if rule.withholds == "this_node" else reached
        new = {(named, file, line) for file, line in at} - taken
        taken |= new
        if new:
            by.setdefault(named, f"{rule.pack}/{rule.name}")
        count += bool(new)
    return count


def withhold_found(
    rule_set: RuleSet,
    nodes: Sequence[FoundNode],
    edges: Sequence[FoundEdge],
    watch: SlowWatch | None = None,
) -> tuple[list[FoundNode], list[FoundEdge], dict[tuple[str, str], int], dict[str, str]]:
    """Run every supported map rule that withholds, once, over what the file rules found, before
    the passes; return the nodes and edges left, each such rule's fires, and each id taken out
    with the first rule, as ``<pack>/<rule>``, that took it out.

    A rule matches, follows and blocks as a map rule in a pass does, on the file rules' map. Each
    result names a node, the matched one or the one ``follow`` reached; at each location of the
    matched node, every node record of that id and every edge record with that node at an end is
    taken out. A fire is one result that names a node and location no fire named before. Every
    rule reads the map as the file rules made it, so no rule sees what another took out.
    ``watch`` times each rule, on ``the map``.
    """
    rules = [rule for rule in rule_set.rules if rule.supported and rule.withholds]
    if not rules:
        return list(nodes), list(edges), {}, {}
    found = {node.id for node in nodes}
    ends = [_landed_end(edge, found) for edge in edges]
    known = found | {end for edge in ends for end in (edge.source, edge.target)}
    places: dict[str, set[tuple[str, int]]] = {}
    by_type: dict[str, set[str]] = {}
    for node in nodes:
        places.setdefault(node.id, set()).add((node.file, node.line))
        by_type.setdefault(node.type, set()).add(node.id)
    out: dict[tuple[str, str, str], set[str]] = {}
    for edge in ends:
        out.setdefault(("edge", edge.kind, edge.source), set()).add(edge.target)
        out.setdefault(("incoming_edge", edge.kind, edge.target), set()).add(edge.source)
    held = _edge_values_of(ends)
    taken: set[tuple[str, str, int]] = set()
    by: dict[str, str] = {}
    fires: dict[tuple[str, str], int] = {}
    for rule in rules:
        if watch is not None:
            watch.begin(f"rule {rule.name} of rutter {rule.pack}", _ON_THE_MAP)
        count = 0
        allowed = (t for t in by_type if _allows(rule_set, t, (rule.matches_type,)))
        for node_id in sorted(set[str]().union(*(by_type[t] for t in allowed))):
            count += _withhold_node(
                rule, rule_set, node_id, known, out, held, places[node_id], taken, by
            )
        fires[(rule.pack, rule.name)] = count
    kept = [node for node in nodes if (node.id, node.file, node.line) not in taken]
    left = [
        edge
        for edge, landed in zip(edges, ends, strict=True)
        if (landed.source, edge.file, edge.fired_at or edge.line) not in taken
        and (landed.target, edge.file, edge.fired_at or edge.line) not in taken
    ]
    return kept, left, fires, by


#: Each character of a section but a line break.
_NOT_A_BREAK = re.compile(r"[^\n]")
#: What a step of the map rules runs on, in place of a file.
_ON_THE_MAP = "the map"
#: What a skipped row says of a fire that made nothing, and of a value a rule cannot read.
_EMITTED_NOTHING = "fired and emitted nothing"
_NO_HOLDER = (
    "this code is in no function, method or class the map holds, so an edge has nothing to start at"
)
_MISSING = "is missing"
_NOT_QUOTED = "is not quoted text"

_READ_ONLY = "this rule reads only what the files write, so it made nothing from it"
_DEPENDS = (
    "its nearest match {} is a node a map rule makes only when this rule's own edge exists, so "
    "the rule gives nothing here"
)


def _unread(
    rules: Sequence[Rule],
    rule_set: RuleSet,
    made: Sequence[FoundNode],
    known: set[str],
    missed: set[tuple[str, str, str]],
    places: Mapping[str, set[tuple[str, int]]],
    joined: Collection[tuple[str, frozenset[str]]],
) -> list[Skipped]:
    """A row for each rule whose ``node_type`` and ``where`` fit a node a map rule made with an id
    no file rule found, at that node's place, and for each ``node`` step that named such a node,
    at the place of the node the rule matched. No row where ``joined``, the kind and the two ends
    of each edge of those rules' kinds, holds one of the rule's kinds between those two nodes:
    another rule made the edge, so the map lacks nothing."""
    unread = {node.id: node for node in made if node.id not in known}
    why = "{} {}, which the rule {}/{} worked out from other rules' results; " + _READ_ONLY
    rows: set[Skipped] = set()
    for rule in rules:
        for node in unread.values():
            if (
                _allows(rule_set, node.type, (rule.matches_type,))
                and _captured(rule.where, node.id, dict(rule_set.values)) is not None
            ):
                rows.add(
                    (
                        node.file,
                        node.line,
                        rule.name,
                        why.format("starts from", node.id, node.pack, node.rule),
                    )
                )
    kinds = {rule.name: {spec.kind for spec in rule.edges} for rule in rules}
    for name, start, miss in missed:
        if miss in unread and not any(
            (kind, frozenset((start, miss))) in joined for kind in kinds[name]
        ):
            maker = unread[miss]
            rows.update(
                (file, line, name, why.format("follows to", miss, maker.pack, maker.rule))
                for file, line in places[start]
            )
    return sorted(rows)


_Record = FoundNode | FoundEdge
#: What each rule, by its pack and name, gave from each id on its last walk from it, and the ids
#: of each rule that may give something else on the finished map.
_Gave = tuple[
    Mapping[tuple[str, str], Mapping[str, Sequence[FoundNode | FoundEdge]]],
    Mapping[tuple[str, str], Set[str]],
]


class _Finished:
    """The map the passes ended on, as a map rule reads it: the types and places of each id a file
    rule found, and the edges whose two ends are such ids. ``without`` takes records out for one
    read and puts them back; a value stays while another record still holds it."""

    def __init__(
        self,
        nodes: Sequence[FoundNode],
        ends: Sequence[FoundEdge],
        made_nodes: Sequence[FoundNode],
        made_edges: Sequence[FoundEdge],
        known: set[str],
    ) -> None:
        self.known = known
        self.typed: dict[str, set[str]] = {}
        self.places: dict[str, set[tuple[str, int]]] = {}
        self.out: dict[tuple[str, str, str], set[str]] = {}
        self.walked: dict[tuple[str, str, str], set[tuple[str, int]]] = {}
        # How many records hold a value, unless that is one, or none; a record ``without`` takes
        # out twice counts below none until it is back.
        self._count: dict[tuple[str, Any, Any], int] = {}
        for node in (*nodes, *made_nodes):
            self._add(node, 1)
        self.found = set(self.typed)
        # The file rules' edges landed before the passes; a map rule's land as the passes read them.
        self.landed = {edge: _landed_end(edge, self.found) for edge in made_edges}
        for edge in (*ends, *made_edges):
            self._add(edge, 1)
        # The ids of each type, and of each matched type, as of the end; ``matched`` reads these
        # and is never called inside ``without``.
        self._by_type: dict[str, set[str]] = {}
        for node_id, types in self.typed.items():
            for name in types:
                self._by_type.setdefault(name, set()).add(node_id)
        self._matched: dict[str, list[str]] = {}

    def unwalked(self, record: _Record) -> bool:
        """Whether the record is an edge with an end no file rule found or named."""
        if isinstance(record, FoundNode):
            return False
        edge = self.landed.get(record, record)
        return edge.source not in self.known or edge.target not in self.known

    def _add(self, record: _Record, step: int) -> None:
        if isinstance(record, FoundNode):
            if record.id in self.known and not record.attribute_only:
                self._hold("type", self.typed, record.id, record.type, step)
                self._hold("place", self.places, record.id, (record.file, record.line), step)
            return
        edge = self.landed.get(record, record)
        if edge.source not in self.known or edge.target not in self.known:
            return
        self._hold("out", self.out, ("edge", edge.kind, edge.source), edge.target, step)
        self._hold("out", self.out, ("incoming_edge", edge.kind, edge.target), edge.source, step)
        walked = (edge.kind, edge.source, edge.target)
        self._hold("walked", self.walked, walked, (edge.file, edge.line), step)

    def _hold(self, tag: str, table: dict[Any, set[Any]], at: Any, value: Any, step: int) -> None:
        held, key = table.setdefault(at, set()), (tag, at, value)
        count = self._count.pop(key, int(value in held)) + step
        if count not in (0, 1):
            self._count[key] = count
        if count > 0:
            held.add(value)
        else:
            held.discard(value)

    @contextmanager
    def without(self, records: Sequence[_Record]) -> Iterator[None]:
        for record in records:
            self._add(record, -1)
        try:
            yield
        finally:
            for record in records:
                self._add(record, 1)

    def matched(self, rule: Rule, rule_set: RuleSet) -> list[str]:
        """The ids, in order, of a type the rule's ``node_type`` allows."""
        if rule.matches_type not in self._matched:
            allowed = (t for t in self._by_type if _allows(rule_set, t, (rule.matches_type,)))
            ids = set[str]().union(*(self._by_type[t] for t in allowed))
            self._matched[rule.matches_type] = sorted(ids)
        return self._matched[rule.matches_type]

    def fires(
        self,
        rule: Rule,
        rule_set: RuleSet,
        node_id: str,
        held: _EdgeValues,
        unread: frozenset[str],
        read: set[tuple[str, str, str]] | None = None,
    ) -> set[_Record]:
        """The records the rule makes from ``node_id`` on this map, as a pass makes them; ``read``
        gets each key of ``out`` a step looked up."""
        types = self.typed.get(node_id, ())
        if not any(_allows(rule_set, t, (rule.matches_type,)) for t in types):
            return set()
        values = _captured(rule.where, node_id, dict(rule_set.values))
        if values is None:
            return set()
        out = self.out if read is None else _Watched(self.out, read)
        more = (self.known, out, None, held, unread)
        if any(_follow(chain, node_id, dict(values), *more) for chain in rule.unless):
            return set()
        made: set[_Record] = set()
        for reached, captured, placed in _follow(rule.follow, node_id, values, *more):
            if any(_follow(chain, reached, dict(captured), *more) for chain in rule.unless_matched):
                continue
            for place in sorted(_placed_at(placed, node_id, self.places, self.walked, held)):
                made.update(
                    _made(rule, rule_set, node_id, reached, captured, place, self.typed, set())
                )
        return made

    def fact(self, record: _Record) -> str:
        """The record as a fact a person reads."""
        if isinstance(record, FoundEdge):
            edge = _landed_end(record, self.found)
            return f"edge {edge.kind} {edge.source} -> {edge.target}"
        if record.attribute_only:
            said = ", ".join(f"{name} {_text(value)}" for name, value, _ in record.attributes)
            return f"attribute {said} on {record.id}"
        return f"node {record.type} {record.id}"


def _made_index(
    made_in: Mapping[_Record, tuple[int, str]], finished: _Finished
) -> tuple[
    dict[tuple[str, str], dict[_Record, tuple[int, str]]],
    dict[Any, list[_Record]],
    dict[tuple[str, str], set[str]],
]:
    """Each rule's records with the pass that made them, each record by the key of ``out`` a walk
    looks it up under (a node by its id), and the edge kinds each rule made."""
    stated: dict[tuple[str, str], dict[_Record, tuple[int, str]]] = {}
    under: dict[Any, list[_Record]] = {}
    made_kinds: dict[tuple[str, str], set[str]] = {}
    for record, made in made_in.items():
        stated.setdefault((record.pack, record.rule), {})[record] = made
        if isinstance(record, FoundEdge):
            edge = _landed_end(record, finished.found)
            under.setdefault(("edge", edge.kind, edge.source), []).append(record)
            under.setdefault(("incoming_edge", edge.kind, edge.target), []).append(record)
            made_kinds.setdefault((record.pack, record.rule), set()).add(record.kind)
        elif not record.attribute_only:
            under.setdefault(record.id, []).append(record)
    return stated, under, made_kinds


def _answer_now(
    rule: Rule,
    rule_set: RuleSet,
    finished: _Finished,
    held: _EdgeValues,
    unread: frozenset[str],
    ended: _Gave | None,
) -> dict[_Record, str]:
    """The rule's answer on the finished map, each record with the first id, in order, it came
    from: what the walk from each id gave, by ``ended``, and one more walk from each id that may
    give something else there, from every id when ``ended`` is ``None``."""
    key = (rule.pack, rule.name)
    given = ended[0].get(key, {}) if ended else {}
    again = ended[1].get(key, frozenset()) if ended else None
    now: dict[_Record, str] = {}
    if not given and again is not None and not again:
        return now
    for node_id in finished.matched(rule, rule_set):
        records: Collection[_Record] = given.get(node_id, ())
        if again is None or node_id in again:
            records = finished.fires(rule, rule_set, node_id, held, unread)
        for record in records:
            now.setdefault(record, node_id)
    return now


def _differ(
    mine: Mapping[_Record, tuple[int, str]],
    now: Mapping[_Record, str],
    finished: _Finished,
    ran: Mapping[tuple[str, str], int],
    key: tuple[str, str],
) -> list[tuple[str, int, str, _Record, str, int, bool]]:
    """The records the rule made and would not make on the finished map, then those it would make
    there and did not make, as rows sorted by place, fact, which of the two, and the record as it
    is written out, which parts two records that state one fact at one place."""
    return sorted(
        [
            (r.file, r.line, finished.fact(r), r, mine[r][1], mine[r][0], True)
            for r in mine
            if r not in now
        ]
        + [
            (r.file, r.line, finished.fact(r), r, now[r], ran[key], False)
            for r in now
            if r not in mine
        ],
        key=lambda row: (*row[:3], row[6], repr(row[3])),
    )


def _other_makers(
    made_kinds: Mapping[tuple[str, str], set[str]], key: tuple[str, str], named: set[str]
) -> str:
    """The other rules that made edges of a kind in ``named``, as ``<pack>/<rule> made <kinds>
    edges``."""
    return ", ".join(
        f"{pack}/{name} made {', '.join(sorted(kinds & named))} edges"
        for (pack, name), kinds in sorted(made_kinds.items())
        if (pack, name) != key and kinds & named
    )


def _near(
    finished: _Finished,
    rule: Rule,
    rule_set: RuleSet,
    at: str,
    held: _EdgeValues,
    unread: frozenset[str],
    looks: bool,
) -> list[Any]:
    """``at`` with each key of ``out`` the rule looked up from it and each id those keys name,
    sorted; only ``at`` when ``looks`` is false."""
    read: set[tuple[str, str, str]] = set()
    if looks:
        finished.fires(rule, rule_set, at, held, unread, read)
    return sorted({at, *(looked[2] for looked in read), *read}, key=str)


def _own_decides(
    finished: _Finished,
    own: Sequence[_Record],
    rule: Rule,
    rule_set: RuleSet,
    at: str,
    held: _EdgeValues,
    unread: frozenset[str],
    record: _Record,
    in_map: bool,
) -> bool:
    """Whether the rule, with its own records ``own`` taken out, gives back its answer on
    ``record``."""
    with finished.without(own):
        return (record in finished.fires(rule, rule_set, at, held, unread)) is in_map


def _row_cause(
    near: Sequence[Any],
    under: Mapping[Any, Sequence[_Record]],
    made_in: Mapping[_Record, tuple[int, str]],
    since: int,
    key: tuple[str, str],
    in_map: bool,
    gives: Callable[[Sequence[_Record]], bool],
    searched: dict[tuple[bool, frozenset[Any]], tuple[str, set[tuple[str, str]]] | None],
    finished: _Finished,
    budget: list[int],
) -> tuple[tuple[str, set[tuple[str, str]]] | None, dict[Any, list[_Record]]]:
    """The row's cause, searched once for rows with the same keys, and the records under each
    near key that another rule made in pass ``since`` or later."""
    groups = {
        k: group
        for k in near
        if (
            group := [
                o for o in under.get(k, ()) if made_in[o][0] >= since and (o.pack, o.rule) != key
            ]
        )
    }
    shared = (in_map, frozenset(groups))
    if shared not in searched:
        searched[shared] = _cause(groups, gives, finished, made_in, budget)
    return searched[shared], groups


def _why(
    cause: tuple[str, set[tuple[str, str]]] | None,
    in_map: bool,
    since: int,
    ran: Mapping[tuple[str, str], int],
    last: int,
    groups: Mapping[Any, Sequence[_Record]],
    makers: str,
) -> str:
    """The words a row gives for the difference: its cause when one was found, else what the rule
    reads that other rules made."""
    if cause and in_map:
        why = f"this rule read the map at the start of pass {since}, before {cause[0]}"
    elif cause:
        why = f"this rule last read the map at the start of pass {since}, before {cause[0]}"
        why += "".join(
            f"; {pack}/{name} {_RUNS_LAST}"
            for pack, name in sorted(cause[1])
            if ran.get((pack, name)) == last > since
        )
    else:
        why = _DIFFERS if in_map else _GIVES
    if not cause and groups:
        why += f"; {_makers(groups.values())} that it reads"
    elif not cause and makers:
        why += f"; {makers} that it reads"
    return why


def _read_early(
    rules: Sequence[Rule],
    rule_set: RuleSet,
    finished: _Finished,
    held: _EdgeValues,
    unread: frozenset[str],
    made_in: Mapping[_Record, tuple[int, str]],
    ran: Mapping[tuple[str, str], int],
    ended: _Gave | None,
) -> tuple[list[ReadEarly], set[_Record]]:
    """Each map rule's answer on the finished map, compared with what it made; a row for each
    record it made that it would not make there, and for each it would make there that it did not
    make. ``ended`` holds each rule's answer as its last walks gave it, and the ids to walk from
    once more; every rule runs once more, changing nothing, when it is ``None``.

    An edge it would not make there, with an end no rule can walk to, is no row: no other answer
    rests on it, so it is in the set returned beside the rows, the edges to take back.

    A difference that the rule's own records decide is no row: a rule that refuses where its own
    edge already is, or that builds on its own edges. Only a record under a key of ``out`` the walk
    from the matched id looked up, or a node of an id it looked up from, can change the answer, so
    the search for a cause reads only those, made in the pass the rule read or later by another
    rule. It takes out each key's records together, one fire per key; inside the first key whose
    absence gives back the rule's answer, it tries single facts, at most ``_TRIES`` a row and
    ``_RULE_TRIES`` a rule. Rows of a rule with the same keys share one search, and only the first
    ``_ROWS`` rows of a rule are searched; the others name the map rules that make what its steps
    name.
    """
    stated, under, made_kinds = _made_index(made_in, finished)
    rows: list[ReadEarly] = []
    taken: set[_Record] = set()
    last = max(ran.values(), default=0)
    for rule in rules:
        key = (rule.pack, rule.name)
        mine = stated.get(key, {})
        now = _answer_now(rule, rule_set, finished, held, unread, ended)
        taken.update(r for r in mine if r not in now and finished.unwalked(r))
        differ = [d for d in _differ(mine, now, finished, ran, key) if d[3] not in taken]
        named = _kinds_named(rule)
        # Its own records can decide only when the rule reads what it makes, or makes nodes.
        reads_own = bool(rule.node_type) or bool(named & made_kinds.get(key, set()))
        makers = _other_makers(made_kinds, key, named)
        searched: dict[tuple[bool, frozenset[Any]], tuple[str, set[tuple[str, str]]] | None] = {}
        budget = [_RULE_TRIES]
        for done, (file, line, fact, record, at, since, in_map) in enumerate(differ):
            looks = reads_own or done < _ROWS
            near = _near(finished, rule, rule_set, at, held, unread, looks)
            own = [o for k in near for o in under.get(k, ()) if (o.pack, o.rule) == key]
            if (
                reads_own
                and own
                and _own_decides(finished, own, rule, rule_set, at, held, unread, record, in_map)
            ):
                continue
            cause: tuple[str, set[tuple[str, str]]] | None = None
            groups: dict[Any, list[_Record]] = {}
            if done < _ROWS:
                gives = partial(
                    _gives_back, finished, rule, rule_set, at, held, unread, record, in_map
                )
                cause, groups = _row_cause(
                    near, under, made_in, since, key, in_map, gives, searched, finished, budget
                )
            why = _why(cause, in_map, since, ran, last, groups, makers)
            rows.append((rule.pack, rule.name, file, line, fact, in_map, why))
    return sorted(rows), taken


def _steps_of(rule: Rule) -> Iterator[tuple[str, Any]]:
    """Each step of the rule, in ``follow`` and its ``unless`` chains, at any depth."""
    chains = [rule.follow, *rule.unless, *rule.unless_matched]
    while chains:
        for name, value in chains.pop():
            yield name, value
            if name == "first_ancestor":
                chains.extend(value[2])
            elif name in ("try", "not"):
                chains.append(value)


def _kinds_named(rule: Rule) -> set[str]:
    """The edge kinds the rule's steps walk."""
    named: set[str] = set()
    for name, value in _steps_of(rule):
        if name in ("edge", "incoming_edge"):
            named.add(value)
        elif name == "ancestors":
            named.update(value)
        elif name == "first_ancestor":
            named.update(value[0])
    return named


#: The most rows of one rule the cause search reads.
_ROWS = 16
#: The most single facts the cause search tries for one row, and for one rule.
_TRIES = 8
_RULE_TRIES = 64


def _cause(
    groups: Mapping[Any, Sequence[_Record]],
    gives: Callable[[Sequence[_Record]], bool],
    finished: _Finished,
    made_in: Mapping[_Record, tuple[int, str]],
    budget: list[int],
) -> tuple[str, set[tuple[str, str]]] | None:
    """The fact, else the records under one key, whose absence gives back the rule's answer, as
    the words that name it and the pass it was made in, with the rules that made it; ``None`` when
    no key's records do. Records of one rule and one pass that state one fact, as an edge made at
    two places, are taken out together: neither is picked over the other. ``budget`` holds the
    tries of one fact the rule has left."""
    for _, group in sorted(groups.items(), key=lambda item: str(item[0])):
        if not gives(group):
            continue
        stated: dict[tuple[int, str, str, str], list[_Record]] = {}
        for o in group:
            stated.setdefault((made_in[o][0], o.pack, o.rule, finished.fact(o)), []).append(o)
        for made, pack, name, fact in sorted(stated)[: min(_TRIES, budget[0])]:
            budget[0] -= 1
            if gives(stated[(made, pack, name, fact)]):
                return f"{pack}/{name} made {fact} in pass {made}", {(pack, name)}
        made = min(made_in[o][0] for o in group)
        return f"{_makers([group])} in pass {made}", {(o.pack, o.rule) for o in group}
    return None


def _makers(groups: Iterable[Sequence[_Record]]) -> str:
    """The rules that made the records, and what they made, as ``<pack>/<rule> made <what>``."""
    made: dict[str, set[str]] = {}
    for group in groups:
        for o in group:
            what = f"{o.kind} edges" if isinstance(o, FoundEdge) else f"{o.type} nodes"
            made.setdefault(f"{o.pack}/{o.rule}", set()).add(what)
    return ", ".join(f"{name} made {', '.join(sorted(w))}" for name, w in sorted(made.items()))


_DIFFERS = "the rule does not give this on the finished map"
_RUNS_LAST = (
    "runs in the last pass, after every other map rule, as each rule that emits only attributes "
    "or a run-time mark does"
)
_GIVES = "the rule gives this on the finished map"


class _Watched(Mapping[tuple[str, str, str], set[str]]):
    """``out`` as a walk reads it, each key looked up, of a kind in ``kinds`` when given, added to
    ``read``."""

    def __init__(
        self,
        out: Mapping[tuple[str, str, str], set[str]],
        read: set[Any],
        kinds: frozenset[str] | None = None,
    ) -> None:
        self._out, self._read, self._kinds = out, read, kinds

    def get(self, key: tuple[str, str, str], default: Any = None) -> Any:
        if self._kinds is None or key[1] in self._kinds:
            self._read.add(key)
        return self._out.get(key, default)

    def unknown(self, node_id: str) -> None:
        """Note the unknown id a ``prefixes`` step named, for a pass, which gives the kinds."""
        if self._kinds is not None:
            self._read.add(_unknown_key(node_id))

    def __getitem__(self, key: tuple[str, str, str]) -> set[str]:
        self._read.add(key)
        return self._out[key]

    def __iter__(self) -> Iterator[tuple[str, str, str]]:
        return iter(self._out)

    def __len__(self) -> int:
        return len(self._out)


def _gives_back(
    finished: _Finished,
    rule: Rule,
    rule_set: RuleSet,
    at: str,
    held: _EdgeValues,
    unread: frozenset[str],
    record: _Record,
    in_map: bool,
    others: Sequence[_Record],
) -> bool:
    """Whether the rule, from ``at``, on the finished map without ``others``, gives ``record`` when
    the map holds it, and does not when the map does not."""
    with finished.without(others):
        return (record in finished.fires(rule, rule_set, at, held, unread)) is in_map


def _walks_to_withheld(
    hits: set[tuple[str, str, str, str]],
    fires: Mapping[tuple[str, str], int],
    withheld: Mapping[str, str],
) -> list[WithheldWalks]:
    """For each rule that fired zero times, the walks of its ``follow`` that named an id a withhold
    rule took out: their number, the first id, and the rule that took it out."""
    walks: dict[tuple[str, str], list[str]] = {}
    for pack, name, _, miss in hits:
        if not fires.get((pack, name)):
            walks.setdefault((pack, name), []).append(miss)
    return [
        (pack, name, len(ids), min(ids), withheld[min(ids)])
        for (pack, name), ids in sorted(walks.items())
    ]


def _landed_end(edge: FoundEdge, found: Collection[str]) -> FoundEdge:
    """The edge with its composed end on the first candidate id a rule found, else the one at
    ``miss_at``."""
    if not edge.candidates:
        return edge
    chosen = next((c for c in edge.candidates if c in found), edge.candidates[edge.miss_at])
    return replace(edge, source=chosen) if edge.source_type else replace(edge, target=chosen)


def _captured(
    where: Sequence[Condition], node_id: str, values: dict[str, str]
) -> dict[str, str] | None:
    """The values with the named captures of each ``id_matches`` pattern searched in the id;
    ``None`` when one does not fit, or when an ``in_table`` or ``not_in_table`` condition fails on
    the id or on one of those captures."""
    groups: dict[str, str] = {}
    for condition in where:
        if isinstance(condition, IdMatches):
            found = condition.pattern.search(node_id)
            if found is None:
                return None
            groups.update({k: v for k, v in found.groupdict().items() if v is not None})
    if not _in_tables(where, node_id, groups):
        return None
    values.update(groups)
    return values


def _in_tables(where: Sequence[Condition], name: str | None, groups: Mapping[str, str]) -> bool:
    """Whether each ``in_table`` condition of ``where`` with no fill finds its capture among
    ``groups``, or ``name`` when it names none, among its keys, and each such ``not_in_table``
    condition does not."""
    return all(
        ((groups.get(c.capture) if c.capture else name) in c.keys) is not c.negate
        for c in where
        if isinstance(c, InTable) and not c.fill
    )


def _fills_in_tables(where: Sequence[Condition], fills: Mapping[str, str]) -> bool:
    """Whether each ``in_table`` condition of ``where`` with a fill finds that fill's value among
    ``fills``, or the capture its pattern takes in that value, among its keys, and each such
    ``not_in_table`` condition does not."""
    for c in where:
        if not isinstance(c, InTable) or not c.fill:
            continue
        text = fills.get(c.fill)
        if text is not None and c.pattern is not None:
            found = c.pattern.search(text)
            text = None if found is None else found.group(c.capture)
        if (text in c.keys) is c.negate:
            return False
    return True


class _EdgeValues(dict[tuple[str, str, str], list[tuple[tuple[str, int], dict[str, str]]]]):
    """The sites of each edge a file rule gives an attribute, by the edge's kind, from and to: the
    place and the text of each attribute written there. ``made`` holds the same for the edges map
    rules make. Only the order of a ``first_ancestor`` step reads it, which takes no text from it:
    an ``edge_attribute`` step that did could feed a value back to the rule that wrote it."""

    def __init__(self) -> None:
        super().__init__()
        self.made: dict[tuple[str, str, str], list[dict[str, str]]] = {}


def _attribute_texts(edge: FoundEdge) -> dict[str, str]:
    return {n: text for n, value in edge.attributes if (text := _text(value)) is not None}


#: The edge a step walked, by kind, from and to, with the name and text of each attribute an
#: ``edge_attribute`` step read on it, which leave only the sites that write them all; an attribute
#: read as ``None`` leaves those that do not write it.
_Walked = tuple[str, str, str, tuple[tuple[str, str | None], ...]]
#: What a walk knows of where its result was written: the edge its last ``place`` step named, or
#: ``None``, and each edge an ``edge`` or ``incoming_edge`` step walked, in order.
_Placed = tuple[_Walked | None, tuple[_Walked, ...]]
_NOWHERE: _Placed = (None, ())


def _edge_values_of(edges: Sequence[FoundEdge]) -> _EdgeValues:
    """The attributes each site of the edges writes, by the edge's kind, from and to; a value with
    no text is left out, and so is an edge no site gives an attribute."""
    found = _EdgeValues()
    found.update({(e.kind, e.source, e.target): [] for e in edges if e.attributes})
    for edge in edges:
        sites = found.get((edge.kind, edge.source, edge.target))
        if sites is not None:
            sites.append(((edge.file, edge.line), _attribute_texts(edge)))
    return found


def _sites(
    held: _EdgeValues | None, walked: _Walked
) -> list[tuple[tuple[str, int], dict[str, str]]]:
    """The sites of the walked edge that write every attribute read on it so far."""
    kind, source, target, read = walked
    return [
        site
        for site in (held.get((kind, source, target), ()) if held is not None else ())
        if all(site[1].get(name) == text for name, text in read)
    ]


def _placed_at(
    placed: _Placed,
    node_id: str,
    places: Mapping[str, set[tuple[str, int]]],
    walked: Mapping[tuple[str, str, str], set[tuple[str, int]]],
    held: _EdgeValues,
) -> set[tuple[str, int]]:
    """The places a fire on ``node_id`` sits at. With a ``place`` step: those of the edge it named.
    Else those of the node; when an edge the walk took from or to the node is written at some of
    them, only those, since the node's other places say nothing of that edge. Edges written at no
    place in common narrow the places to all of theirs."""

    def written(edge: _Walked) -> set[tuple[str, int]]:
        # An edge whose attributes were read holds only at the sites that write them.
        return {at for at, _ in _sites(held, edge)} if edge[3] else walked.get(edge[:3], set())

    named, path = placed
    if named is not None:
        return written(named)
    own = places.get(node_id, set())
    if len(own) < 2:
        return own
    sites = [at for edge in path if node_id in edge[1:3] and (at := written(edge) & own)]
    if not sites:
        return own
    return set.intersection(*sites) or set.union(*sites)


def _read_on(placed: _Placed, walked: _Walked, kept: _Walked) -> _Placed:
    """``placed`` with ``kept``, the edge ``walked`` and the attributes read on it, in its place."""
    named, path = placed
    return kept if named == walked else named, tuple(kept if e == walked else e for e in path)


_Reached = list[tuple[str, dict[str, str], _Placed]]
_More = tuple[
    set[str],
    Mapping[tuple[str, str, str], set[str]],
    set[str] | None,
    _EdgeValues | None,
    frozenset[str],
    set[tuple[bool, str]] | None,
]


def _fitting(
    ids: Collection[str], rest: Sequence[tuple[str, Any]], values: Mapping[str, str]
) -> Collection[str]:
    """The ids the next step can go on from: when it is an ``id_matches`` step, those its pattern
    fits."""
    if not ids or not rest or rest[0][0] != "id_matches":
        return ids
    expression, pattern = rest[0][1]
    filled = filled_pattern(expression, values) if value_names(expression) else pattern
    return [] if filled is None else [i for i in ids if filled.search(i)]


def _follow_edges(
    name: str,
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after an ``edge`` or ``incoming_edge`` step reach from each id it reaches
    from ``at``, with the edge it walked. An ``id_matches`` step right after it runs here, its
    pattern filled and searched once, since one name may lead to a thousand ids."""
    ids = more[1].get((name, value, at))
    if not ids:
        return []
    named, path = placed
    reached: _Reached = []
    if rest and rest[0][0] == "id_matches":
        expression, pattern = rest[0][1]
        filled = filled_pattern(expression, values) if value_names(expression) else pattern
        if filled is None:
            return []
        fits = [(to, found) for to in ids if (found := filled.search(to)) is not None]
        for to, found in sorted(fits, key=lambda fit: fit[0]):
            walked: _Walked = (value, at, to, ()) if name == "edge" else (value, to, at, ())
            got = _with_captures(values, found)
            reached.extend(_follow(rest[1:], to, got, *more, None, (named, (*path, walked))))
        return reached
    for to in sorted(ids):
        walked = (value, at, to, ()) if name == "edge" else (value, to, at, ())
        reached.extend(_follow(rest, to, values, *more, walked, (named, (*path, walked))))
    return reached


def _follow_edge_attribute(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    walked: _Walked | None,
    placed: _Placed,
) -> _Reached:
    """What the steps after an ``edge_attribute`` step reach from ``at`` for each text a site of the
    edge ``walked`` writes for that attribute; nothing when no edge was walked. The sites that
    write it are the ones left to a later step, and to a ``place`` step before this one."""
    if walked is None:
        return []
    reached = []
    for text in sorted({texts[value] for _, texts in _sites(more[3], walked) if value in texts}):
        kept = (*walked[:3], (*walked[3], (value, text)))
        got = {**values, value: text}
        reached.extend(_follow(rest, at, got, *more, kept, _read_on(placed, walked, kept)))
    return reached


def _follow_in_table(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after an ``in_table`` step reach from ``at``; nothing when its capture's
    value is not a key of its table."""
    capture, under, table = value
    key = values.get(capture)
    if key not in table:
        return []
    got = {**values, under: table[key]} if under else values
    return _follow(rest, at, got, *more, None, placed)


def _prefix_stops(
    to: str,
    every: bool,
    misses: set[str] | None,
    unread: frozenset[str],
    crossed: set[tuple[bool, str]] | None,
    over: list[str],
) -> bool:
    """Whether a ``prefixes`` step stops at the unknown id ``to``, a node a map rule made that it
    cannot read; else ``to`` joins ``over`` unless the step runs from every node."""
    if misses is not None:
        misses.add(to)
    # A node a map rule made is nearer, but this walk cannot read it, as a node step.
    if to in unread and not every:
        if crossed is not None:
            crossed.add((True, to))
        return True
    if not every:
        over.append(to)
    return False


def _passed_over(
    found: _Reached, crossed: set[tuple[bool, str]] | None, over: list[str]
) -> _Reached:
    """The result of the nearest known node, after ``crossed`` gets each unknown id passed over
    on the way to it when that result is not empty."""
    if found and crossed is not None:
        crossed.update((False, passed) for passed in over)
    return found


def _follow_prefixes(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after a ``prefixes`` step reach from the node of each prefix of its
    filled value, longest first: the first known node's only, or each one's with ``every``."""
    known, out, misses, _, unread, crossed = more
    of, on, under, template, every, join, left, each_part = value
    text = _fill(of, values)
    parts = text.split(on) if text else []
    reached = []
    over: list[str] = []
    for size in range(len(parts), 0, -1):
        prefix = join.join(parts[:size])
        if not prefix:
            continue
        got = {**values, under: prefix}
        if left:
            got[left] = join.join([each_part] * (len(parts) - size))
        to = _fill(template, got)
        if to is None:
            break
        if to not in known:
            if isinstance(out, _Watched) and not every:
                out.unknown(to)
            if _prefix_stops(to, every, misses, unread, crossed, over):
                break
            continue
        found = _follow(rest, to, got, *more, None, placed)
        if not every:
            return _passed_over(found, crossed, over)
        reached.extend(found)
    return reached


def _follow_node(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after a ``node`` step reach from the id it names; nothing when that id is
    not known, which ``misses`` then gets."""
    known, out, misses, held, unread, crossed = more
    to = _fill(value, values)
    if to is None:
        return []
    if to not in known:
        if misses is not None:
            misses.add(to)
        return []
    return _follow(rest, to, values, known, out, misses, held, unread, crossed, None, placed)


def _follow_id_matches(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after an ``id_matches`` step reach from ``at`` with its captures; nothing
    when its pattern does not fit the id."""
    captured = _id_captures(value, at, values)
    return [] if captured is None else _follow(rest, at, captured, *more, None, placed)


def _id_captures(value: Any, at: str, values: dict[str, str]) -> dict[str, str] | None:
    """The values with the captures an ``id_matches`` step's pattern takes in the id; ``None`` when
    it does not fit."""
    expression, pattern = value
    filled = filled_pattern(expression, values) if value_names(expression) else pattern
    found = None if filled is None else filled.search(at)
    return None if found is None else _with_captures(values, found)


def _with_captures(values: dict[str, str], found: re.Match[str]) -> dict[str, str]:
    """The values with each named capture that took part in the match."""
    if not found.re.groupindex:
        return values
    return {**values, **{k: v for k, v in found.groupdict().items() if v is not None}}


def _follow_ancestors(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after an ``ancestors`` step reach from ``at``, else from the nearest ids its
    kinds reach, breadth first, that give any."""
    out = more[1]
    level, seen = [at], {at}
    while level:
        reached = [r for here in level for r in _follow(rest, here, values, *more, None, placed)]
        if reached:
            return reached
        level = sorted(
            {t for h in level for k in value for t in out.get(("edge", k, h), ())} - seen
        )
        seen.update(level)
    return []


def _merged(
    lines: list[tuple[list[str], bool]], written: list[str]
) -> tuple[list[str], bool] | None:
    """The C3 merge of the lists, the last the bases as ``written``: each step takes the first head
    no other list holds further on. A list is whole, or known only so far: then the merge stops
    where what is not known may come next, and is not whole itself. ``None`` when no head is
    free."""
    merged: list[str] = []
    while lines := [(line, whole) for line, whole in lines if line or not whole]:
        later = {i for line, _ in lines for i in line[1:]}
        heads = (line[0] if line else "" for line, _ in lines if not later.intersection(line[:1]))
        head = next(heads, None)
        if head is None:
            return None
        # Only the base written next is known to come before all that a list leaves out.
        sure = head in written[:1] or all(whole for _, whole in lines)
        if not head or not sure:
            return merged, False
        merged.append(head)
        written = written[1:] if written[:1] == [head] else written
        lines = [(line[1:] if line[:1] == [head] else line, whole) for line, whole in lines]
    return merged, True


def _in_order(
    at: str, kinds: Sequence[str], order: str, more: _More, below: tuple[str, ...] = ()
) -> tuple[list[str], bool] | None:
    """``at`` and its ancestors as the C3 merge orders them, the bases of each taken by the number
    their edge holds under ``order``, and whether that is all of them: the order is known up to a
    base with no number or the number of another. ``None`` when a node is its own ancestor or the
    merge finds no order."""
    if at in below:
        return None
    held = more[3]
    bases = {to: kind for kind in kinds for to in more[1].get(("edge", kind, at), ())}
    if not bases:
        return [at], True
    numbered = []
    for to, kind in bases.items():
        sites = [texts for _, texts in _sites(held, (kind, at, to, ()))]
        sites += held.made.get((kind, at, to), []) if held is not None else []
        numbers = [int(texts[order]) for texts in sites if texts.get(order, "").isdecimal()]
        if not numbers and len(bases) > 1:
            return [at], False
        numbered.append((min(numbers, default=0), to))
    numbered.sort()
    twice = next((n for (n, _), (m, _) in pairwise(numbered) if n == m), None)
    written = [to for number, to in numbered if twice is None or number < twice]
    lines = [_in_order(to, kinds, order, more, (*below, at)) for to in written]
    if any(line is None for line in lines):
        return None
    merged = _merged([*(line for line in lines if line), (written, twice is None)], written)
    return None if merged is None else ([at, *merged[0]], merged[1])


def _follow_first_ancestor(
    value: Any,
    rest: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    more: _More,
    placed: _Placed,
) -> _Reached:
    """What the steps after a ``first_ancestor`` step reach from the first ancestor, in order, that
    one of its ``until`` chains reaches an id from."""
    kinds, order, until = value
    # The node itself comes first whatever its bases are, so its bases are ordered only after it.
    if any(_reaches(steps, at, values, more) for steps in until):
        return _follow(rest, at, values, *more, None, placed)
    for here in (_in_order(at, kinds, order, more) or ([at], False))[0][1:]:
        if any(_reaches(steps, here, values, more) for steps in until):
            return _follow(rest, here, values, *more, None, placed)
    return []


def _follow(
    steps: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    known: set[str],
    out: Mapping[tuple[str, str, str], set[str]],
    misses: set[str] | None = None,
    held: _EdgeValues | None = None,
    unread: frozenset[str] = frozenset(),
    crossed: set[tuple[bool, str]] | None = None,
    walked: _Walked | None = None,
    placed: _Placed = _NOWHERE,
) -> _Reached:
    """Each id the steps reach from the id ``at``, in order, with the values its ``id_matches``
    steps captured and what the walk knows of the result's place. ``out``
    holds the ids an ``edge`` or ``incoming_edge`` step of a kind reaches from an id. An
    ``ancestors`` step runs the steps after it from ``at``, else from the nearest ids its kinds
    reach, breadth first, that give any. A ``first_ancestor`` step runs them from one ancestor only
    (``_follow_first_ancestor``). A ``try`` step runs its steps and the steps after it from
    ``at``, else the steps after it from ``at`` with the values and place it had; an
    ``edge_attribute`` that is its first step reads the edge the step before it walked, and the
    steps after the ``try`` also run once for the sites that do not write that attribute. A ``not``
    step reaches nothing when its own steps reach an id from ``at``, so an ``ancestors`` step
    before it moves on, and else runs the steps after it from ``at``; its captures stay inside it.
    An ``id_matches`` step fills each ``{name}`` with that value as literal text. An
    ``edge_attribute`` step runs the steps after it once for each text a site in ``held`` gives
    that attribute on the edge ``walked``, the one the step before walked, with that text under the
    attribute's name, and leaves only the sites that write it; a ``place`` step places the result
    at the sites left. Both pass that edge on, so either may follow the other.
    An ``in_table`` step stays at ``at`` when the value of its capture is a key of its table, with
    the table's value for that key under its own name when it gives one, and reaches nothing
    otherwise. A ``prefixes`` step cuts its
    filled value at its separator and, longest prefix first, runs the steps after it from the
    first node its template names that is known, with that prefix, its parts joined by its join
    text, under its name; a nearer such node blocks a farther one even when the steps after it
    reach nothing, and so does a nearer node a map rule made, ``unread``, from which it reaches
    nothing. ``crossed`` gets ``(True, id)`` for each such node it stops at, and ``(False, id)``
    for each unknown id it passed over on the way to a farther node that gave a result. With
    ``every`` it runs them from each known node. An empty prefix is never tried.
    Its ``rest`` name holds the parts a prefix leaves off, each written as one fixed text.
    ``misses`` collects each id a ``node`` or ``prefixes`` step names that is not known."""
    if not steps:
        return [(at, values, placed)]
    (name, value), rest = steps[0], steps[1:]
    more = (known, out, misses, held, unread, crossed)
    if name == "id_matches":
        return _follow_id_matches(value, rest, at, values, more, placed)
    if name in ("edge", "incoming_edge"):
        return _follow_edges(name, value, rest, at, values, more, placed)
    if name == "node":
        return _follow_node(value, rest, values, more, placed)
    if name == "try":
        tried = _follow((*value, *rest), at, values, *more, walked, placed)
        if tried and walked and value[0][0] == "edge_attribute":
            lacking = (*walked[:3], (*walked[3], (value[0][1], None)))
            if _sites(held, lacking):
                left = _read_on(placed, walked, lacking)
                return [*tried, *_follow(rest, at, values, *more, None, left)]
        return tried or _follow(rest, at, values, *more, None, placed)
    if name == "not":
        if _reaches(value, at, values, (known, out, None, held, unread, crossed)):
            return []
        return _follow(rest, at, values, *more, None, placed)
    if name == "place":
        return _follow(rest, at, values, *more, walked, (walked, placed[1]))
    if name == "edge_attribute":
        return _follow_edge_attribute(value, rest, at, values, more, walked, placed)
    if name == "in_table":
        return _follow_in_table(value, rest, at, values, more, placed)
    if name == "prefixes":
        return _follow_prefixes(value, rest, values, more, placed)
    if name == "first_ancestor":
        return _follow_first_ancestor(value, rest, at, values, more, placed)
    return _follow_ancestors(value, rest, at, values, more, placed)


def _reaches(
    steps: Sequence[tuple[str, Any]], at: str, values: dict[str, str], more: _More
) -> bool:
    """Whether the steps reach any id from ``at``. Leading edge and ``id_matches`` steps stop at
    the first one that does: a function that binds one name a thousand times is walked once."""
    if not steps:
        return True
    (name, value), rest = steps[0], steps[1:]
    # An edge_attribute or place step reads the edge walked, and a prefixes step fills crossed.
    plain = all(n in ("edge", "incoming_edge", "id_matches", "node") for n, _ in steps)
    if not plain or name == "node":
        return bool(_follow(steps, at, values, *more))
    if name == "id_matches":
        captured = _id_captures(value, at, values)
        return captured is not None and _reaches(rest, at, captured, more)
    ids = _fitting(more[1].get((name, value, at), ()), rest, values)
    return any(_reaches(rest, to, values, more) for to in ids)


def _table_typed(rule: Rule, spec: EdgeSpec, values: Mapping[str, str]) -> str:
    """The end type the edge spec fills from a table value, or a refusal as an engine fault when
    the value is no checked row of that table."""
    # The pack check has checked every row of that table, and the load bound the value outside
    # any try with no later step taking its name.
    typed_as = _fill(spec.to_type, values)
    rows = {
        row
        for name, value in rule.follow
        if name == "in_table" and f"{{{value[1]}}}" == spec.to_type
        for row in value[2].values()
    }
    if typed_as is None or typed_as not in rows:
        raise RuntimeError(
            f"engine fault: the rule {rule.pack}/{rule.name} reached the end type "
            f"{typed_as}, which is no checked row of its table"
        )
    return typed_as


def _attribute_write(
    rule: Rule,
    rule_set: RuleSet,
    name: str,
    template: str,
    at: str,
    values: Mapping[str, str],
    place: tuple[str, int],
    typed: Mapping[str, set[str]],
    skips: set[Skipped],
) -> FoundNode | None:
    """The attribute write one ``writes`` entry makes on ``at``, or ``None`` when its template names
    an absent capture or when ``at`` has no type the attribute's ``on`` allows, which goes to
    ``skips``."""
    file, line = place
    value = _fill(template, values)
    if value is None:
        return None
    allowed = sorted(
        t for t in typed.get(at, ()) if _allows(rule_set, t, rule_set.attributes[name].on)
    )
    if not allowed:
        why = (
            f"is a {', '.join(sorted(typed[at]))}, which the attribute's on does not list"
            if at in typed
            else "is no node a rule found"
        )
        skips.add((file, line, rule.name, f"attribute {name}: {at} {why}"))
        return None
    return FoundNode(
        at,
        allowed[0],
        file,
        line,
        rule.pack,
        rule.name,
        rule.confidence,
        ((name, value, line),),
        attribute_only=True,
    )


def _made(
    rule: Rule,
    rule_set: RuleSet,
    this: str,
    reached: str,
    values: Mapping[str, str],
    place: tuple[str, int],
    typed: Mapping[str, set[str]],
    skips: set[Skipped],
) -> list[FoundNode | FoundEdge]:
    """The node, or the edges and attribute writes, one fire of a map rule makes, at ``place``:
    ``this`` is the id it matched and ``reached`` the id its follow reached. A template naming an
    absent capture makes nothing. ``typed`` holds the types rules found for each id; a write whose
    target has none, or none at or below a type its declaration's ``on`` lists, goes to ``skips``
    instead."""
    file, line = place
    if rule.node_type:
        filled = _fill(rule.id_template, values)
        if filled is None:
            return []
        node_id = f"{namespace_of(rule_set.types, rule.node_type)}::{filled}"
        marks = _read_attributes(rule.templates, values, line)
        return [
            FoundNode(
                node_id, rule.node_type, file, line, rule.pack, rule.name, rule.confidence, marks
            )
        ]
    ends = {"this_node": this, "matched_node": reached}
    made: list[FoundNode | FoundEdge] = []
    words = {word for value in values.values() for word in last_words(value)}
    for spec in rule.edges:
        written = _filled(spec.attributes, values)
        if spec.template is None:
            source, target = ends[spec.start], ends[spec.finish]
            made.append(
                FoundEdge(
                    spec.kind,
                    source,
                    target,
                    file,
                    line,
                    rule.pack,
                    rule.name,
                    rule.confidence,
                    attributes=written,
                )
            )
            continue
        if spec.to_type.startswith("{"):
            typed_as = _table_typed(rule, spec, values)
            spec = replace(spec, to_type=typed_as, types=(typed_as,))
        composed = _fill(spec.template, values)
        if composed is not None:
            whole = ends[spec.start or spec.finish]
            ends_at = [(composed, line)]
            made.extend(_edges(rule, rule_set, spec, file, "", ends_at, None, written, whole))
    for name, template, target in rule.writes:
        write = _attribute_write(
            rule, rule_set, name, template, ends[target], values, place, typed, skips
        )
        if write is not None:
            made.append(write)
    return [_read_as(record, words) for record in made]


_LAST_WORDS = re.compile(r"(?:(\w+)\W+)?(\w+)$")


def last_words(name: str) -> tuple[str, ...]:
    """The name's last word, and the last two as ``a.b`` whatever stands between them."""
    found = _LAST_WORDS.search(name)
    if found is None:
        return ()
    return (found[2],) if found[1] is None else (found[2], f"{found[1]}.{found[2]}")


def _read_as(record: FoundNode | FoundEdge, words: Set[str]) -> FoundNode | FoundEdge:
    """The record, an edge with those of the ``words`` its two ends do not end in."""
    if isinstance(record, FoundNode):
        return record
    own = {word for end in (record.source, record.target) for word in last_words(end)}
    return replace(record, read_as=tuple(sorted(words - own)))


@dataclass(frozen=True, slots=True)
class _TextReading:
    """What every fire of one text rule on one file shares: the rule, the loaded rules, the file,
    its type's settings, the rule's pack's tables, and the names bound in the file."""

    rule: Rule
    rule_set: RuleSet
    file: str
    info: FileInfo
    tables: Mapping[str, Mapping[str, str]]
    names: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class _TextFire:
    """One fire of a text rule: its line, the line of each capture, its values, those of them
    that are not empty, and the match's captures."""

    line: int
    lines: Mapping[str, int]
    values: dict[str, str]
    present: Mapping[str, str]
    captures: Mapping[str, str | None]


def _text_values(
    rule: Rule,
    spans: Mapping[str, list[Span]],
    start: int,
    values: dict[str, str],
    captures: Mapping[str, str | None],
) -> None:
    """Add each value the rule declares to ``values``, in order: the spans that enclose the
    match at ``start``, or what ``_value`` makes."""
    for value in rule.values:
        if value.enclosing is not None:
            held = _held(spans, value.enclosing, start, value.excluding_own)
            joined = value.join.join(held)
            values[value.name] = _reshape(joined, value.normalize, value.case, values)
            continue
        made = _value(value, values, captures)
        if made is not None:
            values[value.name] = made


def _text_bindings(
    rule: Rule, fire: _TextFire, start: int, bound: list[tuple[int, str, str]]
) -> int:
    """Append each name the rule binds at the match to ``bound``; how many it bound."""
    count = 0
    for name_template, target_template in rule.bindings:
        name = _fill(name_template, fire.present, fire.captures)
        target = _fill(target_template, fire.present, fire.captures)
        if name and target:
            bound.append((start, name, target))
            count += 1
    return count


def _text_id(reading: _TextReading, fire: _TextFire, skipped: list[Skipped]) -> str | None:
    """The id of one fire, resolved; when it has none, its empty captures are listed in
    ``skipped``."""
    rule, values, captures = reading.rule, fire.values, fire.captures
    node_id: str | None
    if rule.id_capture:
        node_id = values.get(rule.id_capture)
        empty = [f"capture {rule.id_capture}"] if captures.get(rule.id_capture) == "" else []
        empty = empty if node_id == "" else []
    else:
        node_id = _fill(rule.id_template, fire.present, captures)
        # Only the match's own empty capture is a row: an empty value is a filter.
        named = set(PLACEHOLDER.findall(rule.id_template or ""))
        empty = sorted(n for n in named if captures.get(n) == "" == values.get(n))
        empty = empty if node_id is None else []
    if node_id and rule.id_resolve:
        node_id = resolve_name(
            node_id,
            rule.id_resolve,
            rule.id_separator,
            reading.names,
            fire.present,
            tables=reading.tables,
        )
    if not node_id and empty:
        row = f"no id: {_blank(empty)}"
        skipped.append((reading.file, fire.line, rule.name, row))
    return node_id


def _text_node(reading: _TextReading, fire: _TextFire, node_id: str) -> FoundNode:
    """The node a text rule makes, with the attributes its captures and templates give."""
    rule, line = reading.rule, fire.line
    read = [
        (name, fire.values[source], fire.lines.get(source, line))
        for name, source in rule.attributes
        if source in fire.values
    ]
    for name, template in rule.templates:
        filled = _fill(template, fire.present, fire.captures)
        read += [(name, filled, line)] if filled is not None else []
    return FoundNode(
        id=f"{namespace_of(reading.rule_set.types, rule.node_type)}::{node_id}",
        type=rule.node_type,
        file=reading.file,
        line=line,
        pack=rule.pack,
        rule=rule.name,
        confidence=rule.confidence,
        attributes=tuple(read),
    )


def _text_end(
    reading: _TextReading, fire: _TextFire, spec: EdgeSpec, skipped: list[Skipped]
) -> tuple[str | None, bool]:
    """The end a text rule's edge reads, before it is resolved, or ``None`` with its skipped row
    listed; and whether a capture or value it reads is not there at all."""
    rule, values, line = reading.rule, fire.values, fire.line
    if spec.key and not values.get(spec.key):
        if spec.key in values:
            row = f"no {spec.kind} edge: {_blank([f'the capture {spec.key}'])}"
            skipped.append((reading.file, line, rule.name, row))
        return None, spec.key not in values
    if spec.template is None:
        return values[spec.key], False
    end = _fill(spec.template, fire.present, fire.captures)
    if end is not None:
        return end, False
    empty = sorted(set(PLACEHOLDER.findall(spec.template or "")) - set(fire.present))
    if all(name in values for name in empty):
        row = f"no {spec.kind} edge: {_blank(empty)}"
        skipped.append((reading.file, line, rule.name, row))
    return None, any(name not in values for name in empty)


def _text_edges(
    reading: _TextReading,
    fire: _TextFire,
    node_id: str,
    spec: EdgeSpec,
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> bool:
    """Append the edges the spec gives the fire, or list its skipped row; whether the end reads a
    capture or value that is not there at all."""
    rule, file, line = reading.rule, reading.file, fire.line
    end, silent = _text_end(reading, fire, spec, skipped)
    if end is None:
        return silent
    steps = spec if spec.resolve else reading.info
    fallback = None
    if spec.fallback:
        fallback = resolve_name(
            end, spec.fallback, steps.separator, reading.names, fire.present, tables=reading.tables
        )
    resolved: str | None = end
    if steps.resolve:
        resolved = resolve_name(
            end, steps.resolve, steps.separator, reading.names, fire.present, tables=reading.tables
        )
    if not resolved:
        of = f"edge {spec.kind}: " if len(rule.edges) > 1 else ""
        skipped.append((file, line, rule.name, of + _undeclared(end)))
        return False
    at = fire.lines[spec.key] if spec.key else line
    if spec.template is not None and not spec.finish and not rule.line_capture:
        at = _capture_line(rule, fire, spec.template) or line
    given = _filled(spec.attributes, fire.present, fire.captures)
    made = _edges(rule, reading.rule_set, spec, file, node_id, [(resolved, at)], fallback, given)
    edges.extend(made if at == line else [replace(edge, fired_at=line) for edge in made])
    return False


def _capture_line(rule: Rule, fire: _TextFire, template: str) -> int | None:
    """The line of the last capture the template reads, itself or through a value, or ``None``."""
    for name in reversed(PLACEHOLDER.findall(template)):
        if name in fire.lines:
            return fire.lines[name]
        for value in rule.values:
            if value.name != name:
                continue
            source = f"{{{value.capture}}}" if value.capture else value.template
            at = _capture_line(rule, fire, source or "")
            if at is not None:
                return at
    return None


def _stop_rows(
    rule: Rule, file: str, text: str, stops: Sequence[tuple[int, int]]
) -> Iterator[Skipped]:
    """A row for each place a split stopped reading its list."""
    for at, count in stops:
        row = "no item of the list is read; it does not start with an item"
        if count:
            row = (
                f"the items before item {count} are read; item {count} is not read, or is read "
                "only in part"
            )
        yield (file, text.count("\n", 0, at) + 1, rule.name, row)


def _texts(
    rule: Rule,
    matches: Sequence[re.Match[str]],
    rule_set: RuleSet,
    file: str,
    read_from: tuple[str, dict[str, str], list[tuple[str, int, int]], dict[str, list[Span]]],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    bound: list[tuple[int, str, str]],
    skipped: list[Skipped],
) -> int:
    """The node, the edges or the bindings of each of ``matches``, the rule's pattern's matches in
    the file outside the sections it does not read, in order; the number of fires.

    ``bound`` holds the file's bindings, each with the offset it was found at: a binding rule adds
    to it, one fire per binding whose name and target are not empty, and any other rule resolves a
    name with it, a later binding of a name winning. The id and an edge end take their resolution
    steps, an end without its own taking the file type's; a name no step gives makes nothing.

    ``read_from`` is the file's text, its path values with ``file_stem``, its sections and its
    spans; a capture named ``file_stem`` wins over the file's. A match that
    makes no id, or whose id capture is empty, makes nothing, nor does an edge end whose capture is
    empty; an id capture, or a capture the id template names, that matched empty text lists a row in
    ``skipped``. An id, attribute or edge end whose template names an empty or absent value makes
    nothing; an empty attribute capture is an empty value. A template, a value's among them, fills
    a capture that took no part as empty text when another capture it names took part. An edge
    end that makes nothing is listed in ``skipped`` with the edge's kind and the value it lacks,
    and the other edges still emit. A capture, and an attribute or edge end from it, sits at the
    line it starts on, as does a ``to`` end whose template reads captures, at the last one's line;
    the node, a value and any other template at the line the match starts on, or the line its
    ``line`` capture starts on, which holds for every template end too. With a split, the match
    fires once per item, and the split capture is the item, starting where the item does.
    """
    text, paths, _, spans = read_from
    fired = 0
    names = {name: target for _, name, target in sorted(bound, key=lambda one: one[0])}
    info = rule_set.files.get(rule.filetype, FileInfo())
    tables = rule_set.tables.get(rule.pack, {})
    reading = _TextReading(rule, rule_set, file, info, tables, names)
    stops: list[tuple[int, int]] = []
    # The offset of each line break, so a line is a search, not a count from the file's start.
    breaks = [at.start() for at in re.finditer("\n", text)] if matches else []
    for found, captures, starts in _split_matches(rule, matches, stops):
        taken = {name: value for name, value in captures.items() if value is not None}
        lines = {name: bisect_left(breaks, starts[name]) + 1 for name in taken}
        line = lines.get(rule.line_capture) or bisect_left(breaks, found.start()) + 1
        values = {**paths, FIRE_LINE: str(line), **taken}
        _text_values(rule, spans, found.start(), values, captures)
        present = {name: value for name, value in values.items() if value}
        fire = _TextFire(line, lines, values, present, captures)
        if rule.bindings:
            fired += _text_bindings(rule, fire, found.start(), bound)
            continue
        node_id = _text_id(reading, fire, skipped)
        if not node_id:
            continue
        node_id = _reshape(node_id, rule.normalize, values=values)
        fired += 1
        before = len(nodes) + len(edges)
        if rule.node_type:
            nodes.append(_text_node(reading, fire, node_id))
        silent, written = 0, len(skipped)
        for spec in rule.edges:
            silent += _text_edges(reading, fire, node_id, spec, edges, skipped)
        if _made_nothing(rule, nodes, edges, skipped, before, written, silent):
            skipped.append((file, line, rule.name, _EMITTED_NOTHING))
    skipped.extend(_stop_rows(rule, file, text, stops))
    return fired


def _outside(
    pattern: re.Pattern[str],
    text: str,
    sections: list[tuple[str, int, int]],
    reads: tuple[str, ...],
) -> Iterator[re.Match[str]]:
    """Each match of the pattern, in order, leaving out one that starts inside a section the rule
    does not read; the search resumes at that section's end."""
    if not sections:
        yield from pattern.finditer(text)
        return
    starts = [begin for _, begin, _ in sections]
    at = 0
    while at <= len(text):
        found = pattern.search(text, at)
        if found is None:
            return
        index = bisect_right(starts, found.start()) - 1
        if index >= 0 and found.start() < sections[index][2] and sections[index][0] not in reads:
            at = sections[index][2]
            continue
        yield found
        at = found.end() if found.end() > found.start() else found.end() + 1


def _sections(text: str, declared: Sequence[Section]) -> list[tuple[str, int, int]]:
    """Each section of the text in one pass from the start: its name, start and end.

    The earliest opening wins, the first declared on a tie. A section runs to the end of the first
    closing match after its opening, or to the end of the text, and the search resumes after it.
    In the closing template a braced name of a capture of the opening stands for the text that
    capture matched, escaped. A section with a ``code`` part is given in pieces, one before, between
    and after its parts; a part runs from the end of a match of its opening to the token that
    brings the count of its balance to zero, and is read as the text around the section is.
    """
    found: list[tuple[str, int, int]] = []
    upcoming = [one.opening.search(text) for one in declared]
    # The sections whose code part the pass is in, the innermost last: the section, its closing
    # pattern, and how many brackets of the part are open.
    inside: list[tuple[Section, re.Pattern[str], int]] = []
    at = 0
    while at <= len(text):
        for index, one in enumerate(declared):
            match = upcoming[index]
            if match is not None and match.start() < at:
                upcoming[index] = one.opening.search(text, at)
        opened = [
            (match.start(), index, match)
            for index, match in enumerate(upcoming)
            if match is not None
        ]
        first = min(opened, key=lambda one: (one[0], one[1])) if opened else None
        if inside:
            section, closing, depth = inside[-1]
            _, up, down = section.code
            token = _next_token(up.search(text, at), down.search(text, at))
            if token is not None and (first is None or token[0].start() <= first[0]):
                here, step = token
                at = max(here.end(), here.start() + 1)
                if depth + step > 0:
                    inside[-1] = (section, closing, depth + step)
                    continue
                inside.pop()
                at = _section_pieces(text, section, closing, here.start(), at, found, inside)
                continue
        if first is None:
            break
        begin, index, match = first
        section = declared[index]
        closing = _closing(section.close, match)
        at = _section_pieces(text, section, closing, begin, match.end(), found, inside)
    return found


def _section_pieces(
    text: str,
    section: Section,
    closing: re.Pattern[str],
    begin: int,
    at: int,
    found: list[tuple[str, int, int]],
    inside: list[tuple[Section, re.Pattern[str], int]],
) -> int:
    """Add the piece of a section that starts at ``begin`` and is searched from ``at``: to its end,
    or to the end of the opening of its next code part, which then goes on ``inside``. Where the
    search resumes."""
    closed = closing.search(text, at)
    end = closed.end() if closed is not None else len(text)
    part = section.code[0].search(text, at) if section.code else None
    if part is not None and part.start() < end:
        inside.append((section, closing, 1))
        end = part.end()
    found.append((section.name, begin, end))
    return max(end, begin + 1)


def _closing(close: str, opened: re.Match[str]) -> re.Pattern[str]:
    """The closing pattern, each braced name of a capture of the opening replaced by the text that
    capture matched, escaped."""
    captured = {name: re.escape(value or "") for name, value in opened.groupdict().items()}
    return compile_pattern(PLACEHOLDER.sub(lambda p: captured.get(p.group(1), p.group(0)), close))


def _span_begins(watch: SlowWatch, file: str, pack: str, name: str) -> None:
    watch.begin(f"span {name} of rutter {pack}", file)


def _spans(
    text: str,
    declared: Sequence[tuple[str, str, re.Pattern[str], re.Pattern[str], re.Pattern[str]]],
    sections: list[tuple[str, int, int]],
    starting: Callable[[str, str], None],
) -> dict[str, list[Span]]:
    """Each span of the text by its name, sorted by start: one per match of its opening outside
    the sections.

    From the end of the opening, each opening and closing token outside the sections counts one up
    and one down; the span ends after the closing token that brings the count to zero or below, or
    at the end of the text. ``starting`` is told each span's pack and name before it is read.
    """
    starts = [begin for _, begin, _ in sections]
    found: list[Span] = []
    for pack, name, opening, up, down in declared:
        starting(pack, name)
        for match in _outside(opening, text, sections, ()):
            depth, end = 0, len(text)
            for token, step in _tokens(text, match.end(), up, down, (sections, starts)):
                depth += step
                if depth <= 0:
                    end = token.end()
                    break
            captured = {k: v for k, v in match.groupdict().items() if v is not None}
            found.append((name, match.start(), end, captured))
    named: dict[str, list[Span]] = {}
    for span in sorted(found, key=lambda span: (span[1], span[2])):
        named.setdefault(span[0], []).append(span)
    return named


def _next_token(
    rise: re.Match[str] | None, fall: re.Match[str] | None
) -> tuple[re.Match[str], int] | None:
    """The opening token with step 1 or the closing token with step -1, whichever starts first, the
    opening on a tie; ``None`` when neither is left."""
    if rise is not None and (fall is None or rise.start() <= fall.start()):
        return rise, 1
    if fall is not None:
        return fall, -1
    return None


def _tokens(
    text: str,
    at: int,
    up: re.Pattern[str],
    down: re.Pattern[str],
    held: tuple[list[tuple[str, int, int]], list[int]],
) -> Iterator[tuple[re.Match[str], int]]:
    """Each opening token from ``at`` with step 1 and each closing token with step -1, in order of
    start, the opening first on a tie. The search goes on after each token, so tokens never
    overlap; a token that starts inside a section is skipped and the search goes on after that
    section. ``held`` is the sections and their starts."""
    sections, starts = held
    rise, fall = up.search(text, at), down.search(text, at)
    while True:
        chosen = _next_token(rise, fall)
        if chosen is None:
            return
        token, step = chosen
        index = bisect_right(starts, token.start()) - 1
        if index >= 0 and token.start() < sections[index][2]:
            at = sections[index][2]
        else:
            yield token, step
            at = max(token.end(), token.start() + 1)
        # A search from past the end would find the last empty match there again, forever.
        if at > len(text):
            return
        if rise is not None and rise.start() < at:
            rise = up.search(text, at)
        if fall is not None and fall.start() < at:
            fall = down.search(text, at)


def _held(
    spans: Mapping[str, list[Span]],
    enclosing: tuple[str, str],
    at: int,
    excluding_own: bool = False,
) -> list[str]:
    """The capture of each span of the name that holds the offset, outermost first; a span whose
    capture is absent or empty adds nothing. With ``excluding_own``, a span that opens at the
    offset itself is the match's own and is left out, so a declaration that opens a span reads
    only the spans around it."""
    name, capture = enclosing
    return [
        captured[capture]
        for _, begin, end, captured in spans.get(name, ())
        if begin <= at < end and captured.get(capture) and not (excluding_own and begin == at)
    ]


def _value(
    value: Value, known: Mapping[str, str], captures: Mapping[str, str | None] | None = None
) -> str | None:
    """The value made from the values known, reshaped; ``None`` when what it names is absent.
    ``captures`` are as for ``_fill``."""
    found = known.get(value.capture) if value.capture else _fill(value.template, known, captures)
    return None if found is None else _reshape(found, value.normalize, value.case, known)


def _path_value_path(
    file: str, value: Value, rule_set: RuleSet, folders: Mapping[str, tuple[str, ...]]
) -> str | None:
    """The path a path value searches, as ``_path_values`` describes; ``None`` when the value is
    ``relative_to`` a folder none of whose directories holds the file."""
    path: str | None = file
    deepest: str | None = ""
    if value.relative_to:
        holders = [d for d in folders.get(value.relative_to, ()) if _below(file, d)]
        deepest = max(holders, key=len, default=None)
        path = None if deepest is None else file.removeprefix(deepest.rstrip("/") + "/")
    root = value.root_name
    if path and deepest in ("", ".") and root is not None and root in rule_set.values:
        path = f"{rule_set.values[root]}/{path}"
    return path


def _path_values(
    file: str, info: FileInfo, rule_set: RuleSet, folders: Mapping[str, tuple[str, ...]]
) -> dict[str, str]:
    """The path values of the file type for the file's path, each template filled from its
    pattern's captures and the settings values; one whose pattern does not match is absent.

    A value ``relative_to`` a folder searches the path below the deepest directory of that folder
    that holds the file, and is absent when none does. A value with a ``root_name`` the settings
    give searches a path that starts at the project folder with that name and a slash before it.
    """
    found: dict[str, str] = {}
    for value in info.path_values:
        path = _path_value_path(file, value, rule_set, folders)
        match = value.pattern.search(path) if value.pattern is not None and path else None
        if match is not None:
            captured = {k: v for k, v in match.groupdict().items() if v is not None}
            made = _value(value, {**rule_set.values, **captured})
            if made is not None:
                found[value.name] = made
    return found


def _below(file: str, directory: str) -> bool:
    """Whether the file sits at any depth below the directory; the project folder, written ``""``
    or ``.``, holds every file."""
    return directory in ("", ".") or file.startswith(f"{directory.rstrip('/')}/")


@dataclass(frozen=True, slots=True)
class _Reading:
    """What every fire of one tree rule on one file shares: the rule, the loaded rules, the file's
    grammar, path and parsed tree, the packs the rule sees, and the holder rules among them."""

    rule: Rule
    rule_set: RuleSet
    grammar: Grammar
    file: str
    parsed: ParsedFile
    within: frozenset[str]
    holders: Mapping[str, tuple[Rule, ...]]


def _made_nothing(
    rule: Rule,
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
    before: int,
    written: int,
    silent: int,
) -> bool:
    """Whether a fire made no node, no edge and no skipped row since the counts ``before`` and
    ``written``, though not every edge of the rule lacks what it reads."""
    return (
        len(nodes) + len(edges) == before and len(skipped) == written and silent < len(rule.edges)
    )


@dataclass(slots=True)
class _IdRows:
    """The id rows a declaration rule has listed for one file: each absent source, once, and
    whether the unfilled pattern was listed."""

    absent: set[str]
    unfilled: bool = False


def _declaration_fires(reading: _Reading) -> Iterator[tuple[Node, dict[str, Any]]]:
    """Each fire of a declaration rule on the file: the matched node and the fire's values. The
    fires of one match come together."""
    rule, grammar, parsed = reading.rule, reading.grammar, reading.parsed
    for match in parsed.by_type.get(rule.declaration, ()):
        if not _fires(rule, match, reading.holders, reading.rule_set, grammar, parsed):
            continue
        reads = _docblock_reads(match, rule, grammar, parsed)
        values = _names(match, rule, grammar, parsed, reads)
        if values is None:
            continue
        if not (rule.docblock_each or rule.split):
            reads = _children_reads(match, rule, parsed) if rule.each_pattern else [{}]
        for read in reads:
            yield match, {**values, **read}


def _declaration_place(
    reading: _Reading, match: Node, needs_method: bool
) -> tuple[tuple[str, str, str] | None, tuple[str, str | None] | None]:
    """What depends on the match alone: its holder, and its enclosing method when a fire names
    one."""
    rule, rule_set = reading.rule, reading.rule_set
    grammar, parsed = reading.grammar, reading.parsed
    holder = _holder(match, reading.holders, rule_set, grammar, parsed)
    method = None
    if needs_method:
        enclosing = holder[0] if holder else None
        method = _method(
            match, enclosing, reading.holders, rule, rule_set, reading.within, grammar, parsed
        )
    return holder, method


def _declaration_id(
    reading: _Reading,
    match: Node,
    values: dict[str, Any],
    holder: tuple[str, str, str] | None,
    line: int,
    rows: _IdRows,
    skipped: list[Skipped],
    templated: str | None,
) -> str | None:
    """The id of a declaration rule's fire, or ``None`` with its skipped rows listed;
    ``templated`` is what the rule's id template gives."""
    rule, grammar, file = reading.rule, reading.grammar, reading.file
    if rule.id_argument:
        enclosing = holder[0] if holder else None
        node_id, row = _call_id(match, rule, grammar, reading.parsed, enclosing)
        if node_id is None:
            skipped.append((file, line, rule.name, row))
        return node_id
    if not rule.id_template:
        return _reshape("", rule.normalize, values=values)
    if templated is None:
        _list_id_misses(reading, match, values, holder, line, rows, skipped)
    return templated


def _list_id_misses(
    reading: _Reading,
    match: Node,
    values: dict[str, Any],
    holder: tuple[str, str, str] | None,
    line: int,
    rows: _IdRows,
    skipped: list[Skipped],
) -> None:
    """List, once per file and rule, why a declaration rule's id template gave no id."""
    rule, grammar, file = reading.rule, reading.grammar, reading.file
    if not rows.unfilled and _unfilled_id_pattern(rule, values):
        rows.unfilled = True
        skipped.append((file, line, rule.name, _UNFILLED.format(rule.id_pattern)))
    for name in _lacking(rule, grammar, values) - rows.absent:
        rows.absent.add(name)
        skipped.append((file, line, rule.name, f"the id source {name} is absent"))
    # Having no holder is not a gap; a holder that mints no id is, and so is a held holder,
    # as a method, that holds the fire in no member.
    unheld = _ENCLOSING & set(PLACEHOLDER.findall(rule.id_template or "")) - set(values)
    at = _unheld(reading, match) if holder is None and unheld - rows.absent else None
    for name in sorted(unheld - rows.absent) if at is not None else ():
        rows.absent.add(name)
        row = (
            f"it is written inside the code that starts at line {at}, which has no name the map "
            f"can use, so its {name.replace('_', ' ')} is not known and it is left out"
        )
        skipped.append((file, line, rule.name, row))
    lacked = "enclosing_method" in unheld - rows.absent
    if holder is not None and lacked and _hands_on_id(reading, match):
        rows.absent.add("enclosing_method")
        row = f"the id source enclosing_method is absent: no member of {holder[0]} holds it"
        skipped.append((file, line, rule.name, row))


def _file_end(
    reading: _Reading, match: Node, line: int, allowed: Sequence[str]
) -> list[tuple[str, int]]:
    """The node a rule of one of the allowed types mints on the root of the match's tree."""
    root = match
    while root.parent is not None:
        root = root.parent
    minted = (
        _minted(
            root,
            None,
            reading.rule.filetype,
            reading.rule_set,
            reading.within,
            reading.grammar,
            reading.parsed,
            t,
        )
        for t in allowed
    )
    found = next(filter(None, minted), None)
    return [(found[0], line)] if found else []


def _written_ends(reading: _Reading, match: Node, namespace: str | None) -> list[tuple[str, int]]:
    """The id of each written name among the match's children that resolves, with its line."""
    grammar = reading.grammar
    return [
        (f"{namespace}::{name}", line_of(child))
        for child in match.children
        if child.type in grammar.written
        for name in [reading.parsed.resolve(child, grammar)]
        if name is not None
    ]


def _writes_name(match: Node, grammar: Grammar) -> bool:
    """Whether a child of the match is a written name."""
    return any(child.type in grammar.written for child in match.children)


def _declaration_end(
    reading: _Reading,
    match: Node,
    holder: tuple[str, str, str] | None,
    method: tuple[str, str | None] | None,
    node_id: str,
    line: int,
    end: str,
    allowed: Sequence[str],
    declared: str,
) -> tuple[list[tuple[str, int]], str, bool]:
    """One end of a declaration rule's edge: each id it gives with its line, the name a skipped
    row gives the end, and whether nothing is written for the end to read."""
    rule, rule_set = reading.rule, reading.rule_set
    grammar, parsed = reading.grammar, reading.parsed
    holders, within, types = reading.holders, reading.within, rule_set.types
    namespace = next(iter(namespaces(types, allowed)), None)
    enclosing = holder[0] if holder else None
    if end == "this_node":
        twin = namespace_of(types, rule.twin_type) if rule.twin_type else namespace
        return [(f"{twin}::{node_id}", line)], end, False
    if end == "enclosing_class":
        held = _holder(match, holders, rule_set, grammar, parsed, allowed)
        return ([(held[1], line)] if held else []), end, False
    if end == "enclosing_method":
        member = _method(
            match, enclosing, holders, rule, rule_set, within, grammar, parsed, allowed
        )
        return ([(member[0], line)] if member else []), end, method is None
    if end == "enclosing_file":
        return _file_end(reading, match, line, allowed), end, False
    if declared:
        found = _minted(
            match, enclosing, rule.filetype, rule_set, within, grammar, parsed, declared
        )
        return ([(found[0], line)] if found else []), f"{{declared: {declared}}}", False
    return _written_ends(reading, match, namespace), end, not _writes_name(match, grammar)


def _declaration_edges(
    reading: _Reading,
    match: Node,
    holder: tuple[str, str, str] | None,
    method: tuple[str, str | None] | None,
    node_id: str,
    line: int,
    values: dict[str, Any],
    spec: EdgeSpec,
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """Append the edges the spec gives the fire, one per pair of its ends, and a skipped row for
    each end without a value; the number of ends with nothing written to read."""
    rule, file = reading.rule, reading.file
    kind = reading.rule_set.edge_kinds[spec.kind]
    ends: list[list[tuple[str, int]]] = []
    silent = 0
    for end, allowed, declared in (
        (spec.start, kind.from_types, spec.declared[0]),
        (spec.finish, (spec.to_type,) if spec.to_type else kind.to_types, spec.declared[1]),
    ):
        found, named, unwritten = _declaration_end(
            reading, match, holder, method, node_id, line, end, allowed, declared
        )
        ends.append(found)
        silent += unwritten
        if not found and not unwritten:
            skipped.append((file, line, rule.name, f"no {spec.kind} edge: {_no_end(named)}"))
    marks = tuple((n, v) for n, v, _ in _read_attributes(spec.attributes, values, line))
    edges.extend(
        FoundEdge(
            spec.kind,
            source,
            target,
            file,
            at,
            rule.pack,
            rule.name,
            rule.confidence,
            target_type=spec.declared[1] or spec.to_type,
            source_type=spec.declared[0],
            on_miss="target" if spec.on_miss else "",
            searched_for=target.partition("::")[2] if spec.on_miss else "",
            miss=spec.on_miss,
            declared_ends=tuple(
                side
                for side, named in zip(("source", "target"), spec.declared, strict=True)
                if named
            ),
            attributes=marks,
        )
        for (source, _), (target, at) in product(*ends)
    )
    return silent


def _enclosed(
    rule: Rule,
    values: dict[str, Any],
    holder: tuple[str, str, str] | None,
    method: tuple[str, str | None] | None,
) -> bool:
    """Whether the match sits in the holder the rule asks for; the enclosing type and method are
    added to ``values`` when it does."""
    if rule.holder and (holder is None or holder[2] != rule.holder):
        return False
    if holder is not None:
        values["enclosing_type"] = holder[0]
    if method is not None and method[1] is not None:
        values["enclosing_method"] = method[1]
    return True


def _declaration_emit(
    reading: _Reading,
    match: Node,
    holder: tuple[str, str, str] | None,
    method: tuple[str, str | None] | None,
    node_id: str,
    line: int,
    values: dict[str, Any],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> None:
    """Append the node and the edges of one fire of a declaration rule, or the row that says it
    made nothing."""
    rule, file = reading.rule, reading.file
    before, silent, written = len(nodes) + len(edges), 0, len(skipped)
    if rule.node_type:
        nodes.append(
            FoundNode(
                id=f"{namespace_of(reading.rule_set.types, rule.node_type)}::{node_id}",
                type=rule.node_type,
                file=file,
                line=line,
                pack=rule.pack,
                rule=rule.name,
                confidence=rule.confidence,
                attributes=_read_attributes(rule.templates, values, line),
            )
        )
    for spec in rule.edges:
        silent += _declaration_edges(
            reading, match, holder, method, node_id, line, values, spec, edges, skipped
        )
    if _made_nothing(rule, nodes, edges, skipped, before, written, silent):
        skipped.append((file, line, rule.name, _EMITTED_NOTHING))


def _declarations(
    rule: Rule,
    rule_set: RuleSet,
    grammar: Grammar,
    file: str,
    parsed: ParsedFile,
    within: frozenset[str],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """The nodes or edges of each tree node of the rule's declaration type; the number of fires.

    A match without a direct child of each ``has_child`` type, or failing a ``name_matches``
    condition, is passed. A match whose name child is missing, or whose
    id names a source it lacks, is skipped; a field or value it lacks is listed in ``skipped`` once
    per file, at the first match that lacks it. A match whose id argument is missing, empty or not
    a text literal is skipped and listed at each such match. A node sits at the line
    of its name; an edge to a written name sits at that name's line, any other edge at the line of
    the match's name. With a docblock source's ``each``, the rule fires once per match of its
    pattern, and the match's line stands for the name's.
    """
    holders = _holder_rules(rule_set, rule.filetype, within)
    reading = _Reading(rule, rule_set, grammar, file, parsed, within, holders)
    fired = 0
    rows = _IdRows(set())
    needs_method = "enclosing_method" in PLACEHOLDER.findall(rule.id_template) or any(
        "enclosing_method" in (spec.start, spec.finish) for spec in rule.edges
    )
    # The fires of one match come together; what depends on the match alone is found once.
    placed: tuple[Node, Any, Any] | None = None
    for match, values in _declaration_fires(reading):
        line = int(values[FIRE_LINE])
        values[FIRE_LINE] = str(line)
        if placed is None or placed[0] is not match:
            placed = (match, *_declaration_place(reading, match, needs_method))
        _, holder, method = placed
        if not _enclosed(rule, values, holder, method):
            continue
        templated = None
        if rule.id_template and not rule.id_argument:
            templated = _node_id(rule, values)
        node_id = _declaration_id(reading, match, values, holder, line, rows, skipped, templated)
        if node_id is None:
            continue
        fired += 1
        _declaration_emit(
            reading, match, holder, method, node_id, line, values, nodes, edges, skipped
        )
    return fired


def _attribute_owner(reading: _Reading, match: Node) -> Node | None:
    """The node the attribute is written on, when the rule's attribute is this one and applies to
    that node; ``None`` otherwise."""
    rule, grammar = reading.rule, reading.grammar
    written = next((c for c in match.children if c.type in grammar.written), None)
    owner = match.parent
    while owner is not None and owner.type != grammar.attribute_list:
        owner = owner.parent
    owner = owner.parent if owner is not None else None
    if (
        written is None
        or owner is None
        or owner.type != rule.applies_to
        or reading.parsed.resolve(written, grammar) != rule.attribute
    ):
        return None
    return owner


def _attribute_id(reading: _Reading, match: Node, enclosing: str | None) -> tuple[str | None, str]:
    """The id the rule's id argument gives the attribute, or ``None`` and the skipped row."""
    rule, grammar = reading.rule, reading.grammar
    value, text, row = _argument(match, rule.id_argument, grammar, reading.parsed, enclosing)
    if value is not None and text is None and not rule.must_be_literal:
        text = text_of(value)
    return text or None, row


def _attribute_end(
    reading: _Reading,
    match: Node,
    owner: Node,
    holder: tuple[str, str, str] | None,
    node_id: str,
    spec: EdgeSpec,
    end: str,
    allowed: Sequence[str],
) -> tuple[str | None, str, bool]:
    """One end of an attribute rule's edge: its id or ``None``, the name a skipped row gives the
    end, and whether the end reads an argument the attribute does not have."""
    rule, rule_set = reading.rule, reading.rule_set
    grammar, parsed = reading.grammar, reading.parsed
    namespace = next(iter(namespaces(rule_set.types, allowed)), None)
    if end == "this_node":
        twin = namespace_of(rule_set.types, rule.twin_type) if rule.twin_type else namespace
        return f"{twin}::{node_id}", end, False
    if end == "enclosing_class":
        held = _holder(match, reading.holders, rule_set, grammar, parsed, allowed)
        return (held[1] if held else None), end, False
    if end == "enclosing_method":
        if owner.type in reading.holders or holder is None:
            return None, end, False
        minted = _minted(
            owner,
            holder[0],
            rule.filetype,
            rule_set,
            reading.within,
            grammar,
            parsed,
            keep=partial(_allows, rule_set, allowed=allowed),
        )
        return (minted[0] if minted else None), end, False
    value = argument_of(match, spec.key, grammar)
    enclosing = holder[0] if holder else None
    text = _literal(value, grammar, parsed, enclosing) if value is not None else None
    found = f"{namespace}::{text}" if text is not None else None
    return found, f"argument {spec.key}", value is None


def _attribute_edge(
    reading: _Reading,
    match: Node,
    owner: Node,
    holder: tuple[str, str, str] | None,
    node_id: str,
    line: int,
    spec: EdgeSpec,
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """Append the edge the spec gives the attribute, or a skipped row for each end without a
    value; the number of ends that read an argument the attribute does not have."""
    rule, grammar, file = reading.rule, reading.grammar, reading.file
    kind = reading.rule_set.edge_kinds[spec.kind]
    ends: list[str | None] = []
    silent = 0
    for end, allowed in ((spec.start, kind.from_types), (spec.finish, kind.to_types)):
        found, named, absent = _attribute_end(
            reading, match, owner, holder, node_id, spec, end, allowed
        )
        ends.append(found)
        silent += absent
        if not found and not absent:
            skipped.append((file, line, rule.name, f"no {spec.kind} edge: {_no_end(named)}"))
    source, target = ends
    if source and target:
        enclosing = holder[0] if holder else None
        args = ((name, argument_of(match, key, grammar)) for name, key in spec.attributes)
        texts = ((name, _literal(v, grammar, reading.parsed, enclosing)) for name, v in args if v)
        edges.append(
            FoundEdge(
                spec.kind,
                source,
                target,
                file,
                line,
                rule.pack,
                rule.name,
                rule.confidence,
                attributes=tuple((name, v) for name, v in texts if v is not None),
            )
        )
    return silent


def _attribute_node(
    reading: _Reading, match: Node, node_id: str, line: int, enclosing: str | None
) -> FoundNode:
    """The node an attribute rule makes, with each attribute its arguments give as text."""
    rule, grammar = reading.rule, reading.grammar
    read = ((name, argument_of(match, key, grammar)) for name, key in rule.attributes)
    found = (
        (name, _literal(v, grammar, reading.parsed, enclosing), line_of(v)) for name, v in read if v
    )
    return FoundNode(
        id=f"{namespace_of(reading.rule_set.types, rule.node_type)}::{node_id}",
        type=rule.node_type,
        file=reading.file,
        line=line,
        pack=rule.pack,
        rule=rule.name,
        confidence=rule.confidence,
        attributes=tuple(a for a in found if a[1] is not None),
    )


def _attribute_emit(
    reading: _Reading,
    match: Node,
    owner: Node,
    holder: tuple[str, str, str] | None,
    node_id: str,
    line: int,
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> None:
    """Append the node and the edges of one fire of an attribute rule, or the row that says it
    made nothing."""
    rule = reading.rule
    before, silent, written = len(nodes) + len(edges), 0, len(skipped)
    if rule.node_type:
        enclosing = holder[0] if holder else None
        nodes.append(_attribute_node(reading, match, node_id, line, enclosing))
    for spec in rule.edges:
        silent += _attribute_edge(
            reading, match, owner, holder, node_id, line, spec, edges, skipped
        )
    if _made_nothing(rule, nodes, edges, skipped, before, written, silent):
        skipped.append((reading.file, line, rule.name, _EMITTED_NOTHING))


def _attributes(
    rule: Rule,
    rule_set: RuleSet,
    grammar: Grammar,
    file: str,
    parsed: ParsedFile,
    within: frozenset[str],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """The nodes or edges of each attribute of the rule's class on a declaration of its
    ``applies_to`` type; the number of fires.

    The attribute's written name is resolved as any written name is. A match whose id argument is
    missing, or is not a text literal where the rule needs one, makes nothing and is listed in
    ``skipped`` unless the rule is an edge rule whose twin node rule lists it. An argument that
    fills an attribute or an edge end is left out when it is not a text literal. Every node and
    edge sits at the line of the attribute.
    """
    holders = _holder_rules(rule_set, rule.filetype, within)
    reading = _Reading(rule, rule_set, grammar, file, parsed, within, holders)
    fired = 0
    for match in parsed.by_type.get(grammar.attribute, ()):
        owner = _attribute_owner(reading, match)
        if owner is None:
            continue
        line = line_of(match)
        holder = _holder(match, holders, rule_set, grammar, parsed)
        enclosing = holder[0] if holder else None
        text, row = _attribute_id(reading, match, enclosing) if rule.id_argument else ("", "")
        if text is None:
            if not rule.twin_type:
                skipped.append((file, line, rule.name, row))
            continue
        fired += 1
        _attribute_emit(reading, match, owner, holder, text, line, nodes, edges, skipped)
    return fired


#: The keys at the top level of an annotation's body: each with its value, ``None`` when it is
#: not read, and its line.
_Entries = Mapping[str, tuple[str | None, int]]
#: Where an annotation rule fires: the line, and the names its templates may name there.
_Place = tuple[int, dict[str, str]]


def _group_places(
    rule: Rule,
    file: str,
    reached: Mapping[tuple[str, ...], list[GroupEntry]],
    paths: Sequence[tuple[str, ...]],
    wanted: tuple[str, ...],
    skipped: list[Skipped],
) -> list[_Place]:
    """A place for each entry, of the groups at ``paths``, whose value is quoted text; an entry
    that is not key = value, or whose value is not quoted text, is listed in ``skipped``."""
    places: list[_Place] = []
    for path in paths:
        star = {"group": path[wanted.index("*")]} if "*" in wanted else {}
        group = ".".join(path)
        for key, value, at, nested_group in reached[path]:
            if key is not None and value is not None:
                places.append((at, {"key": key, "value": value, **star}))
            elif rule.twin_type or nested_group:
                continue
            elif key is None:
                bad = f"group {group} holds an entry that is not key = value"
                skipped.append((file, at, rule.name, bad))
            else:
                bad = f"entry {key} of group {group} is not quoted text"
                skipped.append((file, at, rule.name, bad))
    return places


def _stopped_row(
    broken: tuple[tuple[tuple[str, ...], ...], int],
    wanted: tuple[str, ...],
    found: bool,
) -> tuple[int, str] | None:
    """The line and the row for where reading the groups stopped, when it stopped inside a group
    the path reads, or one above it, or before any group the path fits; ``None`` otherwise."""
    open_paths, at = broken
    reading = any(p and len(p) <= len(wanted) and _fits(p, wanted[: len(p)]) for p in open_paths)
    if not reading and found:
        return None
    inner = next((p for p in reversed(open_paths) if p), ())
    state = f"group {'.'.join(inner)} does not close" if inner else ""
    return at, state or "the annotation never closes"


def _each_places(
    reading: _Reading, match: Node, each: str, groups: Groups, skipped: list[Skipped]
) -> list[_Place]:
    """The places of a rule with ``each``: one per entry of the groups its key path fits, each
    with the enclosing type when there is one."""
    rule, file = reading.rule, reading.file
    wanted = tuple(each.split("."))[:-1]
    reached, broken = groups
    paths = [p for p in reached if _fits(p, wanted)]
    places = _group_places(rule, file, reached, paths, wanted, skipped)
    stopped = _stopped_row(broken, wanted, bool(paths)) if broken is not None else None
    if stopped is not None and not rule.twin_type:
        skipped.append((file, stopped[0], rule.name, stopped[1]))
    owner = _holder(
        match.children[0], reading.holders, reading.rule_set, reading.grammar, reading.parsed
    )
    if places and owner is not None:
        places = [(at, {**names, "enclosing_type": owner[0]}) for at, names in places]
    return places


def _annotation_places(
    reading: _Reading,
    match: Node,
    start_line: int,
    as_written: str,
    groups: Groups | None,
    skipped: list[Skipped],
) -> list[_Place]:
    """Where the rule fires on one annotation: at its name, or with ``each`` at each entry."""
    rule = reading.rule
    places: list[_Place] = [(start_line, {})]
    if rule.id_template and rule.each is None:
        owner = _holder(
            match.children[0], reading.holders, reading.rule_set, reading.grammar, reading.parsed
        )
        places = [(start_line, {"enclosing_type": owner[0]} if owner else {})]
    if groups is not None and rule.each is not None:
        places = _each_places(reading, match, rule.each, groups, skipped)
    if rule.annotation == "*":
        places = [(at, {**names, "annotation": as_written}) for at, names in places]
    return places


def _annotation_key(
    reading: _Reading, entries: _Entries, line: int, skipped: list[Skipped]
) -> str | None:
    """The value of the rule's id key, or ``None`` with its skipped row listed."""
    rule = reading.rule
    value = entries.get(rule.id_argument, (None, line))[0]
    # Of any name, an annotation the rule cannot read is not the rule's.
    if value is None and not rule.twin_type and rule.annotation != "*":
        state = _MISSING if rule.id_argument not in entries else _NOT_QUOTED
        skipped.append((reading.file, line, rule.name, f"key {rule.id_argument} {state}"))
    return value


def _annotation_id(
    reading: _Reading,
    entries: _Entries,
    names: dict[str, str],
    line: int,
    skipped: list[Skipped],
) -> tuple[str | None, dict[str, str]]:
    """The id of one fire, ``None`` with its skipped row listed when it has none, and the names
    with the id key's value."""
    rule = reading.rule
    if rule.id_argument:
        value = _annotation_key(reading, entries, line, skipped)
        if value is None or not rule.id_template:
            return value, names
        names = {**names, "value": value}
    if not rule.id_template:
        return "", names
    filled = _fill(rule.id_template, names)
    filled = _reshape(filled, rule.normalize, values=names) if filled else filled
    if filled:
        return filled, names
    given = {name for name, value in names.items() if value}
    lacking = ", ".join(sorted(set(PLACEHOLDER.findall(rule.id_template)) - given))
    if not rule.twin_type:
        skipped.append((reading.file, line, rule.name, f"no id: {lacking} is empty here"))
    return None, names


def _key_end(
    reading: _Reading,
    entries: _Entries,
    line: int,
    spec: EdgeSpec,
    namespace: str | None,
    skipped: list[Skipped],
) -> str | None:
    """The edge end the annotation's key names, or ``None`` with its skipped row listed."""
    rule = reading.rule
    named_id = entries.get(spec.key, (None, 0))[0]
    if named_id is not None:
        return f"{namespace}::{named_id}"
    # A twin node rule reads no such key, so the edge rule lists it.
    if rule.annotation != "*":
        state = _MISSING if spec.key not in entries else _NOT_QUOTED
        skipped.append((reading.file, line, rule.name, f"key {spec.key} {state}"))
    return None


def _template_end(spec: EdgeSpec, names: Mapping[str, str], namespace: str | None) -> str | None:
    """The edge end the spec's template gives, reshaped, or ``None`` when it fills nothing."""
    filled = _fill(spec.template, names)
    if not filled:
        return None
    filled = _reshape(filled, spec.normalize, values=names)
    if not filled:
        return None
    return filled if spec.full_id else f"{namespace}::{filled}"


def _annotation_end(
    reading: _Reading,
    match: Node,
    entries: _Entries,
    names: dict[str, str],
    node_id: str,
    line: int,
    spec: EdgeSpec,
    end: str,
    allowed: Sequence[str],
    skipped: list[Skipped],
) -> str | None:
    """One end of an annotation rule's edge, or ``None`` with its skipped row listed."""
    rule, rule_set, file = reading.rule, reading.rule_set, reading.file
    types = rule_set.types
    namespace = next(iter(namespaces(types, allowed)), None)
    if end == "annotation_key":
        return _key_end(reading, entries, line, spec, namespace, skipped)
    found: str | None
    if end == "this_node":
        twin = (rule.twin_type,) if rule.twin_type else allowed
        found = f"{next(iter(namespaces(types, twin)), None)}::{node_id}"
    elif end == "template":
        typed = namespace_of(types, spec.to_type) if spec.to_type else namespace
        found = _template_end(spec, names, typed)
    else:
        # The declaration's first child has the declaration itself as its nearest enclosing type.
        first = match.children[0]
        held = _holder(first, reading.holders, rule_set, reading.grammar, reading.parsed, allowed)
        found = held[1] if held else None
    if not found:
        skipped.append((file, line, rule.name, f"no {spec.kind} edge: {_no_end(end)}"))
    return found


def _annotation_edge(
    reading: _Reading,
    match: Node,
    entries: _Entries,
    names: dict[str, str],
    node_id: str,
    line: int,
    spec: EdgeSpec,
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> None:
    """Append the edge the spec gives the fire, when both its ends have a value."""
    rule = reading.rule
    kind = reading.rule_set.edge_kinds[spec.kind]
    source, target = (
        _annotation_end(reading, match, entries, names, node_id, line, spec, end, allowed, skipped)
        for end, allowed in ((spec.start, kind.from_types), (spec.finish, kind.to_types))
    )
    if source and target:
        keyed = ((n, entries.get(key, (None, 0))[0]) for n, key in spec.attributes)
        edges.append(
            FoundEdge(
                spec.kind,
                source,
                target,
                reading.file,
                line,
                rule.pack,
                rule.name,
                rule.confidence,
                target_type=spec.to_type,
                attributes=tuple((n, v) for n, v in keyed if v is not None),
            )
        )


def _lacks_end_key(rule: Rule, entries: _Entries) -> bool:
    """Whether the annotation lacks a key an edge end of the rule reads."""
    return any(
        entries.get(spec.key, (None, 0))[0] is None
        for spec in rule.edges
        if spec.finish == "annotation_key"
    )


def _annotation_fire(
    reading: _Reading,
    match: Node,
    entries: _Entries,
    place: _Place,
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> bool:
    """Make the node or the edges of the rule at one place of an annotation; whether it fired."""
    rule, file = reading.rule, reading.file
    line = place[0]
    node_id, names = _annotation_id(
        reading, entries, {**place[1], FIRE_LINE: str(line)}, line, skipped
    )
    if node_id is None:
        return False
    # Of any name, an annotation without the key an edge end reads is not the rule's.
    if rule.annotation == "*" and _lacks_end_key(rule, entries):
        return False
    before, written = len(nodes) + len(edges), len(skipped)
    if rule.node_type:
        read = ((name, *entries[key]) for name, key in rule.attributes if key in entries)
        nodes.append(
            FoundNode(
                id=f"{namespace_of(reading.rule_set.types, rule.node_type)}::{node_id}",
                type=rule.node_type,
                file=file,
                line=line,
                pack=rule.pack,
                rule=rule.name,
                confidence=rule.confidence,
                attributes=tuple(a for a in read if a[1] is not None),
            )
        )
    for spec in rule.edges:
        _annotation_edge(reading, match, entries, names, node_id, line, spec, edges, skipped)
    if len(nodes) + len(edges) == before and len(skipped) == written:
        skipped.append((file, line, rule.name, _EMITTED_NOTHING))
    return True


def _annotation_fires(
    reading: _Reading,
    match: Node,
    read: tuple[int, str, dict[str, tuple[str | None, int]] | None, Groups | None],
    dotted: Sequence[str],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """Make what the rule makes of one annotation, as ``_annotation`` reads it; the number of
    fires. An annotation that never closes is listed in ``skipped``."""
    rule = reading.rule
    start_line, as_written, entries, groups = read
    if entries is None:
        if not rule.twin_type:
            row = "the annotation never closes"
            skipped.append((reading.file, start_line, rule.name, row))
        return 0
    if groups is not None and dotted:
        entries = {**entries, **_dotted(groups[0], dotted)}
    fired = 0
    for place in _annotation_places(reading, match, start_line, as_written, groups, skipped):
        fired += _annotation_fire(reading, match, entries, place, nodes, edges, skipped)
    return fired


def _annotations(
    rule: Rule,
    rule_set: RuleSet,
    grammar: Grammar,
    file: str,
    parsed: ParsedFile,
    within: frozenset[str],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """The nodes or edges of each docblock annotation of the rule's name on a declaration of its
    ``applies_to`` type; the number of fires.

    The docblock is the comment ``_docblock`` gives. A match whose id key is missing, or whose
    value is not read, makes nothing and is listed in ``skipped`` unless the rule is an edge rule
    whose twin node rule lists it, or reads annotations of any name. A node and its edges sit at
    the line of the annotation's name, an attribute at the line of its key.

    With ``each``, each entry of the groups its key path fits whose value is quoted text is a
    match at the line of its key, its id and a ``template`` edge end filled from its key, its value,
    ``enclosing_type`` and, for a star before the last, ``group``. An entry whose value is a group
    makes nothing; one that is not key = value or whose value is not quoted text is listed in
    ``skipped``. When reading stops inside a group the path reads, or one above it, or before any
    group the path fits, the entries read before stay and ``skipped`` lists where it stopped. A
    path the annotation does not hold makes nothing.
    """
    holders = _holder_rules(rule_set, rule.filetype, within)
    reading = _Reading(rule, rule_set, grammar, file, parsed, within, holders)
    fired = 0
    keys = {rule.id_argument, *(k for _, k in rule.attributes)}
    keys |= {k for spec in rule.edges for _, k in spec.attributes}
    keys |= {spec.key for spec in rule.edges if spec.finish == "annotation_key"}
    dotted = sorted(k for k in keys if "." in k)
    read_groups = rule.each is not None or bool(dotted)
    syntax = grammar.annotation
    if syntax is None:  # The load refuses an annotation rule whose grammar has no syntax.
        return 0
    for match in parsed.by_type.get(rule.applies_to, ()):
        docblock = _docblock(match, grammar, rule.docblock_across)
        if docblock is None:
            continue
        comment, text = docblock
        for read in _annotation(text, line_of(comment), rule.annotation, syntax, read_groups):
            fired += _annotation_fires(reading, match, read, dotted, nodes, edges, skipped)
    return fired


def _docblock(
    node: Node, grammar: Grammar, across: Sequence[tuple[str, re.Pattern[str] | None]]
) -> tuple[Node, str] | None:
    """The node's docblock, as its first comment and its text: the nearest earlier sibling that
    ``across`` does not pass, when it is a comment; ``None`` otherwise. A sibling passes when an
    entry names its type and the entry's pattern, if any, fits its text.

    With the grammar's ``comment_run``, when that comment fits it, the docblock also holds each
    earlier comment that fits it, ends on the line before the next one starts, and starts on a
    line no other sibling ends on; their texts are joined in source order, one line apart, so a
    line counted in the text from the first comment's line is its own line.
    """
    before = node.prev_sibling
    while before is not None and any(
        before.type == kind and (pattern is None or pattern.search(text_of(before)))
        for kind, pattern in across
    ):
        before = before.prev_sibling
    if before is None or before.type != grammar.comment:
        return None
    run, fits = [before], grammar.comment_run
    while fits is not None and fits.search(text_of(run[0])):
        earlier = run[0].prev_sibling
        code = earlier.prev_sibling if earlier is not None else None
        if (
            earlier is None
            or earlier.type != grammar.comment
            or earlier.end_point[0] + 1 != run[0].start_point[0]
            or not fits.search(text_of(earlier))
            or code is not None
            and code.end_point[0] == earlier.start_point[0]
        ):
            break
        run.insert(0, earlier)
    return run[0], "\n".join(map(text_of, run))


def _annotation_entry(
    text: str,
    begin: int,
    index: int,
    first: int,
    syntax: AnnotationSyntax,
    entries: dict[str, tuple[str | None, int]],
    position: int,
) -> int:
    """Add the body entry written from ``begin`` to ``index`` to ``entries``, by its key or by
    ``position`` when it has none; the position of the next entry."""
    margin = syntax.margin
    written = text[begin:index]
    alone = syntax.quoted.fullmatch(written.strip(margin)) or syntax.nested.fullmatch(
        written.strip(margin)
    )
    key, equals, value = written.partition(syntax.key_value)
    if alone or written.strip(margin) and not equals:
        at = begin + len(written) - len(written.lstrip(margin))
        entries[str(position)] = (
            alone.group(1) if alone else None,
            first + text.count("\n", 0, at),
        )
    elif equals and key.strip(margin):
        at = begin + len(key) - len(key.lstrip(margin))
        read = syntax.quoted.fullmatch(value.strip(margin)) or syntax.nested.fullmatch(
            value.strip(margin)
        )
        entries[key.strip(margin)] = (
            read.group(1) if read else None,
            first + text.count("\n", 0, at),
        )
    return position + bool(written.strip(margin))


def _annotation_body(
    text: str, begin: int, first: int, syntax: AnnotationSyntax
) -> tuple[dict[str, tuple[str | None, int]], int]:
    """Each key at the top level of the annotation body that starts at ``begin``, and where the
    body closes; ``len(text)`` when the body or a quoted text in it never closes."""
    opens, closes = syntax.arguments[0] + syntax.groups[0], syntax.arguments[1] + syntax.groups[1]
    ends = syntax.entry_separator + syntax.arguments[1]
    entries: dict[str, tuple[str | None, int]] = {}
    depth, index, position = 0, begin, 0
    while index < len(text):
        char = text[index]
        if char == syntax.quote:
            index = text.find(syntax.quote, index + 1)
            if index < 0:
                break
        elif char in opens:
            depth += 1
        elif char in closes and depth:
            depth -= 1
        elif char in ends and not depth:
            position = _annotation_entry(text, begin, index, first, syntax, entries, position)
            if char == syntax.arguments[1]:
                return entries, index
            begin = index + 1
        index += 1
    return entries, len(text)


def _annotation(
    text: str, first: int, name: str, syntax: AnnotationSyntax, groups: bool = False
) -> list[tuple[int, str, dict[str, tuple[str | None, int]] | None, Groups | None]]:
    """Each top-level annotation of the name in the docblock's text, whose first line is
    ``first``, or of any name for ``*``: the line of its name, the name as written, and each key
    at the top level of its body with its value and its line; ``None`` in place of the keys when
    the body or a quoted text in it never closes. With ``groups``, last, the body's groups as
    ``_groups`` reads them, else ``None``.

    An annotation is where the syntax's ``start`` finds one. The body runs to the matching
    closing mark of the arguments, counting nested opening marks and skipping quoted text. An
    entry written without a key is keyed by its position among the body's entries, from 0. A
    value that is not read is ``None``. A start inside an earlier annotation's body, of any name,
    is not another annotation.
    """
    found: list[tuple[int, str, dict[str, tuple[str | None, int]] | None, Groups | None]] = []
    done = 0
    for start in syntax.start.finditer(text):
        if start.start() < done:
            continue
        line = first + text.count("\n", 0, start.start(syntax.name_group))
        entries, done = _annotation_body(text, start.end(), first, syntax)
        as_written = start.group(syntax.name_group)
        if name not in ("*", as_written):
            continue
        inside = _groups(text, start.end(), first, syntax) if groups else None
        found.append((line, as_written, entries if done < len(text) else None, inside))
    return found


def _group_open(
    text: str,
    index: int,
    char: str,
    top: tuple[tuple[str, ...] | None, str, int, int],
    syntax: AnnotationSyntax,
) -> tuple[tuple[str, ...] | None, str, int, int]:
    """The group that the opening mark ``char`` at ``index`` opens inside the open group ``top``,
    as ``_groups`` keeps it: its path, the mark that closes it, and the start of its entry."""
    path, _, start, _ = top
    group = syntax.groups[0]
    key, equals, _ = text[start:index].partition(syntax.key_value)
    named = equals and char == group and path is not None
    name = _entry_key(key, syntax) if named else None
    inside = (*path, name) if path is not None and name else None
    return inside, syntax.groups[1] if char == group else syntax.arguments[1], index + 1, -1


def _group_close(
    text: str,
    index: int,
    char: str,
    open_: list[tuple[tuple[str, ...] | None, str, int, int]],
    found: dict[tuple[str, ...], list[GroupEntry]],
    first: int,
    syntax: AnnotationSyntax,
) -> bool:
    """Adds the entry that the separator or closing mark ``char`` at ``index`` ends to ``found``
    and moves past it in ``open_``; whether that closed the annotation body."""
    path, closing, start, inner = open_[-1]
    if path is not None:
        entry = _entry(text, start, index, inner, first, syntax)
        if entry is not None:
            found.setdefault(path, []).append(entry)
    if char == syntax.entry_separator:
        open_[-1] = (path, closing, index + 1, -1)
        return False
    open_.pop()
    if not open_:
        return True
    outer = open_[-1]
    open_[-1] = (outer[0], outer[1], outer[2], index + 1)
    return False


def _groups(text: str, begin: int, first: int, syntax: AnnotationSyntax) -> Groups:
    """The groups of the annotation body that starts at ``begin`` in the comment's text, whose
    first line is ``first``: each group read, by its key path, with each entry read before the
    reading stopped; and where it stopped, or ``None`` when the body closes.

    A group is the value of a key written in the syntax's group marks, its entries split at entry
    separators outside quoted text and nested marks, an empty one, as after a trailing separator,
    left out. An entry is its key, quoted or a bare word, its value and the line of its key. The
    value is quoted text without its quotes, or the text of a nested annotation that holds one
    quoted text, else ``None``. An entry that is not key and value has no key. Reading stops at a
    closing mark that is not the one the innermost open group needs, or at the end of the text,
    with the paths of the groups open there, the body's own empty path first, and the mark's line.
    """
    found: dict[tuple[str, ...], list[GroupEntry]] = {}
    opening, ending = syntax.arguments[0], syntax.arguments[1]
    group, group_end, separator = syntax.groups[0], syntax.groups[1], syntax.entry_separator
    # Each open group: its path, None inside a nested annotation, the mark that closes it, the
    # start of its current entry, and the end of the last group closed inside that entry.
    open_: list[tuple[tuple[str, ...] | None, str, int, int]] = [((), ending, begin, -1)]
    index = begin
    while index < len(text):
        char = text[index]
        closing = open_[-1][1]
        if char == syntax.quote:
            index = text.find(syntax.quote, index + 1)
            if index < 0:
                break
        elif char in (opening, group):
            open_.append(_group_open(text, index, char, open_[-1], syntax))
        elif char in (separator, ending, group_end) and (char in (separator, closing)):
            if _group_close(text, index, char, open_, found, first, syntax):
                return found, None
        elif char in (ending, group_end):
            break
        index += 1
    stopped = tuple(p for p, _, _, _ in open_ if p is not None)
    return found, (stopped, first + text.count("\n", 0, min(index, len(text))))


def _fits(path: tuple[str, ...], wanted: tuple[str, ...]) -> bool:
    """Whether the group's key path is the wanted one, a star standing for any key."""
    if len(path) != len(wanted):
        return False
    return all(w in ("*", p) for p, w in zip(path, wanted, strict=True))


def _dotted(
    groups: Mapping[tuple[str, ...], list[GroupEntry]], keys: Sequence[str]
) -> dict[str, tuple[str | None, int]]:
    """Each dotted key that names an entry of a group, with its value, as ``_groups`` reads it,
    and its line; the last such entry wins, as at the top level of the body."""
    found: dict[str, tuple[str | None, int]] = {}
    for dotted in keys:
        *path, last = dotted.split(".")
        for key, value, line, _ in groups.get(tuple(path), ()):
            if key == last:
                found[dotted] = (value, line)
    return found


def _entry_key(written: str, syntax: AnnotationSyntax) -> str | None:
    """The key as written before an entry's key-value mark, quoted or a bare word; ``None`` for
    anything else."""
    key = written.strip(syntax.margin)
    read = syntax.quoted.fullmatch(key) or re.fullmatch(r"(\w+)", key)
    return read.group(1) if read else None


def _entry(
    text: str, start: int, end: int, inner: int, first: int, syntax: AnnotationSyntax
) -> GroupEntry | None:
    """The entry written from ``start`` to ``end`` as ``_groups`` reads it, ``inner`` the end of
    the last group closed inside it or -1; ``None`` for an empty one."""
    margin = syntax.margin
    written = text[start:end]
    if not written.strip(margin):
        return None
    at = start + len(written) - len(written.lstrip(margin))
    line = first + text.count("\n", 0, at)
    key, equals, value = written.partition(syntax.key_value)
    name, value = _entry_key(key, syntax), value.strip(margin)
    if not equals or name is None or not value:
        return None, None, line, False
    if inner >= 0 and text[inner:end].strip(margin):
        return None, None, line, False
    read = syntax.quoted.fullmatch(value) or syntax.nested.fullmatch(value)
    return name, read.group(1) if read else None, line, inner >= 0 and value[0] == syntax.groups[0]


def _has_children(rule: Rule, node: Node, parsed: ParsedFile) -> bool:
    """Whether the tree node has a direct child of each ``has_child`` type and each
    ``name_matches`` child, whose whole text matches that condition's pattern."""
    if rule.has_child:
        held = {c.type for c in node.children}
        if not all(kind in held for kind in rule.has_child):
            return False
    for child, pattern, nth in rule.name_matches:
        found = _child(node, child, nth)
        if found is None or not pattern.fullmatch(parsed.code_of(found)):
            return False
    return True


def _passes_where(
    rule: Rule,
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> bool:
    """Whether the tree node passes each of the rule's ``in_table`` and ``not_in_table``
    conditions, as ``_fires`` describes them."""
    named = _child(node, rule.name_child)
    name = None if named is None else text_of(named)
    if not _in_tables(rule.where, name, _name_groups(rule, node, parsed)):
        return False
    if any(isinstance(c, InTable) and c.fill for c in rule.where):
        holder = _holder(node, holders, rule_set, grammar, parsed)
        fills = {} if holder is None else {"enclosing_type": holder[0]}
        if rule.reference and named is not None and named.type in grammar.written:
            resolved = parsed.resolve(named, grammar)
            if resolved is not None:
                fills["qualified_name"] = resolved
        if not _fills_in_tables(rule.where, fills):
            return False
    return True


def _passes_within(
    rule: Rule,
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> bool:
    """Whether the tree nodes ``_holder_walk`` passes hold one of each ``within`` condition's
    types and none of the ``not_within`` types."""
    walked = _holder_walk(node, holders, rule_set, grammar, parsed)[0]
    passed: Set[str | FieldStep] = parsed.holder_walks[(node.id, id(holders))][3]
    steps = {t for t in chain(rule.not_within, *rule.within) if not isinstance(t, str)}
    if steps:
        filled = any(e[3] is not None and isinstance(e[3][2], str) for e in steps)
        passed |= _field_steps(
            node, walked, steps, _name_groups(rule, node, parsed) if filled else {}, parsed
        )
    return not (passed & rule.not_within or not all(passed & kinds for kinds in rule.within))


def _fires(
    rule: Rule,
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> bool:
    """Whether the tree node has a direct child of each of the rule's ``has_child`` types, has
    each ``name_matches`` child, whose whole text matches that condition's pattern, has among the
    tree nodes ``_holder_walk`` passes one of each ``within`` condition's types and none of the
    ``not_within`` types, and passes each ``in_table`` and ``not_in_table`` condition on the text
    of its name child, on a capture of those patterns, on ``enclosing_type``, the full name
    ``_holder`` gives the node's nearest enclosing type among ``holders``, or on a reference
    rule's ``qualified_name``, its name child resolved as a written name."""
    if not _has_children(rule, node, parsed):
        return False
    if rule.flow_tests and _flow_groups(rule, node, grammar, parsed) is None:
        return False
    # The table conditions are tested before the climb, which costs more.
    if rule.where and not _passes_where(rule, node, holders, rule_set, grammar, parsed):
        return False
    return not (rule.within or rule.not_within) or _passes_within(
        rule, node, holders, rule_set, grammar, parsed
    )


def _field_steps(
    node: Node,
    walked: Sequence[Node],
    steps: set[FieldStep],
    values: Mapping[str, str],
    parsed: ParsedFile,
) -> set[FieldStep]:
    """The entries among ``steps`` the climb from the node meets: a walked node of the entry's
    type, arrived at from the entry's field, on the first step when the entry is direct, with a
    child in the field of its ``with`` test that is of that test's kind and whose whole text
    matches its pattern, each ``{name}`` in it filled with that capture of ``values``."""
    found: set[FieldStep] = set()
    types = {entry[0] for entry in steps}
    child = node
    for step, parent in enumerate(walked):
        if parent.type not in types:
            child = parent
            continue
        field = next(
            (parent.field_name_for_child(i) for i, c in enumerate(parent.children) if c == child),
            None,
        )
        found |= {
            entry
            for entry in steps
            if (entry[0], entry[1]) == (parent.type, field)
            and (step == 0 or not entry[2])
            and (entry[3] is None or _has_tested_child(parent, *entry[3], values, parsed))
        }
        child = parent
    return found


def _has_tested_child(
    node: Node,
    field: str,
    kind: str,
    text: re.Pattern[str] | str | None,
    values: Mapping[str, str],
    parsed: ParsedFile,
) -> bool:
    """Whether the node has a child in the field of that kind, ``""`` for any, whose whole text
    matches the pattern, ``None`` for any. A text given as an expression has each ``{name}`` filled
    with that value, escaped, as one group; when a value it names is absent or empty, as a capture
    that took no text, or the filled expression does not compile, no child matches."""
    if isinstance(text, str):
        if not all(values.get(name) for name in value_names(text)):
            return False
        pattern = filled_pattern(text, values, grouped=True)
        if pattern is None:
            return False
    else:
        pattern = text
    return any(
        (not kind or c.type == kind) and (pattern is None or pattern.fullmatch(parsed.code_of(c)))
        for c in node.children_by_field_name(field)
    )


def _name_groups(rule: Rule, node: Node, parsed: ParsedFile) -> dict[str, str]:
    """The named groups of each of the rule's ``name_matches`` patterns that fits its child."""
    values: dict[str, str] = {}
    for child, pattern, nth in rule.name_matches:
        found = _child(node, child, nth)
        fits = pattern.fullmatch(parsed.code_of(found)) if found is not None else None
        if fits is not None:
            values.update({k: v for k, v in fits.groupdict().items() if v is not None})
    return values


def _flow_groups(
    rule: Rule, node: Node, grammar: Grammar, parsed: ParsedFile
) -> dict[str, str] | None:
    """The captures of the rule's conditions on what the code writes about a child at the node;
    ``None`` when one of them does not hold."""
    values: dict[str, str] = {}
    for test in rule.flow_tests:
        place = _child(node, test.child)
        if place is None or grammar.flow is None:
            return None
        found = flow_values(test, place, grammar.flow, parsed)
        if found is None:
            return None
        values.update(found)
    return values


def _argument(
    node: Node,
    key: str,
    grammar: Grammar,
    parsed: ParsedFile,
    holder: str | None,
    call: bool = False,
    qualified: bool = False,
) -> tuple[Node | None, str | None, str]:
    """The attribute's or, with ``call``, the call's argument at the key, ``None`` when missing;
    its text, as ``_literal`` reads it, or with ``qualified`` the full name of the scope its
    constant names, ``None`` when it has none; and the skipped row for no text."""
    value = argument_of(node, key, grammar, call)
    state: str | None
    if qualified:
        scope = _scope(value, grammar, parsed, holder) if value is not None else None
        name = scope[0] if scope is not None and scope[1] in grammar.constant_names_scope else None
        if value is None:
            state = _MISSING
        elif value.type == grammar.constant_access:
            state = _unscoped(value, grammar, parsed, holder)
        else:
            state = f"is a {value.type}, not a constant naming its scope"
        return value, name, f"argument {key} {state}"
    literal = _literal(value, grammar, parsed, holder, call) if value is not None else None
    if value is None:
        state = _MISSING
    elif literal == "":
        state = "is empty"
    elif value.type == grammar.constant_access:
        state = "is a class constant whose class gives it no written text in the project"
    else:
        state = "is not a text literal"
    return value, literal, f"argument {key} {state}"


def _literal(
    value: Node, grammar: Grammar, parsed: ParsedFile, holder: str | None, call: bool = False
) -> str | None:
    """The text of a text literal; for a class constant access, the text the run collected for
    that constant, its scope resolved as a written name, or else the enclosing class ``holder``
    when the grammar's enclosing scope texts name this one; ``None`` for any other node, any
    other scope, or a constant with no collected text."""
    if value.type != grammar.constant_access:
        return literal_of(value, grammar, call)
    scope = _scope(value, grammar, parsed, holder)
    return parsed.constants.get(scope) if scope is not None else None


def _scope(
    value: Node, grammar: Grammar, parsed: ParsedFile, holder: str | None
) -> tuple[str, str] | None:
    """For a class constant access, the full name of its scope, resolved as a written name, or
    the enclosing class ``holder`` when the grammar's enclosing scope texts name this one, and the
    constant's name; ``None`` for any other node or any other scope."""
    named = value.named_children
    if (
        value.type != grammar.constant_access
        or len(named) < 2
        or named[0].type not in grammar.constant_scope
        or named[-1].type not in grammar.constant_name
    ):
        return None
    if named[0].type in grammar.written:
        scope = parsed.resolve(named[0], grammar)
    elif text_of(named[0]) in grammar.constant_enclosing:
        scope = holder
    else:
        return None
    return (scope, text_of(named[-1])) if scope is not None else None


def _unscoped(value: Node, grammar: Grammar, parsed: ParsedFile, holder: str | None) -> str:
    """Why the constant access ``value`` names no scope, the checks of ``_scope`` and the names
    the grammar lists, in a row's words."""
    named = value.named_children
    if len(named) < 2 or named[-1].type not in grammar.constant_name:
        kind = named[-1].type if named else "nothing"
        return f"is a constant whose name is a {kind}, which constant_access.name does not list"
    scope, name = named[0], text_of(named[-1])
    if scope.type not in grammar.constant_scope:
        return (
            f"is a constant whose scope is a {scope.type}, which constant_access.scope does not "
            "list"
        )
    if scope.type not in grammar.written and text_of(scope) not in grammar.constant_enclosing:
        return (
            f"is a constant whose scope {text_of(scope)} is neither a written name nor a text "
            "constant_access.enclosing lists"
        )
    if _scope(value, grammar, parsed, holder) is None:
        return f"is a constant whose scope {text_of(scope)} resolves to no full name"
    return (
        f"names the constant {name}, which constant_access.names_scope does not list; names are "
        "compared exactly"
    )


def _collect(
    parsed: ParsedFile,
    grammar: Grammar,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    constants: dict[tuple[str, str], str],
) -> None:
    """Each class constant of the file whose value is a text literal into ``constants``, by the
    full name of its enclosing type declaration and its name; of two, the first read stays."""
    for node in parsed.by_type.get(grammar.constant_declaration, ()):
        named = node.named_children
        holder = _holder(node, holders, rule_set, grammar, parsed)
        if (
            len(named) < 2
            or holder is None
            or named[0].type not in grammar.constant_declared_name
            or named[-1].type not in grammar.constant_value
        ):
            continue
        text = literal_of(named[-1], grammar, call=True)
        if text is not None:
            constants.setdefault((holder[0], text_of(named[0])), text)


def _call_id(
    node: Node, rule: Rule, grammar: Grammar, parsed: ParsedFile, holder: str | None
) -> tuple[str | None, str]:
    """The bare id the rule's call argument gives at the node, ``None`` when it holds no text;
    and the skipped row for no text."""
    _, literal, row = _argument(
        node, rule.id_argument, grammar, parsed, holder, call=True, qualified=rule.id_qualified
    )
    return (_reshape(literal, rule.normalize, values=parsed.values) if literal else None), row


def _holder_rules(
    rule_set: RuleSet, filetype: str, within: frozenset[str]
) -> dict[str, tuple[Rule, ...]]:
    """The supported node rules with a ``body_child`` that read the file type, by declaration type.

    Only rules of the packs in ``within`` count, the rule's own pack and those it depends on, so
    another pack's rule on the same tree node never names the holder. Packs load dependencies
    first, so for one declaration type the rules are listed last loaded first: of the rules that
    fire on a node, the rule's own pack wins, else the dependency loaded last.
    """
    global _holders_of
    rules, known = _holders_of
    if rules is not rule_set.rules:
        rules, known = rule_set.rules, {}
        _holders_of = (rules, known)
    if (filetype, within) in known:
        return known[(filetype, within)]
    found: dict[str, tuple[Rule, ...]] = {}
    for other in rule_set.rules:
        if (
            other.supported
            and other.body_child
            and other.node_type
            and other.filetype == filetype
            and other.pack in within
        ):
            found[other.declaration] = (other, *found.get(other.declaration, ()))
    known[(filetype, within)] = found
    return found


#: The rules ``_holder_rules`` last read, held so their identity stays theirs, and its answers
#: for them by file type and packs.
_holders_of: tuple[
    tuple[Rule, ...], dict[tuple[str, frozenset[str]], dict[str, tuple[Rule, ...]]]
] = ((), {})


def _node_rules(
    rule_set: RuleSet, filetype: str, within: frozenset[str]
) -> dict[str, tuple[Rule, ...]]:
    """The supported node rules of the packs in ``within`` that read the file type, by declaration
    type, in load order."""
    global _node_rules_of
    rules, known = _node_rules_of
    if rules is not rule_set.rules:
        rules, known = rule_set.rules, {}
        _node_rules_of = (rules, known)
    if (filetype, within) not in known:
        found: dict[str, list[Rule]] = {}
        for rule in rule_set.rules:
            if (
                rule.supported
                and rule.node_type
                and rule.declaration
                and rule.filetype == filetype
                and rule.pack in within
            ):
                found.setdefault(rule.declaration, []).append(rule)
        known[(filetype, within)] = {name: tuple(held) for name, held in found.items()}
    return known[(filetype, within)]


#: The rules ``_node_rules`` last read, and its answers for them, as ``_holders_of`` holds them.
_node_rules_of: tuple[
    tuple[Rule, ...], dict[tuple[str, frozenset[str]], dict[str, tuple[Rule, ...]]]
] = ((), {})


def _mint_candidate(
    rule: Rule,
    node: Node,
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
    node_type: str,
    keep: Callable[[str], bool] | None,
    holders: Mapping[str, tuple[Rule, ...]],
) -> bool:
    """Whether the rule of ``_node_rules`` is one ``_minted`` tries on the tree node: of the wanted
    type, and firing there."""
    return bool(
        rule.node_type
        and rule.node_type == (node_type or rule.node_type)
        and (keep is None or keep(rule.node_type))
        and _fires(rule, node, holders, rule_set, grammar, parsed)
    )


def _minted(
    node: Node,
    holder: str | None,
    filetype: str,
    rule_set: RuleSet,
    within: frozenset[str],
    grammar: Grammar,
    parsed: ParsedFile,
    node_type: str = "",
    keep: Callable[[str], bool] | None = None,
) -> tuple[str, str | None] | None:
    """The id the first node rule that fires on the tree node and mints an id there gives it, and
    the declared name that rule reads, inside the type ``holder`` when there is one, of the type
    ``node_type`` when that is given, and of a type ``keep`` holds for when that is given.

    Only rules of the packs in ``within`` count, as in ``_holder_rules``. A rule that fires and
    mints no id passes the node to the next, for ``enclosing_method`` as for ``{declared: <type>}``.
    """
    holders = _holder_rules(rule_set, filetype, within)
    for rule in _node_rules(rule_set, filetype, within).get(node.type, ()):
        if not _mint_candidate(rule, node, rule_set, grammar, parsed, node_type, keep, holders):
            continue
        values = _names(node, rule, grammar, parsed)
        if values is None:
            continue
        if rule.id_argument:
            node_id, _ = _call_id(node, rule, grammar, parsed, holder)
        else:
            node_id = _node_id(
                rule, values if holder is None else {**values, "enclosing_type": holder}
            )
        if node_id is not None:
            namespace = namespace_of(rule_set.types, rule.node_type)
            return f"{namespace}::{node_id}", values.get("declared_name")
    return None


def _method(
    match: Node,
    holder: str | None,
    holders: Mapping[str, tuple[Rule, ...]],
    rule: Rule,
    rule_set: RuleSet,
    within: frozenset[str],
    grammar: Grammar,
    parsed: ParsedFile,
    allowed: Sequence[str] = (),
) -> tuple[str, str | None] | None:
    """The id and the declared name ``_minted`` gives the member of the enclosing type ``holder``
    that holds the match, as for an attribute's ``enclosing_method``; ``None`` outside a type, and
    when the match's nearest holder is no type with such a member, as a function in a method.

    With ``allowed``, the edge end's types, the node is of one of them or below one. Without, it
    is the first node of a type that is not internal, else the first node: an internal node is a
    rule's helper and does not name the member."""
    bodies = {other.body_child for rules in holders.values() for other in rules}
    passed, firing = _holder_walk(match, holders, rule_set, grammar, parsed)
    if holder is None or next(firing, None) is None:
        return None
    # The member sits in a body of the nearest holder, the last node passed.
    for member, parent in zip(passed, passed[1:-1], strict=False):
        if parent.type in bodies:
            return _member_node(member, holder, rule, rule_set, within, grammar, parsed, allowed)
    return None


def _member_node(
    member: Node,
    holder: str,
    rule: Rule,
    rule_set: RuleSet,
    within: frozenset[str],
    grammar: Grammar,
    parsed: ParsedFile,
    allowed: Sequence[str],
) -> tuple[str, str | None] | None:
    """The id and the declared name ``_minted`` gives the member, as ``_method`` chooses them."""
    if allowed:
        return _minted(
            member,
            holder,
            rule.filetype,
            rule_set,
            within,
            grammar,
            parsed,
            keep=lambda t: _allows(rule_set, t, allowed),
        )
    return _minted(
        member,
        holder,
        rule.filetype,
        rule_set,
        within,
        grammar,
        parsed,
        keep=lambda t: not rule_set.types[t].internal,
    ) or _minted(member, holder, rule.filetype, rule_set, within, grammar, parsed)


#: The longest text an attribute filled from a declaration's sources holds; the rest is cut.
_ATTRIBUTE_CAP = 300


def _read_attributes(
    templates: Sequence[tuple[str, str]], values: Mapping[str, Any], line: int
) -> tuple[tuple[str, str, int], ...]:
    """Each attribute of a declaration rule, on its node or an edge, at ``line``. A constant
    template is kept as written; one naming the id's sources is filled from ``values``, its
    whitespace runs made single spaces, cut at ``_ATTRIBUTE_CAP`` characters, and left out when
    that leaves no text."""
    read = []
    for name, template in templates:
        if not PLACEHOLDER.search(template):
            read.append((name, template, line))
            continue
        text = " ".join(str(_fill(template, values) or "").split())[:_ATTRIBUTE_CAP].rstrip()
        read += [(name, text, line)] if text else []
    return tuple(read)


def _name_values(
    node: Node, rule: Rule, grammar: Grammar, parsed: ParsedFile, values: dict[str, Any]
) -> bool:
    """Adds to ``values`` the declared name, its line and column and the full name ``_names``
    reads from the rule's name child and name path; ``False`` when the node has no such name."""
    name = node.child_by_field_name(rule.name_child) if rule.name_child else node
    for step in rule.name_path:
        name = _child(name, step) if name is not None else None
    if name is None:
        return False
    values["declared_name"], values[FIRE_LINE] = parsed.code_of(name), line_of(name)
    values[FIRE_COLUMN] = column_of(name)
    qualified = grammar.join(values)
    if qualified is not None:
        values["qualified_name"] = qualified
    return True


def _field_values(
    node: Node, rule: Rule, grammar: Grammar, parsed: ParsedFile, values: dict[str, Any]
) -> bool:
    """Adds to ``values`` the text of each node field the rule's id names, as ``_names`` reads
    it; ``False`` at a qualified field holding no written name."""
    for field in rule.fields:
        child = node.child_by_field_name(field)
        if child is not None and field in rule.qualified:
            child = _written_in(child, grammar)
            if child is None:
                return False
        if child is not None:
            written = parsed.resolve(child, grammar) if field in rule.qualified else None
            values[field] = written or parsed.code_of(child)
    return True


def _names(
    node: Node,
    rule: Rule,
    grammar: Grammar,
    parsed: ParsedFile,
    reads: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """The file's values and the namespace in force; with a name child the declared and the full
    name; ``line``, the line of the name child, of the first of ``reads`` that holds one, or else
    of the node, as text, and ``column``, the column of the name child or else of the node; the
    text of each node field the rule's id names, read as the name child, a qualified field read at
    its first written name; and the value a docblock source's group takes
    in the comment that is the node's previous sibling, or the first of ``reads`` when the caller
    read them already.

    ``None`` when the rule names a name child the node does not have, a qualified field holding no
    written name, or a docblock source the node has no comment for or the pattern does not match.
    A field the node lacks, a namespace from an absent value and a full name with an absent part
    are left out.
    """
    values: dict[str, Any] = dict(parsed.values)
    if not grammar.namespace_value or grammar.namespace_value in parsed.values:
        values["namespace"] = parsed.namespace_at(node)
    if (rule.name_child or rule.name_path) and not _name_values(
        node, rule, grammar, parsed, values
    ):
        return None
    if not _field_values(node, rule, grammar, parsed, values):
        return None
    if rule.docblock is not None:
        if reads is None:
            reads = _docblock_reads(node, rule, grammar, parsed)
        if not reads:
            return None
        values.update(reads[0])
    values[FIRE_LINE] = str(values.get(FIRE_LINE) or line_of(node))
    values[FIRE_COLUMN] = str(values.get(FIRE_COLUMN) or column_of(node))
    return values


def _split_matches(
    rule: Rule, matches: Sequence[re.Match[str]], stops: list[tuple[int, int]] | None = None
) -> Iterator[tuple[re.Match[str], dict[str, str | None], dict[str, int]]]:
    """Each match with its captures and the offset each starts at; with the rule's split, once per
    item of the split capture, which then holds the item, and with ``index``; with the split's
    item pattern, also with the value of its named group. A reading with the item pattern that
    stops where text other than whitespace remains adds to ``stops`` the offset it stopped at and
    the number of the item it stopped at."""
    for found in matches:
        captures = found.groupdict()
        starts = {name: found.start(name) for name in captures}
        if rule.split is None:
            yield found, captures, starts
            continue
        group, on = rule.split
        value = captures[group] or ""
        base = found.start(group)
        if rule.split_pattern:
            items, stop, stopped_at = _items_read(value, on, rule.split_pattern)
            if stops is not None and value[stop:].strip():
                stops.append((base + stop, stopped_at))
        else:
            items = [(n, offset, item, {}) for n, offset, item in _items(value, on)]
        for number, offset, item, picked in items:
            at = {group: base + offset, FIRE_INDEX: found.start()}
            at |= {name: base + start for name, (_, start) in picked.items()}
            read = {name: text for name, (text, _) in picked.items()}
            yield (
                found,
                {**captures, group: item, **read, FIRE_INDEX: str(number)},
                {**starts, **at},
            )


def _items_read(
    value: str, on: re.Pattern[str], item: re.Pattern[str]
) -> tuple[list[tuple[int, int, str, dict[str, tuple[str, int]]]], int, int]:
    """The items of ``value`` read from its start: an item where ``item`` matches, then a match of
    ``on`` right after it, then the next item. The reading stops where no item matches, or where
    ``on`` does not follow or takes no character. Each item with its number from 1, its offset and
    text, and its named group's value and offset in ``value``. An empty item, or one whose group is
    empty or took no part, is left out and still counts. Then the offset where the reading stopped,
    and the number of the item there: one not read, or one read where no separator follows, so
    perhaps only in part; 0 when no item matches at the start."""
    read = []
    at = number = 0
    while (fit := item.match(value, at)) is not None:
        number += 1
        picked = {name: (fit.group(name) or "", fit.start(name)) for name in item.groupindex}
        if fit.group() and all(text for text, _ in picked.values()):
            read.append((number, fit.start(), fit.group(), picked))
        sep = on.match(value, fit.end())
        if sep is None or sep.end() == sep.start():
            return read, fit.end(), number
        at = sep.end()
    return read, at, number + 1 if number else 0


def _items(value: str, on: re.Pattern[str]) -> list[tuple[int, int, str]]:
    """The items of ``value`` cut at each match of ``on``: each with its number from 1 and its
    offset in ``value``. An empty item is left out and still counts. A match of ``on`` that takes
    no character does not cut."""
    seps = ((sep.start(), sep.end()) for sep in on.finditer(value) if sep.end() > sep.start())
    cuts = [(0, 0), *seps, (len(value), 0)]
    pieces = [(cuts[i][1], cuts[i + 1][0]) for i in range(len(cuts) - 1)]
    return [(n, a, value[a:b]) for n, (a, b) in enumerate(pieces, 1) if b > a]


def _docblock_match_reads(
    found: re.Match[str],
    index: int,
    written: str,
    group: str,
    before: Node,
    text: str,
    rule: Rule,
    grammar: Grammar,
    parsed: ParsedFile,
) -> list[dict[str, Any]]:
    """The reads of one docblock match, ``index`` its number from 1 and ``written`` its group's
    value: one read, or with a split one per item."""
    items = _items(written, rule.split[1]) if rule.split else [(index, 0, written)]
    reads = []
    for number, _, item in items:
        resolved = parsed.resolve(before, grammar, item) if rule.docblock_qualified else None
        read: dict[str, Any] = {group: resolved or item}
        if rule.docblock_each:
            at = line_of(before) + text.count("\n", 0, found.start())
            read |= {FIRE_INDEX: str(index), FIRE_LINE: at}
        elif rule.split:
            read |= {FIRE_INDEX: str(number)}
        reads.append(read)
    return reads


def _docblock_reads(
    node: Node, rule: Rule, grammar: Grammar, parsed: ParsedFile
) -> list[dict[str, Any]]:
    """The value the rule's docblock source's group takes in the node's docblock, the comment
    ``_docblock`` gives, resolved when the source is qualified: from the first match only, or with
    ``each`` from every match in order, each with ``index``, its number from 1, and ``line``, the
    line where it starts. With a split, the first match's value gives one read per item, each with
    ``index``. A match whose group takes no part reads nothing and still counts; no comment reads
    nothing."""
    docblock = _docblock(node, grammar, rule.docblock_across)
    if rule.docblock is None or docblock is None:
        return []
    before, text = docblock
    [group] = rule.docblock.groupindex
    first = None if rule.docblock_each else rule.docblock.search(text)
    only = [first] if first else []
    matches = rule.docblock.finditer(text) if rule.docblock_each else only
    reads = []
    for index, found in enumerate(matches, 1):
        written = found.group(group)
        if written:
            reads += _docblock_match_reads(
                found, index, written, group, before, text, rule, grammar, parsed
            )
    return reads


def _each_members(node: Node, rule: Rule) -> list[Node]:
    """The nodes ``match.each`` counts as children, comments and other extras still among them;
    none when a step is absent."""
    if rule.each_child == ITSELF:
        return _reached_through([node], rule) if rule.each_through else list(node.named_children)
    steps = rule.each_path or (rule.each_child,)
    held: Node | None = node
    for step in steps[:-1]:
        held = _child(held, step) if held is not None else None
    if held is None:
        return []
    last = steps[-1]
    members = [c for c in held.children_by_field_name(last) if c.is_named]
    if not members and rule.each_path:
        members = [c for c in held.named_children if c.type == last][:1]
    if rule.each_through:
        return _reached_through(members, rule)
    if not members:
        return []
    if not any(member.type in rule.each_of for member in members):
        members = members[0].named_children
    return members


def _reached_through(members: Sequence[Node], rule: Rule) -> list[Node]:
    """The nodes of an ``of`` type among the members and under them, to any depth, in document
    order; the walk enters a node of a ``through`` type only."""
    reached, left = [], list(reversed(members))
    while left:
        node = left.pop()
        if node.type in rule.each_of:
            reached.append(node)
        if node.type in rule.each_through:
            left.extend(reversed(node.named_children))
    return reached


def _children_reads(node: Node, rule: Rule, parsed: ParsedFile) -> list[dict[str, Any]]:
    """With ``match.each``, the children the rule fires on, in order, each the value its pattern's
    group takes in the child's whole text, with ``index``, the child's number from 1, and ``line``
    and ``column``, its line and column. The path walks every step but its last as ``name_child``
    does; ``ITSELF`` is the matched node, whose named children are the children. The last step
    reaches the members of that field, or else the first named child of that
    type: when a member is of an ``of`` type, every member is a child; otherwise the children are
    the named children of the first member. With ``through``, the children are the nodes of an
    ``of`` type ``_reached_through`` finds. A comment or other extra is no child. A child of a
    type outside ``of``, that the pattern does not fit, or whose group is empty or took no part,
    reads nothing and still counts; an absent step reads nothing."""
    if rule.each_pattern is None:
        return []
    members = _each_members(node, rule)
    if not members:
        return []
    [group] = rule.each_pattern.groupindex
    reads = []
    counted = (child for child in members if not child.is_extra)
    for index, child in enumerate(counted, 1):
        written = parsed.code_of(child) if child.type in rule.each_of else None
        fits = None if written is None else rule.each_pattern.fullmatch(written)
        if fits is not None and fits.group(group):
            read = {group: fits.group(group), FIRE_INDEX: str(index), FIRE_LINE: line_of(child)}
            read[FIRE_COLUMN] = str(column_of(child))
            reads.append(read)
    return reads


#: The values a holder gives what it holds.
_ENCLOSING = frozenset({"enclosing_type", "enclosing_method"})


def _lacking(rule: Rule, grammar: Grammar, values: Mapping[str, Any]) -> set[str]:
    """The fields and values the id template names that are absent, a full name standing for its
    absent parts; an absent enclosing type or method is not one, since having none is not a gap.

    With an id pattern, its source and the values it names count too, and its captures do not; a
    source the pattern does not fit lacks nothing."""
    names = set(PLACEHOLDER.findall(rule.id_template)) - set(values)
    names -= _ENCLOSING
    if rule.id_pattern:
        pattern, source = _id_pattern(rule, values), values.get(rule.id_source)
        if pattern is not None and source is not None and pattern.search(source) is None:
            return set()
        captures = set(compile_unfilled(rule.id_pattern).groupindex)
        named = {rule.id_source, *value_names(rule.id_pattern)}
        names = names - captures | named - set(values)
    if "qualified_name" in names:
        names = names - {"qualified_name"} | {p for p in grammar.parts if p not in values}
    if "namespace" in names and grammar.namespace_value:
        names = names - {"namespace"} | {grammar.namespace_value}
    return names


def _holder(
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
    allowed: Sequence[str] = (),
) -> tuple[str, str, str] | None:
    """The full name, the node id and the tree node type of the nearest enclosing type
    declaration, or ``None``.

    A type declaration is a tree node a declaration rule with a ``body_child`` fires on, and that
    rule mints its id. A nearer node that holds such a body but no rule fires on, an anonymous
    class, ends the walk with ``None``. With ``allowed``, an edge end's types, the id is the first
    such rule's of one of them or below one, and ``None`` when no rule of them fires there.

    A holder whose rule has no full name or names ``enclosing_type`` in its id, a method or a
    nameless class, hands on its bare id as its full name, as ``_holder_values`` reads it.
    """
    passed, firing = _holder_walk(node, holders, rule_set, grammar, parsed)
    rule = next(firing, None)
    if rule is not None and allowed and not _allows(rule_set, rule.node_type, allowed):
        rule = next((r for r in firing if _allows(rule_set, r.node_type, allowed)), None)
    if rule is None:
        return None
    parent = passed[-1]
    found = _holder_values(parent, rule, holders, rule_set, grammar, parsed)
    node_id = _node_id(rule, found[0], empty_ok=True) if found is not None else None
    if found is None or node_id is None:
        return None
    values, held = found
    namespace = namespace_of(rule_set.types, rule.node_type)
    return node_id if held else values["qualified_name"], f"{namespace}::{node_id}", parent.type


def _holder_values(
    parent: Node,
    rule: Rule,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> tuple[dict[str, Any], bool] | None:
    """The values the holder rule mints the holder's id from, and whether the holder hands on
    that id rather than its full name; ``None`` when the holder has no such name.

    A holder whose rule has no full name or names ``enclosing_type`` in its id, a method or a
    nameless class, reads ``enclosing_type`` from its own holder and hands on its id. One whose
    id names ``enclosing_method`` reads it as its own fire does, with its own pack's rules."""
    values = _names(parent, rule, grammar, parsed)
    if values is None:
        return None
    named = PLACEHOLDER.findall(rule.id_template)
    held = "qualified_name" not in values or "enclosing_type" in named
    method = "enclosing_method" in named
    outer = _holder(parent, holders, rule_set, grammar, parsed) if held or method else None
    if outer is not None:
        values["enclosing_type"] = outer[0]
    if outer is not None and method:
        within = rule_set.within[rule.pack]
        member = _method(parent, outer[0], holders, rule, rule_set, within, grammar, parsed)
        if member is not None and member[1] is not None:
            values["enclosing_method"] = member[1]
    return values, held


def _unheld(reading: _Reading, match: Node) -> int | None:
    """The line of the match's nearest holder when the holder rule that fires there names an
    enclosing value it lacks, so it mints no id and hands on nothing; ``None`` otherwise."""
    grammar, parsed = reading.grammar, reading.parsed
    passed, firing = _holder_walk(match, reading.holders, reading.rule_set, grammar, parsed)
    rule = next(firing, None)
    if rule is None:
        return None
    found = _holder_values(passed[-1], rule, reading.holders, reading.rule_set, grammar, parsed)
    lacking = _ENCLOSING & set(PLACEHOLDER.findall(rule.id_template))
    if found is None or not lacking - set(found[0]):
        return None
    return line_of(passed[-1])


def _hands_on_id(reading: _Reading, match: Node) -> bool:
    """Whether the match's nearest holder hands on its own id rather than its full name, as
    ``_holder_values`` decides it."""
    grammar, parsed = reading.grammar, reading.parsed
    passed, firing = _holder_walk(match, reading.holders, reading.rule_set, grammar, parsed)
    rule = next(firing, None)
    if rule is None:
        return False
    found = _holder_values(passed[-1], rule, reading.holders, reading.rule_set, grammar, parsed)
    return found is not None and found[1]


def _holder_walk(
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> tuple[list[Node], Iterator[Rule]]:
    """The tree nodes from the node's parent up to its nearest holder, that holder last, and the
    holder rules that fire on it, in order.

    A holder is a tree node a rule among ``holders`` fires on. A nearer node that holds such a
    rule's body but no rule fires on, an anonymous class, ends the walk, last, with no rules; so
    does the root. A holder reached from a child its rule names under ``outside_body`` holds
    nothing of it, and the walk goes on. The walk is kept, since each rule on a node asks for it.
    """
    key = (node.id, id(holders))
    if key not in parsed.holder_walks:
        up, fired = _walk_up(node, holders, rule_set, grammar, parsed)
        parsed.holder_walks[key] = (holders, up, fired, frozenset(n.type for n in up))
    _, passed, rules, _ = parsed.holder_walks[key]
    if not rules:
        return passed, iter(())
    rest = (r for r in rules[1:] if _fires(r, passed[-1], holders, rule_set, grammar, parsed))
    return passed, chain(rules[:1], rest)


def _walk_up(
    node: Node,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> tuple[list[Node], tuple[Rule, ...]]:
    """What ``_holder_walk`` keeps: the nodes passed, and the holder's rules from the first that
    fires on it."""
    bodies = frozenset(rule.body_child for rules in holders.values() for rule in rules)
    passed: list[Node] = []
    below, parent = node, parsed.parent_of(node)
    while parent is not None:
        passed.append(parent)
        rules = holders.get(parent.type, ())
        outside = below.type
        if any(
            outside in r.outside_body and _fires(r, parent, holders, rule_set, grammar, parsed)
            for r in rules
        ):
            below, parent = parent, parsed.parent_of(parent)
            continue
        for at, rule in enumerate(rules):
            if _fires(rule, parent, holders, rule_set, grammar, parsed):
                return passed, tuple(rules[at:])
        if parsed.has_child_of(parent, bodies):
            break
        below, parent = parent, parsed.parent_of(parent)
    return passed, ()


def _entries(each: str | None, data: dict[str, Entry]) -> list[tuple[str | None, int, Any, bool]]:
    """Each place a rule fires: its key, its line, the mapping its key paths read inside, and
    whether its value is a mapping or empty.

    Without ``each`` that is the whole file once. With it, each entry of the mapping ``each``
    names, in file order. An entry whose value is text holds that text under ``TEXT`` alone, and
    any other value that is not a mapping is read as empty.
    """
    if each is None:
        return [(None, 1, data, True)]
    found = []
    for hit in resolve_path(data, each) if each else [Hit(data, 1, None)]:
        for key, entry in hit.value.items() if isinstance(hit.value, dict) else []:
            scope = {TEXT: entry} if isinstance(entry.value, str) else entry.value
            mapping = entry.value is None or isinstance(entry.value, dict)
            found.append((key, entry.line, scope if isinstance(scope, dict) else {}, mapping))
    return found


def _spec_found(
    rule: Rule,
    rule_set: RuleSet,
    spec: EdgeSpec,
    file: str,
    node_id: str,
    entry: tuple[str | None, int],
    data: dict[str, Entry],
    edges: list[FoundEdge],
    skipped: list[Skipped],
    paths: Mapping[str, str],
) -> tuple[bool, bool]:
    """The edges one edge spec of a fire finds, appended to ``edges``, with its row in
    ``skipped`` if it lost a value; whether it stated an edge, and whether its own filters removed
    every value it reached."""
    line = entry[1]
    lost: list[bool] = []
    ends = _ends(spec, data, entry, paths, lost)
    sources = [path for mode, path in spec.parts if mode not in ("entry", "file")] or [spec.key]
    keyed = {path for mode, path in spec.parts if mode == "each"}
    # A value that states nothing is as a key path that reaches nothing; an each part's key
    # states its value.
    reached = any(
        not _empty(hit.value, spec.each) or (path in keyed and hit.key is not None)
        for path in sources
        for hit in resolve_path(data, path)
    )
    filtered = spec.matches or spec.pattern or spec.listed_at or spec.not_matches
    # A value the edge's own filter removed is not one the rule failed to build. A filtered
    # edge with an end makes its edge: a type with no id namespace is refused at load.
    stated = reached and (not filtered or bool(lost))
    removed = bool(reached and filtered and not ends and not lost)
    if reached and (lost or (not ends and not filtered)):
        row = f"no {spec.kind} edge: {_empty_key(', '.join(sources))}"
        skipped.append((file, line, rule.name, row))
    for end, at, held in ends:
        edges.extend(_edges(rule, rule_set, spec, file, node_id, [(end, at)], None, held))
    return stated, removed


def _found(
    rule: Rule,
    rule_set: RuleSet,
    file: str,
    node_id: str,
    entry: tuple[str | None, int],
    data: dict[str, Entry],
    nodes: list[FoundNode],
    edges: list[FoundEdge],
    skipped: list[Skipped],
    paths: Mapping[str, str],
) -> bool:
    """The node or the edges one fire of the rule finds, appended to ``nodes`` or ``edges``;
    whether the edges' own filters removed every value they reached, so the fire lists no row.

    ``entry`` is the fire's key, ``None`` for a whole file, and its line. ``paths`` holds the
    names the fire's id may name, which an edge template may name too. A fire that makes no edge
    though a key path of one of its edges reached a value, and lists no edge, is listed in
    ``skipped``, unless each such edge's ``where``, ``pattern`` or ``listed_at`` removed every value
    it reached. An edge whose key path reached a value is listed when it lost a value as ``_ends``
    says, though its other values made ends, or when it gave no end and has no ``where``,
    ``pattern`` or ``listed_at``, which choose between edges; a key path that reaches nothing, or
    only values that state nothing, states no edge.
    """
    line = entry[1]
    types = rule_set.types
    if rule.node_type:
        namespace = namespace_of(types, rule.node_type)
        found = tuple(_attribute(data, name, path) for name, path in rule.attributes)
        nodes.append(
            FoundNode(
                id=f"{namespace}::{node_id}",
                type=rule.node_type,
                file=file,
                line=line,
                pack=rule.pack,
                rule=rule.name,
                confidence=rule.confidence,
                attributes=tuple(a for a in found if a is not None),
            )
        )
    before, stated, written, removed = len(edges), False, len(skipped), False
    for spec in rule.edges:
        spec_stated, spec_removed = _spec_found(
            rule, rule_set, spec, file, node_id, entry, data, edges, skipped, paths
        )
        stated = stated or spec_stated
        removed = removed or spec_removed
    if stated and len(edges) == before and len(skipped) == written:
        skipped.append((file, line, rule.name, _EMITTED_NOTHING))
    return removed and len(edges) == before and len(skipped) == written


def _own_namespace(
    rule: Rule, types: Mapping[str, Any], near: Sequence[str], whole: str
) -> str | None:
    """The id namespace of the fire's own end: ``""`` when ``whole`` names it, else the one of the
    rule's ``twin_type``, else the first of the kind's types at the near side."""
    if whole:
        return ""
    if rule.twin_type:
        return namespace_of(types, rule.twin_type)
    return next(iter(namespaces(types, near)))


def _end_edge(
    rule: Rule,
    spec: EdgeSpec,
    rule_set: RuleSet,
    file: str,
    this: str,
    end_at: tuple[str, int],
    candidates: tuple[str, ...],
    fallback: str | None,
    other: str | None,
    written: tuple[tuple[str, Any], ...],
) -> FoundEdge:
    """The edge between the id ``this`` and one composed end at its line, with its candidates."""
    end, at = end_at
    flipped = not spec.start
    composed = end if spec.full_id else f"{other}::{end}"
    candidates, miss_at, searched = _missed(spec, rule_set, candidates, end, fallback)
    composed = candidates[miss_at] if candidates else composed
    far_end = "source" if flipped else "target"
    return FoundEdge(
        kind=spec.kind,
        source=composed if flipped else this,
        target=this if flipped else composed,
        file=file,
        line=at,
        pack=rule.pack,
        rule=rule.name,
        confidence=rule.confidence,
        target_type="" if flipped else spec.to_type,
        source_type=spec.to_type if flipped else "",
        on_miss=far_end if spec.on_miss or spec.into else "",
        searched_for=end.partition("::")[2] if spec.full_id else searched,
        miss=spec.on_miss,
        into=_into(spec, rule_set.types),
        candidates=candidates,
        miss_at=miss_at,
        types_tried=spec.types,
        attributes=written,
    )


def _edges(
    rule: Rule,
    rule_set: RuleSet,
    spec: EdgeSpec,
    file: str,
    node_id: str,
    ends: list[tuple[str, int]],
    fallback: str | None = None,
    written: tuple[tuple[str, Any], ...] = (),
    whole: str = "",
) -> list[FoundEdge]:
    """One edge per composed end and its line, between it and the fire's own node, or the node of
    the id ``whole`` when it is given, each with the attributes ``written``.

    The composed end is the from end when the spec's ``start`` is ``""``. An end that is not a
    full id takes the id namespace of its ``type``, else the one of the kind's types at its side,
    and makes no edge when they have none.
    """
    kind = rule_set.edge_kinds[spec.kind]
    flipped = not spec.start
    near, far = (kind.to_types, kind.from_types) if flipped else (kind.from_types, kind.to_types)
    types = rule_set.types
    own = _own_namespace(rule, types, near, whole)
    other = (
        namespace_of(types, spec.to_type)
        if spec.to_type
        else next(iter(namespaces(types, far)), None)
    )
    found = []
    for end, at in ends:
        candidates = () if spec.full_id else _candidates(spec, types, end, fallback, other)
        if not spec.full_id and other is None and not candidates:
            continue
        this = whole or f"{own}::{node_id}"
        edge = _end_edge(
            rule, spec, rule_set, file, this, (end, at), candidates, fallback, other, written
        )
        found.append(edge)
    return found


def _filled(
    templates: Sequence[tuple[str, str]],
    values: Mapping[str, str],
    captures: Mapping[str, str | None] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Each attribute whose template ``_fill`` fills, with its value."""
    return tuple(
        (name, value)
        for name, template in templates
        if (value := _fill(template, values, captures)) is not None
    )


def _candidates(
    spec: EdgeSpec,
    types: Mapping[str, Any],
    end: str,
    fallback: str | None = None,
    far: str | None = None,
) -> tuple[str, ...]:
    """The id of the end under each of the spec's candidate types, in order, then the id of a
    different ``fallback`` name under each. An end of one type, or of none, takes ``to_type`` or
    else the namespace ``far`` as its one candidate when it has a fallback name."""
    spaces = [namespace_of(types, name) for name in spec.types]
    if fallback is None or fallback == end:
        return tuple(f"{space}::{end}" for space in spaces)
    if not spaces:
        untyped: list[str | None] = [far] if far else []
        spaces = [namespace_of(types, spec.to_type)] if spec.to_type else untyped
    return tuple(f"{space}::{name}" for name in (end, fallback) for space in spaces)


def _into(spec: EdgeSpec, types: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """The spec's ``boundary`` with the into node's whole id in place of its name."""
    if spec.into is None:
        return None
    name, kind, edge = spec.into
    return f"{namespace_of(types, kind)}::{name}", kind, edge


def _missed(
    spec: EdgeSpec,
    rule_set: RuleSet,
    candidates: tuple[str, ...],
    end: str,
    fallback: str | None,
) -> tuple[tuple[str, ...], int, str]:
    """The candidates with the id an end takes when none is mapped, that id's index, and the name
    it searched for: the end's own, or the fallback name under ``on_miss_name: fallback``. The id
    is the first candidate a boundary group lists, else the name under the namespace of
    ``to_type``, added last when no candidate has it."""
    second = spec.miss_fallback and candidates and fallback is not None and fallback != end
    name = str(fallback) if second else end
    if not candidates:
        return (), 0, name
    # _candidates lists the first name under each type, then the fallback name under each.
    missed = candidates[len(candidates) // 2 if second else 0]
    if spec.to_type:
        missed = f"{namespace_of(rule_set.types, spec.to_type)}::{name}"
    missed = next((c for c in candidates if c in rule_set.boundary), missed)
    if missed not in candidates:
        candidates = (*candidates, missed)
    return candidates, candidates.index(missed), name


def _within(pack: str, packs: Sequence[LoadedPack]) -> frozenset[str]:
    """The pack's name and the name of every pack it depends on, directly or not."""
    depends = {p.name.pack: [d.partition("@")[0] for d in p.manifest.depends] for p in packs}
    seen: set[str] = set()
    pending = [pack]
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            pending.extend(depends.get(name, []))
    return frozenset(seen)


def _enclosers(
    rule: Rule, rule_set: RuleSet, packs: Sequence[LoadedPack]
) -> list[tuple[Rule, bool]]:
    """Each declaration rule, in rule order, that can give a reference rule's match its enclosing
    node, whatever the file, and whether it is of the rule's pack or a pack it depends on."""
    within = _within(rule.pack, packs)
    return [
        (other, other.pack in within)
        for other in rule_set.rules
        if other.supported
        and other.declaration
        and other.node_type
        and other.filetype == rule.filetype
        and (other.pack in within or rule.pack in other.encloses_for)
        and all(
            _allows(rule_set, other.node_type, rule_set.edge_kinds[spec.kind].from_types)
            for spec in rule.edges
        )
    ]


#: The declaration rules that may enclose a reference, by declaration type, each with the holder
#: rules its pack sees.
_Enclosers = Mapping[str, list[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]]


@dataclass(frozen=True, slots=True)
class _Referring:
    """What every fire of one reference rule on one file shares beyond its reading: the rules
    that may enclose a reference, the pack's tables, whether an edge's to end reads the name
    child, whether an edge names a template, and whether an edge needs an enclosing declaration."""

    declared: _Enclosers
    tables: Mapping[str, Mapping[str, str]]
    reads_name: bool
    templated: bool
    needed: bool


def _reference_enclosers(
    reading: _Reading,
    packs: Sequence[LoadedPack],
    selected: Mapping[tuple[str, str], set[str]],
    enclosers: Sequence[tuple[Rule, bool]],
) -> _Enclosers:
    """The enclosing rules that read the file, by declaration type: those that take the
    reference rule's pack's place first, then the pack's own."""
    rule, rule_set, file = reading.rule, reading.rule_set, reading.file
    declared: dict[str, list[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]] = {}
    enclosing_rules: dict[str, list[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]] = {}
    for other, own in enclosers:
        if file not in selected[(other.pack, other.name)]:
            continue
        if own:
            declared.setdefault(other.declaration, []).append((other, reading.holders))
        else:
            theirs = _holder_rules(rule_set, rule.filetype, _within(other.pack, packs))
            enclosing_rules.setdefault(other.declaration, []).append((other, theirs))
    for declaration, taking in enclosing_rules.items():
        declared[declaration] = [*taking, *declared.get(declaration, ())]
    return declared


def _reference_fires(reading: _Reading) -> Iterator[tuple[Node, dict[str, Any]]]:
    """Each fire of a reference rule on the file: the matched node and what the fire reads of
    its children. The fires of one match come together."""
    rule = reading.rule
    for match in reading.parsed.by_type.get(rule.reference, ()):
        if not _fires(
            rule, match, reading.holders, reading.rule_set, reading.grammar, reading.parsed
        ):
            continue
        reads = _children_reads(match, rule, reading.parsed) if rule.each_pattern else [{}]
        for read in reads:
            yield match, read


def _reference_place(
    reading: _Reading, referring: _Referring, match: Node, skipped: list[Skipped]
) -> tuple[Any, ...] | None:
    """What the fires of one match share, found once; ``None``, its row listed, when the match
    makes nothing."""
    rule, rule_set, file = reading.rule, reading.rule_set, reading.file
    grammar, parsed = reading.grammar, reading.parsed
    reads_name = referring.reads_name
    line = line_of(match)
    written = _child(match, rule.name_child)
    if written is not None and text_of(written) in rule.skip_names:
        return None
    member = _child(match, rule.member_child) if rule.member_child else None
    if (
        written is None
        or (reads_name and written.type not in grammar.written)
        or (rule.member_child and member is None)
        or (reads_name and rule.whole_written and not _all_written(written, grammar.written))
    ):
        skipped.append((file, line, rule.name, _unnamed(rule, written)))
        return None
    source: str | None = ""
    if referring.needed:
        source = _enclosing(match, referring.declared, rule_set, grammar, parsed)
    if source is None:
        skipped.append((file, line, rule.name, _NO_HOLDER))
        return None
    known = {"namespace": parsed.namespace_at(match)}
    values = {}
    if referring.templated:
        values = _template_values(
            match, rule, reading.holders, rule_set, reading.within, grammar, parsed
        )
    return written, member, source, known, values


def _reference_name(
    reading: _Reading,
    match: Node,
    shared: tuple[Any, ...],
    spec: EdgeSpec,
    values: Mapping[str, Any],
) -> tuple[str | None, str | None, str, str | None]:
    """What one edge of a reference rule reads at a fire, before it is resolved: the name, the
    name as written when the name child gives it, the reason a missing name has, and the id the
    edge starts at, ``None`` when it has none."""
    rule, grammar, parsed = reading.rule, reading.grammar, reading.parsed
    written, member, source = shared[:3]
    separator = spec.separator or grammar.separator
    reason = _undeclared(text_of(written))
    # A name_matches group that took no part fills as empty, as in a text rule's template.
    groups = {g: values.get(g) for _, pattern, _ in rule.name_matches for g in pattern.groupindex}
    start = source if spec.from_template is None else _fill(spec.from_template, values, groups)
    if spec.template is not None or start is None:
        name = _fill(spec.template, values, groups) if start is not None else None
        unfilled = spec.template if start is not None else spec.from_template
        return name, None, _no_value(unfilled, values, written), start
    if spec.key:
        holder = _holder(match, reading.holders, reading.rule_set, grammar, parsed)
        enclosing = holder[0] if holder else None
        _, name, row = _argument(
            match, spec.key, grammar, parsed, enclosing, call=True, qualified=spec.qualified
        )
        name = name or None
        return name, None, reason if name is not None else row, start
    name = parsed.resolve(written, grammar, table=spec.imports_table)
    as_written = text_of(written)
    if name is not None and member is not None:
        name = separator.join((name, text_of(member)))
        as_written = separator.join((as_written, text_of(member)))
    return name, as_written, reason, start


def _no_value(template: str | None, values: Mapping[str, Any], written: Node) -> str:
    """The skipped row of a reference rule's template end that ``_fill`` left unfilled."""
    missing = [name for name in PLACEHOLDER.findall(template or "") if name not in values]
    if "enclosing_type" in missing:
        return "this code is in no type the map holds, so an edge has nothing to start at"
    said = " or ".join(name.replace("_", " ") for name in missing)
    return f"the code does not say the {said} of {_shown(text_of(written))}, so the map has no edge"


def _unnamed(rule: Rule, written: Node | None) -> str:
    """The skipped row of a reference rule's name child that is absent or no written name."""
    if written is None:
        return f"the code writes no {rule.name_child} here, so the map has no edge"
    return (
        f"the {rule.name_child} {_shown(text_of(written))} is not a plain written name, so the "
        "rule cannot say what it is and the map has no edge"
    )


def _undeclared(name: str) -> str:
    """The skipped row of a name no resolution step of a rule gives a target."""
    return (
        f"nothing here declares or imports {_shown(name)} in a way the rule reads, so the map has "
        "no edge"
    )


def _shown(text: str) -> str:
    """Source text as a skipped row quotes it: on one line, in back quotes, and cut at 60."""
    line = " ".join(text.split())
    return f"`{line if len(line) <= 60 else line[:57] + '...'}`"


def _reference_end(
    reading: _Reading,
    referring: _Referring,
    match: Node,
    shared: tuple[Any, ...],
    spec: EdgeSpec,
    values: Mapping[str, Any],
) -> tuple[str | None, str | None, str, str | None]:
    """What one edge of a reference rule reads at a fire: the name, resolved, a different name
    its fallback steps give, the reason a missing name has, and the id the edge starts at."""
    name, as_written, reason, start = _reference_name(reading, match, shared, spec, values)
    if name is None:
        return None, None, reason, start
    separator = spec.separator or reading.grammar.separator
    bindings = reading.parsed.bindings_at(match.start_byte, spec.imports_table)
    known, tables = shared[3], referring.tables
    fallback = None
    if spec.fallback:
        fallback = resolve_name(
            as_written or name, spec.fallback, separator, bindings, known, tables=tables
        )
    if spec.resolve:
        name = resolve_name(name, spec.resolve, separator, bindings, known, tables=tables)
    return name, fallback, reason, start


def _reference_edge(
    reading: _Reading,
    spec: EdgeSpec,
    name: str,
    start: str,
    fallback: str | None,
    line: int,
    values: Mapping[str, Any],
) -> FoundEdge:
    """The edge a reference rule makes from ``start`` to the name it read."""
    rule, types = reading.rule, reading.rule_set.types
    kind = reading.rule_set.edge_kinds[spec.kind]
    far = next(iter(namespaces(types, kind.to_types)), None)
    candidates = () if spec.full_id else _candidates(spec, types, name, fallback, far)
    candidates, miss_at, searched = _missed(spec, reading.rule_set, candidates, name, fallback)
    if spec.from_template is not None:
        start = f"{next(iter(namespaces(types, kind.from_types)))}::{start}"
    if spec.full_id:
        target_id = name
    elif candidates:
        target_id = candidates[miss_at]
    else:
        target_id = f"{far}::{name}"
    return FoundEdge(
        kind=spec.kind,
        source=start,
        target=target_id,
        file=reading.file,
        line=line,
        pack=rule.pack,
        rule=rule.name,
        confidence=rule.confidence,
        target_type=spec.to_type,
        on_miss="target" if spec.on_miss or spec.into else "",
        searched_for=searched,
        miss=spec.on_miss,
        into=_into(spec, types),
        candidates=candidates,
        miss_at=miss_at,
        types_tried=spec.types,
        attributes=_filled(spec.attributes, values),
    )


def _written_line(
    reading: _Reading, match: Node, shared: tuple[Any, ...], spec: EdgeSpec, line: int
) -> int:
    """The line that writes the name of an edge's end, ``line``, the fire's own, when none does:
    the last line of the name child, since a name over several lines ends with its last part; the
    argument's line; or, of a template end, the line where the last capture it names starts, the
    ``from`` end's when both are templates."""
    rule = reading.rule
    if match.start_point[0] == match.end_point[0]:
        return line
    if spec.template is None:
        if spec.key:
            value = argument_of(match, spec.key, reading.grammar, True)
            return line if value is None else line_of(value)
        named: Node = shared[1] or shared[0]
        return line_of(named) + text_of(named).count("\n")
    for name in reversed(PLACEHOLDER.findall(spec.from_template or spec.template)):
        if rule.each_pattern is not None and name in rule.each_pattern.groupindex:
            return line
        for child, pattern, nth in rule.name_matches:
            at = _child(match, child, nth) if name in pattern.groupindex else None
            text = text_of(at) if at is not None else ""
            fits = pattern.fullmatch(text) if at is not None else None
            if at is not None and fits is not None and fits.start(name) >= 0:
                return line_of(at) + text.count("\n", 0, fits.start(name))
    return line


def _list_once(rows: Iterable[Skipped], listed: set[Skipped], skipped: list[Skipped]) -> None:
    """Append each row not yet in ``listed`` to ``skipped``, once."""
    for once in rows:
        if once not in listed:
            listed.add(once)
            skipped.append(once)


def _reference_fire(
    reading: _Reading,
    referring: _Referring,
    match: Node,
    shared: tuple[Any, ...],
    line: int,
    values: Mapping[str, Any],
    listed: set[Skipped],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> bool:
    """Append the edges of one fire of a reference rule, and a skipped row for each edge without
    a name or a start; whether it fired. When no edge reads a name, each reason is listed once
    per match and the rule does not fire."""
    rule, file = reading.rule, reading.file
    ends = [_reference_end(reading, referring, match, shared, spec, values) for spec in rule.edges]
    if ends and not any(name for name, _, _, _ in ends):
        # No name depends on the child: list the row once per match, at the match's line.
        at = line_of(match) if rule.each_pattern else line
        reasons = dict.fromkeys(reason for _, _, reason, _ in ends)
        _list_once(((file, at, rule.name, reason) for reason in reasons), listed, skipped)
        return False
    for spec, (name, fallback, reason, start) in zip(rule.edges, ends, strict=True):
        if not name or start is None:
            skipped.append((file, line, rule.name, f"edge {spec.kind}: {reason}"))
            continue
        at = _written_line(reading, match, shared, spec, line)
        edge = _reference_edge(reading, spec, name, start, fallback, at, values)
        edges.append(edge if at == line else replace(edge, fired_at=line))
    return True


def _references(
    rule: Rule,
    rule_set: RuleSet,
    grammar: Grammar,
    file: str,
    parsed: ParsedFile,
    packs: Sequence[LoadedPack],
    selected: Mapping[tuple[str, str], set[str]],
    enclosers: Sequence[tuple[Rule, bool]],
    edges: list[FoundEdge],
    skipped: list[Skipped],
) -> int:
    """One edge per spec for each tree node of the rule's reference type; the number of fires.

    The edge runs from the node the nearest enclosing declaration was given: a tree node that a
    declaration rule of the rule's pack, or of a pack it depends on, gives a map node in this file,
    of a type each edge kind of the rule allows at its from end. A declaration rule whose
    ``encloses_for`` names the rule's pack counts too, ahead of those at the same tree node, and
    mints the id its own pack gives. ``selected`` holds the files each declaration rule reads, by
    pack and rule name.
    The name is the text of the name child, a written name the grammar resolves; a member child's
    text follows it, joined with the end's separator or the grammar's. An end that reads the call's
    argument takes that argument's text literal instead, unresolved by the grammar. The end's own
    steps then run on that name. A reference with no enclosing declaration, whose name child is not
    a written name, or holds a node that is not one under ``whole_written``, whose argument is
    missing, empty or not a text literal, or that no step gives a name, makes nothing and is listed
    in ``skipped``. A name child written exactly as one of the rule's ``skip_names``, written name
    or not, or a match failing a ``name_matches`` condition, makes nothing, is not listed and is
    not a fire. An edge sits at the line that writes its end's name. ``enclosers`` are the
    declaration rules that can enclose the reference, as ``_enclosers`` gives them.
    """
    within = _within(rule.pack, packs)
    holders = _holder_rules(rule_set, rule.filetype, within)
    reading = _Reading(rule, rule_set, grammar, file, parsed, within, holders)
    templated = any(
        s.template is not None or s.from_template is not None or s.attributes for s in rule.edges
    )
    referring = _Referring(
        declared=_reference_enclosers(reading, packs, selected, enclosers),
        tables=rule_set.tables.get(rule.pack, {}),
        # The name child must be a written name only when an edge's to end reads it.
        reads_name=any(spec.template is None for spec in rule.edges),
        templated=templated,
        # An edge whose from end is a template needs no enclosing declaration.
        needed=any(spec.from_template is None for spec in rule.edges),
    )
    fired = 0
    placed: tuple[Node, tuple[Any, ...] | None] | None = None
    listed: set[Skipped] = set()
    for match, read in _reference_fires(reading):
        line = read.pop(FIRE_LINE, None) or line_of(match)
        if placed is None or placed[0] is not match:
            placed, listed = (match, _reference_place(reading, referring, match, skipped)), set()
        shared = placed[1]
        if shared is None:
            continue
        values = {**shared[4], **read, FIRE_LINE: str(line)} if templated else {}
        fired += _reference_fire(
            reading, referring, match, shared, line, values, listed, edges, skipped
        )
    return fired


def _template_values(
    match: Node,
    rule: Rule,
    holders: Mapping[str, tuple[Rule, ...]],
    rule_set: RuleSet,
    within: frozenset[str],
    grammar: Grammar,
    parsed: ParsedFile,
) -> dict[str, str]:
    """The values a reference rule's templates read at the match: the named groups of each of its
    ``name_matches`` conditions; ``enclosing_type``, the full name of the nearest enclosing type
    declaration; and ``enclosing_method``, the declared name of that type's member holding the
    match. A value the match lacks is left out."""
    values = {
        **_name_groups(rule, match, parsed),
        **(_flow_groups(rule, match, grammar, parsed) or {}),
    }
    holder = _holder(match, holders, rule_set, grammar, parsed)
    if holder is not None:
        values["enclosing_type"] = holder[0]
        method = _method(match, holder[0], holders, rule, rule_set, within, grammar, parsed)
        if method is not None and method[1] is not None:
            values["enclosing_method"] = method[1]
    return values


def _all_written(node: Node, written: frozenset[str]) -> bool:
    """Whether every named node below the node has a type among the written names."""
    return all(c.type in written and _all_written(c, written) for c in node.named_children)


def _allows(rule_set: RuleSet, name: str, allowed: Sequence[str]) -> bool:
    """Whether the type or one of its ancestors is among the allowed types."""
    seen: set[str] = set()
    while name not in allowed and name in rule_set.types and name not in seen:
        seen.add(name)
        name = rule_set.types[name].parent or ""
    return name in allowed


def _child(node: Node, name: str, nth: int = 0) -> Node | None:
    """The node's child in the field ``name``, else its first named child of that type; with
    ``nth``, its nth named child of that type, the field not read; the node for ``ITSELF``."""
    if name == ITSELF:
        return node
    if nth:
        return next(islice((c for c in node.named_children if c.type == name), nth - 1, None), None)
    found = node.child_by_field_name(name)
    return found or next((c for c in node.named_children if c.type == name), None)


def _written_in(node: Node, grammar: Grammar) -> Node | None:
    """The node if it is a written name, else the first written name below it, depth first."""
    if node.type in grammar.written:
        return node
    return next(filter(None, (_written_in(c, grammar) for c in node.named_children)), None)


def _first_fired(
    node: Node,
    declared: Mapping[str, Sequence[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> tuple[Rule | None, Mapping[str, tuple[Rule, ...]]]:
    """The first declaration rule listed for the node's type that fires on it, with the holder
    rules it is listed beside; ``None`` and no holders when none fires."""
    for listed, beside in declared.get(node.type, ()):
        if _fires(listed, node, beside, rule_set, grammar, parsed):
            return listed, beside
    return None, {}


def _enclosing(
    node: Node,
    declared: Mapping[str, Sequence[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> str | None:
    """The id the nearest enclosing tree node a declaration rule maps was given, or ``None``.

    The id is minted as the first declaration rule that fires on the node mints it, each rule with
    the holder rules it is listed beside; an ancestor it mints no id for is passed, and so is one
    whose rule names under ``outside_body`` the child the node is reached from.
    """
    below, parent = node, node.parent
    while parent is not None:
        rule, holders = _first_fired(parent, declared, rule_set, grammar, parsed)
        if rule is not None and below.type in rule.outside_body:
            rule = None
        values = _names(parent, rule, grammar, parsed) if rule is not None else None
        if rule is not None and values is not None:
            holder = _holder(parent, holders, rule_set, grammar, parsed)
            if holder is not None:
                values["enclosing_type"] = holder[0]
            node_id = _node_id(rule, values)
            if node_id is not None:
                return f"{namespace_of(rule_set.types, rule.node_type)}::{node_id}"
        below, parent = parent, parent.parent
    return None


def _same(left: Any, right: Any) -> bool:
    return type(left) is type(right) and bool(left == right)


def _holds(
    data: dict[str, Entry],
    source: str,
    mapping: bool,
    condition: KeyEquals | HasKey | IdMatches | IsMapping,
) -> bool:
    """Whether one condition other than a table test holds; ``source`` is what ``id_matches``
    searches and ``mapping`` what ``is_mapping`` compares."""
    if isinstance(condition, IsMapping):
        return mapping is condition.value
    if isinstance(condition, IdMatches):
        return condition.pattern.search(source) is not None
    hits = resolve_path(data, condition.path)
    if isinstance(condition, HasKey):
        return bool(hits)
    equal = any(_same(hit.value, condition.value) for hit in hits) or (
        condition.value is None and not hits
    )
    return equal is not condition.negate


def _attribute(data: dict[str, Entry], name: str, path: str) -> tuple[str, Any, int] | None:
    hits = resolve_path(data, path)
    return (name, plain(hits[0].value), hits[0].line) if hits else None


def _empty(value: Any, each: bool = False) -> bool:
    """Whether the value states nothing: null, an empty list or mapping, or, read with ``each``,
    one whose every item states nothing."""
    if isinstance(value, (list, dict)) and each:
        items = value if isinstance(value, list) else value.values()
        return all(_empty(item.value) for item in items)
    return value is None or value in ([], {})


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    return str(value).lower() if isinstance(value, bool) else str(value)


#: An end value, the line of the key or item that states it, and the edge's attributes there.
_End = tuple[str, int, tuple[tuple[str, Any], ...]]


def _end_items(spec: EdgeSpec, hit: Hit) -> list[Hit]:
    """The values one key hit states: each item of a list or mapping read with ``each``, else the
    hit itself."""
    items = hit.value if spec.each and isinstance(hit.value, list) else None
    if spec.each and isinstance(hit.value, dict):
        items = list(hit.value.values())
    return [Hit(i.value, i.line, None) for i in items] if items else [hit]


def _filtered(spec: EdgeSpec, raw: str) -> bool:
    """Whether the edge's own ``matches`` or ``not_matches`` filter leaves the value out."""
    return (spec.matches is not None and not fnmatchcase(raw, spec.matches)) or any(
        fnmatchcase(raw, glob) for glob in spec.not_matches
    )


def _end_matches(spec: EdgeSpec, raw: str) -> list[dict[str, str]]:
    """The values one end text gives a template: the text under the key's name, with the named
    groups of each match of the edge's pattern when it has one."""
    name = part_name("key", spec.key)
    if spec.pattern is None:
        return [{name: raw}]
    found = spec.pattern.finditer(raw) if spec.each else [spec.pattern.search(raw)]
    return [
        {name: raw, **{k: v for k, v in m.groupdict().items() if v is not None}}
        for m in found
        if m is not None
    ]


def _item_ends(
    spec: EdgeSpec,
    item: Hit,
    paths: Mapping[str, str],
    given: tuple[tuple[str, Any], ...],
    ends: list[_End],
    lost: list[bool],
) -> None:
    """Add to ``ends`` each end one item states, and to ``lost`` an item for each value it loses."""
    if _empty(item.value):
        return
    raw = _text(item.value)
    if raw is None:
        lost.append(True)
        return
    if _filtered(spec, raw):
        return
    for values in _end_matches(spec, raw):
        end = _fill(spec.template, {**paths, **values}) if spec.template is not None else raw
        if end is not None:
            ends.append((end, item.line, given))
        else:
            lost.append(True)


def _ends(
    spec: EdgeSpec,
    data: dict[str, Entry],
    entry: tuple[str | None, int],
    paths: Mapping[str, str],
    lost: list[bool] | None = None,
) -> list[_End]:
    """Each end value the edge names, with the line of the key or item that states it and the
    edge's attributes there. A template may also name what the fire's id may name. ``lost`` gains an
    item for each value left out for a cause other than the edge's own filter; a value that states
    nothing, as ``_empty`` says, is left out without one."""
    lost = [] if lost is None else lost
    if spec.parts:
        return _composed(spec, data, entry, paths, lost)
    ends: list[_End] = []
    for hit, item_hit in _paired_hits(data, spec.key):
        given = _edge_values(spec.attributes, data, item_hit)
        for item in _end_items(spec, hit):
            _item_ends(spec, item, paths, given, ends, lost)
    return ends


def _paired_hits(data: dict[str, Entry], path: str) -> list[tuple[Hit, Hit | None]]:
    """Each place the key path reaches, in ``resolve_path``'s order, with the list item it lies in:
    the hit of the path cut after its last star, ``None`` when no segment is a star."""
    split = split_item(path) if path else None
    if split is None:
        return [(hit, None) for hit in resolve_path(data, path)]
    prefix, rest = split
    return [
        (hit, item)
        for item in resolve_path(data, prefix)
        for hit in (resolve_path(item.value, rest) if rest else [item])
    ]


def _edge_values(
    attributes: Sequence[tuple[str, str]], data: dict[str, Entry], item: Hit | None
) -> tuple[tuple[str, Any], ...]:
    """Each attribute of a data rule's edge whose key path reaches a text, number or true or false
    value first: a path with a star read inside the list ``item`` of the end, which the rule's
    check has made the same list, else read in the fire's ``data``."""
    found = []
    for name, path in attributes:
        split = split_item(path)
        if split is None:
            hits = resolve_path(data, path)
        elif item is None:
            hits = []
        else:
            hits = resolve_path(item.value, split[1]) if split[1] else [item]
        value = plain(hits[0].value) if hits else None
        if value is not None and not isinstance(value, (dict, list)):
            found.append((name, value))
    return tuple(found)


def _key_part(data: dict[str, Entry], path: str) -> tuple[str, int] | None:
    """The text and line of the first value a fixed part's key path reaches; ``None`` when it
    reaches none or the value is not text."""
    hits = resolve_path(data, path)
    if hits and _text(hits[0].value) is not None:
        return str(_text(hits[0].value)), hits[0].line
    return None


def _composed_parts(
    spec: EdgeSpec,
    data: dict[str, Entry],
    entry: tuple[str | None, int],
    lost: list[bool],
) -> tuple[dict[str, str], list[tuple[Hit, Hit | None]] | None, int] | None:
    """The fixed part values, the each hits and the line the list form's parts give; ``None`` when
    the form gives no edge, after a lost value goes into ``lost``."""
    fixed: dict[str, str] = {}
    each: list[tuple[Hit, Hit | None]] | None = None
    line = 0
    for mode, path in spec.parts:
        if mode == "file":
            line = entry[1]
            continue
        if mode == "entry":
            if entry[0] is None:
                return None
            fixed[part_name(mode, path)], line = entry[0], line or entry[1]
            continue
        if mode == "each":
            each = _paired_hits(data, path)
            continue
        found = _key_part(data, path)
        if found is None:
            lost.append(True)
            return None
        fixed[part_name(mode, path)], line = found[0], line or found[1]
    return fixed, each, line


def _each_key(spec: EdgeSpec, hit: Hit, lost: list[bool]) -> str | None:
    """The key one each entry gives the template; ``None`` when it gives none or the edge's filter
    leaves it out, after a lost value goes into ``lost``."""
    key = hit.key if hit.key is not None else _text(hit.value)
    if key is None:
        lost.extend([] if _empty(hit.value) else [True])
        return None
    text = str(key)
    if (spec.matches is not None and not fnmatchcase(text, spec.matches)) or any(
        fnmatchcase(text, glob) for glob in spec.not_matches
    ):
        return None
    return text


def _composed(
    spec: EdgeSpec,
    data: dict[str, Entry],
    entry: tuple[str | None, int],
    paths: Mapping[str, str],
    lost: list[bool],
) -> list[_End]:
    """The list form: one template over several key sources, one edge per matched each entry.

    An ``entry`` part is the fire's own key, at its line; a whole-file fire has none. With
    ``listed_at``, an end that is not an item of the list at that key path gives no edge. A fixed
    part the file lacks, an each item that is neither a key nor text, and a template left without a
    value each lose the value into ``lost``; a ``listed_at`` path the file lacks lists nothing, so
    it removes every end as a filter does.
    """
    parts = _composed_parts(spec, data, entry, lost)
    if parts is None:
        return []
    fixed, each, line = parts
    listed = None
    if spec.listed_at is not None:
        listed = {_text(item.value) for item in resolve_path(data, f"{spec.listed_at}.*")}
    ends = []
    for hit, item in each if each is not None else [(Hit(None, line, None), None)]:
        values = {**paths, **fixed}
        if each is not None:
            key = _each_key(spec, hit, lost)
            if key is None:
                continue
            values["key"] = key
        end = _fill(spec.template, values)
        if end is None:
            lost.append(True)
        elif listed is None or end in listed:
            ends.append((end, hit.line, _edge_values(spec.attributes, data, item)))
    return ends


#: What a skipped row says of an edge end that is the place its code is written in.
_NO_PLACE = {
    "enclosing_class": "the code is in no class, function or method the map holds",
    "enclosing_method": "the code is in no function or method the map holds",
    "enclosing_file": "the map holds no thing for the file",
}


def _no_end(named: str) -> str:
    """Why an end a skipped row names as ``named`` gave no node."""
    if named in _NO_PLACE:
        return _NO_PLACE[named]
    if named.startswith("{declared: "):
        return f"no rule makes a {named[len('{declared: ') : -1]} of the code there"
    return f"{named} gives no name there"


def _blank(names: Sequence[str]) -> str:
    """Why a value built from ``names``, a match's captures or values, is not built."""
    return f"{', '.join(names)} matched empty text"


def _empty_key(path: str) -> str:
    return f"the value under {path} is empty or not text"


@cache
def _template_parts(template: str) -> tuple[str, ...]:
    """The template cut at its names: text, name, text, and so on."""
    return tuple(PLACEHOLDER.split(template))


def _fill(
    template: str | None,
    values: Mapping[str, str],
    captures: Mapping[str, str | None] | None = None,
) -> str | None:
    """The template with each ``{name}`` replaced; ``None`` when a name has no value.

    ``captures`` are the match's: one that took no part fills as empty text when another capture
    the template names took part, and the template is ``None`` otherwise.
    """
    if template is None:
        return None
    if not captures:
        parts = list(_template_parts(template))
        for at in range(1, len(parts), 2):
            if parts[at] not in values:
                return None
            parts[at] = values[parts[at]]
        return "".join(parts)
    names = PLACEHOLDER.findall(template)
    unfilled = [name for name in names if name not in values]
    if any(captures.get(name, "") is not None for name in unfilled):
        return None
    if unfilled and all(captures.get(name) is None for name in names):
        return None
    return PLACEHOLDER.sub(lambda found: values.get(found.group(1), ""), template)


def _node_id(rule: Rule, values: Mapping[str, str], *, empty_ok: bool = False) -> str | None:
    """The rule's bare id: its template filled from ``values``, then each normalize step applied.

    ``None`` when the template names a key ``values`` lacks, or when the filled text is empty and
    ``empty_ok`` is false; the empty test comes before any normalize step. An id pattern runs
    first: searched in the text of its source, its named captures join ``values``; ``None`` when
    the source or a value the pattern names is absent, or the pattern does not fit.
    """
    if rule.id_pattern:
        pattern, source = _id_pattern(rule, values), values.get(rule.id_source)
        found = pattern.search(source) if pattern is not None and source is not None else None
        if found is None:
            return None
        values = {**values, **{k: v for k, v in found.groupdict().items() if v is not None}}
    filled = _fill(rule.id_template, values)
    if filled is None or not (filled or empty_ok):
        return None
    return _reshape(filled, rule.normalize, values=values)


_UNFILLED = "the pattern {} does not compile once its values are filled in"


def _uncompiled(
    rule: Rule, rule_set: RuleSet, info: FileInfo, values: Mapping[str, str]
) -> list[str]:
    """Each normalize step's pattern the rule fills from the file's values, and its file type's
    path values fill from the settings values, whose pattern and ``with`` text name only values
    given and whose pattern does not compile once they are filled in: the step does not run on the
    file. An import's step counts only for a rule that reads the imports."""
    tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
    grammar = rule_set.grammars[rule.filetype] if tree else None
    imports = grammar.imports if grammar is not None and _reads_imports(rule, grammar) else ()
    steps = [
        *rule.normalize,
        *(step for value in rule.values for step in value.normalize),
        *(step for entry in imports for step in entry.normalize),
    ]
    filled = [(step.pattern, made, values) for step, made in steps]
    paths = (step for value in info.path_values for step in value.normalize)
    filled += [(step.pattern, made, rule_set.values) for step, made in paths]
    return sorted(
        {
            pattern
            for pattern, made, given in filled
            if value_names(pattern)
            and all(name in given for name in (*value_names(pattern), *value_names(made)))
            and filled_pattern(pattern, given) is None
        }
    )


def _unfilled_id_pattern(rule: Rule, values: Mapping[str, str]) -> bool:
    """Whether the rule's id pattern names only values given and does not compile once they are
    filled in."""
    names = value_names(rule.id_pattern)
    return bool(names) and all(n in values for n in names) and _id_pattern(rule, values) is None


def _id_pattern(rule: Rule, values: Mapping[str, str]) -> re.Pattern[str] | None:
    """The rule's id pattern, each ``{name}`` filled with that value as literal text; ``None`` when
    a value it names is absent or the filled pattern does not compile."""
    return filled_pattern(rule.id_pattern, values)


def file_rule_matches(
    listings: Listings,
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
    folders: Mapping[str, tuple[str, ...]],
    selection: Selection,
) -> dict[str, bool]:
    """Each file a file rule of ``run_file_rules`` matches, chosen as it chooses them with no rule
    run, and whether a rule that matches it reads its content.

    A rule reads content when it searches text, reads the tree, or reads the data for ``where``,
    ``attributes``, ``edges`` or ``each``; any other rule takes the file's path alone.
    """
    matched: dict[str, bool] = {}
    picked: dict[_PickKey, _Picked] = {}
    types = FileTypes.build(packs, selection.extensions)
    for rule in rule_set.rules:
        if not rule.supported or rule.matches_type:
            continue
        reads = bool(
            rule.text is not None
            or rule.declaration
            or rule.attribute
            or rule.annotation
            or rule.reference
            or rule.where
            or rule.attributes
            or rule.edges
            or rule.each is not None
        )
        for file, _, _ in _matches(listings, rule, types, folders, selection, set(), set(), picked):
            matched[file] = matched.get(file, False) or reads
    return matched


def rules_without_files(
    listings: Listings,
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
    folders: Mapping[str, tuple[str, ...]],
    selection: Selection,
    idle: set[tuple[str, str]],
) -> tuple[tuple[str, str, str, str], ...]:
    """Each file rule among ``idle`` whose file pattern cannot select a file its folders hold of
    its type and ending, chosen as ``run_file_rules`` chooses them, as its pack, its name, its
    pattern and the reason.

    A name is matched as its stem, without its folder and its claimed ending, so a pattern that
    holds a ``/``, or that fits no stem and fits a whole name with its ending, is named for it. A
    rule whose folders hold no such file, or whose pattern fits no name for another reason, is
    not: a project often lacks a kind of file a rule reads.
    """
    found = []
    picked: dict[_PickKey, _Picked] = {}
    types = FileTypes.build(packs, selection.extensions)
    for rule in rule_set.rules:
        if not rule.supported or rule.matches_type or (rule.pack, rule.name) not in idle:
            continue
        if _matches(listings, rule, types, folders, selection, set(), set(), picked):
            continue
        directories = tuple(sorted({path for name in rule.folders for path in folders[name]}))
        candidates = [
            f"{stem}.{ending}"
            for _, stem, _, ending in picked[(directories, rule.filetype)][2]
            if not rule.endings or ending in rule.endings
        ]
        whole = next((name for name in candidates if fnmatchcase(name, rule.glob)), None)
        if candidates and "/" in rule.glob:
            reason = "names are matched without their folder, and it holds a /"
        elif whole is not None:
            reason = f"names are matched without their ending, and it matches {whole} with it"
        else:
            continue
        found.append((rule.pack, rule.name, rule.glob, reason))
    return tuple(sorted(found))


_PickKey = tuple[tuple[str, ...], str]
#: The files read, the files removed, and each file read with its stem, its types and ending.
_Picked = tuple[list[str], list[str], list[tuple[str, str, frozenset[str], str]]]


def _matches(
    listings: Listings,
    rule: Rule,
    types: FileTypes,
    folders: Mapping[str, tuple[str, ...]],
    selection: Selection,
    read: set[str],
    removed: set[str],
    picked: dict[_PickKey, _Picked],
) -> list[tuple[str, str, frozenset[str]]]:
    """The files the rule reads, each with its stem and the names of the types claiming it.

    ``picked`` holds, for the run, each directory list and file type already selected, so the
    folders are listed and the files claimed once.
    """
    directories = tuple(sorted({path for name in rule.folders for path in folders[name]}))
    if (directories, rule.filetype) not in picked:
        kept, dropped = select_files(listings, directories, rule.filetype, types, selection)
        claims = []
        for file in kept:
            claimed = types.claim(posixpath.basename(file))
            names, stem = claimed if claimed is not None else (frozenset(), "")
            claims.append((file, stem, names, posixpath.basename(file)[len(stem) + 1 :]))
        picked[(directories, rule.filetype)] = (kept, dropped, claims)
    kept, dropped, claims = picked[(directories, rule.filetype)]
    read.update(kept)
    removed.update(dropped)
    return [
        (file, stem, names)
        for file, stem, names, ending in claims
        if fnmatchcase(stem, rule.glob) and (not rule.endings or ending in rule.endings)
    ]


#: The pattern key each engine function that calls a rutter's pattern applies, as an author writes
#: the key, by the function's code, or by its code and its caller's: what ``PatternTooSlow``
#: names. A function that calls two keys names both.
PATTERN_KEYS: dict[CodeType | tuple[CodeType, CodeType], str] = {
    _outside.__code__: "match.text",
    (_outside.__code__, _spans.__code__): "spans.open",
    _tokens.__code__: "spans.balance",
    _sections.__code__: "sections.open or sections.close",
    _path_values.__code__: "path_values.pattern",
    _captured.__code__: "id_matches",
    _holds.__code__: "id_matches",
    _fills_in_tables.__code__: "in_table.pattern",
    _docblock.__code__: "match.docblock_across or identity.comment_run",
    _annotation.__code__: "annotation.line_prefix",
    _annotation_entry.__code__: "annotation.line_prefix",
    _entry_key.__code__: "annotation",
    _entry.__code__: "annotation",
    _fires.__code__: "name_matches",
    _has_children.__code__: "name_matches",
    _name_groups.__code__: "name_matches",
    _has_tested_child.__code__: "with.text",
    _items_read.__code__: "split.item or split.on",
    _items.__code__: "split.on",
    _docblock_reads.__code__: "docblock",
    _children_reads.__code__: "each.pattern",
    _lacking.__code__: "id.pattern",
    _node_id.__code__: "id.pattern",
    _ends.__code__: "edges.pattern",
    _end_matches.__code__: "edges.pattern",
    _reshape.__code__: "normalize.replace",
}
