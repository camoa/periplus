"""Step three: run the supported rules over the selected files and count each fire."""

from __future__ import annotations

import posixpath
import re
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from functools import partial
from itertools import chain, islice, product
from typing import Any

from tree_sitter import Node

from periplus.engine.packload import (
    PLACEHOLDER,
    TEXT,
    Condition,
    EdgeSpec,
    FileInfo,
    HasKey,
    IdMatches,
    InTable,
    IsMapping,
    KeyEquals,
    Rule,
    RuleSet,
    Value,
    _reads_imports,
    namespace_of,
    namespaces,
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
    Grammar,
    ParsedFile,
    argument_of,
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
    "Skipped",
    "file_rule_matches",
    "run_file_rules",
    "run_map_rules",
    "withhold_found",
]

#: One match that made nothing because its id argument is missing or not a text literal: the file,
#: the line of the attribute or annotation, the rule and the reason.
Skipped = tuple[str, int, str, str]

#: A docblock annotation value that is read: text in double quotes, or a nested annotation whose
#: body is one such text; its name is word characters and those of the grammar's separator.
_QUOTED = re.compile(r'"([^"]*)"')
_NESTED = r'@[\w{}]+\([\s*]*"([^"]*)"[\s*]*\)'

#: What is stripped around a key or a value of an annotation body: space and the docblock's stars.
_MARGIN = " \t\r\n*"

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
    root = listings.root
    nodes: list[FoundNode] = []
    edges: list[FoundEdge] = []
    fires: dict[tuple[str, str], int] = {}
    contents: dict[str, dict[str, Entry]] = {}
    trees: dict[str, ParsedFile] = {}
    texts: dict[str, str] = {}
    paths: dict[tuple[str, str], dict[str, str]] = {}
    sections: dict[tuple[str, str], list[tuple[str, int, int]]] = {}
    spans: dict[tuple[str, str], list[Span]] = {}
    matched: dict[tuple[tuple[str, str], str, int, tuple[str, ...]], list[re.Match[str]]] = {}
    bound: dict[str, list[tuple[int, str, str]]] = {}
    read: set[str] = set()
    removed: set[str] = set()
    filtered: set[tuple[str, str]] = set()
    skipped: list[Skipped] = []
    selected: dict[tuple[str, str], set[str]] = {}
    file_types = FileTypes.build(packs, selection.extensions)
    picked: dict[_PickKey, _Picked] = {}
    picking = (file_types, folders, selection, read, removed, picked)
    constants: dict[tuple[str, str], str] = {}
    # Every file a tree rule reads is parsed and its constants collected before any rule runs, so
    # a constant declared in a file read after its use is found.
    for rule in rule_set.rules:
        grammar = rule_set.grammars.get(rule.filetype)
        tree_rule = rule.declaration or rule.attribute or rule.annotation or rule.reference
        if not (rule.supported and rule.text is None and tree_rule and grammar):
            continue
        if not grammar.constant_declaration:
            continue
        info = rule_set.files.get(rule.filetype, FileInfo())
        holders = _holder_rules(rule_set, rule.filetype, frozenset(p.name.pack for p in packs))
        for file, _, _ in _matches(listings, rule, *picking):
            own = (file, rule.filetype)
            if own not in paths:
                paths[own] = {**rule_set.values, **_path_values(file, info, rule_set, folders)}
            if file not in trees:
                trees[file] = parse_file(
                    read_file(root / file, file), grammar, paths[own], constants
                )
                _collect(trees[file], grammar, holders, rule_set, constants)
    for rule in sorted(rule_set.rules, key=lambda one: not one.bindings):
        if not rule.supported or rule.matches_type:
            continue
        fired = 0
        info = rule_set.files.get(rule.filetype, FileInfo())
        # Each file's patterns that do not compile once filled, and the fires before the file.
        unfilled: list[tuple[str, list[str], int]] = []
        enclosing: list[tuple[Rule, bool]] | None = None
        within = _within(rule.pack, packs)
        timed = f"rule {rule.name} of rutter {rule.pack}"
        for file, stem, _ in _matches(listings, rule, *picking):
            watch.begin(timed, file)
            own = (file, rule.filetype)
            if own not in paths:
                paths[own] = {**rule_set.values, **_path_values(file, info, rule_set, folders)}
            unfilled.append((file, _uncompiled(rule, rule_set, info, paths[own]), fired))
            if rule.text is not None:
                if file not in texts:
                    texts[file] = load_text(root / file, file)
                if own not in sections:
                    watch.begin(f"the sections of file type {rule.filetype}", file)
                    sections[own] = _sections(texts[file], info.sections)
                    spans[own] = _spans(
                        texts[file],
                        info.spans,
                        sections[own],
                        partial(_span_begins, watch, file),
                    )
                    watch.begin(timed, file)
                # Rules that share a pattern, as anchored rules do, search the file once.
                searched = (own, rule.text.pattern, rule.text.flags, rule.reads_sections)
                if searched not in matched:
                    reads = rule.reads_sections
                    matched[searched] = list(_outside(rule.text, texts[file], sections[own], reads))
                stemmed = {**paths[own], "file_stem": stem}
                read_from = (texts[file], stemmed, sections[own], spans[own])
                made = (nodes, edges, bound.setdefault(file, []), skipped)
                fired += _texts(rule, matched[searched], rule_set, file, read_from, *made)
                continue
            if rule.declaration or rule.attribute or rule.annotation or rule.reference:
                grammar = rule_set.grammars[rule.filetype]
                if file not in trees:
                    source = read_file(root / file, file)
                    trees[file] = parse_file(source, grammar, paths[own], constants)
                tree = (grammar, file, trees[file], within)
                if rule.reference:
                    for other in rule_set.rules:
                        owner = (other.pack, other.name)
                        if other.supported and other.declaration and owner not in selected:
                            hits = _matches(listings, other, *picking)
                            selected[owner] = {found[0] for found in hits}
                    if enclosing is None:
                        enclosing = _enclosers(rule, rule_set, packs)
                    found_in = (selected, enclosing, edges, skipped)
                    fired += _references(
                        rule, rule_set, grammar, file, trees[file], packs, *found_in
                    )
                elif rule.annotation:
                    found = (nodes, edges, skipped)
                    fired += _annotations(rule, rule_set, *tree, *found)
                elif rule.attribute:
                    found = (nodes, edges, skipped)
                    fired += _attributes(rule, rule_set, *tree, *found)
                else:
                    fired += _declarations(rule, rule_set, *tree, nodes, edges, skipped)
                continue
            data: dict[str, Entry] = {}
            if rule.where or rule.attributes or rule.edges or rule.each is not None:
                if file not in contents:
                    named = file_types.named(rule.filetype)
                    form = min((k.format for k in named if k.reader == "data"), default=None)
                    contents[file] = DATA_READERS[form or SHORT_FORM_FORMAT](root / file, file)
                data = contents[file]
            for key, line, scope, mapping in _entries(rule.each, data):
                if not all(
                    _holds(scope, key or stem, mapping, c)
                    for c in rule.where
                    if not isinstance(c, InTable)
                ) or (rule.where and _captured(rule.where, key or stem, {}) is None):
                    continue
                fired += 1
                values = {**paths[own], "file_stem": stem}
                values.update({} if key is None else {"key": key})
                for value in rule.values:
                    given = _value(value, values)
                    if given is not None:
                        values[value.name] = given
                node_id = _fill(rule.id_template, values)
                if node_id is None:
                    continue
                node_id = _reshape(node_id, rule.normalize, values=values)
                fire = (key, line)
                lists = (nodes, edges, skipped)
                if _found(rule, rule_set, file, node_id, fire, scope, *lists, paths[own]):
                    filtered.add((rule.pack, rule.name))
        watch.end()
        # A step runs only where the rule fires, so a file it fired nothing on lists no row.
        ends = [start for _, _, start in unfilled[1:]] + [fired] if unfilled else []
        for (file, patterns, start), end in zip(unfilled, ends, strict=True):
            if end > start:
                skipped.extend((file, 1, rule.name, _UNFILLED.format(p)) for p in patterns)
        fires[(rule.pack, rule.name)] = fired
    broken = sorted(file for file, parsed in trees.items() if parsed.broken)
    opened = sorted({*contents, *trees, *texts})
    return nodes, edges, fires, opened, read, removed, broken, sorted(skipped), filtered


def run_map_rules(
    rule_set: RuleSet, nodes: Sequence[FoundNode], edges: Sequence[FoundEdge]
) -> tuple[
    list[FoundNode], list[FoundEdge], dict[tuple[str, str], int], list[MapPass], list[Skipped]
]:
    """Run every supported map rule over what the file rules found, in passes, until a pass adds
    nothing; return the nodes and edges the map rules made, each map rule's fires, the passes,
    and a skipped row for each rule that would start from, or follow a ``node`` step to, a node a
    map rule made with an id no file rule found, and for each attribute write whose target no rule
    found or has a type its declaration's ``on`` does not reach.

    A pass reads the map as it stood when the pass began, rules in load order and nodes in id
    order, so a rule reads what another made only in a later pass. The ids a map rule reads are
    fixed by the file rules: each node they found and each end of their edges, an end with
    candidate ids on the first a rule found. A rule matches such a node that a rule found of its
    ``node_type`` or a type below it; it reads an edge whose two ends are such ids, and never an end
    a map rule composed that is no such id. So the records the passes can make are finite and the
    last pass adds none.

    A fire is one matched node that each ``where`` pattern fits and from which no ``unless`` chain
    reaches a node, with one node its ``follow`` reaches, that makes a node or edge record no pass
    made before. A fire makes one record at each location of the matched node, or, when a ``place``
    step placed its result, at each location of the edge that step walked. An ``unless`` chain
    reads the pass's map too, so an edge a later pass makes does not take back an earlier fire.
    An ``unless_matched`` chain runs from the node ``follow`` reached, with its captures, and when
    it reaches a node that one result makes nothing. An ``edge_attribute`` step reads the values
    the file rules wrote on an edge, never a map rule's, so its values are finite too.

    A rule that marks its node ``resolution`` runs only in one last pass, after a pass of the
    others added nothing, and reads the map as it stood then: a mark is never taken back, so it
    must not be made before a pass that would resolve the place. One pass, not passes, because
    such rules may read each other's nodes where a file rule found the same id.
    """
    rules = [
        rule
        for rule in rule_set.rules
        if rule.supported and rule.matches_type and not rule.withholds
    ]
    if not rules:
        return [], [], {}, [], []
    marking = [rule for rule in rules if any(name == "resolution" for name, _ in rule.templates)]
    active, last = [rule for rule in rules if rule not in marking], False
    found = {node.id for node in nodes}
    ends = [_landed_end(edge, found) for edge in edges]
    known = found | {end for edge in ends for end in (edge.source, edge.target)}
    # Only the file rules' values: a value a map rule wrote, read back, could grow every pass.
    held = _edge_values_of(ends)
    placing = any(_places(rule.follow) for rule in rules)
    made_nodes: list[FoundNode] = []
    made_edges: list[FoundEdge] = []
    seen: set[FoundNode | FoundEdge] = set()
    fires = {(rule.pack, rule.name): 0 for rule in rules}
    passes: list[MapPass] = []
    missed: set[tuple[str, str, str]] = set()
    skips: set[Skipped] = set()
    while True:
        typed: dict[str, set[str]] = {}
        places: dict[str, set[tuple[str, int]]] = {}
        for node in (*nodes, *made_nodes):
            if node.id in known and not node.attribute_only:
                typed.setdefault(node.id, set()).add(node.type)
                places.setdefault(node.id, set()).add((node.file, node.line))
        found = set(typed)
        out: dict[tuple[str, str, str], set[str]] = {}
        # The places of each edge a step walks, by kind, from and to, for a place step.
        walked: dict[tuple[str, str, str], set[tuple[str, int]]] = {}
        for edge in (*ends, *(_landed_end(edge, found) for edge in made_edges)):
            if edge.source in known and edge.target in known:
                out.setdefault(("edge", edge.kind, edge.source), set()).add(edge.target)
                out.setdefault(("incoming_edge", edge.kind, edge.target), set()).add(edge.source)
                if placing:
                    walked.setdefault((edge.kind, edge.source, edge.target), set()).add(
                        (edge.file, edge.line)
                    )
        by_type: dict[str, set[str]] = {}
        for node_id, names in typed.items():
            for name in names:
                by_type.setdefault(name, set()).add(node_id)
        # The ids of each matched type and the types below it, in id order, as of the pass start.
        candidates: dict[str, list[str]] = {}
        added: list[FoundNode | FoundEdge] = []
        fired: list[tuple[str, str, int]] = []
        for rule in active:
            count = 0
            if rule.matches_type not in candidates:
                allowed = (t for t in by_type if _allows(rule_set, t, (rule.matches_type,)))
                ids = set[str]().union(*(by_type[t] for t in allowed))
                candidates[rule.matches_type] = sorted(ids)
            for node_id in candidates[rule.matches_type]:
                values = _captured(rule.where, node_id, dict(rule_set.values))
                if values is None or any(
                    _follow(chain, node_id, dict(values), known, out, None, held)
                    for chain in rule.unless
                ):
                    continue
                misses: set[str] = set()
                followed = _follow(rule.follow, node_id, values, known, out, misses, held)
                missed.update((rule.name, node_id, miss) for miss in misses)
                for reached, captured, placed in followed:
                    if any(
                        _follow(chain, reached, dict(captured), known, out, None, held)
                        for chain in rule.unless_matched
                    ):
                        continue
                    made = [
                        record
                        for place in sorted(walked[placed] if placed else places[node_id])
                        for record in _made(
                            rule, rule_set, node_id, reached, captured, place, typed, skips
                        )
                    ]
                    new = [record for record in made if record not in seen]
                    seen.update(new)
                    added.extend(new)
                    count += bool(new)
            if count:
                fired.append((rule.pack, rule.name, count))
                fires[(rule.pack, rule.name)] += count
        passes.append((len(passes) + 1, tuple(fired)))
        made_nodes.extend(record for record in added if isinstance(record, FoundNode))
        made_edges.extend(record for record in added if isinstance(record, FoundEdge))
        if added and not last:
            continue
        if marking and not last:
            active, last = marking, True
            continue
        return (
            made_nodes,
            made_edges,
            fires,
            passes,
            sorted({*_unread(rules, rule_set, made_nodes, known, missed, places), *skips}),
        )


def withhold_found(
    rule_set: RuleSet, nodes: Sequence[FoundNode], edges: Sequence[FoundEdge]
) -> tuple[list[FoundNode], list[FoundEdge], dict[tuple[str, str], int]]:
    """Run every supported map rule that withholds, once, over what the file rules found, before
    the passes; return the nodes and edges left, and each such rule's fires.

    A rule matches, follows and blocks as a map rule in a pass does, on the file rules' map. Each
    result names a node, the matched one or the one ``follow`` reached; at each location of the
    matched node, every node record of that id and every edge record with that node at an end is
    taken out. A fire is one result that names a node and location no fire named before. Every
    rule reads the map as the file rules made it, so no rule sees what another took out.
    """
    rules = [rule for rule in rule_set.rules if rule.supported and rule.withholds]
    if not rules:
        return list(nodes), list(edges), {}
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
    fires: dict[tuple[str, str], int] = {}
    for rule in rules:
        count = 0
        allowed = (t for t in by_type if _allows(rule_set, t, (rule.matches_type,)))
        for node_id in sorted(set[str]().union(*(by_type[t] for t in allowed))):
            values = _captured(rule.where, node_id, dict(rule_set.values))
            if values is None or any(
                _follow(chain, node_id, dict(values), known, out, None, held)
                for chain in rule.unless
            ):
                continue
            followed = _follow(rule.follow, node_id, values, known, out, None, held)
            for reached, captured, _ in followed:
                if any(
                    _follow(chain, reached, dict(captured), known, out, None, held)
                    for chain in rule.unless_matched
                ):
                    continue
                named = node_id if rule.withholds == "this_node" else reached
                new = {(named, file, line) for file, line in places[node_id]} - taken
                taken |= new
                count += bool(new)
        fires[(rule.pack, rule.name)] = count
    kept = [node for node in nodes if (node.id, node.file, node.line) not in taken]
    left = [
        edge
        for edge, landed in zip(edges, ends, strict=True)
        if (landed.source, edge.file, edge.line) not in taken
        and (landed.target, edge.file, edge.line) not in taken
    ]
    return kept, left, fires


_READ_ONLY = "a map rule reads only nodes whose ids the file rules found"


def _unread(
    rules: Sequence[Rule],
    rule_set: RuleSet,
    made: Sequence[FoundNode],
    known: set[str],
    missed: set[tuple[str, str, str]],
    places: Mapping[str, set[tuple[str, int]]],
) -> list[Skipped]:
    """A row for each rule whose ``node_type`` and ``where`` fit a node a map rule made with an id
    no file rule found, at that node's place, and for each ``node`` step that named such a node,
    at the place of the node the rule matched."""
    unread = {node.id: node for node in made if node.id not in known}
    why = "{} {}, which map rule {}/{} made; " + _READ_ONLY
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
    for name, start, miss in missed:
        if miss in unread:
            maker = unread[miss]
            rows.update(
                (file, line, name, why.format("follows to", miss, maker.pack, maker.rule))
                for file, line in places[start]
            )
    return sorted(rows)


def _landed_end(edge: FoundEdge, found: set[str]) -> FoundEdge:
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


#: The texts each edge attribute holds on an edge, by the edge's kind, from and to, and its name.
_EdgeValues = Mapping[tuple[str, str, str, str], set[str]]


def _edge_values_of(edges: Iterable[FoundEdge]) -> dict[tuple[str, str, str, str], set[str]]:
    """The text of each attribute value the edges hold, by kind, from, to and attribute name; a
    value with no text is left out."""
    found: dict[tuple[str, str, str, str], set[str]] = {}
    for edge in edges:
        for name, value in edge.attributes:
            text = _text(value)
            if text is not None:
                found.setdefault((edge.kind, edge.source, edge.target, name), set()).add(text)
    return found


def _follow(
    steps: Sequence[tuple[str, Any]],
    at: str,
    values: dict[str, str],
    known: set[str],
    out: Mapping[tuple[str, str, str], set[str]],
    misses: set[str] | None = None,
    held: _EdgeValues | None = None,
    walked: tuple[str, str, str] | None = None,
    placed: tuple[str, str, str] | None = None,
) -> list[tuple[str, dict[str, str], tuple[str, str, str] | None]]:
    """Each id the steps reach from the id ``at``, in order, with the values its ``id_matches``
    steps captured and the edge its last ``place`` step placed the result at, or ``None``. ``out``
    holds the ids an ``edge`` or ``incoming_edge`` step of a kind reaches from an id. An
    ``ancestors`` step runs the steps after it from ``at``, else from the nearest ids its kinds
    reach, breadth first, that give any. A ``try`` step runs its steps and the steps after it from
    ``at``, else the steps after it from ``at`` with the values and place it had. An
    ``id_matches`` step fills each ``{name}`` with that value as literal text. An
    ``edge_attribute`` step runs the steps after it once for each text ``held`` gives that
    attribute on the edge ``walked``, the kind, from and to of the edge the step before walked,
    with that text under the attribute's name; a ``place`` step places the result at that edge.
    Both pass that edge on, so either may follow the other. An ``in_table`` step stays at ``at``
    when the value of its capture is a key of its table, with the table's value for that key under
    its own name when it gives one, and reaches nothing otherwise.
    ``misses`` collects each id a ``node`` step names that is not known."""
    if not steps:
        return [(at, values, placed)]
    (name, value), rest = steps[0], steps[1:]
    more = (known, out, misses, held)
    if name == "try":
        tried = _follow((*value, *rest), at, values, *more, None, placed)
        return tried or _follow(rest, at, values, *more, None, placed)
    if name in ("edge", "incoming_edge"):
        return [
            r
            for to in sorted(out.get((name, value, at), ()))
            for r in _follow(
                rest,
                to,
                values,
                *more,
                (value, at, to) if name == "edge" else (value, to, at),
                placed,
            )
        ]
    if name == "place":
        return _follow(rest, at, values, *more, walked, walked)
    if name == "edge_attribute":
        texts = (held or {}).get((*walked, value), set()) if walked else set()
        return [
            r
            for text in sorted(texts)
            for r in _follow(rest, at, {**values, value: text}, *more, walked, placed)
        ]
    if name == "in_table":
        capture, under, table = value
        key = values.get(capture)
        if key not in table:
            return []
        got = {**values, under: table[key]} if under else values
        return _follow(rest, at, got, *more, None, placed)
    if name == "node":
        to = _fill(value, values)
        if to is not None and to not in known and misses is not None:
            misses.add(to)
        return (
            _follow(rest, to, values, *more, None, placed) if to is not None and to in known else []
        )
    if name == "id_matches":
        expression, pattern = value
        filled = filled_pattern(expression, values) if value_names(expression) else pattern
        captured = None if filled is None else _captured((IdMatches(filled),), at, dict(values))
        if captured is None:
            return []
        return _follow(rest, at, captured, *more, None, placed)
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


def _places(steps: Sequence[tuple[str, Any]]) -> bool:
    """Whether a ``place`` step sits among the steps, inside a ``try`` at any depth."""
    return any(name == "place" or (name == "try" and _places(value)) for name, value in steps)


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
            # A type from a table value: the pack check has checked every row of that table, and
            # the load bound the value outside any try with no later step taking its name.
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
            spec = replace(spec, to_type=typed_as, types=(typed_as,))
        composed = _fill(spec.template, values)
        if composed is not None:
            whole = ends[spec.start or spec.finish]
            ends_at = [(composed, line)]
            made.extend(_edges(rule, rule_set, spec, file, "", ends_at, None, written, whole))
    for name, template, target in rule.writes:
        value = _fill(template, values)
        if value is None:
            continue
        at = ends[target]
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
            continue
        made.append(
            FoundNode(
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
        )
    return made


def _texts(
    rule: Rule,
    matches: Sequence[re.Match[str]],
    rule_set: RuleSet,
    file: str,
    read_from: tuple[str, dict[str, str], list[tuple[str, int, int]], list[Span]],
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
    empty. An id, attribute or edge end whose template names an empty or absent value makes
    nothing; an empty attribute capture is an empty value. A template, a value's among them, fills
    a capture that took no part as empty text when another capture it names took part. An edge
    end that makes nothing is listed in ``skipped`` with the edge's kind and the value it lacks,
    and the other edges still emit. A capture, and an attribute or edge end from it, sits at the
    line it starts on; the node, a value and anything made from a template at the line the match
    starts on, or the line its ``line`` capture starts on.
    """
    text, paths, sections, spans = read_from
    types = rule_set.types
    fired = 0
    names = {name: target for _, name, target in sorted(bound, key=lambda one: one[0])}
    info = rule_set.files.get(rule.filetype, FileInfo())
    tables = rule_set.tables.get(rule.pack, {})
    for found in matches:
        captures = found.groupdict()
        taken = {name: value for name, value in captures.items() if value is not None}
        lines = {name: text.count("\n", 0, found.start(name)) + 1 for name in taken}
        line = lines.get(rule.line_capture) or text.count("\n", 0, found.start()) + 1
        values = {**paths, **taken}
        for value in rule.values:
            if value.enclosing is not None:
                held = _held(spans, value.enclosing, found.start(), value.excluding_own)
                values[value.name] = _reshape(
                    value.join.join(held), value.normalize, value.case, values
                )
                continue
            made = _value(value, values, captures)
            if made is not None:
                values[value.name] = made
        present = {name: value for name, value in values.items() if value}
        if rule.bindings:
            for name_template, target_template in rule.bindings:
                name = _fill(name_template, present, captures)
                target = _fill(target_template, present, captures)
                if name and target:
                    bound.append((found.start(), name, target))
                    fired += 1
            continue
        node_id = (
            values.get(rule.id_capture)
            if rule.id_capture
            else _fill(rule.id_template, present, captures)
        )
        if node_id and rule.id_resolve:
            node_id = resolve_name(
                node_id, rule.id_resolve, rule.id_separator, names, present, tables=tables
            )
        if not node_id:
            continue
        node_id = _reshape(node_id, rule.normalize, values=values)
        fired += 1
        before = len(nodes) + len(edges)
        if rule.node_type:
            read = [
                (name, values[source], lines.get(source, line))
                for name, source in rule.attributes
                if source in values
            ]
            for name, template in rule.templates:
                filled = _fill(template, present, captures)
                read += [(name, filled, line)] if filled is not None else []
            nodes.append(
                FoundNode(
                    id=f"{namespace_of(types, rule.node_type)}::{node_id}",
                    type=rule.node_type,
                    file=file,
                    line=line,
                    pack=rule.pack,
                    rule=rule.name,
                    confidence=rule.confidence,
                    attributes=tuple(read),
                )
            )
        silent, written = 0, len(skipped)
        for spec in rule.edges:
            lacking = f"capture {spec.key}" if spec.key else ""
            if spec.key and not values.get(spec.key):
                silent += spec.key not in values
                if spec.key in values:
                    row = f"edge {spec.kind}: no value for {lacking}"
                    skipped.append((file, line, rule.name, row))
                continue
            end = (
                _fill(spec.template, present, captures)
                if spec.template is not None
                else values[spec.key]
            )
            if end is None:
                empty = sorted(set(PLACEHOLDER.findall(spec.template or "")) - set(present))
                silent += any(name not in values for name in empty)
                if all(name in values for name in empty):
                    row = f"edge {spec.kind}: no value for {', '.join(empty)}"
                    skipped.append((file, line, rule.name, row))
                continue
            steps = spec if spec.resolve else info
            fallback = None
            if spec.fallback:
                fallback = resolve_name(
                    end, spec.fallback, steps.separator, names, present, tables=tables
                )
            if steps.resolve:
                end = resolve_name(
                    end, steps.resolve, steps.separator, names, present, tables=tables
                )
            if not end:
                reason = f"no resolution step holds for {lacking or spec.template}"
                skipped.append((file, line, rule.name, f"edge {spec.kind}: {reason}"))
                continue
            at = lines[spec.key] if spec.key else line
            given = _filled(spec.attributes, present, captures)
            edges.extend(
                _edges(rule, rule_set, spec, file, node_id, [(end, at)], fallback, given)
            )
        if (
            len(nodes) + len(edges) == before
            and len(skipped) == written
            and silent < len(rule.edges)
        ):
            skipped.append((file, line, rule.name, "fired and emitted nothing"))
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


def _sections(
    text: str, declared: Sequence[tuple[str, re.Pattern[str], str]]
) -> list[tuple[str, int, int]]:
    """Each section of the text in one pass from the start: its name, start and end.

    The earliest opening wins, the first declared on a tie. A section runs to the end of the first
    closing match after its opening, or to the end of the text, and the search resumes after it.
    In the closing template a braced name of a capture of the opening stands for the text that
    capture matched, escaped.
    """
    found: list[tuple[str, int, int]] = []
    upcoming = [opening.search(text) for _, opening, _ in declared]
    at = 0
    while True:
        for index, (_, opening, _) in enumerate(declared):
            match = upcoming[index]
            if match is not None and match.start() < at:
                upcoming[index] = opening.search(text, at)
        opened = [
            (match.start(), index, match)
            for index, match in enumerate(upcoming)
            if match is not None
        ]
        if not opened:
            break
        begin, index, match = min(opened, key=lambda one: (one[0], one[1]))
        name, _, close = declared[index]
        closing = _closing(close, match)
        closed = closing.search(text, match.end())
        end = closed.end() if closed is not None else len(text)
        found.append((name, begin, end))
        at = max(end, begin + 1)
    return found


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
) -> list[Span]:
    """Each span of the text, sorted by start: one per match of its opening outside the sections.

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
    return sorted(found, key=lambda span: (span[1], span[2], span[0]))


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
        if rise is not None and (fall is None or rise.start() <= fall.start()):
            token, step = rise, 1
        elif fall is not None:
            token, step = fall, -1
        else:
            return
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
    spans: list[Span], enclosing: tuple[str, str], at: int, excluding_own: bool = False
) -> list[str]:
    """The capture of each span of the name that holds the offset, outermost first; a span whose
    capture is absent or empty adds nothing. With ``excluding_own``, a span that opens at the
    offset itself is the match's own and is left out, so a declaration that opens a span reads
    only the spans around it."""
    name, capture = enclosing
    return [
        captured[capture]
        for span, begin, end, captured in spans
        if span == name and begin <= at < end and captured.get(capture)
        and not (excluding_own and begin == at)
    ]


def _value(
    value: Value, known: Mapping[str, str], captures: Mapping[str, str | None] | None = None
) -> str | None:
    """The value made from the values known, reshaped; ``None`` when what it names is absent.
    ``captures`` are as for ``_fill``."""
    found = known.get(value.capture) if value.capture else _fill(value.template, known, captures)
    return None if found is None else _reshape(found, value.normalize, value.case, known)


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
        path: str | None = file
        deepest: str | None = ""
        if value.relative_to:
            holders = [d for d in folders.get(value.relative_to, ()) if _below(file, d)]
            deepest = max(holders, key=len, default=None)
            path = None if deepest is None else file.removeprefix(deepest.rstrip("/") + "/")
        root = value.root_name
        if path and deepest in ("", ".") and root is not None and root in rule_set.values:
            path = f"{rule_set.values[root]}/{path}"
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
    the match's name.
    """
    holders = _holder_rules(rule_set, rule.filetype, within)
    types = rule_set.types
    fired = 0
    absent: set[str] = set()
    unfilled = False
    needs_method = "enclosing_method" in PLACEHOLDER.findall(rule.id_template) or any(
        "enclosing_method" in (spec.start, spec.finish) for spec in rule.edges
    )
    for match in parsed.by_type.get(rule.declaration, ()):
        if not _fires(rule, match, holders, rule_set, grammar, parsed):
            continue
        values = _names(match, rule, grammar, parsed)
        if values is None:
            continue
        line = values.pop("line", None) or line_of(match)
        holder = _holder(match, holders, rule_set, grammar, parsed)
        if rule.holder and (holder is None or holder[2] != rule.holder):
            continue
        if holder is not None:
            values["enclosing_type"] = holder[0]
        method = None
        if needs_method:
            enclosing = holder[0] if holder else None
            method = _method(match, enclosing, holders, rule, rule_set, within, grammar, parsed)
            if method is not None and method[1] is not None:
                values["enclosing_method"] = method[1]
        node_id: str | None
        if rule.id_argument:
            node_id, row = _call_id(match, rule, grammar, parsed, holder[0] if holder else None)
            if node_id is None:
                skipped.append((file, line, rule.name, row))
                continue
        elif rule.id_template:
            node_id = _node_id(rule, values)
            if node_id is None:
                if not unfilled and _unfilled_id_pattern(rule, values):
                    unfilled = True
                    skipped.append((file, line, rule.name, _UNFILLED.format(rule.id_pattern)))
                for name in _lacking(rule, grammar, values) - absent:
                    absent.add(name)
                    skipped.append((file, line, rule.name, f"the id source {name} is absent"))
                continue
        else:
            node_id = _reshape("", rule.normalize, values=values)
        fired += 1
        before, silent, written = len(nodes) + len(edges), 0, len(skipped)
        if rule.node_type:
            nodes.append(
                FoundNode(
                    id=f"{namespace_of(types, rule.node_type)}::{node_id}",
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
            kind = rule_set.edge_kinds[spec.kind]
            ends: list[list[tuple[str, int]]] = []
            for end, allowed, declared in (
                (spec.start, kind.from_types, spec.declared[0]),
                (spec.finish, kind.to_types, spec.declared[1]),
            ):
                namespace = next(iter(namespaces(types, allowed)), None)
                unwritten = False
                if end == "this_node":
                    twin = namespace_of(types, rule.twin_type) if rule.twin_type else namespace
                    ends.append([(f"{twin}::{node_id}", line)])
                elif end == "enclosing_class":
                    held = _holder(match, holders, rule_set, grammar, parsed, allowed)
                    ends.append([(held[1], line)] if held else [])
                elif end == "enclosing_method":
                    enclosing = holder[0] if holder else None
                    member = _method(
                        match, enclosing, holders, rule, rule_set, within, grammar, parsed, allowed
                    )
                    ends.append([(member[0], line)] if member else [])
                    unwritten = method is None
                elif end == "enclosing_file":
                    root = match
                    while root.parent is not None:
                        root = root.parent
                    found = next(
                        filter(
                            None,
                            (
                                _minted(
                                    root, None, rule.filetype, rule_set, within, grammar, parsed, t
                                )
                                for t in allowed
                            ),
                        ),
                        None,
                    )
                    ends.append([(found[0], line)] if found else [])
                elif declared:
                    found = _minted(
                        match,
                        holder[0] if holder else None,
                        rule.filetype,
                        rule_set,
                        within,
                        grammar,
                        parsed,
                        declared,
                    )
                    ends.append([(found[0], line)] if found else [])
                    end = f"{{declared: {declared}}}"
                else:
                    ends.append(
                        [
                            (f"{namespace}::{name}", line_of(child))
                            for child in match.children
                            if child.type in grammar.written
                            for name in [parsed.resolve(child, grammar)]
                            if name is not None
                        ]
                    )
                    unwritten = not any(child.type in grammar.written for child in match.children)
                silent += unwritten
                if not ends[-1] and not unwritten:
                    lacking = f"edge {spec.kind}: no value for {end}"
                    skipped.append((file, line, rule.name, lacking))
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
                    target_type=spec.declared[1],
                    source_type=spec.declared[0],
                    declared_ends=tuple(
                        side
                        for side, named in zip(("source", "target"), spec.declared, strict=True)
                        if named
                    ),
                    attributes=marks,
                )
                for (source, _), (target, at) in product(*ends)
            )
        if (
            len(nodes) + len(edges) == before
            and len(skipped) == written
            and silent < len(rule.edges)
        ):
            skipped.append((file, line, rule.name, "fired and emitted nothing"))
    return fired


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
    types = rule_set.types
    fired = 0
    for match in parsed.by_type.get(grammar.attribute, ()):
        written = next((c for c in match.children if c.type in grammar.written), None)
        owner = match.parent
        while owner is not None and owner.type != grammar.attribute_list:
            owner = owner.parent
        owner = owner.parent if owner is not None else None
        if (
            written is None
            or owner is None
            or owner.type != rule.applies_to
            or parsed.resolve(written, grammar) != rule.attribute
        ):
            continue
        line = line_of(match)
        node_id = ""
        holder = _holder(match, holders, rule_set, grammar, parsed)
        enclosing = holder[0] if holder else None
        if rule.id_argument:
            value, text, row = _argument(match, rule.id_argument, grammar, parsed, enclosing)
            if value is not None and text is None and not rule.must_be_literal:
                text = text_of(value)
            if not text:
                if not rule.twin_type:
                    skipped.append((file, line, rule.name, row))
                continue
            node_id = text
        fired += 1
        before, silent, skipped_before = len(nodes) + len(edges), 0, len(skipped)
        if rule.node_type:
            read = ((name, argument_of(match, key, grammar)) for name, key in rule.attributes)
            found = (
                (name, _literal(v, grammar, parsed, enclosing), line_of(v)) for name, v in read if v
            )
            nodes.append(
                FoundNode(
                    id=f"{namespace_of(types, rule.node_type)}::{node_id}",
                    type=rule.node_type,
                    file=file,
                    line=line,
                    pack=rule.pack,
                    rule=rule.name,
                    confidence=rule.confidence,
                    attributes=tuple(a for a in found if a[1] is not None),
                )
            )
        for spec in rule.edges:
            kind = rule_set.edge_kinds[spec.kind]
            ends: list[str | None] = []
            for end, allowed in ((spec.start, kind.from_types), (spec.finish, kind.to_types)):
                namespace = next(iter(namespaces(types, allowed)), None)
                absent = False
                if end == "this_node":
                    twin = namespace_of(types, rule.twin_type) if rule.twin_type else namespace
                    ends.append(f"{twin}::{node_id}")
                elif end == "enclosing_class":
                    held = _holder(match, holders, rule_set, grammar, parsed, allowed)
                    ends.append(held[1] if held else None)
                elif end == "enclosing_method":
                    minted = (
                        _minted(
                            owner,
                            holder[0],
                            rule.filetype,
                            rule_set,
                            within,
                            grammar,
                            parsed,
                            keep=partial(_allows, rule_set, allowed=allowed),
                        )
                        if owner.type not in holders and holder is not None
                        else None
                    )
                    ends.append(minted[0] if minted else None)
                else:
                    value = argument_of(match, spec.key, grammar)
                    text = (
                        _literal(value, grammar, parsed, enclosing) if value is not None else None
                    )
                    ends.append(f"{namespace}::{text}" if text is not None else None)
                    end, absent = f"argument {spec.key}", value is None
                silent += absent
                if not ends[-1] and not absent:
                    skipped.append((file, line, rule.name, f"edge {spec.kind}: no value for {end}"))
            source, target = ends
            if source and target:
                args = ((name, argument_of(match, key, grammar)) for name, key in spec.attributes)
                texts = ((name, _literal(v, grammar, parsed, enclosing)) for name, v in args if v)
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
        if (
            len(nodes) + len(edges) == before
            and len(skipped) == skipped_before
            and silent < len(rule.edges)
        ):
            skipped.append((file, line, rule.name, "fired and emitted nothing"))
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

    The docblock is the comment that is the declaration's previous sibling; no other comment is
    read. A match whose id key is missing, or whose value is not read, makes nothing and is listed
    in ``skipped`` unless the rule is an edge rule whose twin node rule lists it. A node and its
    edges sit at the line of the annotation's name, an attribute at the line of its key.

    With ``each``, each entry of the groups its key path fits whose value is quoted text is a
    match at the line of its key, its id and a ``template`` edge end filled from its key, its value,
    ``enclosing_type`` and, for a star before the last, ``group``. An entry whose value is a group
    makes nothing; one that is not key = value or whose value is not quoted text is listed in
    ``skipped``. When reading stops inside a group the path reads, or one above it, or before any
    group the path fits, the entries read before stay and ``skipped`` lists where it stopped. A
    path the annotation does not hold makes nothing.
    """
    holders = _holder_rules(rule_set, rule.filetype, within)
    types = rule_set.types
    fired = 0
    for match in parsed.by_type.get(rule.applies_to, ()):
        comment = match.prev_sibling
        if comment is None or comment.type != grammar.comment:
            continue
        keys = {rule.id_argument, *(k for _, k in rule.attributes)}
        keys |= {k for spec in rule.edges for _, k in spec.attributes}
        keys |= {spec.key for spec in rule.edges if spec.finish == "annotation_key"}
        dotted = sorted(k for k in keys if "." in k)
        read_groups = rule.each is not None or bool(dotted)
        for line, entries, groups in _annotation(
            comment, rule.annotation, grammar.separator, read_groups
        ):
            if entries is None:
                if not rule.twin_type:
                    skipped.append((file, line, rule.name, "the annotation never closes"))
                continue
            if groups is not None and dotted:
                entries = {**entries, **_dotted(groups[0], dotted)}
            places: list[tuple[int, dict[str, str]]] = [(line, {})]
            if groups is not None and rule.each is not None:
                places, wanted = [], tuple(rule.each.split("."))[:-1]
                reached, broken = groups
                paths = [p for p in reached if _fits(p, wanted)]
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
                if broken is not None and not rule.twin_type:
                    open_paths, at = broken
                    reading = any(
                        p and len(p) <= len(wanted) and _fits(p, wanted[: len(p)])
                        for p in open_paths
                    )
                    if reading or not paths:
                        inner = next((p for p in reversed(open_paths) if p), ())
                        state = f"group {'.'.join(inner)} does not close" if inner else ""
                        state = state or "the annotation never closes"
                        skipped.append((file, at, rule.name, state))
                owner = _holder(match.children[0], holders, rule_set, grammar, parsed)
                if places and owner is not None:
                    places = [(at, {**names, "enclosing_type": owner[0]}) for at, names in places]
            for line, names in places:
                node_id = ""
                if rule.id_template:
                    filled = _fill(rule.id_template, names)
                    filled = _reshape(filled, rule.normalize, values=names) if filled else filled
                    if not filled:
                        given = {name for name, value in names.items() if value}
                        named = set(PLACEHOLDER.findall(rule.id_template))
                        lacking = ", ".join(sorted(named - given))
                        if not rule.twin_type:
                            skipped.append((file, line, rule.name, f"id: no value for {lacking}"))
                        continue
                    node_id = filled
                elif rule.id_argument:
                    value = entries.get(rule.id_argument, (None, line))[0]
                    if value is None:
                        absent = rule.id_argument not in entries
                        state = "is missing" if absent else "is not quoted text"
                        if not rule.twin_type:
                            row = f"key {rule.id_argument} {state}"
                            skipped.append((file, line, rule.name, row))
                        continue
                    node_id = value
                fired += 1
                before, written = len(nodes) + len(edges), len(skipped)
                if rule.node_type:
                    read = (
                        (name, *entries[key]) for name, key in rule.attributes if key in entries
                    )
                    nodes.append(
                        FoundNode(
                            id=f"{namespace_of(types, rule.node_type)}::{node_id}",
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
                    kind = rule_set.edge_kinds[spec.kind]
                    ends: list[str | None] = []
                    pairs = ((spec.start, kind.from_types), (spec.finish, kind.to_types))
                    for end, allowed in pairs:
                        namespace = next(iter(namespaces(types, allowed)), None)
                        if end == "this_node":
                            twin = (rule.twin_type,) if rule.twin_type else allowed
                            ends.append(f"{next(iter(namespaces(types, twin)), None)}::{node_id}")
                        elif end == "annotation_key":
                            named_id = entries.get(spec.key, (None, 0))[0]
                            absent = spec.key not in entries
                            ends.append(None if named_id is None else f"{namespace}::{named_id}")
                            # A twin node rule reads no such key, so the edge rule lists it.
                            if named_id is None:
                                state = "is missing" if absent else "is not quoted text"
                                skipped.append((file, line, rule.name, f"key {spec.key} {state}"))
                            continue
                        elif end == "template":
                            filled = _fill(spec.template, names)
                            if filled:
                                filled = _reshape(filled, spec.normalize, values=names)
                            whole = filled if spec.full_id else f"{namespace}::{filled}"
                            ends.append(whole if filled else None)
                        else:
                            # The declaration's first child has the declaration itself as its
                            # nearest enclosing type.
                            first = match.children[0]
                            held = _holder(first, holders, rule_set, grammar, parsed, allowed)
                            ends.append(held[1] if held else None)
                        if not ends[-1]:
                            lacking = f"edge {spec.kind}: no value for {end}"
                            skipped.append((file, line, rule.name, lacking))
                    source, target = ends
                    if source and target:
                        keyed = ((n, entries.get(key, (None, 0))[0]) for n, key in spec.attributes)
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
                                attributes=tuple((n, v) for n, v in keyed if v is not None),
                            )
                        )
                if len(nodes) + len(edges) == before and len(skipped) == written:
                    skipped.append((file, line, rule.name, "fired and emitted nothing"))
    return fired


def _annotation(
    comment: Node, name: str, separator: str, groups: bool = False
) -> list[tuple[int, dict[str, tuple[str | None, int]] | None, Groups | None]]:
    """Each annotation of the name in the comment: the line of its name, and each key at the top
    level of its body with its value and its line; ``None`` in place of the keys when the body or a
    quoted text in it never closes. With ``groups``, last, the body's groups as ``_groups`` reads
    them, else ``None``.

    The name follows an at sign at the start of a line, after the comment's own leading star and
    spaces, and an opening parenthesis follows it. The body runs to the matching closing
    parenthesis, counting nested ones and skipping quoted text. A value that is not read is
    ``None``. A start inside an earlier annotation's body is not another annotation.
    """
    text = text_of(comment)
    first = line_of(comment)
    found: list[tuple[int, dict[str, tuple[str | None, int]] | None, Groups | None]] = []
    done = 0
    nested = re.compile(_NESTED.format(re.escape(separator)))
    for start in re.finditer(rf"^[ \t]*(?:/\*+|\*)?[ \t]*@({re.escape(name)})\(", text, re.M):
        if start.start() < done:
            continue
        line = first + text.count("\n", 0, start.start(1))
        entries: dict[str, tuple[str | None, int]] = {}
        depth, begin, index = 0, start.end(), start.end()
        done = len(text)
        while index < len(text):
            char = text[index]
            if char == '"':
                index = text.find('"', index + 1)
                if index < 0:
                    break
            elif char in "({":
                depth += 1
            elif char in ")}" and depth:
                depth -= 1
            elif char in ",)" and not depth:
                key, equals, value = text[begin:index].partition("=")
                if equals and key.strip(_MARGIN):
                    at = begin + len(key) - len(key.lstrip(_MARGIN))
                    read = _QUOTED.fullmatch(value.strip(_MARGIN)) or nested.fullmatch(
                        value.strip(_MARGIN)
                    )
                    entries[key.strip(_MARGIN)] = (
                        read.group(1) if read else None,
                        first + text.count("\n", 0, at),
                    )
                if char == ")":
                    done = index
                    break
                begin = index + 1
            index += 1
        inside = _groups(text, start.end(), first, nested) if groups else None
        found.append((line, entries if done < len(text) else None, inside))
    return found


def _groups(text: str, begin: int, first: int, nested: re.Pattern[str]) -> Groups:
    """The groups of the annotation body that starts at ``begin`` in the comment's text, whose
    first line is ``first``: each group read, by its key path, with each entry read before the
    reading stopped; and where it stopped, or ``None`` when the body closes.

    A group is the value of a key written in braces, its entries split at commas outside quoted
    text and nested marks, an empty one, as after a trailing comma, left out. An entry is its key,
    quoted or a bare word, its value and the line of its key. The value is quoted text without its
    quotes, or the text of a nested annotation that holds one quoted text, else ``None``. An entry
    that is not key = value has no key. Reading stops at a closing mark that is not the one the
    innermost open group needs, or at the end of the text, with the paths of the groups open
    there, the body's own empty path first, and the mark's line.
    """
    found: dict[tuple[str, ...], list[GroupEntry]] = {}
    # Each open group: its path, None inside a nested annotation, the mark that closes it, the
    # start of its current entry, and the end of the last group closed inside that entry.
    open_: list[tuple[tuple[str, ...] | None, str, int, int]] = [((), ")", begin, -1)]
    index = begin
    while index < len(text):
        char = text[index]
        path, closing, start, inner = open_[-1]
        if char == '"':
            index = text.find('"', index + 1)
            if index < 0:
                break
        elif char in "({":
            key, equals, _ = text[start:index].partition("=")
            name = _entry_key(key) if equals and char == "{" and path is not None else None
            inside = (*path, name) if path is not None and name else None
            open_.append((inside, "}" if char == "{" else ")", index + 1, -1))
        elif char in ",)}" and (char == "," or char == closing):
            if path is not None:
                entry = _entry(text, start, index, inner, first, nested)
                if entry is not None:
                    found.setdefault(path, []).append(entry)
            if char == ",":
                open_[-1] = (path, closing, index + 1, -1)
            else:
                open_.pop()
                if not open_:
                    return found, None
                outer = open_[-1]
                open_[-1] = (outer[0], outer[1], outer[2], index + 1)
        elif char in ")}":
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


def _entry_key(written: str) -> str | None:
    """The key as written before an entry's equals sign, quoted or a bare word; ``None`` for
    anything else."""
    key = written.strip(_MARGIN)
    read = _QUOTED.fullmatch(key) or re.fullmatch(r"(\w+)", key)
    return read.group(1) if read else None


def _entry(
    text: str, start: int, end: int, inner: int, first: int, nested: re.Pattern[str]
) -> GroupEntry | None:
    """The entry written from ``start`` to ``end`` as ``_groups`` reads it, ``inner`` the end of
    the last group closed inside it or -1; ``None`` for an empty one."""
    written = text[start:end]
    if not written.strip(_MARGIN):
        return None
    at = start + len(written) - len(written.lstrip(_MARGIN))
    line = first + text.count("\n", 0, at)
    key, equals, value = written.partition("=")
    name, value = _entry_key(key), value.strip(_MARGIN)
    if not equals or name is None or not value:
        return None, None, line, False
    if inner >= 0 and text[inner:end].strip(_MARGIN):
        return None, None, line, False
    read = _QUOTED.fullmatch(value) or nested.fullmatch(value)
    return name, read.group(1) if read else None, line, inner >= 0 and value[0] == "{"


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
    if not (
        all(any(c.type == kind for c in node.children) for kind in rule.has_child)
        and all(
            (found := _child(node, child, nth)) is not None and pattern.fullmatch(text_of(found))
            for child, pattern, nth in rule.name_matches
        )
    ):
        return False
    if rule.within or rule.not_within:
        passed = {n.type for n in _holder_walk(node, holders, rule_set, grammar, parsed)[0]}
        if passed & rule.not_within or not all(passed & kinds for kinds in rule.within):
            return False
    if not rule.where:
        return True
    named = _child(node, rule.name_child)
    name = None if named is None else text_of(named)
    if not _in_tables(rule.where, name, _name_groups(rule, node)):
        return False
    if not any(isinstance(c, InTable) and c.fill for c in rule.where):
        return True
    holder = _holder(node, holders, rule_set, grammar, parsed)
    fills = {} if holder is None else {"enclosing_type": holder[0]}
    if rule.reference and named is not None and named.type in grammar.written:
        resolved = parsed.resolve(named, grammar)
        if resolved is not None:
            fills["qualified_name"] = resolved
    return _fills_in_tables(rule.where, fills)


def _name_groups(rule: Rule, node: Node) -> dict[str, str]:
    """The named groups of each of the rule's ``name_matches`` patterns that fits its child."""
    values: dict[str, str] = {}
    for child, pattern, nth in rule.name_matches:
        found = _child(node, child, nth)
        fits = pattern.fullmatch(text_of(found)) if found is not None else None
        if fits is not None:
            values.update({k: v for k, v in fits.groupdict().items() if v is not None})
    return values


def _argument(
    node: Node,
    key: str,
    grammar: Grammar,
    parsed: ParsedFile,
    holder: str | None,
    call: bool = False,
) -> tuple[Node | None, str | None, str]:
    """The attribute's or, with ``call``, the call's argument at the key, ``None`` when missing;
    its text, as ``_literal`` reads it, ``None`` when it has none; and the skipped row for no
    text."""
    value = argument_of(node, key, grammar, call)
    literal = _literal(value, grammar, parsed, holder, call) if value is not None else None
    state = (
        "is missing"
        if value is None
        else "is empty"
        if literal == ""
        else "is a class constant with no declared text"
        if value.type == grammar.constant_access
        else "is not a text literal"
    )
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
    named = value.named_children
    if (
        len(named) < 2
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
    return parsed.constants.get((scope, text_of(named[-1]))) if scope is not None else None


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
    _, literal, row = _argument(node, rule.id_argument, grammar, parsed, holder, call=True)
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
    for rule in rule_set.rules:
        if not (
            rule.supported
            and rule.node_type
            and rule.node_type == (node_type or rule.node_type)
            and (keep is None or keep(rule.node_type))
            and rule.declaration == node.type
            and rule.filetype == filetype
            and rule.pack in within
            and _fires(rule, node, holders, rule_set, grammar, parsed)
        ):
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


def _names(node: Node, rule: Rule, grammar: Grammar, parsed: ParsedFile) -> dict[str, Any] | None:
    """The file's values and the namespace in force; with a name child the declared and the full
    name and ``line``; the text of each node field the rule's id names, read as the name child, a
    qualified field read at its first written name; and the value a docblock source's group takes
    in the comment that is the node's previous sibling.

    ``None`` when the rule names a name child the node does not have, a qualified field holding no
    written name, or a docblock source the node has no comment for or the pattern does not match.
    A field the node lacks, a namespace from an absent value and a full name with an absent part
    are left out.
    """
    values: dict[str, Any] = dict(parsed.values)
    if not grammar.namespace_value or grammar.namespace_value in parsed.values:
        values["namespace"] = parsed.namespace_at(node)
    if rule.name_child or rule.name_path:
        name = node.child_by_field_name(rule.name_child) if rule.name_child else node
        for step in rule.name_path:
            name = _child(name, step) if name is not None else None
        if name is None:
            return None
        values["declared_name"], values["line"] = text_of(name), line_of(name)
        qualified = grammar.join(values)
        if qualified is not None:
            values["qualified_name"] = qualified
    for field in rule.fields:
        child = node.child_by_field_name(field)
        if child is not None and field in rule.qualified:
            child = _written_in(child, grammar)
            if child is None:
                return None
        if child is not None:
            written = parsed.resolve(child, grammar) if field in rule.qualified else None
            values[field] = written or text_of(child)
    if rule.docblock is not None:
        before = node.prev_sibling
        found = (
            rule.docblock.search(text_of(before))
            if before is not None and before.type == grammar.comment
            else None
        )
        [group] = rule.docblock.groupindex
        if found is None or not found.group(group):
            return None
        written = found.group(group)
        values[group] = (
            parsed.resolve(before, grammar, written)
            if rule.docblock_qualified and before is not None
            else None
        ) or written
    return values


def _lacking(rule: Rule, grammar: Grammar, values: Mapping[str, Any]) -> set[str]:
    """The fields and values the id template names that are absent, a full name standing for its
    absent parts; an absent enclosing type or method is not one, since having none is not a gap.

    With an id pattern, its source and the values it names count too, and its captures do not; a
    source the pattern does not fit lacks nothing."""
    names = set(PLACEHOLDER.findall(rule.id_template)) - set(values)
    names -= {"enclosing_type", "enclosing_method"}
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
    """
    passed, firing = _holder_walk(node, holders, rule_set, grammar, parsed)
    rule = next(firing, None)
    if rule is not None and allowed and not _allows(rule_set, rule.node_type, allowed):
        rule = next((r for r in firing if _allows(rule_set, r.node_type, allowed)), None)
    if rule is None:
        return None
    parent = passed[-1]
    values = _names(parent, rule, grammar, parsed)
    node_id = _node_id(rule, values, empty_ok=True) if values is not None else None
    if values is None or node_id is None or "qualified_name" not in values:
        return None
    namespace = namespace_of(rule_set.types, rule.node_type)
    return values["qualified_name"], f"{namespace}::{node_id}", parent.type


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
    does the root.
    """
    bodies = frozenset(rule.body_child for rules in holders.values() for rule in rules)
    passed: list[Node] = []
    parent = node.parent
    while parent is not None:
        passed.append(parent)
        firing = (
            r
            for r in holders.get(parent.type, ())
            if _fires(r, parent, holders, rule_set, grammar, parsed)
        )
        first = next(firing, None)
        if first is not None:
            return passed, chain((first,), firing)
        if parsed.has_child_of(parent, bodies):
            break
        parent = parent.parent
    return passed, iter(())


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
    file's path values, which an edge template may name. A fire that makes no edge though a key
    path of one of its edges reached a value, and lists no edge, is listed in ``skipped``, unless
    each such edge's ``where``, ``pattern`` or ``listed_at`` removed every value it reached. An edge
    whose key path reached a value is listed when it lost a value as ``_ends`` says, though its
    other values made ends, or when it gave no end and has no ``where``, ``pattern`` or
    ``listed_at``, which choose between edges; a key path that reaches nothing, or only values that
    state nothing, states no edge.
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
        stated = stated or (reached and (not filtered or bool(lost)))
        removed = removed or bool(reached and filtered and not ends and not lost)
        if reached and (lost or (not ends and not filtered)):
            row = f"edge {spec.kind}: no value for key {', '.join(sources)}"
            skipped.append((file, line, rule.name, row))
        for end, at, held in ends:
            edges.extend(_edges(rule, rule_set, spec, file, node_id, [(end, at)], None, held))
    if stated and len(edges) == before and len(skipped) == written:
        skipped.append((file, line, rule.name, "fired and emitted nothing"))
    return removed and len(edges) == before and len(skipped) == written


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
    own = (
        ""
        if whole
        else namespace_of(types, rule.twin_type)
        if rule.twin_type
        else next(iter(namespaces(types, near)))
    )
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
        this, composed = whole or f"{own}::{node_id}", end if spec.full_id else f"{other}::{end}"
        miss_at, searched = _missed(spec, candidates, end, fallback)
        composed = candidates[miss_at] if candidates else composed
        found.append(
            FoundEdge(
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
                on_miss=("source" if flipped else "target") if spec.on_miss or spec.into else "",
                searched_for=end.partition("::")[2] if spec.full_id else searched,
                miss=spec.on_miss,
                into=_into(spec, types),
                candidates=candidates,
                miss_at=miss_at,
                types_tried=spec.types,
                attributes=written,
            )
        )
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
        spaces = [namespace_of(types, spec.to_type)] if spec.to_type else [far] if far else []
    return tuple(f"{space}::{name}" for name in (end, fallback) for space in spaces)


def _into(spec: EdgeSpec, types: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """The spec's ``boundary`` with the into node's whole id in place of its name."""
    if spec.into is None:
        return None
    name, kind, edge = spec.into
    return f"{namespace_of(types, kind)}::{name}", kind, edge


def _missed(
    spec: EdgeSpec, candidates: tuple[str, ...], end: str, fallback: str | None
) -> tuple[int, str]:
    """The index of the candidate an end takes when none is mapped, and the name it searched for:
    under ``on_miss_name: fallback``, the fallback name's first candidate, else the first name's."""
    if spec.miss_fallback and candidates and fallback is not None and fallback != end:
        # _candidates lists the first name under each type, then the fallback name under each.
        return len(candidates) // 2, fallback
    return 0, end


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
    not a fire. An edge sits at the reference's line. ``enclosers`` are the declaration rules that
    can enclose the reference, as ``_enclosers`` gives them.
    """
    within = _within(rule.pack, packs)
    holders = _holder_rules(rule_set, rule.filetype, within)
    declared: dict[str, list[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]] = {}
    enclosing_rules: dict[str, list[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]] = {}
    for other, own in enclosers:
        if file in selected[(other.pack, other.name)]:
            if own:
                declared.setdefault(other.declaration, []).append((other, holders))
            else:
                theirs = _holder_rules(rule_set, rule.filetype, _within(other.pack, packs))
                enclosing_rules.setdefault(other.declaration, []).append((other, theirs))
    for declaration, taking in enclosing_rules.items():
        declared[declaration] = [*taking, *declared.get(declaration, ())]
    tables = rule_set.tables.get(rule.pack, {})
    # The name child must be a written name only when an edge's to end reads it.
    reads_name = any(spec.template is None for spec in rule.edges)
    templated = any(
        s.template is not None or s.from_template is not None or s.attributes for s in rule.edges
    )
    fired = 0
    for match in parsed.by_type.get(rule.reference, ()):
        if not _fires(rule, match, holders, rule_set, grammar, parsed):
            continue
        line = line_of(match)
        written = _child(match, rule.name_child)
        if written is not None and text_of(written) in rule.skip_names:
            continue
        member = _child(match, rule.member_child) if rule.member_child else None
        if (
            written is None
            or (reads_name and written.type not in grammar.written)
            or (rule.member_child and member is None)
            or (reads_name and rule.whole_written and not _all_written(written, grammar.written))
        ):
            skipped.append((file, line, rule.name, f"{rule.name_child} is not a written name"))
            continue
        # An edge whose from end is a template needs no enclosing declaration.
        needed = any(spec.from_template is None for spec in rule.edges)
        source = _enclosing(match, declared, rule_set, grammar, parsed) if needed else ""
        if source is None:
            skipped.append((file, line, rule.name, "no enclosing declaration is mapped"))
            continue
        bindings = parsed.imports.get(parsed.block_at(match.start_byte), {})
        known = {"namespace": parsed.namespace_at(match)}
        values = (
            _template_values(match, rule, holders, rule_set, within, grammar, parsed)
            if templated
            else {}
        )
        names, reasons, starts, fallbacks = [], [], [], []
        for spec in rule.edges:
            separator = spec.separator or grammar.separator
            reason = f"no resolution step holds for {rule.name_child}"
            start = source if spec.from_template is None else _fill(spec.from_template, values)
            as_written = None
            if spec.template is not None or start is None:
                name = _fill(spec.template, values) if start is not None else None
                reason = "no enclosing type is mapped"
            elif spec.key:
                holder = _holder(match, holders, rule_set, grammar, parsed)
                enclosing = holder[0] if holder else None
                _, name, row = _argument(match, spec.key, grammar, parsed, enclosing, call=True)
                name = name or None
                reason = reason if name is not None else row
            else:
                name = parsed.resolve(written, grammar)
                as_written = text_of(written)
                if name is not None and member is not None:
                    name = separator.join((name, text_of(member)))
                    as_written = separator.join((as_written, text_of(member)))
            fallback = None
            if name is not None and spec.fallback:
                fallback = resolve_name(
                    as_written or name, spec.fallback, separator, bindings, known, tables=tables
                )
            if name is not None and spec.resolve:
                name = resolve_name(name, spec.resolve, separator, bindings, known, tables=tables)
            names.append(name)
            fallbacks.append(fallback)
            reasons.append(reason)
            starts.append(start)
        if names and not any(names):
            for reason in dict.fromkeys(reasons):
                skipped.append((file, line, rule.name, reason))
            continue
        fired += 1
        rows = zip(rule.edges, names, reasons, starts, fallbacks, strict=True)
        for spec, name, reason, start, fallback in rows:
            if not name or start is None:
                skipped.append((file, line, rule.name, f"edge {spec.kind}: {reason}"))
                continue
            kind = rule_set.edge_kinds[spec.kind]
            far = next(iter(namespaces(rule_set.types, kind.to_types)), None)
            candidates = (
                () if spec.full_id else _candidates(spec, rule_set.types, name, fallback, far)
            )
            miss_at, searched = _missed(spec, candidates, name, fallback)
            if spec.from_template is not None:
                start = f"{next(iter(namespaces(rule_set.types, kind.from_types)))}::{start}"
            edges.append(
                FoundEdge(
                    kind=spec.kind,
                    source=start,
                    target=name
                    if spec.full_id
                    else candidates[miss_at]
                    if candidates
                    else f"{far}::{name}",
                    file=file,
                    line=line,
                    pack=rule.pack,
                    rule=rule.name,
                    confidence=rule.confidence,
                    target_type=spec.to_type,
                    on_miss="target" if spec.on_miss or spec.into else "",
                    searched_for=searched,
                    miss=spec.on_miss,
                    into=_into(spec, rule_set.types),
                    candidates=candidates,
                    miss_at=miss_at,
                    types_tried=spec.types,
                    attributes=_filled(spec.attributes, values),
                )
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
    values = _name_groups(rule, match)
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
    ``nth``, its nth named child of that type, the field not read."""
    if nth:
        return next(islice((c for c in node.named_children if c.type == name), nth - 1, None), None)
    found = node.child_by_field_name(name)
    return found or next((c for c in node.named_children if c.type == name), None)


def _written_in(node: Node, grammar: Grammar) -> Node | None:
    """The node if it is a written name, else the first written name below it, depth first."""
    if node.type in grammar.written:
        return node
    return next(filter(None, (_written_in(c, grammar) for c in node.named_children)), None)


def _enclosing(
    node: Node,
    declared: Mapping[str, Sequence[tuple[Rule, Mapping[str, tuple[Rule, ...]]]]],
    rule_set: RuleSet,
    grammar: Grammar,
    parsed: ParsedFile,
) -> str | None:
    """The id the nearest enclosing tree node a declaration rule maps was given, or ``None``.

    The id is minted as the first declaration rule that fires on the node mints it, each rule with
    the holder rules it is listed beside; an ancestor it mints no id for is passed.
    """
    parent = node.parent
    while parent is not None:
        rule: Rule | None = None
        holders: Mapping[str, tuple[Rule, ...]] = {}
        for listed, beside in declared.get(parent.type, ()):
            if _fires(listed, parent, beside, rule_set, grammar, parsed):
                rule, holders = listed, beside
                break
        values = _names(parent, rule, grammar, parsed) if rule is not None else None
        if rule is not None and values is not None:
            holder = _holder(parent, holders, rule_set, grammar, parsed)
            if holder is not None:
                values["enclosing_type"] = holder[0]
            node_id = _node_id(rule, values)
            if node_id is not None:
                return f"{namespace_of(rule_set.types, rule.node_type)}::{node_id}"
        parent = parent.parent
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


def _ends(
    spec: EdgeSpec,
    data: dict[str, Entry],
    entry: tuple[str | None, int],
    paths: Mapping[str, str],
    lost: list[bool] | None = None,
) -> list[_End]:
    """Each end value the edge names, with the line of the key or item that states it and the
    edge's attributes there. A template may also name the file's path values. ``lost`` gains an
    item for each value left out for a cause other than the edge's own filter; a value that states
    nothing, as ``_empty`` says, is left out without one."""
    lost = [] if lost is None else lost
    if spec.parts:
        return _composed(spec, data, entry, paths, lost)
    ends = []
    for hit, item_hit in _paired_hits(data, spec.key):
        given = _edge_values(spec.attributes, data, item_hit)
        items = hit.value if spec.each and isinstance(hit.value, list) else None
        if spec.each and isinstance(hit.value, dict):
            items = list(hit.value.values())
        for item in [Hit(i.value, i.line, None) for i in items] if items else [hit]:
            if _empty(item.value):
                continue
            raw = _text(item.value)
            if raw is None:
                lost.append(True)
                continue
            if (spec.matches is not None and not fnmatchcase(raw, spec.matches)) or any(
                fnmatchcase(raw, glob) for glob in spec.not_matches
            ):
                continue
            name = spec.key.rsplit(".", 1)[-1]
            if spec.pattern is None:
                matches = [{name: raw}]
            else:
                found = spec.pattern.finditer(raw) if spec.each else [spec.pattern.search(raw)]
                matches = [
                    {name: raw, **{k: v for k, v in m.groupdict().items() if v is not None}}
                    for m in found
                    if m is not None
                ]
            for values in matches:
                end = (
                    _fill(spec.template, {**paths, **values}) if spec.template is not None else raw
                )
                if end is not None:
                    ends.append((end, item.line, given))
                else:
                    lost.append(True)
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
    fixed: dict[str, str] = {}
    each: list[tuple[Hit, Hit | None]] | None = None
    line = 0
    for mode, path in spec.parts:
        if mode == "file":
            line = entry[1]
            continue
        if mode == "entry":
            if entry[0] is None:
                return []
            fixed["key"], line = entry[0], line or entry[1]
            continue
        if mode == "each":
            each = _paired_hits(data, path)
            continue
        hits = resolve_path(data, path)
        if hits and _text(hits[0].value) is not None:
            fixed[path.rsplit(".", 1)[-1]] = str(_text(hits[0].value))
            line = line or hits[0].line
        else:
            lost.append(True)
            return []
    listed = None
    if spec.listed_at is not None:
        listed = {_text(item.value) for item in resolve_path(data, f"{spec.listed_at}.*")}
    ends = []
    for hit, item in each if each is not None else [(Hit(None, line, None), None)]:
        values = {**paths, **fixed}
        if each is not None:
            key = hit.key if hit.key is not None else _text(hit.value)
            if key is None:
                lost.extend([] if _empty(hit.value) else [True])
                continue
            values["key"] = str(key)
            if (spec.matches is not None and not fnmatchcase(values["key"], spec.matches)) or any(
                fnmatchcase(values["key"], glob) for glob in spec.not_matches
            ):
                continue
        end = _fill(spec.template, values)
        if end is None:
            lost.append(True)
        elif listed is None or end in listed:
            ends.append((end, hit.line, _edge_values(spec.attributes, data, item)))
    return ends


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
    captures = captures or {}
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
