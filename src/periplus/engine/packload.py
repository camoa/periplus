"""Step one: read every rule file of the loaded packs into typed records and the type table."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from types import MappingProxyType
from typing import Any

from periplus.engine.pattern import compile_pattern, compile_unfilled, value_names
from periplus.engine.select import FileTypes, FolderUnresolved, holds_double_star
from periplus.engine.source import split_item
from periplus.engine.tree import STEPS, Grammar, ImportRule, Step, _parser
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.manifest import MANIFEST_FILENAME, LoadedPack
from periplus.validate import MANIFEST_SCHEMA, PACK_FILE_SCHEMA, _schema, pack_files

__all__ = [
    "PLACEHOLDER",
    "TEXT",
    "Attribute",
    "BoundaryEntry",
    "Condition",
    "EXECUTED_KEYS",
    "UNEXECUTED_KEYS",
    "EdgeAttribute",
    "EdgeKind",
    "EdgeSpec",
    "FileInfo",
    "HasKey",
    "IdMatches",
    "KeyEquals",
    "PackRulesUnreadable",
    "Rule",
    "RuleSet",
    "TypeInfo",
    "Value",
    "declared_values",
    "load_rules",
    "namespace_of",
    "namespaces",
    "node_types",
    "twin_type",
    "unexecuted",
]

#: The prefix of a rule's key paths.
_RULE = "file.rules.*."

#: The key paths, below their holder, of resolution steps and the separator beside them.
_RESOLVE = (
    *(".resolve", ".resolve.*.full_if_prefixed", ".resolve.*.prefix_with"),
    *(".resolve.*.prefix_bare_with", ".separator"),
)

#: The key paths, below a rule's id or edge end, of the steps that look a name up in a table.
_TABLE_STEPS = (".resolve.*.lookup_last_segment_in",)

#: No tables, for a rule read alone.
_NO_TABLES: Mapping[str, Mapping[str, str]] = MappingProxyType({})

#: The ``where`` conditions that test a name, or a capture of it, against a table's keys.
_TABLE_CONDITIONS = ("in_table", "not_in_table")
#: The conditions of a declaration rule on the tree nodes between its match and its holder.
_ANCESTRY = frozenset({"within", "not_within"})

#: The steps of a map rule's follow.
_FOLLOW_STEPS = (
    "edge", "incoming_edge", "edge_attribute", "place", "ancestors", "node", "id_matches", "try",
    "in_table",
)

#: Every key path of the two pack schemas that the engine or the pack check executes. ``*`` is one
#: key or item. A path starts with the document it sits in: ``manifest.`` or ``file.``.
EXECUTED_KEYS = frozenset(
    {
        *(f"manifest.{k}" for k in ("pack", "version", "depends", "folders", "identity")),
        "manifest.folder_candidates",
        "manifest.optional_folders",
        "manifest.tables",
        "manifest.add_table_rows",
        "manifest.values",
        *(f"manifest.boundary{k}" for k in ("", ".*.type", ".*.ancestry", ".*.names")),
        *(f"manifest.identity.call_{k}" for k in ("arguments", "argument", "argument_name")),
        *(f"manifest.identity.{k}" for k in ("written_names", "comment", "attribute", "resolve")),
        *(f"manifest.identity.qualified_name{k}" for k in ("", ".parts", ".separator")),
        *(f"manifest.identity.namespace{k}" for k in ("", ".declaration", ".name_child")),
        "manifest.identity.namespace.path_value",
        *(
            f"manifest.identity.attribute.{k}"
            for k in ("node", "list", "arguments", "argument", "argument_name", "literals")
        ),
        "manifest.identity.attribute.literal_content",
        *(f"manifest.identity.call_literal{k}" for k in ("s", "_content", "_delimiters")),
        *(f"manifest.detect{k}" for k in ("", ".any_of", ".any_of.*.path", ".any_of.*.contains")),
        *(
            f"manifest.grammar{k}"
            for k in ("", ".provider", ".provider_version", ".language", ".grammar_version")
        ),
        *(
            f"manifest.grammar.constant_access{k}"
            for k in ("", ".node", ".scope", ".name", ".enclosing")
        ),
        *(f"manifest.grammar.constant_declaration{k}" for k in ("", ".node", ".name", ".value")),
        *(
            f"manifest.files{k}"
            for k in (
                *("", ".extends", ".extensions", ".add_extensions", ".exclude", ".add_excludes"),
                ".supporting",
                *(".types", ".types.*.endings", ".types.*.names", ".types.*.reader"),
                ".types.*.format",
                *(f".types.*.path_values{k}" for k in ("", ".*.pattern", ".*.template")),
                ".types.*.path_values.*.relative_to",
                ".types.*.path_values.*.root_name",
                *(f".types.*.path_values.*{k}" for k in (".case", ".normalize")),
                *(f".types.*.path_values.*.normalize.*{k}" for k in (".replace", ".with")),
                *(f".types.*.sections{k}" for k in ("", ".*.name", ".*.open", ".*.close")),
                *(f".types.*.spans{k}" for k in ("", ".*.name", ".*.open", ".*.balance")),
                *(f".types.*{k}" for k in _RESOLVE),
            )
        ),
        *(f"file.needs{k}" for k in ("", ".types", ".roles")),
        *("file.roles", "file.roles.*.name"),
        *(
            f"file.edge_kinds{k}"
            for k in ("", ".*.kind", ".*.from", ".*.to", ".*.groups", ".*.realizes", ".*.cause")
        ),
        "file.edge_kinds.*.description",
        *(f"file.attributes{k}" for k in ("", ".*.name", ".*.on", ".*.description")),
        *(f"file.attributes{k}" for k in (".*.spreads", ".*.mark")),
        *(f"file.edge_attributes{k}" for k in ("", ".*.name", ".*.on", ".*.description")),
        *(f"file.attributes.*.spreads_along{k}" for k in ("", ".*.kind", ".*.to")),
        *(
            f"file.node_types{k}"
            for k in ("", ".*.name", ".*.parent", ".*.abstract", ".*.id_namespace", ".*.internal")
        ),
        *("file.node_types.*.boundary", "file.node_types.*.description"),
        *(f"file.imports{k}" for k in ("", ".*.ast", ".*.group_ast", ".*.clause", ".*.facts")),
        *(f"file.imports.*.bind{k}" for k in ("", ".name", ".prefix_from_group", ".strip_prefix")),
        "file.imports.*.bind.skip_when_field_set",
        *(f"file.imports.*.bind{k}" for k in (".unbound_aliases", ".normalize")),
        *(f"file.imports.*.bind.normalize.*{k}" for k in (".replace", ".with")),
        "file.rules",
        *(f"{_RULE}{k}" for k in ("rule", "reads", "in", "confidence", "match", "id", "emits")),
        *(f"{_RULE}line{k}" for k in ("", ".capture")),
        *(f"{_RULE}values{k}" for k in ("", ".*.from", ".*.from.capture", ".*.template")),
        *(f"{_RULE}values.*{k}" for k in (".from.enclosing", ".from.excluding_own", ".join")),
        *(
            f"{_RULE}values.*{k}"
            for k in (".normalize", ".normalize.*.replace", ".normalize.*.with")
        ),
        f"{_RULE}values.*.case",
        *(
            f"{_RULE}match.{k}"
            for k in (
                *("file", "ending", "filetype", "each", "where", "declaration", "name_child"),
                *("reference", "skip_names", "whole_written"),
                *("body_child", "holder", "attribute", "annotation", "text", "reads_sections"),
                "encloses_for",
                *("node_type", "follow", "unless", "unless_matched"),
            )
        ),
        *(f"{_RULE}match.follow.*.{k}" for k in _FOLLOW_STEPS),
        *(
            f"{_RULE}match.{key}.*.*.{k}"
            for key in ("unless", "unless_matched")
            for k in _FOLLOW_STEPS
        ),
        *(
            f"{_RULE}match.{key}.in_table.{k}"
            for key in ("follow.*", "unless.*.*", "unless_matched.*.*")
            for k in ("table", "capture", "value")
        ),
        f"{_RULE}match.skip_names.*.table",
        *(
            f"{_RULE}match.where.*.{k}"
            for k in ("key", "has_key", "id_matches", "is_mapping", "applies_to", "has_child")
        ),
        *(f"{_RULE}match.where.*.{k}" for k in ("within", "not_within")),
        *(f"{_RULE}match.where.*.name_matches{k}" for k in ("", ".child", ".nth", ".pattern")),
        *(
            f"{_RULE}match.where.*.{c}{k}"
            for c in _TABLE_CONDITIONS
            for k in ("", ".table", ".capture", ".fill", ".pattern")
        ),
        *(
            f"{_RULE}id.{k}"
            for k in (
                *("from", "from.capture", "from.attribute_argument", "from.annotation_key"),
                *("from.argument", "from.*.qualified", "from.*.docblock"),
                *("from.*.qualified.docblock", "pattern"),
                *("template", "must_be", "normalize", "normalize.*.replace", "normalize.*.with"),
            )
        ),
        *(f"{_RULE}id{k}" for k in (*_RESOLVE, *_TABLE_STEPS)),
        *(f"{_RULE}emits.*.binding{k}" for k in ("", ".name", ".target")),
        f"{_RULE}emits.*.withhold",
        *(f"{_RULE}emits.*.{k}" for k in ("node", "node.type", "attribute", "attribute.name")),
        *(f"{_RULE}emits.*.{k}" for k in ("attribute.from", "attribute.template", "edge")),
        f"{_RULE}emits.*.attribute.target",
        f"{_RULE}emits.*.edge.kind",
        *(f"{_RULE}emits.*.edge.attributes{k}" for k in ("", ".*.template", ".*.from")),
        *(
            f"{_RULE}emits.*.edge.attributes.*.from.{k}"
            for k in ("key", "attribute_argument", "annotation_key")
        ),
        f"{_RULE}emits.*.edge.to.from.attribute_argument",
        f"{_RULE}emits.*.edge.to.from.annotation_key",
        f"{_RULE}emits.*.edge.to.from.argument",
        *(f"{_RULE}emits.*.edge.to.normalize{k}" for k in ("", ".*.replace", ".*.with")),
        *(
            f"{_RULE}emits.*.edge.{end}{k}"
            for end in ("from", "to")
            for k in (
                *("", ".from", ".template", ".type", ".each", ".pattern", ".where", ".on_miss"),
                *(".where.*.matches", ".where.*.listed_at", ".from.key", ".from.capture"),
                ".on_miss_name",
                *(".boundary", ".boundary.kind", ".boundary.into"),
                *(".boundary.into.template", ".boundary.into.type"),
                ".where.*.not_matches",
                *(".from.*.key", ".from.*.each", ".types", ".declared", *_RESOLVE),
                *_TABLE_STEPS,
                *(
                    k.replace(".resolve", ".fallback", 1)
                    for k in (*_RESOLVE, *_TABLE_STEPS)
                    if k.startswith(".resolve")
                ),
            )
        ),
    }
)


def _schema_paths(schema: Mapping[str, Any], node: object, path: str) -> set[str]:
    """Each key path below ``path`` the schema node accepts, its ``$defs`` followed. ``$schema``
    names the contract a file is written against and carries no data, so it is left out."""
    if not isinstance(node, Mapping):
        return set()
    if "$ref" in node:
        return _schema_paths(schema, schema["$defs"][node["$ref"].rsplit("/", 1)[-1]], path)
    found: set[str] = set()
    for name, child in node.get("properties", {}).items():
        if name != "$schema":
            found |= {f"{path}.{name}", *_schema_paths(schema, child, f"{path}.{name}")}
    for branch in (*node.get("oneOf", ()), *node.get("anyOf", ())):
        found |= _schema_paths(schema, branch, path)
    for key in ("items", "additionalProperties"):
        found |= _schema_paths(schema, node.get(key), f"{path}.*")
    return found


#: Every other key path the two pack schemas accept. A rule that holds one is not executed; a pack
#: that holds any other one is reported as a rule the engine cannot execute.
UNEXECUTED_KEYS: tuple[str, ...] = tuple(
    sorted(
        {
            path
            for name, document in (("manifest", MANIFEST_SCHEMA), ("file", PACK_FILE_SCHEMA))
            for path in _schema_paths(_schema(document), _schema(document), name)
        }
        - EXECUTED_KEYS
    )
)


def unexecuted(document: object, prefix: str) -> list[str]:
    """The paths of ``UNEXECUTED_KEYS`` that start with ``prefix`` and that the document holds,
    each without the prefix, leaving out a path below another one found. A rule's paths are found
    only under the rule prefix ``file.rules.*.``, since the rule itself is reported."""
    paths, trie = _unexecuted_trie(prefix)
    held: set[str] = set()
    _held(document, trie, held)
    found = [path for path in paths if path in held]
    return [path for path in found if not any(path.startswith(f"{q}.") for q in found)]


@cache
def _unexecuted_trie(prefix: str) -> tuple[tuple[str, ...], dict[str, Any]]:
    """The paths of ``UNEXECUTED_KEYS`` that ``unexecuted`` looks for under ``prefix``, without
    it, and the same paths as a tree of segments, each written ``.<segment>``; the node a path ends
    at holds the path under ``""``."""
    paths = tuple(
        path.removeprefix(prefix)
        for path in UNEXECUTED_KEYS
        if path.startswith(prefix) and (prefix == _RULE or not path.startswith(_RULE))
    )
    trie: dict[str, Any] = {}
    for path in paths:
        node = trie
        for segment in path.split("."):
            node = node.setdefault(f".{segment}", {})
        node[""] = path
    return paths, trie


def _held(value: object, trie: Mapping[str, Any], held: set[str]) -> None:
    """Add to ``held`` each path of the trie the value holds, ``*`` standing for any entry."""
    for key, below in trie.items():
        if key == "":
            held.add(below)
        elif key == ".*":
            children = list(value.values()) if isinstance(value, Mapping) else []
            children += value if isinstance(value, list) else []
            for child in children:
                _held(child, below, held)
        elif isinstance(value, Mapping) and key[1:] in value:
            _held(value[key[1:]], below, held)


#: The values a reference rule gives its edge ends' templates, beside its name_matches groups.
_REFERENCE_VALUES = {"enclosing_type", "enclosing_method"}

#: The values a tree declaration or reference rule's table condition may test with ``fill``.
_TABLE_FILLS = frozenset({"enclosing_type"})

#: A reference rule's fills: beside those, ``qualified_name``, its first name child resolved as the
#: written name its edge end reads.
_REFERENCE_FILLS = _TABLE_FILLS | {"qualified_name"}

#: The keys of the rule shapes this engine executes. A rule with any other key is not run.
_RULE_KEYS = {"rule", "reads", "in", "match", "id", "emits", "confidence"}

#: The match keys of a rule that reads a parse tree.
_DECLARATION_MATCH = {
    *("declaration", "name_child", "body_child", "holder", "where", "filetype", "file", "ending"),
    "encloses_for",
}

#: The names the engine fills for a declaration rule's id. Any other name its template holds is a
#: path value, a settings value or a field of the matched node.
_TREE_FILLED = {
    *("declared_name", "namespace", "qualified_name", "enclosing_type", "enclosing_method"),
}

#: The edge ends of a tree rule that name a node, where the other kind of end is a written name.
_TREE_ENDS = {"this_node", "enclosing_class"}

#: The names a template of an annotation rule with ``match.each`` may fill: the entry's key and
#: value, and the full name of the declaration's nearest enclosing type; ``group``, the key a star
#: before the last one stands for, joins them when the path has one.
_EACH_FILLED = {"key", "value", "enclosing_type"}

#: The edge ends of a declaration rule: those, and the node the file's own rule made for it.
_DECLARATION_ENDS = {*_TREE_ENDS, "enclosing_file", "enclosing_method"}

#: The edge ends of an attribute rule that name a node; the other kind is an argument's value.
_ATTRIBUTE_ENDS = {"this_node", "enclosing_class", "enclosing_method"}

#: The edge ends whose value is the whole id another rule minted, namespace and all.
_WHOLE_ENDS = {"enclosing_declaration", "enclosing_class", "enclosing_method", "declared"}

#: A ``{name}`` in an id or edge template.
PLACEHOLDER = re.compile(r"\{(\w+)\}")

#: The key path an edge source ``text`` reads: an entry whose value is text holds it under this key
#: alone, which no other key path reaches.
TEXT = ""


class PackRulesUnreadable(HarnessError):
    """A rule file cannot be read, a type is declared twice, or a rule emits an undeclared type."""

    code = ExitCode.PACK_RULES_UNREADABLE


@dataclass(frozen=True, slots=True)
class TypeInfo:
    """One node type: its id namespace, its parent type, the pack that declared it, and whether
    it is marked internal or boundary."""

    name: str
    id_namespace: str | None
    parent: str | None
    pack: str
    internal: bool = False
    boundary: bool = False
    #: The pack's one-line text of what a node of this type is; ``""`` for none.
    description: str = ""


@dataclass(frozen=True, slots=True)
class KeyEquals:
    """A ``where`` condition: a value at the key path equals ``value``, type included, or with
    ``negate`` none does.

    An absent key equals ``None``.
    """

    path: str
    value: Any
    negate: bool = False


@dataclass(frozen=True, slots=True)
class HasKey:
    """A ``where`` condition: the key path reaches something."""

    path: str


@dataclass(frozen=True, slots=True)
class IdMatches:
    """A ``where`` condition: the pattern is found in the entry's key or the file's stem."""

    pattern: re.Pattern[str]


@dataclass(frozen=True, slots=True)
class IsMapping:
    """A ``where`` condition: whether the entry's value is a mapping, an empty value counting as an
    empty mapping, equals ``value``. A whole file's root is a mapping."""

    value: bool


@dataclass(frozen=True, slots=True)
class InTable:
    """A ``where`` condition: the rule's name, or the named ``capture`` of a name or id pattern in
    the same ``where``, is one of ``keys``, a table's keys; with ``negate`` it is not. With
    ``fill`` it tests the value of that name the engine fills at the match instead, or with
    ``pattern`` too, the ``capture`` of that pattern searched in it. A capture that took no text,
    and a fill the match lacks, is none of them."""

    keys: frozenset[str]
    capture: str = ""
    negate: bool = False
    fill: str = ""
    pattern: re.Pattern[str] | None = None


Condition = KeyEquals | HasKey | IdMatches | IsMapping | InTable


@dataclass(frozen=True, slots=True)
class Value:
    """A named value: one capture, or a template filled from the values known, then reshaped by
    ``normalize`` and then ``case``, ``lower``, ``upper`` or ``""``. A path value holds the
    ``pattern`` searched in the file's path, and its template is filled from that pattern's
    captures; with ``relative_to``, a folder name, the pattern is searched in the path below the
    deepest directory of that folder that holds the file. ``root_name`` names a settings value
    put, with a slash, before a searched path that starts at the project folder. ``enclosing``
    names a span and one capture of its opening: the value joins that capture of each span
    holding the match with ``join``; with ``excluding_own`` a span that opens where the match
    starts is left out."""

    name: str
    capture: str
    template: str | None
    normalize: tuple[tuple[re.Pattern[str], str], ...] = ()
    case: str = ""
    pattern: re.Pattern[str] | None = None
    relative_to: str = ""
    enclosing: tuple[str, str] | None = None
    join: str = ""
    excluding_own: bool = False
    root_name: str | None = None


@dataclass(frozen=True, slots=True)
class FileInfo:
    """What a declared file type says about its files: the values its path gives, and its
    sections, each a name, an opening pattern and a closing template; and the resolution steps,
    with their separator, an edge end of a text rule takes when it declares none. Last its spans,
    each the pack that declares it, a name, an opening pattern, and the opening and closing tokens
    it balances."""

    path_values: tuple[Value, ...] = ()
    sections: tuple[tuple[str, re.Pattern[str], str], ...] = ()
    resolve: tuple[Step, ...] = ()
    separator: str = ""
    spans: tuple[tuple[str, str, re.Pattern[str], re.Pattern[str], re.Pattern[str]], ...] = ()


@dataclass(frozen=True, slots=True)
class Rule:
    """One rule. ``supported`` is false for a shape this engine does not execute.

    ``each`` is the key path whose mapping entries the rule fires on, ``""`` for the file's top
    level, or ``None`` for the whole file. ``id_template`` names ``{file_stem}`` and ``{key}``.

    A rule that reads a parse tree holds ``declaration``, the tree node type it fires on, and its
    ``id_template`` names the tree sources instead; it is ``""`` for an edge rule with no id, and
    for an id from the call's argument ``id_argument``, a position.

    A rule that matches an attribute holds ``attribute``, the full name of its class, and
    ``applies_to``, the tree node type the attribute sits on. Its id is the value of the argument
    ``id_argument``, a name or a position, and ``must_be_literal`` says that value must be a text
    literal. Its ``attributes`` pair a name with an argument.

    A rule that matches a docblock annotation holds ``annotation``, the bare name written after the
    at sign, and ``applies_to``; ``id_argument`` and the second of each ``attributes`` pair name a
    key of the annotation's body, a dotted key one inside a group. With ``each``, keys joined by
    dots that end in a star, it fires on each entry of the group there, and its ``id_template``
    names ``{key}``, ``{value}``, ``{enclosing_type}`` and, for a star before the last, ``{group}``.
    """

    pack: str
    name: str
    supported: bool
    folders: tuple[str, ...]
    glob: str
    filetype: str
    node_type: str
    confidence: str
    where: tuple[Condition, ...] = ()
    normalize: tuple[tuple[re.Pattern[str], str], ...] = ()
    attributes: tuple[tuple[str, str], ...] = ()
    edges: tuple[EdgeSpec, ...] = ()
    reason: str = ""
    twin_type: str = ""
    each: str | None = None
    id_template: str = "{file_stem}"
    #: A declaration rule: the pattern searched in the text of the source ``id_source``, its named
    #: captures joining the values ``id_template`` may name; ``""`` for none.
    id_pattern: str = ""
    id_source: str = ""
    declaration: str = ""
    name_child: str = ""
    #: A declaration rule: the children walked from the match to its name, each by field or node
    #: type, when ``name_child`` is a list; ``name_child`` is then ``""``.
    name_path: tuple[str, ...] = ()
    #: A declaration rule: the pattern of its id's docblock source, whose one named group is the
    #: value, and whether that value is resolved through the file's imports and namespace.
    docblock: re.Pattern[str] | None = None
    docblock_qualified: bool = False
    body_child: str = ""
    #: A declaration rule: the tree node type its nearest enclosing holder must be; ``""`` for any.
    holder: str = ""
    #: A declaration rule: the packs whose reference rules take its node as an enclosing
    #: declaration, ahead of their own pack's rules at the same tree node.
    encloses_for: tuple[str, ...] = ()
    #: A declaration rule: the tree node types the match must have as direct children, and the
    #: fields of the matched node its id names.
    has_child: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()
    #: A declaration rule: for each ``within`` condition, the tree node types one of which must
    #: lie between the match and its nearest holder, that holder included; and the types of its
    #: ``not_within`` conditions, none of which may.
    within: tuple[frozenset[str], ...] = ()
    not_within: frozenset[str] = frozenset()
    #: A declaration rule: the fields its id reads resolved through the file's imports.
    qualified: tuple[str, ...] = ()
    #: A declaration or reference rule: each child, by field or node type, the pattern its whole
    #: text must match, and its place among the children of that node type, 0 when unnamed.
    name_matches: tuple[tuple[str, re.Pattern[str], int], ...] = ()
    attribute: str = ""
    applies_to: str = ""
    id_argument: str = ""
    must_be_literal: bool = False
    annotation: str = ""
    #: A reference rule: the tree node type it fires on, its ``name_child`` the written name's
    #: child, and ``member_child`` the child whose text follows the resolved name, or ``""``.
    #: ``skip_names`` holds the written names that make nothing, and ``whole_written`` says every
    #: node below the written name must be a written name too.
    reference: str = ""
    member_child: str = ""
    skip_names: frozenset[str] = frozenset()
    whole_written: bool = False
    #: A rule that reads its file as text: the pattern it fires on, and the capture of the id.
    #: Its ``attributes`` and each edge's ``key`` name a capture.
    text: re.Pattern[str] | None = None
    id_capture: str = ""
    #: A text or file rule's named values in order; a text rule's sections its match reads inside,
    #: and each attribute given as a name and a template; a text rule's ``id_template`` is its id
    #: template.
    values: tuple[Value, ...] = ()
    reads_sections: tuple[str, ...] = ()
    templates: tuple[tuple[str, str], ...] = ()
    #: A text rule's bindings, each a name template and a target template, and its id's
    #: resolution steps with their separator.
    bindings: tuple[tuple[str, str], ...] = ()
    id_resolve: tuple[Step, ...] = ()
    id_separator: str = ""
    #: A text rule's ``line`` capture: the node, its values and templates sit at its line.
    line_capture: str = ""
    #: A declaration, text or reference rule's ``match.ending``: the claimed endings of the files
    #: it reads; empty for any.
    endings: tuple[str, ...] = ()
    #: A map rule: the node type it matches, ``""`` on a file rule, and its follow steps, each a
    #: step name and its value: a kind, a tuple of kinds, a template, a pattern's expression and its
    #: unfilled compiled form, or a try's steps; and its unless and unless_matched chains, steps of
    #: the same kinds.
    matches_type: str = ""
    follow: tuple[tuple[str, Any], ...] = ()
    unless: tuple[tuple[tuple[str, Any], ...], ...] = ()
    unless_matched: tuple[tuple[tuple[str, Any], ...], ...] = ()
    #: A map rule's attributes, each its name, its template and the node it is written on,
    #: ``this_node`` or ``matched_node``.
    writes: tuple[tuple[str, str, str], ...] = ()
    #: A map rule that withholds: the node it takes out, ``this_node`` or ``matched_node``; ``""``
    #: for any other rule.
    withholds: str = ""


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    """One edge a rule emits. ``parts`` is the list form of the end's source.

    A part is ``("key", path)``, ``("each", path)`` or ``("entry", "")`` for the entry's own key;
    ``from: []`` is the one part ``("file", "")``, a template over the path values alone;
    without parts the end reads ``key``. A rule
    that reads data runs from ``this_node`` to that end, and ``finish`` is ``""``. A rule that
    reads a parse tree names each end in ``start`` and ``finish``: ``this_node``,
    ``enclosing_class``, ``declared`` for the node of the type ``declared`` holds at that end, or,
    for ``finish``, ``qualified_name`` for each name written in the match. An attribute rule also
    names ``enclosing_method``, and its ``finish`` may be ``attribute_argument`` with the argument
    in ``key``. A reference rule's ``key`` is the position of the call's argument its end reads,
    or ``""`` for the written name.
    """

    kind: str
    key: str
    each: bool
    matches: str | None
    pattern: re.Pattern[str] | None
    template: str | None
    parts: tuple[tuple[str, str], ...]
    start: str = "this_node"
    finish: str = ""
    #: The template begins with a declared id namespace and two colons, so its value is a full id.
    full_id: bool = False
    #: The key path of a list in the same file that must hold the end's value; ``None`` for none.
    listed_at: str | None = None
    #: Globs a list-form end's each key, or a key end's each value, must not match; the end's
    #: ``matches`` glob it must.
    not_matches: tuple[str, ...] = ()
    #: The type the composed end has when no rule finds it; ``""`` for the kind's types there.
    #: A data or text rule's composed end is the from end when ``start`` is ``""``.
    to_type: str = ""
    #: The state the composed end takes when no rule maps its id, ``unresolved`` or
    #: ``unknown_boundary``; ``""`` for none.
    on_miss: str = ""
    #: ``boundary``: the into node's name and type, and the edge kind from the end to it.
    into: tuple[str, str, str] | None = None
    #: A text rule's end: its resolution steps and their separator.
    resolve: tuple[Step, ...] = ()
    separator: str = ""
    #: The steps that resolve the written name a second time; its ids follow the first name's.
    fallback: tuple[Step, ...] = ()
    #: ``on_miss_name: fallback``: when no candidate is mapped, the end is the fallback name's.
    miss_fallback: bool = False
    #: The composed end's candidate types, in order, in place of ``to_type``; ``to_type`` is the
    #: first of them.
    types: tuple[str, ...] = ()
    #: The node type of a ``declared`` end, at from and at to; ``""`` at an end that is not one.
    declared: tuple[str, str] = ("", "")
    #: A reference rule's from end written as a template, in place of ``enclosing_declaration``.
    from_template: str | None = None
    #: An annotation rule's ``template`` end: the normalize steps run on its filled text.
    normalize: tuple[tuple[re.Pattern[str], str], ...] = ()
    #: The edge's attributes, each its name and its source: a template on a text, map,
    #: declaration or reference rule; a key path on a data rule; an argument on an attribute rule;
    #: a key on an annotation rule.
    attributes: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class EdgeKind:
    """One edge kind: the types allowed at each end, whether its from end belongs to the
    container at its to end, which end is a concrete form of the other: ``from``, ``to``, or
    ``""`` for neither, the one-line text of what it says, ``""`` for none, and which end sets off
    the other: ``from``, ``to``, ``none``, ``touch`` when the from end only points at the to end,
    or ``""`` when neither the kind nor its ``groups`` or ``realizes`` says."""

    name: str
    from_types: tuple[str, ...]
    to_types: tuple[str, ...]
    groups: bool = False
    realizes: str = ""
    description: str = ""
    cause: str = ""


@dataclass(frozen=True, slots=True)
class Attribute:
    """One declared node attribute: the types a rule may write it on, whether a container's value
    reaches its members, the further edge kinds it travels along with the end each goes to, the
    mark a reader shows for it, ``""`` for none, and its text; and the pack and file that declared
    it first."""

    name: str
    on: tuple[str, ...]
    spreads: bool = False
    along: tuple[tuple[str, str], ...] = ()
    mark: str = ""
    description: str = ""
    pack: str = field(default="", compare=False)
    file: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True)
class EdgeAttribute:
    """One declared edge attribute: the edge kinds a rule may write it on and its text; and the
    pack and file that declared it first."""

    name: str
    on: tuple[str, ...]
    description: str = ""
    pack: str = field(default="", compare=False)
    file: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True)
class BoundaryEntry:
    """One name a boundary group lists: the pack and group that list it, the group's node type,
    the type that classifies a first-party descendant of it or ``None``, and the edge kinds that
    carry descent toward it."""

    pack: str
    group: str
    type: str
    classifies: str | None
    ancestry: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RuleSet:
    """Every rule in load order, the table of declared types and the table of edge kinds.

    ``grammars`` holds, for each file type a supported tree rule reads, the grammar of its pack.
    ``values`` holds the project's settings values, which every template may name.
    ``tables`` holds, for each pack, the tables its table steps may name.
    ``boundary`` holds, by node id, each listing of a name by a boundary group of a loaded pack,
    sorted by pack and group. ``attributes`` holds each declared attribute by name, and
    ``edge_attributes`` each declared edge attribute.
    """

    rules: tuple[Rule, ...]
    types: Mapping[str, TypeInfo]
    edge_kinds: Mapping[str, EdgeKind]
    conflicts: tuple[Problem, ...] = ()
    grammars: Mapping[str, Grammar] = field(default_factory=dict)
    files: Mapping[str, FileInfo] = field(default_factory=dict)
    values: Mapping[str, str] = field(default_factory=dict)
    tables: Mapping[str, Mapping[str, Mapping[str, str]]] = field(default_factory=dict)
    boundary: Mapping[str, tuple[BoundaryEntry, ...]] = field(default_factory=dict)
    attributes: Mapping[str, Attribute] = field(default_factory=dict)
    edge_attributes: Mapping[str, EdgeAttribute] = field(default_factory=dict)


def load_rules(
    packs: Sequence[LoadedPack],
    values: Mapping[str, str] | None = None,
    origins: Mapping[str, str] | None = None,
) -> RuleSet:
    """Read each pack's rule files, in pack order and then file order, and check the types.

    Raises ``PackRulesUnreadable`` for an unreadable file, a type entry with no string name, a
    type declared twice, and a supported rule that emits a type with no id namespace. An edge kind
    declared twice with different ends is left in ``RuleSet.conflicts``, so the run can report it
    beside the other problems of the packs, and so is a name the settings ``values`` and a pack
    both give, a path value template or normalize step naming a value nothing gives, and a
    declaration rule's id naming a name that is no field of its grammar and no value, and so is a
    boundary group whose type, classifying type or ancestry kind the run cannot use. ``origins``
    names the settings file of each settings value. Every pack given has passed its schema.
    """
    values = dict(values or {})
    types: dict[str, TypeInfo] = {}
    kinds: dict[str, EdgeKind] = {}
    attributes: dict[str, Attribute] = {}
    edge_attributes: dict[str, EdgeAttribute] = {}
    conflicts: list[Problem] = []
    declared_at: dict[str, tuple[str, str]] = {}
    rules: list[Rule] = []
    items: list[Mapping[str, Any]] = []
    sources: list[str] = []
    siblings: dict[str, list[Mapping[str, Any]]] = {}
    imports: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    tables = _tables(packs, conflicts)
    for pack in packs:
        for relative, document, readable, _ in pack_files(pack):
            if relative == MANIFEST_FILENAME:
                continue
            if not readable or not isinstance(document, Mapping):
                raise PackRulesUnreadable(
                    f"{pack.name.pack}/{relative} cannot be read as a rule file",
                    {"pack": pack.name.pack, "file": relative},
                )
            _read_types(pack.name.pack, document.get("node_types"), types)
            _read_kinds(
                pack.name.pack, relative, document.get("edge_kinds"), kinds, conflicts, declared_at
            )
            _read_attributes(
                pack.name.pack, relative, document.get("attributes"), attributes, conflicts
            )
            _read_edge_attributes(
                pack.name.pack,
                relative,
                document.get("edge_attributes"),
                edge_attributes,
                conflicts,
            )
            imports.setdefault(pack.name.pack, []).extend(
                (f"{pack.name.pack}/{relative}", entry) for entry in document.get("imports", [])
            )
            for item in document.get("rules", []):
                rules.append(_read_rule(pack.name.pack, item, tables[pack.name.pack]))
                items.append(item)
                sources.append(relative)
                siblings.setdefault(pack.name.pack, []).append(item)
    prefixes = tuple(f"{t.id_namespace}::" for t in types.values() if t.id_namespace)
    twins = {pack: node_rules(entries) for pack, entries in siblings.items()}
    rules = [
        _check_edges(_full_ids(_with_twin(rule, item, twins[rule.pack]), prefixes), types, kinds)
        for rule, item in zip(rules, items, strict=True)
    ]
    file_types = FileTypes.build(packs, {})
    rules = [_check_ending(_check_reader(rule, file_types), file_types) for rule in rules]
    files = _file_info(packs)
    own = {pack.name.pack: declared_values(pack) for pack in packs}
    declared = {name for names in own.values() for name in names}
    # A rule may rely on a value its pack, or a pack it depends on, declares; a given one is shared.
    known = {
        pack: {**dict.fromkeys((n for p in walk for n in own.get(p, [])), ""), **values}
        for pack, walk in _visible_packs(packs).items()
    }
    rules = [
        _check_names(rule, files.get(rule.filetype, FileInfo()), known[rule.pack]) for rule in rules
    ]
    conflicts.extend(
        _collisions(rules, sources, files, packs, values, origins or {}, declared, known)
    )
    conflicts.extend(_unknown_grammar_kinds(packs, imports))
    grammars: dict[str, Grammar] = {}
    for index, rule in enumerate(rules):
        tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
        if rule.supported and tree and rule.filetype not in grammars:
            try:
                grammars[rule.filetype] = _grammar(rule.filetype, packs, imports)
            except _Unsupported as reason:
                rules[index] = replace(rule, supported=False, reason=str(reason))
        if rules[index].supported and rule.declaration:
            conflicts.extend(_unknown_fields(rule, sources[index], grammars[rule.filetype]))
        if rules[index].supported and tree and (unknown_kinds := _unknown_kinds(rule, grammars)):
            rules[index] = replace(rule, supported=False, reason=unknown_kinds)
        if rules[index].supported and rule.attribute and not grammars[rule.filetype].attribute:
            missing = f"the grammar for {rule.filetype} declares no identity.attribute block"
            rules[index] = replace(rule, supported=False, reason=missing)
        if rules[index].supported and rule.annotation and not grammars[rule.filetype].comment:
            missing = f"the grammar for {rule.filetype} declares no identity.comment"
            rules[index] = replace(rule, supported=False, reason=missing)
        if rules[index].supported and tree and _reads_imports(rule, grammars[rule.filetype]):
            paths = {value.name for value in files.get(rule.filetype, FileInfo()).path_values}
            given = paths | set(known[rule.pack])
            unknown: dict[str, set[str]] = {}
            for entry in grammars[rule.filetype].imports:
                absent = set(_step_names(entry.normalize)) - given
                if absent:
                    unknown.setdefault(entry.source, set()).update(absent)
            if unknown:
                unread = "; ".join(
                    f"the imports of {source} have a normalize step naming "
                    f"{', '.join(sorted(names))}, which is no path value or settings value"
                    for source, names in sorted(unknown.items())
                )
                rules[index] = replace(rule, supported=False, reason=unread)
    visible = _visible_packs(packs)
    rules = [
        _check_encloses(rule, rules, types, kinds, visible[rule.pack][1:])
        if rule.supported and rule.encloses_for
        else rule
        for rule in rules
    ]
    for rule in rules:
        if (
            rule.supported
            and rule.node_type in types
            and namespace_of(types, rule.node_type) is None
        ):
            raise PackRulesUnreadable(
                f"rule {rule.name} of {rule.pack} emits {rule.node_type}, "
                "which no loaded pack declares with an id_namespace",
                {"pack": rule.pack, "rule": rule.name, "type": rule.node_type},
            )
    boundary = _boundary_entries(packs, types, kinds, conflicts)
    return RuleSet(
        rules=tuple(rules),
        types=types,
        edge_kinds=kinds,
        conflicts=tuple(conflicts),
        grammars=grammars,
        files=files,
        values=values,
        tables=tables,
        boundary=boundary,
        attributes=attributes,
        edge_attributes=edge_attributes,
    )


def declared_values(pack: LoadedPack) -> list[str]:
    """The settings value names the pack's manifest declares its rules read, sorted."""
    found = pack.manifest.document.get("values")
    return sorted(str(name) for name in found) if isinstance(found, Mapping) else []


def _tables(
    packs: Sequence[LoadedPack], problems: list[Problem]
) -> dict[str, dict[str, Mapping[str, str]]]:
    """The tables of each pack and of every pack it depends on, directly or not; of two tables of
    one name, the one of the pack nearer in the walk from the pack wins. A table holds the rows
    the loaded packs' ``add_table_rows`` give it; the problems of those rows go to ``problems``."""
    declared: dict[str, dict[str, Mapping[str, str]]] = {}
    for p in packs:
        own = p.manifest.document.get("tables")
        declared[p.name.pack] = dict(own) if isinstance(own, Mapping) else {}
    problems.extend(_add_rows(packs, declared))
    found: dict[str, dict[str, Mapping[str, str]]] = {}
    for pack, walk in _visible_packs(packs).items():
        visible: dict[str, Mapping[str, str]] = {}
        for name in walk:
            for table, entries in declared.get(name, {}).items():
                visible.setdefault(table, entries)
        found[pack] = visible
    return found


def _add_rows(
    packs: Sequence[LoadedPack], declared: dict[str, dict[str, Mapping[str, str]]]
) -> list[Problem]:
    """Add each pack's ``add_table_rows`` to the tables in ``declared``, and return the problem of
    each row group naming a pack it does not depend on or a table that pack does not declare, and
    of each key given a value other than the owner's or, without one, the first adding pack's by
    name. A grown table lists the owner's rows and then the added keys sorted, so neither the
    order the packs load in nor the order their rows are written in changes it."""
    walks = _visible_packs(packs)
    added: dict[tuple[str, str], dict[str, list[tuple[str, str]]]] = {}
    problems: list[Problem] = []
    for pack in sorted(packs, key=lambda p: p.name.pack):
        name = pack.name.pack
        where = f"{name}/{MANIFEST_FILENAME}: add_table_rows"
        found = pack.manifest.document.get("add_table_rows")
        for owner, tables in sorted((found if isinstance(found, Mapping) else {}).items()):
            detail = {"pack": name, "owner": str(owner)}
            if owner not in walks[name][1:]:
                message = f"{where} names {owner}, which {name} does not depend on"
                problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                continue
            for table, rows in sorted(tables.items()):
                if table not in declared.get(owner, {}):
                    message = (
                        f"{where} names the table {table} of {owner}, which {owner} does not "
                        "declare under tables"
                    )
                    problems.append(
                        Problem(ExitCode.PACK_RULES_UNREADABLE, message, {**detail, "table": table})
                    )
                    continue
                for key, value in rows.items():
                    given = added.setdefault((owner, table), {}).setdefault(str(key), [])
                    given.append((name, str(value)))
    for (owner, table), keys in sorted(added.items()):
        grown = dict(declared[owner][table])
        for key, given in sorted(keys.items()):
            first, kept = (owner, grown[key]) if key in grown else given[0]
            problems.extend(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{adder}/{MANIFEST_FILENAME}: add_table_rows gives {key} in the table "
                    f"{table} of {owner} the value {value}, where {first} gives {kept}",
                    {"pack": adder, "owner": owner, "table": table, "key": key},
                )
                for adder, value in given
                if value != kept
            )
            grown.setdefault(key, kept)
        declared[owner][table] = grown
    return problems


def _visible_packs(packs: Sequence[LoadedPack]) -> dict[str, list[str]]:
    """Each pack's name, then the name of every pack it depends on, directly or not, nearer
    first."""
    depends = {p.name.pack: [d.partition("@")[0] for d in p.manifest.depends] for p in packs}
    found: dict[str, list[str]] = {}
    for pack in depends:
        seen: list[str] = []
        pending = [pack]
        while pending:
            name = pending.pop(0)
            if name not in seen:
                seen.append(name)
                pending.extend(depends.get(name, []))
        found[pack] = seen
    return found


def _boundary(packs: Sequence[LoadedPack]) -> dict[str, Mapping[str, Mapping[str, Any]]]:
    """The boundary groups each pack declares, by pack. No rule names a group, so no group hides
    another of the same name."""
    declared: dict[str, Mapping[str, Mapping[str, Any]]] = {}
    for p in packs:
        own = p.manifest.document.get("boundary")
        declared[p.name.pack] = own if isinstance(own, Mapping) else {}
    return declared


#: The boundary block's working shape, named by each refusal of a group.
_BOUNDARY_SHAPE = (
    "boundary: {<group>: {type: <node type>, ancestry: [<edge kind>], "
    "names: {<name>: <node type or ~>}}}"
)


def _boundary_entries(
    packs: Sequence[LoadedPack],
    types: Mapping[str, TypeInfo],
    kinds: Mapping[str, EdgeKind],
    conflicts: list[Problem],
) -> dict[str, tuple[BoundaryEntry, ...]]:
    """Each listing of a name by a group a loaded pack declares, by node id, sorted by pack and
    group; an id several groups list keeps each listing.

    A group whose type no pack the declaring pack sees declares with an id namespace, whose names
    value no such pack declares, or whose ancestry names a kind no pack declares is left out, with
    a problem in ``conflicts``.
    """
    declared = _boundary(packs)
    found: dict[str, list[BoundaryEntry]] = {}
    for pack, walk in _visible_packs(packs).items():
        for group, spec in declared[pack].items():
            kind = str(spec["type"])
            namespace = namespace_of(types, kind)
            reasons: list[str] = []
            if kind not in types or types[kind].pack not in walk or namespace is None:
                reasons.append(
                    f"the type {kind}, which neither {pack} nor a pack it depends on declares "
                    "with an id_namespace"
                )
            else:
                reasons.extend(
                    f"the names value {value} for {name}, which neither {pack} nor a pack it "
                    "depends on declares"
                    for name, value in spec["names"].items()
                    if value is not None and (value not in types or types[value].pack not in walk)
                )
            reasons.extend(
                f"the ancestry kind {edge}, which no loaded pack declares"
                for edge in spec["ancestry"]
                if edge not in kinds
            )
            for reason in reasons:
                conflicts.append(
                    Problem(
                        ExitCode.RULE_NOT_EXECUTABLE,
                        f"{pack}/{MANIFEST_FILENAME}: the boundary group {group} names {reason}; "
                        f"write {_BOUNDARY_SHAPE}",
                        {"pack": pack, "file": MANIFEST_FILENAME, "group": str(group)},
                    )
                )
            if reasons:
                continue
            for name, value in spec["names"].items():
                found.setdefault(f"{namespace}::{name}", []).append(
                    BoundaryEntry(pack, str(group), kind, value, tuple(spec["ancestry"]))
                )
    return {
        node: tuple(sorted(entries, key=lambda e: (e.pack, e.group)))
        for node, entries in found.items()
    }


def _file_info(packs: Sequence[LoadedPack]) -> dict[str, FileInfo]:
    """Each declared file type's path values, sections and spans, by type name.

    Raises ``PackRulesUnreadable`` for a pattern that does not compile, a span whose balance is not
    two different tokens, and a ``relative_to`` naming a folder no loaded pack declares or
    whose value holds ``**``, naming the pack.
    """
    found: dict[str, FileInfo] = {}
    for pack in packs:
        files = pack.manifest.document.get("files")
        declared = files.get("types") if isinstance(files, Mapping) else None
        for name, spec in declared.items() if isinstance(declared, Mapping) else ():
            try:
                values = tuple(
                    _read_value(str(key), value, path=True)
                    for key, value in spec.get("path_values", {}).items()
                )
                sections = tuple(
                    (str(s["name"]), _regex(s["open"]), _closing(s["close"], s["open"]))
                    for s in spec.get("sections", [])
                )
                steps = _read_steps(spec.get("resolve", []))
                spans = tuple(
                    (pack.name.pack, str(s["name"]), _regex(s["open"]), *_balance(s["balance"]))
                    for s in spec.get("spans", [])
                )
                for value in values:
                    _flat_folder(value, packs)
            except _Unsupported as reason:
                raise PackRulesUnreadable(
                    f"{pack.name.pack}/{MANIFEST_FILENAME}: the file type {name}: {reason}",
                    {"pack": pack.name.pack, "file": MANIFEST_FILENAME, "name": str(name)},
                ) from reason
            known = found.get(name, FileInfo())
            found[name] = FileInfo(
                known.path_values + values,
                known.sections + sections,
                known.resolve or steps,
                known.separator if known.resolve else str(spec.get("separator", "")),
                known.spans + spans,
            )
    return found


def _balance(pair: object) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """A span's opening and closing tokens: an entry of one character matches that character,
    and a longer one is a pattern, refused when it matches the empty text. The two entries are
    compared as written only."""
    if not (
        isinstance(pair, list)
        and len(pair) == 2
        and all(isinstance(c, str) and c for c in pair)
        and pair[0] != pair[1]
    ):
        raise _Unsupported("a span's balance is not two different tokens")
    tokens = []
    for token in pair:
        pattern = re.compile(re.escape(token)) if len(token) == 1 else _regex(token)
        if pattern.match("") is not None:
            raise _Unsupported(f"the balance entry {token} matches the empty text")
        tokens.append(pattern)
    return tokens[0], tokens[1]


def _flat_folder(value: Value, packs: Sequence[LoadedPack]) -> None:
    """Refuse a ``relative_to`` naming a folder no loaded pack declares, or whose value holds
    ``**``: the deepest directory below it would win over the folder itself."""
    if not value.relative_to:
        return
    key = f"path_values.{value.name}.relative_to"
    try:
        deep = holds_double_star(value.relative_to, packs, {})
    except FolderUnresolved as error:
        raise _Unsupported(f"{key} names the folder {value.relative_to}: {error}") from error
    if deep:
        raise _Unsupported(f"{key} names the folder {value.relative_to}, whose value holds **")


def _closing(close: object, opening: object) -> str:
    """The closing template, checked to compile with each placeholder of a named capture of the
    opening pattern standing for empty text."""
    groups = _regex(opening).groupindex
    if not isinstance(close, str):
        raise _Unsupported("a section's close is not a string")
    _regex(PLACEHOLDER.sub(lambda p: "" if p.group(1) in groups else p.group(0), close))
    return close


def _check_names(rule: Rule, info: FileInfo, values: Mapping[str, str]) -> Rule:
    """The rule, marked not executed when a template or a normalize step names a value nothing
    gives, a value's template names a value defined after it, or the match reads a section its
    file type does not declare. A declaration rule is given the fields its id names."""
    tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
    known = {value.name for value in info.path_values} | set(values)
    normalize = [*rule.normalize, *(step for value in rule.values for step in value.normalize)]
    # An annotation rule's steps fill from its entry alone; _build_attribute checks their names.
    unnamed = set() if rule.annotation else set(_step_names(normalize)) - known
    if rule.supported and unnamed:
        reason = (
            f"a normalize step names {', '.join(sorted(unnamed))}, which is no path value or "
            "settings value"
        )
        return replace(rule, supported=False, reason=reason)
    if rule.supported and rule.declaration:
        captures = set(compile_unfilled(rule.id_pattern).groupindex)
        clash = captures & (_TREE_FILLED | known)
        unknown = set(value_names(rule.id_pattern)) - known
        if clash or unknown:
            reason = (
                f"the id pattern captures {', '.join(sorted(clash))}, a name the engine, a path "
                "value or a settings value gives"
                if clash
                else f"the id pattern names {', '.join(sorted(unknown))}, which is no path value "
                "or settings value"
            )
            return replace(rule, supported=False, reason=reason)
        named = {*PLACEHOLDER.findall(rule.id_template), rule.id_source} - {""}
        named = named - _TREE_FILLED - known - captures - set(_groups(rule.docblock))
        if set(rule.qualified) - named:
            lacking = ", ".join(sorted(set(rule.qualified) - named))
            reason = f"the id source qualified names {lacking}, which is no field of the match"
            return replace(rule, supported=False, reason=reason)
        return replace(rule, fields=tuple(sorted(named)))
    if rule.supported and rule.matches_type:
        return _check_map_names(rule, values)
    if not rule.supported or tree:
        return rule
    if rule.text is not None:
        known |= {"file_stem", *rule.text.groupindex}
    else:
        known |= {"file_stem", *(("key",) if rule.each is not None else ())}
    for value in rule.values:
        later = set(PLACEHOLDER.findall(value.template or "")) - known
        if later:
            missing = ", ".join(sorted(later))
            reason = (
                f"the value {value.name} names {missing}, which is no capture, path value, "
                "settings value or value defined before it"
            )
            return replace(rule, supported=False, reason=reason)
        known.add(value.name)
    templates = [rule.id_template, *(v.template or "" for v in rule.values)]
    if rule.text is not None:
        templates += [t for _, t in rule.templates] + [e.template or "" for e in rule.edges]
        templates += [t for e in rule.edges for _, t in e.attributes]
        templates += [t for binding in rule.bindings for t in binding]
    names = {name for template in templates for name in PLACEHOLDER.findall(template)}
    if names - known:
        missing = ", ".join(sorted(names - known))
        return replace(
            rule,
            supported=False,
            reason=f"a template names {missing}, which is "
            "no capture, value, path value or settings value the rule has",
        )
    if rule.text is not None:
        steps = [
            *rule.id_resolve,
            *(s for edge in rule.edges for s in edge.resolve + edge.fallback),
        ]
        prefixing = ("prefix_with", "prefix_bare_with")
        named = {argument for kind, argument in steps if kind in prefixing} - known
        if any(not edge.resolve for edge in rule.edges):
            paths = {value.name for value in info.path_values} | set(values)
            named |= {argument for kind, argument in info.resolve if kind in prefixing} - paths
        if named:
            return replace(
                rule,
                supported=False,
                reason=f"a prefix_with step names {', '.join(sorted(named))}, which is "
                "no capture, value, path value or settings value the rule has",
            )
    sections = {name for name, _, _ in info.sections}
    if set(rule.reads_sections) - sections:
        missing = ", ".join(sorted(set(rule.reads_sections) - sections))
        reason = f"match.reads_sections names {missing}, which its file type does not declare"
        return replace(rule, supported=False, reason=reason)
    captured = {
        (name, group) for _, name, opening, _, _ in info.spans for group in opening.groupindex
    }
    for value in rule.values:
        if value.enclosing is not None and value.enclosing not in captured:
            span, capture = value.enclosing
            reason = (
                f"the value {value.name} names the capture {capture} of the span {span}, which "
                "its file type does not declare"
            )
            return replace(rule, supported=False, reason=reason)
    return rule


def _check_map_names(rule: Rule, values: Mapping[str, str]) -> Rule:
    """The map rule, marked not executed when a follow or unless step's node template, or an
    in_table step, names a name that no id_matches before it captures and no settings value gives,
    an in_table step gives a capture already made, or its id or an edge
    template names one that no id_matches of the rule captures and no settings value gives. An
    unless chain knows only the captures of ``where`` and its own; an unless_matched chain knows
    those of ``follow`` too."""
    known = set(values)
    for condition in rule.where:
        known |= set(condition.pattern.groupindex) if isinstance(condition, IdMatches) else set()

    tabled: set[str] = set()

    def walk(steps: Sequence[tuple[str, Any]], inside: str, known: set[str]) -> str | None:
        """The reason the first node or id_matches step names a capture nothing before it made, or
        a step captures a name an in_table step before it gives, or None; a ``try`` is walked in
        place, its captures known to the steps after it."""
        for name, value in steps:
            taken = (
                set(value[1].groupindex)
                if name == "id_matches"
                else {value}
                if name == "edge_attribute"
                else set()
            )
            if taken & tabled:
                shown = value[0] if name == "id_matches" else value
                return (
                    f"the follow step {name} {shown}{inside} captures "
                    f"{', '.join(sorted(taken & tabled))}, which an in_table step before it "
                    "gives from a table"
                )
            if name == "id_matches" and set(value_names(value[0])) - known:
                lacking = ", ".join(sorted(set(value_names(value[0])) - known))
                return (
                    f"the follow step id_matches {value[0]}{inside} names {lacking}, "
                    "which no id_matches captures before it"
                )
            if name == "id_matches":
                known.update(value[1].groupindex)
            elif name == "edge_attribute":
                known.add(value)
            elif name == "in_table" and value[0] not in known:
                return (
                    f"the follow step in_table{inside} names the capture {value[0]}, "
                    "which no id_matches captures before it"
                )
            elif name == "in_table" and value[1] in known:
                return (
                    f"the follow step in_table{inside} gives the capture {value[1]}, "
                    "which a step before it already captures"
                )
            elif name == "in_table" and value[1]:
                known.add(value[1])
                tabled.add(value[1])
            elif name == "try":
                reason = walk(value, " inside try", known)
                if reason:
                    return reason
            elif name == "node" and set(PLACEHOLDER.findall(value)) - known:
                lacking = ", ".join(sorted(set(PLACEHOLDER.findall(value)) - known))
                return (
                    f"the follow step node {value}{inside} names {lacking}, "
                    "which no id_matches captures before it"
                )
        return None

    unless = [(chain, walk(chain, " inside unless", set(known))) for chain in rule.unless]
    followed = walk(rule.follow, "", known)
    hint = "; a chain that names a capture of follow goes in unless_matched"
    reasons: list[str | None] = [
        reason + (hint if walk(chain, "", set(known)) is None else "")
        for chain, reason in unless
        if reason
    ]
    reasons.append(followed)
    reasons += [walk(chain, " inside unless_matched", set(known)) for chain in rule.unless_matched]
    reason = next(filter(None, reasons), None)
    if reason:
        return replace(rule, supported=False, reason=reason)
    templates = [rule.id_template, *(edge.template or "" for edge in rule.edges)]
    templates += [t for edge in rule.edges for _, t in edge.attributes]
    missing = sorted({name for t in templates for name in PLACEHOLDER.findall(t)} - known)
    if missing:
        reason = f"a template names {', '.join(missing)}, which no id_matches of the rule captures"
        return replace(rule, supported=False, reason=reason)
    return rule


def _unknown_fields(rule: Rule, source: str, grammar: Grammar) -> list[Problem]:
    """A problem for each name the declaration rule's id reads as a node field that is no field of
    the grammar, naming the rule, the template and the name. A grammar that cannot be imported
    is left to the grammar check."""
    try:
        language = _parser(grammar.language).language
    except Exception:  # noqa: BLE001 - any failure of a grammar's import, reported elsewhere
        language = None
    if language is None:
        return []
    return [
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{rule.pack}/{source}: the rule {rule.name} has the id template "
            f"{rule.id_template}, which names {name}, no field of the {grammar.language} "
            "grammar, path value or settings value",
            {"pack": rule.pack, "file": source, "rule": rule.name, "name": name},
        )
        for name in rule.fields
        if language.field_id_for_name(name) is None
    ]


_TYPE, _EITHER, _FIELD = "node type", "field or node type", "field"


def _undefined(language_name: str, keys: Iterable[tuple[str, Iterable[str], str]]) -> list[str]:
    """For each key, given with the names it holds and what it reads them as, ``node type``,
    ``field`` or ``field or node type``, the sentences naming those the grammar ``language_name``
    defines as no such thing. A supertype counts as no node type, since no node has it as its own
    type. Empty when the grammar cannot be imported: the grammar check reports that."""
    try:
        language = _parser(language_name).language
    except Exception:  # noqa: BLE001 - any failure of a grammar's import, reported elsewhere
        return []
    if language is None:
        return []
    found = []
    for key, names, what in keys:
        unknown: set[str] = set()
        supertypes: set[str] = set()
        for name in names:
            named = language.id_for_node_kind(name, True)
            # node_kind_is_supertype answers true for most kinds in tree-sitter 0.26.0; this list
            # holds the supertypes only.
            supertype = named in language.supertypes
            if what != _FIELD and (
                language.id_for_node_kind(name, False) is not None
                or (named is not None and not supertype)
            ):
                continue
            if what != _TYPE and language.field_id_for_name(name) is not None:
                continue
            (supertypes if supertype and what != _FIELD else unknown).add(name)
        head = f"{key} names {{}}, no {what} of the {language_name} grammar"
        if unknown:
            found.append(head.format(", ".join(sorted(unknown))))
        if supertypes:
            sentence = head.format(", ".join(sorted(supertypes)))
            found.append(f"{sentence}: a supertype, the type of no node")
    return found


def _unknown_kinds(rule: Rule, grammars: Mapping[str, Grammar]) -> str:
    """Why the rule cannot run when a key of it names a tree node type or a field the grammar of
    its file type does not define, or, where a child is read by field else by node type, neither;
    ``""`` when none does."""
    children = [*rule.name_path, *([rule.name_child, rule.member_child] if rule.reference else [])]
    # A string name_child of a declaration rule is read as a field only.
    field = [rule.name_child] if rule.declaration and rule.name_child else []
    plain = [child for child, _, nth in rule.name_matches if not nth and child != rule.name_child]
    keys = [
        ("match.declaration", [rule.declaration] if rule.declaration else [], _TYPE),
        ("match.reference", [rule.reference] if rule.reference else [], _TYPE),
        ("match.holder", [rule.holder] if rule.holder else [], _TYPE),
        ("match.name_child", [child for child in children if child], _EITHER),
        ("match.name_child", field, _FIELD),
        # A field here names no node type, so the holder's body ends no walk: used on purpose.
        ("match.body_child", [rule.body_child] if rule.body_child else [], _EITHER),
        ("has_child", rule.has_child, _TYPE),
        ("applies_to", [rule.applies_to] if rule.applies_to else [], _TYPE),
        ("name_matches", [child for child, _, nth in rule.name_matches if nth], _TYPE),
        ("name_matches", plain, _EITHER),
        ("within", set().union(*rule.within), _TYPE),
        ("not_within", rule.not_within, _TYPE),
    ]
    return "; ".join(_undefined(grammars[rule.filetype].language, keys))


def _unknown_grammar_kinds(
    packs: Sequence[LoadedPack], imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]]
) -> list[Problem]:
    """A problem for each key of a pack's grammar and identity blocks, and of the imports entries
    of its files, that names a tree node type or a field the grammar the pack pins does not
    define."""
    problems: list[Problem] = []
    for pack in packs:
        document = pack.manifest.document
        grammar, identity = document.get("grammar"), document.get("identity")
        if not isinstance(grammar, Mapping):
            continue
        identity = identity if isinstance(identity, Mapping) else {}
        access, declared = grammar.get("constant_access"), grammar.get("constant_declaration")
        attribute = identity.get("attribute")
        blocks = [
            ("grammar.constant_access", access, ("node", "scope", "name")),
            ("grammar.constant_declaration", declared, ("node", "name", "value")),
            ("identity.namespace", identity.get("namespace"), ("declaration",)),
            ("identity.attribute", attribute, ("node", "list", "argument", "literals")),
            ("identity.attribute", attribute, ("literal_content",)),
            ("identity", identity, ("written_names", "comment", "call_argument", "call_literals")),
            ("identity", identity, ("call_literal_content", "call_literal_delimiters")),
        ]
        keys = [
            (f"{prefix}.{key}", _names(block, key), _TYPE)
            for prefix, block, found in blocks
            for key in found
        ]
        # A call's arguments are its child in that field, else of that node type.
        keys.append(("identity.call_arguments", _names(identity, "call_arguments"), _EITHER))
        fields = [
            ("identity.namespace", identity.get("namespace"), "name_child"),
            ("identity.attribute", attribute, "arguments"),
            ("identity.attribute", attribute, "argument_name"),
            ("identity", identity, "call_argument_name"),
        ]
        keys += [(f"{prefix}.{key}", _names(block, key), _FIELD) for prefix, block, key in fields]
        language = str(grammar["language"])
        problems.extend(
            Problem(
                ExitCode.RULE_NOT_EXECUTABLE,
                f"{pack.name.pack}/{MANIFEST_FILENAME}: {reason}",
                {"pack": pack.name.pack, "file": MANIFEST_FILENAME},
            )
            for reason in _undefined(language, keys)
        )
        for source, entry in imports.get(pack.name.pack, []):
            kinds = ("ast", "group_ast", "clause")
            found = [(f"imports.{k}", _names(entry, k), _TYPE) for k in kinds]
            found.append(("imports.facts", _names(entry, "facts"), _FIELD))
            problems.extend(
                Problem(
                    ExitCode.RULE_NOT_EXECUTABLE,
                    f"{source}: {reason}",
                    {"pack": pack.name.pack, "file": source.split("/", 1)[1]},
                )
                for reason in _undefined(language, found)
            )
    return problems


def _names(block: object, key: str) -> list[str]:
    """The text, or the texts of the list or of the mapping's values, at ``key`` of a mapping;
    empty for anything else."""
    value = block.get(key) if isinstance(block, Mapping) else None
    value = list(value.values()) if isinstance(value, Mapping) else value
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value] if isinstance(value, list) else []


def _collisions(
    rules: Sequence[Rule],
    sources: Sequence[str],
    files: Mapping[str, FileInfo],
    packs: Sequence[LoadedPack],
    values: Mapping[str, str],
    origins: Mapping[str, str],
    declared_names: set[str],
    known: Mapping[str, Mapping[str, str]],
) -> list[Problem]:
    """Each path value name that the engine fills already (on a tree file type, also the names it
    fills for a declaration rule and ``line``), that a rule on its file type captures or names as
    a value, or that a settings value gives or a pack declares; each such settings value name
    the engine fills, or a rule captures or names as a value; each path value template
    naming a name that is no capture of its pattern and no settings value, or both; each
    path value normalize step or ``root_name`` naming a name that is no settings value; and each
    given settings value a ``root_name`` names that is no folder name: a problem naming the pack,
    the file and the names, and the settings file of a settings value. A template or a normalize
    step may rely only on a value ``known`` holds for its pack: one the pack or a pack it depends
    on declares, or the settings give."""
    problems: list[Problem] = []
    tree_filled = {"file_stem", "key", "line", *_TREE_FILLED}
    settings = set(values) | declared_names

    def setting(name: str) -> str:
        if name not in values:
            return (
                f"the settings value {name} (a loaded rutter declares it, and the project "
                "settings do not give it)"
            )
        origin = f" of {origins[name]}" if name in origins else ""
        return f"the settings value {name}{origin}"

    for pack in packs:
        named_roots: set[str] = set()
        files_block = pack.manifest.document.get("files")
        declared = files_block.get("types") if isinstance(files_block, Mapping) else None
        for kind, spec in declared.items() if isinstance(declared, Mapping) else ():
            path_values = spec.get("path_values", {}) if isinstance(spec, Mapping) else {}
            tree = isinstance(spec, Mapping) and spec.get("reader") == "tree"
            visible = set(known[pack.name.pack])
            for name, value in path_values.items():
                if name in (tree_filled if tree else {"file_stem", "key"}):
                    problems.append(_collision(pack.name.pack, MANIFEST_FILENAME, name, kind))
                where = f"{pack.name.pack}/{MANIFEST_FILENAME}: the path value {name} of the file "
                detail = {"pack": pack.name.pack, "file": MANIFEST_FILENAME, "name": name}
                if name in settings:
                    message = f"{where}type {kind} has the name of {setting(name)}"
                    problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                captures = set(compile_pattern(value["pattern"]).groupindex)
                named = set(PLACEHOLDER.findall(value["template"]))
                for missing in sorted(named - captures - visible):
                    message = (
                        f"{where}type {kind} has the template {value['template']}, which names "
                        f"{missing}, no capture of its pattern and no settings value"
                    )
                    problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                for both in sorted(named & captures & settings):
                    message = (
                        f"{where}type {kind} has the template {value['template']}, which names "
                        f"{both}, both a capture of its pattern and a settings value"
                    )
                    problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                for step in value.get("normalize", []):
                    names = {*value_names(str(step["replace"])), *value_names(str(step["with"]))}
                    for missing in sorted(names - visible):
                        message = (
                            f"{where}type {kind} has the normalize step '{step['replace']}' with "
                            f"'{step['with']}', which names {missing}, no settings value"
                        )
                        problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                root = value.get("root_name")
                if root is not None and root not in visible:
                    message = f"{where}type {kind} has the root_name {root}, no settings value"
                    problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
                elif root is not None and root in values and root not in named_roots:
                    named_roots.add(root)
                    folder = values[root]
                    if folder in ("", ".", "..") or any(
                        c in "/\\" or c.isspace() or not c.isprintable() for c in folder
                    ):
                        message = (
                            f"{setting(root)}, which {pack.name.pack}/{MANIFEST_FILENAME} reads "
                            f"as the name of the project folder, is {folder!r}, which is no "
                            "folder name"
                        )
                        problems.append(
                            Problem(ExitCode.PACK_RULES_UNREADABLE, message, {"name": root})
                        )
    for rule, source in zip(rules, sources, strict=True):
        names = {value.name for value in files.get(rule.filetype, FileInfo()).path_values}
        given = {*(rule.text.groupindex if rule.text is not None else ())}
        given |= {value.name for value in rule.values}
        problems.extend(
            _collision(rule.pack, source, name, rule.filetype) for name in sorted(names & given)
        )
        problems.extend(
            Problem(
                ExitCode.PACK_RULES_UNREADABLE,
                f"{rule.pack}/{source}: the rule {rule.name} captures or names the value {name}, "
                f"which is also {setting(name)}",
                {"pack": rule.pack, "file": source, "name": name},
            )
            for name in sorted(settings & given)
        )
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{setting(name)} has a name the engine fills",
            {"name": name},
        )
        for name in sorted(settings & tree_filled)
    )
    return problems


def _collision(pack: str, file: str, name: str, kind: str) -> Problem:
    return Problem(
        ExitCode.PACK_RULES_UNREADABLE,
        f"{pack}/{file}: the path value {name} of the file type {kind} is a name the engine or "
        "a rule already fills",
        {"pack": pack, "file": file, "name": name},
    )


def _check_reader(rule: Rule, types: FileTypes) -> Rule:
    """The rule, marked not executed when every type of its file type is read otherwise than the
    rule reads: a text rule text, a tree rule a tree, any other rule that reads content data. A
    file type no pack declares is read as data."""
    if rule.text is not None:
        needed = "text"
    elif rule.declaration or rule.attribute or rule.annotation or rule.reference:
        needed = "tree"
    elif rule.where or rule.attributes or rule.edges or rule.each is not None:
        needed = "data"
    else:
        return rule
    readers = {kind.reader for kind in types.named(rule.filetype)} or {"data"}
    if not rule.supported or needed in readers:
        return rule
    reason = f"the rule reads {needed}, and the file type {rule.filetype} is read as "
    return replace(rule, supported=False, reason=reason + ", ".join(sorted(readers)))


def _check_ending(rule: Rule, types: FileTypes) -> Rule:
    """The rule, marked not executed when its ``match.ending`` names an ending no pack claims."""
    claimed = sorted({ending for kind in types.types for ending in kind.endings})
    unclaimed = [ending for ending in rule.endings if ending not in claimed]
    if not rule.supported or not unclaimed:
        return rule
    reason = f"match.ending names {', '.join(unclaimed)}, which no pack claims; the claimed "
    return replace(rule, supported=False, reason=reason + f"endings are {', '.join(claimed)}")


def _grammar(
    filetype: str,
    packs: Sequence[LoadedPack],
    imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]],
) -> Grammar:
    """The grammar of the pack that declares the file type read as a tree, and pins one.

    Its ``identity`` block gives the full-name parts and
    separator, the namespace declaration and its name field, and the written-name node types. The
    class constant keys come from the ``grammar`` block of the first pack that reads the file type
    and declares them; the manifest schema refuses one without the other.
    """
    owners = {kind.pack for kind in FileTypes.build(packs, {}).named(filetype)}
    constants: Mapping[str, Any] = next(
        (
            block
            for pack in packs
            for block in [pack.manifest.document.get("grammar")]
            if pack.name.pack in owners
            and isinstance(block, Mapping)
            and "constant_access" in block
        ),
        {},
    )
    for pack in packs:
        document = pack.manifest.document
        grammar, identity = document.get("grammar"), document.get("identity")
        if pack.name.pack not in owners or not isinstance(grammar, Mapping):
            continue
        unread = _Unsupported(
            f"{pack.name.pack}/{MANIFEST_FILENAME} declares the grammar for {filetype}, and "
            "its identity block or an imports entry lacks a key the engine reads: "
            "qualified_name.parts and .separator, namespace.declaration and .name_child or "
            "namespace.path_value, "
            "written_names, an import's ast, clause and facts with a bind naming only its "
            "facts, last_segment or path, an optional attribute mapping, an optional comment "
            "and optional resolution steps"
        )
        if not isinstance(identity, Mapping):
            raise unread
        try:
            qualified, namespace = identity["qualified_name"], identity["namespace"]
            attribute = identity.get("attribute", {})
            access = constants.get("constant_access", {})
            declaration = constants.get("constant_declaration", {})
            if "path_value" in namespace:
                namespace = {"declaration": "", "name_child": "", **namespace}
            return Grammar(
                language=str(grammar["language"]),
                parts=tuple(str(part) for part in qualified["parts"]),
                separator=str(qualified["separator"]),
                namespace=str(namespace["declaration"]),
                namespace_name=str(namespace["name_child"]),
                namespace_value=str(namespace.get("path_value", "")),
                written=frozenset(str(name) for name in identity["written_names"]),
                imports=tuple(_import_rule(*entry) for entry in imports.get(pack.name.pack, [])),
                attribute=str(attribute.get("node", "")),
                attribute_list=str(attribute.get("list", "")),
                arguments=str(attribute.get("arguments", "")),
                argument=str(attribute.get("argument", "")),
                argument_name=str(attribute.get("argument_name", "")),
                literals=frozenset(str(name) for name in attribute.get("literals", [])),
                literal_content=str(attribute.get("literal_content", "")),
                comment=str(identity.get("comment", "")),
                resolve=_read_steps(identity.get("resolve", [])),
                call_arguments=str(identity.get("call_arguments", "arguments")),
                call_argument=str(identity.get("call_argument", "")),
                call_argument_name=str(identity.get("call_argument_name", "")),
                call_literals=frozenset(map(str, identity.get("call_literals", []))),
                call_literal_content=frozenset(map(str, identity.get("call_literal_content", []))),
                call_literal_delimiters=frozenset(
                    map(str, identity.get("call_literal_delimiters", []))
                ),
                constant_access=str(access.get("node", "")),
                constant_scope=frozenset(map(str, access.get("scope", []))),
                constant_name=frozenset(map(str, access.get("name", []))),
                constant_enclosing=frozenset(map(str, access.get("enclosing", []))),
                constant_declaration=str(declaration.get("node", "")),
                constant_declared_name=frozenset(map(str, declaration.get("name", []))),
                constant_value=frozenset(map(str, declaration.get("value", []))),
            )
        except (KeyError, TypeError) as error:
            raise unread from error
    raise _Unsupported(f"no loaded pack declares a grammar for the file type {filetype}")


def _step_names(normalize: Iterable[tuple[re.Pattern[str], str]]) -> list[str]:
    """Each value the normalize steps name, in a pattern or a replacement."""
    return [n for step, made in normalize for n in (*value_names(step.pattern), *value_names(made))]


def _reads_imports(rule: Rule, grammar: Grammar) -> bool:
    """Whether a tree rule may resolve a name with ``bound_first_segment``, the one resolution
    step that reads a file's imports: among the grammar's steps or its edges' own."""
    edges = (step for spec in rule.edges for step in (*spec.resolve, *spec.fallback))
    return any(kind == "bound_first_segment" for kind, _ in (*grammar.resolve, *edges))


def _import_rule(source: str, entry: Mapping[str, Any]) -> ImportRule:
    """One ``imports`` entry of the file ``source``. Raises ``KeyError`` when its ``bind`` names a
    fact it lacks."""
    bind, facts = entry.get("bind", {}), {str(k): str(v) for k, v in entry["facts"].items()}
    rule = ImportRule(
        declaration=entry["ast"],
        group=entry.get("group_ast"),
        clause=entry["clause"],
        facts=tuple(facts.items()),
        names=tuple(str(source) for source in bind.get("name", [])),
        prefix_from_group=bind.get("prefix_from_group") is True,
        strip_prefix=str(bind.get("strip_prefix", "")),
        skip_when=str(bind.get("skip_when_field_set", "")),
        normalize=_read_normalize(bind["normalize"]) if "normalize" in bind else (),
        unbound_aliases=frozenset(str(alias) for alias in bind.get("unbound_aliases", [])),
        source=source,
    )
    for fact in (*rule.names, *([rule.skip_when] if rule.skip_when else [])):
        if fact not in ("last_segment", "path") and fact not in facts:
            raise KeyError(fact)
    return rule


def namespace_of(types: Mapping[str, TypeInfo], name: str) -> str | None:
    """The type's own id namespace, or the nearest ancestor's along ``parent``."""
    seen: set[str] = set()
    while name in types and name not in seen:
        seen.add(name)
        if types[name].id_namespace is not None:
            return types[name].id_namespace
        parent = types[name].parent
        if parent is None:
            return None
        name = parent
    return None


def namespaces(types: Mapping[str, TypeInfo], names: Sequence[str]) -> list[str]:
    """The distinct id namespaces of the types that have one, sorted so the first is stable."""
    found = {namespace_of(types, name) for name in names}
    return sorted(namespace for namespace in found if namespace is not None)


def node_types(rule: Mapping[str, Any]) -> list[str]:
    """The type of each node the rule entry emits."""
    return [str(emit["node"]["type"]) for emit in rule.get("emits", []) if "node" in emit]


def node_rules(entries: Iterable[Mapping[str, Any]]) -> list[tuple[Mapping[str, Any], str]]:
    """Each rule entry that emits a node, in order, with the type of its first node."""
    return [(entry, nodes[0]) for entry in entries if (nodes := node_types(entry))]


def twin_type(
    rule: Mapping[str, Any], nodes: Sequence[tuple[Mapping[str, Any], str]]
) -> str | None:
    """The node type of the edge rule's twin, or ``None`` when it has none.

    The twin is the first other rule of the same pack that emits a node and whose ``match``, ``id``
    and ``in`` equal the edge rule's as documents. ``nodes`` is ``node_rules`` of every rule entry
    of that pack.
    """
    for other, first in nodes:
        if other is not rule and all(
            other.get(key) == rule.get(key) for key in ("match", "id", "in")
        ):
            return first
    return None


def _with_twin(
    rule: Rule, item: Mapping[str, Any], nodes: Sequence[tuple[Mapping[str, Any], str]]
) -> Rule:
    """An edge rule, given the type of its twin node rule."""
    if not (rule.supported and rule.edges):
        return rule
    found = twin_type(item, nodes)
    return replace(rule, twin_type=found) if found else rule


def _full_ids(rule: Rule, prefixes: tuple[str, ...]) -> Rule:
    """The rule, each edge marked ``full_id`` when its template begins with one of the prefixes."""
    edges = tuple(
        replace(edge, full_id=(edge.template or "").startswith(prefixes)) for edge in rule.edges
    )
    return replace(rule, edges=edges) if edges != rule.edges else rule


def _check_edges(rule: Rule, types: Mapping[str, TypeInfo], kinds: Mapping[str, EdgeKind]) -> Rule:
    """The rule, marked not executed when an edge it emits cannot be minted."""
    # A map rule's node ends name nodes already in the map, by their whole id.
    whole = _WHOLE_ENDS | set(_MAP_ENDS) if rule.matches_type else _WHOLE_ENDS
    for edge in rule.edges if rule.supported else ():
        kind = kinds.get(edge.kind)
        if kind is None:
            continue
        from_twin = bool(rule.twin_type) and edge.start == "this_node"
        to_twin = bool(rule.twin_type) and edge.finish == "this_node"
        # A composed end that is a full id, or that lists its types, needs no namespace of its
        # kind's types; neither does an end that takes the whole id of a node another rule found.
        composed_full = edge.full_id or bool(edge.types)
        from_full = composed_full and not edge.start or edge.start in whole
        to_full = composed_full and bool(edge.start) or edge.finish in whole
        # A map rule's type from a table value is checked row by row with the packs.
        tabled = bool(rule.matches_type)
        if any(
            namespace_of(types, t) is None
            for t in edge.types
            if not (tabled and t.startswith("{"))
        ):
            reason = f"a type the end of {edge.kind} lists has no id namespace"
            return replace(rule, supported=False, reason=reason)
        if not from_twin and not from_full and len(namespaces(types, kind.from_types)) != 1:
            reason = f"the types at the from end of {edge.kind} do not share one id namespace"
        elif not to_twin and not to_full and len(namespaces(types, kind.to_types)) != 1:
            reason = f"the types at the to end of {edge.kind} do not share one id namespace"
        else:
            continue
        return replace(rule, supported=False, reason=reason)
    return rule


def _check_encloses(
    rule: Rule,
    rules: Sequence[Rule],
    types: Mapping[str, TypeInfo],
    kinds: Mapping[str, EdgeKind],
    depends: Sequence[str],
) -> Rule:
    """The rule, marked not executed when a pack its ``encloses_for`` names is not among
    ``depends``, the packs its pack depends on, or has no supported reference rule that would take
    its node: one that reads the same file type, starts an edge at ``enclosing_declaration``, and
    emits only edges of kinds that allow the rule's type, or an ancestor of it, at their from end.
    """
    lineage: set[str] = set()
    name: str | None = rule.node_type
    while name is not None and name not in lineage:
        lineage.add(name)
        name = types[name].parent if name in types else None
    for pack in rule.encloses_for:
        if pack not in depends:
            reason = (
                f"match.encloses_for names the pack {pack}, which the rule's pack does not depend "
                "on"
            )
            return replace(rule, supported=False, reason=reason)
        if not any(
            other.supported
            and other.reference
            and other.pack == pack
            and other.filetype == rule.filetype
            and any(edge.from_template is None for edge in other.edges)
            and all(
                edge.kind in kinds and lineage & set(kinds[edge.kind].from_types)
                for edge in other.edges
            )
            for other in rules
        ):
            reason = (
                f"match.encloses_for names the pack {pack}, no reference rule of which reads "
                f"{rule.filetype}, starts an edge at enclosing_declaration and has only edges of "
                f"kinds that allow {rule.node_type} at their from end"
            )
            return replace(rule, supported=False, reason=reason)
    return rule


def _read_kinds(
    pack: str,
    file: str,
    declared: object,
    kinds: dict[str, EdgeKind],
    conflicts: list[Problem],
    declared_at: dict[str, tuple[str, str]],
) -> None:
    for entry in declared if isinstance(declared, list) else []:
        name = entry.get("kind") if isinstance(entry, Mapping) else None
        ends: list[tuple[str, ...]] = []
        for end in (entry.get("from"), entry.get("to")) if isinstance(entry, Mapping) else ():
            listed = [end] if isinstance(end, str) else end
            if isinstance(listed, list) and all(isinstance(t, str) for t in listed):
                ends.append(tuple(sorted(listed)))
        if not isinstance(name, str) or len(ends) != 2:
            raise PackRulesUnreadable(
                f"an edge_kinds entry of {pack} is not a mapping with a string kind and its ends",
                {"pack": pack},
            )
        text = entry.get("description")
        said = text if isinstance(text, str) else ""
        realizes = {True: "from", "to": "to"}.get(entry.get("realizes"), "")
        groups = entry.get("groups") is True
        # The end that sets off the other is the one that is not the concrete form.
        implied = "none" if groups else {"from": "to", "to": "from"}.get(realizes, "")
        cause = entry.get("cause", implied)
        if groups and cause != "none":
            message = (
                f"the edge kind {name} declares cause: {cause} in {pack}/{file}, but groups: true "
                "says neither end sets off the other; declare cause: none or leave it out"
            )
            detail = {"kind": name, "pack": pack, "file": file}
            conflicts.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
        kind = EdgeKind(name, ends[0], ends[1], groups, realizes, said, cause)
        first_pack, first_file = declared_at.setdefault(name, (pack, file))
        known = kinds.setdefault(name, kind)
        # A declaration without a text agrees with one that has it; the text is kept.
        if not known.description:
            known = kinds[name] = replace(known, description=kind.description)
        if known != replace(kind, description=kind.description or known.description):
            message = (
                f"the edge kind {name} is declared with different ends, groups, realizes, cause "
                f"or description in {pack}/{file}, after {first_pack}/{first_file}"
            )
            detail = {"kind": name, "pack": pack, "file": file}
            conflicts.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))


def _read_attributes(
    pack: str,
    file: str,
    declared: object,
    attributes: dict[str, Attribute],
    conflicts: list[Problem],
) -> None:
    """Each attribute the file declares into ``attributes``; one declared again with other types,
    spread or mark, or another text, into ``conflicts``. The schema has checked the shape."""
    for entry in declared if isinstance(declared, list) else []:
        attribute = Attribute(
            name=entry["name"],
            on=tuple(sorted(entry["on"])),
            spreads=entry.get("spreads") is True,
            along=tuple(sorted({(s["kind"], s["to"]) for s in entry.get("spreads_along", ())})),
            mark=entry.get("mark", ""),
            description=entry.get("description", ""),
            pack=pack,
            file=file,
        )
        known = attributes.setdefault(attribute.name, attribute)
        # A declaration without a text agrees with one that has it; the text is kept.
        if not known.description:
            known = attributes[attribute.name] = replace(known, description=attribute.description)
        if known != replace(attribute, description=attribute.description or known.description):
            conflicts.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"the attribute {attribute.name} is declared with different types, spreads, "
                    f"mark or description in {pack}/{file}, after {known.pack}/{known.file}",
                    {"attribute": attribute.name, "pack": pack, "file": file},
                )
            )


def _read_edge_attributes(
    pack: str,
    file: str,
    declared: object,
    attributes: dict[str, EdgeAttribute],
    conflicts: list[Problem],
) -> None:
    """Each edge attribute the file declares into ``attributes``; one declared again with other
    kinds, or another text, into ``conflicts``. The schema has checked the shape."""
    for entry in declared if isinstance(declared, list) else []:
        attribute = EdgeAttribute(
            name=entry["name"],
            on=tuple(sorted(entry["on"])),
            description=entry.get("description", ""),
            pack=pack,
            file=file,
        )
        known = attributes.setdefault(attribute.name, attribute)
        # A declaration without a text agrees with one that has it; the text is kept.
        if not known.description:
            known = attributes[attribute.name] = replace(known, description=attribute.description)
        if known != replace(attribute, description=attribute.description or known.description):
            conflicts.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"the edge attribute {attribute.name} is declared with different kinds or "
                    f"description in {pack}/{file}, after {known.pack}/{known.file}",
                    {"attribute": attribute.name, "pack": pack, "file": file},
                )
            )


def _read_types(pack: str, declared: object, types: dict[str, TypeInfo]) -> None:
    for entry in declared if isinstance(declared, list) else []:
        name = entry.get("name") if isinstance(entry, Mapping) else None
        if not isinstance(name, str):
            raise PackRulesUnreadable(
                f"a node_types entry of {pack} is not a mapping with a string name",
                {"pack": pack},
            )
        if name in types:
            raise PackRulesUnreadable(
                f"the type {name} is declared by both {types[name].pack} and {pack}",
                {"type": name},
            )
        types[name] = TypeInfo(
            name=name,
            id_namespace=entry.get("id_namespace"),
            parent=entry.get("parent"),
            pack=pack,
            internal=entry.get("internal") is True,
            boundary=entry.get("boundary") is True,
            description=text if isinstance(text := entry.get("description"), str) else "",
        )


class _Unsupported(Exception):
    """A rule shape the engine does not execute, with the reason."""


def _read_rule(pack: str, item: Any, tables: Mapping[str, Mapping[str, str]] = _NO_TABLES) -> Rule:
    """The rule as a record; ``supported`` holds only for the shapes the engine runs. ``tables``
    holds the tables its steps and its ``skip_names`` may name."""
    name = str(item.get("rule")) if isinstance(item, Mapping) else ""
    try:
        keys = unexecuted(item, _RULE)
        if keys:
            raise _Unsupported(f"the key {', '.join(keys)} is accepted and not executed")
        return _build_rule(pack, item, tables)
    except _Unsupported as reason:
        return Rule(pack, name, False, (), "", "", "", "", reason=str(reason))


def _build_rule(pack: str, item: Any, tables: Mapping[str, Mapping[str, str]]) -> Rule:
    if "holder" in item.get("match", {}) and "declaration" not in item["match"]:
        raise _Unsupported("only a tree declaration rule takes match.holder")
    if "encloses_for" in item.get("match", {}) and "declaration" not in item["match"]:
        raise _Unsupported("only a tree declaration rule takes match.encloses_for")
    if item.get("reads") != "map" and any(
        isinstance(emit.get("attribute"), Mapping) and "target" in emit["attribute"]
        for emit in item.get("emits", [])
        if isinstance(emit, Mapping)
    ):
        raise _Unsupported("only a map rule takes attribute.target")
    if item.get("reads") == "map":
        return _build_map(pack, item, tables)
    if (
        isinstance(item.get("id"), Mapping)
        and "pattern" in item["id"]
        and "declaration" not in item["match"]
    ):
        raise _Unsupported("only the id of a tree declaration rule takes a pattern")
    if "text" in item["match"]:
        return _build_text(pack, item, frozenset(tables))
    if isinstance(item.get("id"), Mapping) and {"resolve", "separator"} & set(item["id"]):
        raise _Unsupported("only the id of a text rule takes resolution steps")
    if "declaration" in item["match"]:
        return _build_declaration(pack, item, tables)
    if "reference" in item["match"]:
        return _build_reference(pack, item, tables)
    if "attribute" in item["match"] or "annotation" in item["match"]:
        return _build_attribute(pack, item)
    shape = _Unsupported("the rule has a shape the engine does not execute")
    if (
        not isinstance(item, Mapping)
        or not _RULE_KEYS <= set(item) <= {*_RULE_KEYS, "values"}
        or item["reads"] != "file"
    ):
        raise shape
    match, emits, folders = item["match"], item["emits"], item["in"]
    values = item.get("values", {})
    if not isinstance(values, Mapping):
        raise _Unsupported("the values of a file rule are not a mapping")
    read_values = tuple(_read_value(str(name), spec) for name, spec in values.items())
    if any(value.template is None for value in read_values):
        raise _Unsupported("a value of a file rule without match.text is not a template")
    for name in sorted({"file_stem", "key"} & set(map(str, values))):
        raise _Unsupported(f"the value {name} of a file rule has a name the engine gives")
    if (
        not isinstance(folders, list)
        or not all(isinstance(folder, str) for folder in folders)
        or not isinstance(match, dict)
        or not {"file", "filetype"} <= set(match) <= {"file", "filetype", "where", "each"}
        or not isinstance(match["file"], str)
        or not isinstance(match["filetype"], str)
        or not isinstance(item["id"], dict)
        or not set(item["id"]) <= {"from", "normalize", "template"}
        or not isinstance(emits, list)
        or not isinstance(item["confidence"], str)
    ):
        raise shape
    entries = [e for e in emits if isinstance(e, dict) and len(e) == 1]
    if len(entries) != len(emits) or not entries:
        raise shape
    nodes = [e["node"] for e in entries if "node" in e]
    attributes = [e["attribute"] for e in entries if "attribute" in e]
    edges = [e["edge"] for e in entries if "edge" in e]
    if len(nodes) + len(attributes) + len(edges) != len(entries) or (
        edges and (nodes or attributes)
    ):
        raise shape
    if not edges and (
        len(nodes) != 1 or not isinstance(nodes[0], dict) or set(nodes[0]) != {"type"}
    ):
        raise shape
    each = _read_each(match["each"]) if "each" in match else None
    read_edges = tuple(_read_edge(e) for e in edges)
    if each is None and any(edge.key == TEXT and not edge.parts for edge in read_edges):
        raise _Unsupported("an edge end from text needs match.each")
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=tuple(folders),
        glob=match["file"],
        filetype=match["filetype"],
        node_type=str(nodes[0]["type"]) if nodes else "",
        confidence=item["confidence"],
        where=_read_where(match.get("where", []), tables),
        normalize=_read_normalize(item["id"].get("normalize", [])),
        attributes=tuple(_read_attribute(a) for a in attributes),
        edges=read_edges,
        each=each,
        id_template=_id_template(item["id"], each is not None),
        values=read_values,
    )


def _refuse_resolution_value(pack: str, kind: str, templates: Iterable[tuple[str, str]]) -> None:
    """The resolution mark takes the one value the map schema allows, whatever rule sets it."""
    if any(name == "resolution" and template != "runtime" for name, template in templates):
        raise PackRulesUnreadable(
            f"a {kind} rule of {pack} gives the resolution attribute a template other "
            "than runtime, the only value the map schema allows",
            {"pack": pack},
        )


def _build_text(pack: str, item: Mapping[str, Any], tables: frozenset[str]) -> Rule:
    """A rule that reads its file as text and fires on each match of ``match.text``. The id comes
    from one capture or a template; each attribute from one capture, one value or a template; each
    edge runs between this_node and an end from one capture or a template, in either direction.
    A template names captures, path values and the rule's ``values``. A rule that emits bindings
    emits nothing else and has no id; the id and an edge end may hold resolution steps."""
    match, emits, block = item["match"], item["emits"], item.get("id")
    bindings = [emit["binding"] for emit in emits if "binding" in emit]
    if bindings:
        if "id" in item or len(bindings) != len(emits):
            raise _Unsupported("a text rule with a binding emits only bindings and has no id")
        block = {"template": ""}
    if (
        not _RULE_KEYS - {"id"} <= set(item) <= {*_RULE_KEYS, "values", "line"}
        or item["reads"] != "file"
        or not {"file", "filetype", "text"} <= set(match)
        or not set(match) <= {"file", "ending", "filetype", "text", "reads_sections"}
        or not isinstance(block, Mapping)
        or not set(block) <= {"from", "template", "normalize", "resolve", "separator"}
        or len({"from", "template"} & set(block)) != 1
        or not isinstance(block.get("template", ""), str)
        or not isinstance(match.get("reads_sections", []), list)
    ):
        raise _Unsupported(
            "a text rule is not a file rule with in, an id from one capture or a template, and "
            "match.file, match.filetype and match.text, with optional ending, reads_sections, "
            "values and line"
        )
    pattern = _regex(match["text"])
    values = item.get("values", {})
    if not isinstance(values, Mapping):
        raise _Unsupported("the values of a text rule are not a mapping")
    read_values = tuple(_read_value(str(name), spec) for name, spec in values.items())
    nodes = node_types(item)
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    edges = [emit["edge"] for emit in emits if "edge" in emit]
    if (
        len(nodes) + len(attributes) + len(edges) + len(bindings) != len(emits)
        or len(nodes) > 1
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
        or (edges and (nodes or attributes))
        or (not edges and not nodes and not bindings)
        or not all(isinstance(b.get(k), str) for b in bindings for k in ("name", "target"))
    ):
        raise _Unsupported(
            "a text rule emits one node with a type and attributes, edges, or bindings"
        )
    read: list[tuple[str, str]] = []
    templates: list[tuple[str, str]] = []
    captures = [_capture(block["from"])] if "from" in block else []
    named = [value.name for value in read_values]
    for attribute in attributes:
        name, source = attribute.get("name"), attribute.get("from")
        if not isinstance(name, str) or set(attribute) not in (
            {"name", "from"},
            {"name", "template"},
        ):
            raise _Unsupported(
                "an attribute of a text rule is not a name and a capture, a value or a template"
            )
        if "template" in attribute and isinstance(attribute["template"], str):
            templates.append((name, attribute["template"]))
            _refuse_resolution_value(pack, "text", templates[-1:])
        elif isinstance(source, Mapping) and set(source) == {"value"} and source["value"] in named:
            read.append((name, str(source["value"])))
        else:
            read.append((name, _capture(source)))
            captures.append(read[-1][1])
    specs = []
    for edge in edges:
        flipped = edge.get("to") == "this_node" != edge.get("from")
        end = edge.get("from") if flipped else edge.get("to")
        if (
            set(edge) - {"attributes"} != {"kind", "from", "to"}
            or "this_node" not in (edge.get("from"), edge.get("to"))
            or not isinstance(end, Mapping)
            or not set(end)
            <= {
                *("from", "template", "type", "types", "on_miss", "on_miss_name", "resolve"),
                *("fallback", "separator", "boundary"),
            }
            or not {"from", "template"} & set(end)
            or not isinstance(end.get("template", ""), str)
            or not _types_ok(end)
        ):
            raise _Unsupported(
                "an edge of a text rule does not run between this_node and a capture or a template"
            )
        key = _capture(end["from"]) if "from" in end else ""
        captures += [key] if key else []
        specs.append(
            EdgeSpec(
                edge["kind"],
                key,
                False,
                None,
                None,
                end.get("template"),
                (),
                start="" if flipped else "this_node",
                finish="this_node" if flipped else "",
                to_type=end.get("type", next(iter(end.get("types", [])), "")),
                on_miss=end.get("on_miss", ""),
                into=_read_into(end),
                resolve=_read_steps(end.get("resolve", []), tables),
                separator=str(end.get("separator", "")),
                fallback=_read_fallback(end, tables),
                miss_fallback=_read_miss_name(end),
                types=tuple(end.get("types", ())),
                attributes=_edge_templates(edge),
            )
        )
    captures += [value.capture for value in read_values if value.capture]
    line = _capture(item["line"]) if "line" in item else ""
    captures += [line] if line else []
    if any(capture not in pattern.groupindex for capture in captures):
        raise _Unsupported("a capture a text rule names is not a named group of match.text")
    if set(named) & set(pattern.groupindex):
        raise _Unsupported("a value of a text rule has the name of a capture")
    if "file_stem" in named:
        raise _Unsupported("the value file_stem of a text rule has a name the engine gives")
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=tuple(item["in"]),
        glob=match["file"],
        endings=_read_ending(match),
        filetype=match["filetype"],
        node_type=nodes[0] if nodes else "",
        confidence=item["confidence"],
        normalize=_read_normalize(block.get("normalize", [])),
        attributes=tuple(read),
        edges=tuple(specs),
        id_template=block.get("template", ""),
        text=pattern,
        id_capture=_capture(block["from"]) if "from" in block else "",
        values=read_values,
        reads_sections=tuple(str(name) for name in match.get("reads_sections", [])),
        templates=tuple(templates),
        bindings=tuple((b["name"], b["target"]) for b in bindings),
        id_resolve=_read_steps(block.get("resolve", []), tables),
        id_separator=str(block.get("separator", "")),
        line_capture=line,
    )


def _read_steps(steps: object, tables: frozenset[str] = frozenset()) -> tuple[Step, ...]:
    """Resolution steps: each a kind that takes no text, or a mapping of one kind to its text. A
    table step's text is one of ``tables``."""
    read: list[Step] = []
    for step in steps if isinstance(steps, list) else [None]:
        pair = next(iter(step.items()), (None, "")) if isinstance(step, Mapping) else (step, "")
        kind, text = pair
        if (
            not isinstance(kind, str)
            or kind not in STEPS
            or (isinstance(step, Mapping) and len(step) != 1)
            or STEPS[kind] != (isinstance(text, str) and text != "")
        ):
            raise _Unsupported(
                "a resolution step is not bound_first_segment, as_written, or one of "
                "full_if_prefixed, prefix_with, prefix_bare_with and lookup_last_segment_in with "
                "its text"
            )
        if kind.startswith("lookup_") and text not in tables:
            raise _Unsupported(
                f"the resolution step {kind} names {text}, which no tables key of the pack or a "
                "pack it depends on declares"
            )
        read.append((kind, text))
    return tuple(read)


def _read_fallback(end: Mapping[str, Any], tables: frozenset[str]) -> tuple[Step, ...]:
    """An end's fallback steps, or none without the key."""
    if "fallback" not in end:
        return ()
    if not isinstance(end["fallback"], list):
        raise _Unsupported("fallback is not a list of resolve steps")
    return _read_steps(end["fallback"], tables)


def _read_miss_name(end: Mapping[str, Any]) -> bool:
    """Whether an end puts its on_miss mark under its fallback name."""
    if "on_miss_name" not in end:
        return False
    if end["on_miss_name"] != "fallback" or not {"on_miss", "fallback"} <= set(end):
        raise _Unsupported("on_miss_name is fallback, in an end that has on_miss and fallback")
    return True


def _read_into(end: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """An end's ``boundary``: the into node's name and type, and the edge kind to it; ``None``
    without the key. The schema has checked its shape."""
    if "boundary" not in end:
        return None
    mark = end["boundary"]
    if PLACEHOLDER.search(mark["into"]["template"]):
        raise _Unsupported("boundary.into.template names a placeholder; write the name itself")
    return mark["into"]["template"], mark["into"]["type"], mark["kind"]


def _read_value(name: str, spec: object, path: bool = False) -> Value:
    """One value: from one capture, the capture of each enclosing span with a join, or a
    template, or for a path value a pattern and a template with an optional ``relative_to`` and
    ``root_name``; with optional normalize and case."""
    keys = set(spec) - {"normalize", "case"} if isinstance(spec, Mapping) else set()
    source = spec.get("from") if isinstance(spec, Mapping) else None
    span = (
        source
        if isinstance(source, Mapping)
        and {"enclosing", "capture"} <= set(source) <= {"enclosing", "capture", "excluding_own"}
        and isinstance(source.get("excluding_own", False), bool)
        else None
    )
    enclosing = span is not None
    if path:
        wanted = keys - {"relative_to", "root_name"} == {"pattern", "template"}
    else:
        wanted = keys in ({"from"}, {"template"}) or (enclosing and keys == {"from", "join"})
    strings = ("template", "relative_to", "join", "root_name")
    if (
        not isinstance(spec, Mapping)
        or not wanted
        or not all(isinstance(spec.get(k, ""), str) for k in strings)
        or spec.get("case", "") not in ("", "lower", "upper")
    ):
        raise _Unsupported(
            f"the value {name} is not from one capture, from an enclosing span's capture, or a "
            "template, with optional normalize and case"
        )
    return Value(
        name,
        _capture(source) if "from" in spec and not enclosing else "",
        spec.get("template"),
        _read_normalize(spec.get("normalize", [])),
        str(spec.get("case", "")),
        _regex(spec["pattern"]) if path else None,
        str(spec.get("relative_to", "")),
        (str(span["enclosing"]), str(span["capture"])) if span is not None else None,
        str(spec.get("join", "")),
        bool(span.get("excluding_own", False)) if span is not None else False,
        spec.get("root_name"),
    )


def _capture(source: object) -> str:
    """The group ``{capture: name}`` names."""
    if not isinstance(source, Mapping) or set(source) != {"capture"}:
        raise _Unsupported("a source of a text rule is not one capture")
    return str(source["capture"])


def _build_declaration(
    pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]
) -> Rule:
    """A rule that reads a parse tree: it fires on each tree node of the ``declaration`` type."""
    match, emits = item["match"], item["emits"]
    if (
        set(item) | {"id"} != _RULE_KEYS
        or item["reads"] != "file"
        or not set(match) <= _DECLARATION_MATCH
        or "filetype" not in match
        or not isinstance(match.get("name_child", ""), (str, list))
    ):
        raise _Unsupported(
            "a declaration rule is not a file rule with in, match.filetype and no match keys "
            "beyond declaration, name_child, body_child, holder, encloses_for, where, file and "
            "ending"
        )
    where = match.get("where", [])
    if not isinstance(where, list) or not all(
        isinstance(c, Mapping)
        and len(c) == 1
        and set(c) <= {"has_child", "name_matches", *_ANCESTRY, *_TABLE_CONDITIONS}
        and (isinstance(next(iter(c.values())), str) or "has_child" not in c)
        and all(
            isinstance(c[k], list) and c[k] and all(isinstance(t, str) and t for t in c[k])
            for k in _ANCESTRY & set(c)
        )
        for c in where
    ):
        raise _Unsupported(
            "the match.where of a declaration rule holds only has_child, name_matches, within, "
            "not_within, in_table and not_in_table conditions, within and not_within each a list "
            "of tree node types"
        )
    nodes = node_types(item)
    edges = [_read_tree_edge(emit["edge"]) for emit in emits if "edge" in emit]
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    if (
        len(nodes) + len(edges) + len(attributes) != len(emits)
        or len(nodes) > 1
        or (attributes and not nodes)
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
    ):
        raise _Unsupported("a declaration rule emits one node with a type, or edges only")
    if "encloses_for" in match and not nodes:
        raise _Unsupported("match.encloses_for needs a rule that emits a node")
    block = item.get("id", {})
    source = block.get("from") if isinstance(block, Mapping) and "pattern" not in block else None
    listed = [source] if isinstance(source, str) else source if isinstance(source, list) else []
    written = attributes or any(edge.attributes for edge in edges)
    read = {_qualified(s) if isinstance(s, Mapping) else s for s in listed} if written else set()
    if any(not set(PLACEHOLDER.findall(t)) <= read for e in edges for _, t in e.attributes):
        raise _Unsupported(
            "an edge attribute of a declaration rule is a template naming only the sources of its "
            "id"
        )
    if not all(
        isinstance(a, Mapping)
        and set(a) == {"name", "template"}
        and isinstance(a["name"], str)
        and re.fullmatch(r"[a-z][a-z0-9_]*", a["name"])
        and isinstance(a["template"], str)
        and set(PLACEHOLDER.findall(a["template"])) <= read
        for a in attributes
    ):
        raise _Unsupported(
            "a declaration rule's attribute template names only the sources of its id"
        )
    _refuse_resolution_value(pack, "declaration", ((a["name"], a["template"]) for a in attributes))
    argument = _argument(block.get("from"), "argument") if isinstance(block, Mapping) else None
    if argument is not None and not set(block) <= {"from", "normalize"}:
        raise _Unsupported("an id from a call's argument takes only an optional normalize")
    if argument is not None and "body_child" in match:
        raise _Unsupported("an id from a call's argument cannot be combined with match.body_child")
    template = _tree_id(item["id"]) if "id" in item and argument is None else ""
    pattern = block.get("pattern", "") if template else ""
    if pattern:
        _regex(pattern, compile_unfilled)
    if not (template or argument) and (
        nodes or any("this_node" in (e.start, e.finish) for e in edges)
    ):
        raise _Unsupported("a declaration rule that emits a node or names this_node needs an id")
    if "name_child" not in match and {"declared_name", "qualified_name"} & set(
        PLACEHOLDER.findall(template + (f"{{{block['from']}}}" if pattern else ""))
    ):
        raise _Unsupported("an id from declared_name or qualified_name needs match.name_child")
    sources = [s for s in block.get("from", ()) if isinstance(s, Mapping)] if template else []
    docblocks = [d for d in map(_docblock, sources) if d is not None]
    if len(docblocks) > 1:
        raise _Unsupported("a declaration rule's id has one docblock source")
    name_child = match.get("name_child", "")
    path = tuple(name_child) if isinstance(name_child, list) else ()
    name_matches = _name_matches(where, None if path else name_child or None)
    patterns = [pattern for _, pattern, _ in name_matches]
    named = bool(name_child) and not path
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=tuple(item["in"]),
        glob=match.get("file", "*"),
        filetype=match["filetype"],
        node_type=nodes[0] if nodes else "",
        confidence=item["confidence"],
        edges=tuple(edges),
        templates=tuple((a["name"], a["template"]) for a in attributes),
        id_template=template,
        id_pattern=pattern,
        id_source=str(block["from"]) if pattern else "",
        qualified=tuple(s["qualified"] for s in sources if _docblock(s) is None),
        docblock=docblocks[0][0] if docblocks else None,
        docblock_qualified=bool(docblocks) and docblocks[0][1],
        normalize=_read_normalize(item["id"].get("normalize", [])) if "id" in item else (),
        declaration=match["declaration"],
        endings=_read_ending(match),
        name_child="" if path else name_child,
        name_path=path,
        body_child=match.get("body_child", ""),
        holder=match.get("holder", ""),
        encloses_for=tuple(match.get("encloses_for", ())),
        has_child=tuple(c["has_child"] for c in where if "has_child" in c),
        within=tuple(frozenset(c["within"]) for c in where if "within" in c),
        not_within=frozenset(t for c in where for t in c.get("not_within", ())),
        id_argument=argument or "",
        name_matches=name_matches,
        where=_table_conditions(
            where, tables, patterns, "name_matches", named=named, fills=_TABLE_FILLS
        ),
    )


def _build_map(pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]) -> Rule:
    """A rule that reads the map: it fires on each node of ``match.node_type`` or a type below it
    that its ``where`` holds for and no ``unless`` chain reaches a node from, once for each node
    its ``follow`` steps reach that no ``unless_matched`` chain reaches a node from."""
    match, emits = item["match"], item["emits"]
    if (
        "in" in item
        or not set(match) <= {"node_type", "where", "follow", "unless", "unless_matched"}
        or "node_type" not in match
    ):
        raise _Unsupported(
            "a map rule is not a rule with match.node_type, optional where, follow, unless and "
            "unless_matched, and no in"
        )
    if "unless_matched" in match and "follow" not in match:
        raise _Unsupported("match.unless_matched needs match.follow")
    where = _read_where(match.get("where", []), tables)
    if not all(isinstance(condition, IdMatches | InTable) for condition in where):
        raise _Unsupported(
            "the match.where of a map rule holds only id_matches, in_table and not_in_table "
            "conditions"
        )
    withholds = [emit["withhold"] for emit in emits if "withhold" in emit]
    unplaced = "a map rule that withholds takes no place step" if withholds else ""
    follow = _read_follow(match.get("follow", []), unplaced, tables)
    if withholds and (
        len(emits) != 1
        or withholds[0] not in _MAP_ENDS
        or ("matched_node" in withholds and not follow)
    ):
        raise _Unsupported(
            "a map rule that withholds emits one withhold, this_node or matched_node, and nothing "
            "else; matched_node needs match.follow"
        )
    nodes = node_types(item)
    edges = [_read_map_edge(emit["edge"], bool(follow)) for emit in emits if "edge" in emit]
    given = {value[1] for name, value in follow if name == "in_table" and value[1]}
    tried = _table_values(follow) - given
    for edge in edges:
        typed = [t for t in (edge.to_type, *edge.types) if "{" in t]
        found = PLACEHOLDER.fullmatch(edge.types[0]) if len(edge.types) == 1 else None
        if typed and found is not None and found[1] in tried:
            raise _Unsupported(
                f"the {'to' if edge.start else 'from'} end's type {typed[0]} comes from an "
                "in_table step inside a try, which can leave it unset; an end takes a type only "
                "from an in_table step outside any try"
            )
        if typed and found is not None and edge.into is not None:
            # The boundary check reads the end's types at load, which a table value is not.
            raise _Unsupported(
                f"the {'to' if edge.start else 'from'} end's type {typed[0]} comes from a table, "
                "and such an end takes no boundary"
            )
        if typed and (found is None or found[1] not in given):
            raise _Unsupported(
                f"the {'to' if edge.start else 'from'} end's type {typed[0]} is not one {{name}} "
                "that an in_table step's value gives, as the one item of types; an end takes a "
                "type from a capture only through a table"
            )
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    if any(a.get("name") == "resolution" for a in attributes) and not nodes:
        raise _Unsupported(
            "a map rule writes the attribute resolution only beside the node it emits"
        )
    # Beside a node, only the run-time mark, as a file rule writes it.
    marks = attributes if nodes else []
    if any(a.get("name") != "resolution" for a in marks):
        raise _Unsupported("beside its node a map rule writes only the attribute resolution")
    if any(a.keys() != {"name", "template"} for a in marks):
        raise _Unsupported(
            "the attribute resolution beside a node takes a name and a template only"
        )
    block = item.get("id")
    if (
        len(nodes) + len(edges) + len(attributes) + len(withholds) != len(emits)
        or len(nodes) > 1
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
        or (nodes and edges)
        or ((edges or attributes) and not nodes and block is not None)
        or (nodes and not (isinstance(block, Mapping) and set(block) == {"template"}))
    ):
        raise _Unsupported(
            "a map rule emits one node with a type and an id from one template, or edges and "
            "attributes and no id"
        )
    templates = tuple((str(a["name"]), str(a["template"])) for a in marks)
    writes = tuple(
        (str(a["name"]), a.get("template"), a.get("target", "this_node"))
        for a in attributes
        if not nodes
    )
    if any(
        not {"name", "template"} <= set(a) <= {"name", "template", "target"} for a in attributes
    ) or any(target not in _MAP_ENDS for _, _, target in writes):
        raise _Unsupported(
            "an attribute of a map rule is not a name and a template, with an optional target "
            "this_node or matched_node"
        )
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=(),
        glob="",
        filetype="",
        node_type=nodes[0] if nodes else "",
        confidence=item["confidence"],
        where=where,
        edges=tuple(edges),
        id_template=str(block["template"]) if nodes and block is not None else "",
        matches_type=str(match["node_type"]),
        follow=tuple(follow),
        unless=tuple(
            tuple(_read_follow(chain, _UNPLACED, tables)) for chain in match.get("unless", [])
        ),
        unless_matched=tuple(
            tuple(_read_follow(chain, _UNPLACED, tables))
            for chain in match.get("unless_matched", [])
        ),
        templates=templates,
        writes=writes,
        withholds=withholds[0] if withholds else "",
    )


def _read_follow(
    steps: list[Mapping[str, Any]],
    unplaced: str = "",
    tables: Mapping[str, Mapping[str, str]] = _NO_TABLES,
) -> list[tuple[str, Any]]:
    """A map rule's follow steps, each as its name and value; a ``try`` holds its own steps, an
    ``id_matches`` its expression and that expression compiled before its values are known, and an
    ``in_table`` its capture, the name its value goes under or ``""``, and the table it names among
    ``tables``. ``unplaced``, when given, is the reason a ``place`` step at any depth is refused."""
    follow: list[tuple[str, Any]] = []
    for step in steps:
        ((name, value),) = step.items()
        if name in _ON_EDGE and (not follow or follow[-1][0] not in (*_WALKS, *_ON_EDGE)):
            raise _Unsupported(f"the follow step {name} comes right after an edge step")
        if name == "place" and unplaced:
            raise _Unsupported(unplaced)
        if name == "place" and value != "edge":
            raise _Unsupported("the follow step place takes the value edge")
        if name == "id_matches":
            value = (value, _regex(value, compile_unfilled))
        elif name == "ancestors":
            value = tuple(value)
        elif name == "in_table":
            if value["table"] not in tables:
                raise _Unsupported(
                    f"the follow step in_table names the table {value['table']}, which no tables "
                    "key of the pack or a pack it depends on declares"
                )
            value = (value["capture"], value.get("value", ""), tables[value["table"]])
        elif name == "try":
            if (
                not isinstance(value, list)
                or not value
                or not all(
                    isinstance(inner, Mapping)
                    and len(inner) == 1
                    and set(inner) <= set(_FOLLOW_STEPS)
                    for inner in value
                )
            ):
                raise _Unsupported("try is not a list of follow steps")
            value = tuple(_read_follow(value, unplaced, tables))
        follow.append((name, value))
    return follow


def _table_values(steps: Sequence[tuple[str, Any]]) -> set[str]:
    """The names the ``in_table`` steps among the read follow steps give a table's value under,
    inside a ``try`` at any depth."""
    names: set[str] = set()
    for name, value in steps:
        if name == "in_table" and value[1]:
            names.add(value[1])
        elif name == "try":
            names |= _table_values(value)
    return names


#: The follow steps that walk an edge, whose attributes an ``edge_attribute`` step after reads and
#: whose place a ``place`` step after gives the fire.
_WALKS = ("edge", "incoming_edge")

#: The follow steps that read the edge a step before walked, right after it or after each other.
_ON_EDGE = ("edge_attribute", "place")

#: Why a ``place`` step in an unless or unless_matched chain is refused: those chains make nothing.
_UNPLACED = "the follow step place sits in follow, not in unless"

#: The ends of a map rule's edge that name a node: the node it matched, and the node its follow
#: steps reached.
_MAP_ENDS = ("this_node", "matched_node")


def _read_map_edge(edge: Mapping[str, Any], followed: bool) -> EdgeSpec:
    """An edge of a map rule: between two node ends, or a node end and one composed end."""
    start, end = edge.get("from"), edge.get("to")
    composed = [e for e in (start, end) if isinstance(e, Mapping)]
    named = [e for e in (start, end) if isinstance(e, str) and e in _MAP_ENDS]
    if (
        set(edge) - {"attributes"} != {"kind", "from", "to"}
        or len(named) + len(composed) != 2
        or len(composed) > 1
        or ("matched_node" in named and not followed)
        or any(
            not {"template"} <= set(c) <= {"template", "type", "types", "on_miss", "boundary"}
            or not isinstance(c["template"], str)
            or not _types_ok(c)
            for c in composed
        )
    ):
        raise _Unsupported(
            "an edge of a map rule does not run between this_node or matched_node and one of them "
            "or a template with type or types, on_miss and boundary; matched_node needs "
            "match.follow"
        )
    attributes = _edge_templates(edge)
    if not composed:
        ends = (str(start), str(end))
        return EdgeSpec(edge["kind"], "", False, None, None, None, (), *ends, attributes=attributes)
    part, flipped = composed[0], isinstance(start, Mapping)
    return EdgeSpec(
        edge["kind"],
        "",
        False,
        None,
        None,
        part["template"],
        (),
        start="" if flipped else str(start),
        finish=str(end) if flipped else "",
        to_type=part.get("type", next(iter(part.get("types", [])), "")),
        on_miss=part.get("on_miss", ""),
        into=_read_into(part),
        types=tuple(part.get("types", ())),
        attributes=attributes,
    )


def _edge_templates(
    edge: Mapping[str, Any],
    refused: str = "an edge's attributes are not each a name and a template",
) -> tuple[tuple[str, str], ...]:
    """An edge's attributes, each its name and its template, by name."""
    given = edge.get("attributes", {})
    if not isinstance(given, Mapping) or not all(
        isinstance(name, str) and isinstance(value, Mapping) and set(value) == {"template"}
        and isinstance(value["template"], str)
        for name, value in given.items()
    ):
        raise _Unsupported(refused)
    return tuple(sorted((name, value["template"]) for name, value in given.items()))


def _edge_sources(edge: Mapping[str, Any], key: str, refused: str) -> tuple[tuple[str, str], ...]:
    """An edge's attributes, each its name and the source ``{from: {<key>: <source>}}`` names, by
    name."""
    given = edge.get("attributes", {})
    read = [
        (name, _argument(value.get("from"), key) if set(value) == {"from"} else None)
        for name, value in (given.items() if isinstance(given, Mapping) else [(None, {})])
        if isinstance(value, Mapping)
    ]
    if not isinstance(given, Mapping) or len(read) != len(given) or any(
        not isinstance(name, str) or source is None for name, source in read
    ):
        raise _Unsupported(refused)
    return tuple(sorted((str(name), str(source)) for name, source in read))


def _read_ending(match: Mapping[str, Any]) -> tuple[str, ...]:
    """A rule's ``match.ending``, one ending or a list of them; empty when absent."""
    ending = match.get("ending", [])
    return (ending,) if isinstance(ending, str) else tuple(ending)


def _template_end(end: object) -> bool:
    """Whether an edge end is ``{template: <text>}`` and nothing else."""
    return (
        isinstance(end, Mapping) and set(end) == {"template"} and isinstance(end["template"], str)
    )


def _types_ok(end: Mapping[str, Any]) -> bool:
    """Whether an end gives ``type`` or a list of ``types``, not both."""
    listed = end.get("types", [])
    return not {"type", "types"} <= set(end) and all(isinstance(t, str) for t in listed)


def _build_reference(
    pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]
) -> Rule:
    """A rule that fires on each tree node of the ``reference`` type: an edge from the node the
    nearest enclosing declaration was given to the name its ``name_child`` writes."""
    match, emits = item["match"], item["emits"]
    child = match.get("name_child")
    fields = [child] if isinstance(child, str) else child if isinstance(child, list) else []
    if (
        set(item) != _RULE_KEYS - {"id"}
        or item["reads"] != "file"
        or not set(match)
        <= {
            *("reference", "name_child", "filetype", "file", "ending"),
            *("skip_names", "whole_written", "where"),
        }
        or "filetype" not in match
        or not fields
        or not all(isinstance(field, str) for field in fields)
        or any("edge" not in emit for emit in emits)
    ):
        raise _Unsupported(
            "a reference rule is not a file rule with in, match.reference, match.name_child, "
            "match.filetype and edges only, and no id"
        )
    if len(fields) > 2:
        raise _Unsupported(
            "the name_child of a reference rule is one field, or a name and a member"
        )
    where = match.get("where", [])
    if not isinstance(where, list) or not all(
        isinstance(c, Mapping)
        and len(c) == 1
        and set(c) <= {"name_matches", *_ANCESTRY, *_TABLE_CONDITIONS}
        and all(
            isinstance(c[k], list) and c[k] and all(isinstance(t, str) and t for t in c[k])
            for k in _ANCESTRY & set(c)
        )
        for c in where
    ):
        raise _Unsupported(
            "the match.where of a reference rule holds only name_matches, within, not_within, "
            "in_table and not_in_table conditions, within and not_within each a list of tree "
            "node types"
        )
    name_matches = _name_matches(where, fields[0])
    groups = {group for _, pattern, _ in name_matches for group in pattern.groupindex}
    specs = []
    for emit in emits:
        edge = emit["edge"]
        end = edge.get("to")
        argument = _argument(end.get("from"), "argument") if isinstance(end, Mapping) else None
        start = edge.get("from")
        if (
            set(edge) - {"attributes"} != {"kind", "from", "to"}
            or (start != "enclosing_declaration" and not _template_end(start))
            or not isinstance(end, Mapping)
            or not set(end)
            <= {
                *("type", "types", "on_miss", "on_miss_name", "resolve", "fallback", "separator"),
                *("from", "template", "boundary"),
            }
            or ("from" in end and argument is None)
            or not _types_ok(end)
        ):
            raise _Unsupported(
                "an edge of a reference rule does not run from enclosing_declaration or a template "
                "to an end of type or types, resolve, separator, on_miss and boundary, and from a "
                "call's "
                "argument or a template"
            )
        to_template = end.get("template")
        from_template = start["template"] if isinstance(start, Mapping) else None
        names = set(PLACEHOLDER.findall(f"{to_template or ''}{from_template or ''}"))
        if (
            (to_template is not None and ("from" in end or not isinstance(to_template, str)))
            or (to_template is not None and from_template is not None)
            or not names <= _REFERENCE_VALUES | groups
        ):
            raise _Unsupported(
                "a template end of a reference rule is one end of an edge, naming only "
                "enclosing_type, enclosing_method and the named groups of its name_matches "
                "conditions"
            )
        refused = (
            "an edge attribute of a reference rule is a template naming only enclosing_type, "
            "enclosing_method and the named groups of its name_matches conditions"
        )
        attributes = _edge_templates(edge, refused)
        named = _REFERENCE_VALUES | groups
        if any(not set(PLACEHOLDER.findall(t)) <= named for _, t in attributes):
            raise _Unsupported(refused)
        specs.append(
            EdgeSpec(
                edge["kind"],
                argument or "",
                False,
                None,
                None,
                to_template,
                (),
                start="enclosing_declaration" if from_template is None else "template",
                to_type=end.get("type", next(iter(end.get("types", [])), "")),
                on_miss=end.get("on_miss", ""),
                into=_read_into(end),
                resolve=_read_steps(end.get("resolve", []), frozenset(tables)),
                separator=str(end.get("separator", "")),
                fallback=_read_fallback(end, frozenset(tables)),
                miss_fallback=_read_miss_name(end),
                # The one-type form is a list of that one type.
                types=tuple(end.get("types", ())) or tuple(end.get("type", "").split()),
                from_template=from_template,
                attributes=attributes,
            )
        )
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=tuple(item["in"]),
        glob=match.get("file", "*"),
        filetype=match["filetype"],
        node_type="",
        confidence=item["confidence"],
        edges=tuple(specs),
        id_template="",
        name_child=fields[0],
        reference=match["reference"],
        endings=_read_ending(match),
        member_child=fields[1] if len(fields) > 1 else "",
        skip_names=_skip_names(match.get("skip_names", ()), tables),
        whole_written=match.get("whole_written") is True,
        name_matches=name_matches,
        within=tuple(frozenset(c["within"]) for c in where if "within" in c),
        not_within=frozenset(t for c in where for t in c.get("not_within", ())),
        where=_table_conditions(
            where, tables, (p for _, p, _ in name_matches), "name_matches", fills=_REFERENCE_FILLS
        ),
    )


def _skip_names(listed: Iterable[Any], tables: Mapping[str, Mapping[str, str]]) -> frozenset[str]:
    """A reference rule's ``skip_names``: each name listed, and the keys of each table an item
    ``{table: <name>}`` names among ``tables``."""
    names: set[str] = set()
    for entry in listed:
        if not isinstance(entry, Mapping):
            names.add(str(entry))
        elif entry["table"] in tables:
            names.update(tables[entry["table"]])
        else:
            raise _Unsupported(
                f"skip_names names the table {entry['table']}, which no tables key of the pack or "
                "a pack it depends on declares"
            )
    return frozenset(names)


def _build_attribute(pack: str, item: Mapping[str, Any]) -> Rule:
    """A rule that fires on each attribute of one class, or each docblock annotation of one name,
    written on one kind of declaration."""
    match, emits = item["match"], item["emits"]
    where = match.get("where")
    shape = "annotation" if "annotation" in match else "attribute"
    key = "annotation_key" if shape == "annotation" else "attribute_argument"
    each = match.get("each") if shape == "annotation" else None
    if (
        set(item) | {"id"} != _RULE_KEYS
        or item["reads"] != "file"
        or not set(match) <= {shape, "filetype", "where", *(("each",) if each is not None else ())}
        or "filetype" not in match
        or not (isinstance(where, list) and len(where) == 1 and set(where[0]) == {"applies_to"})
    ):
        raise _Unsupported(
            f"an {shape} rule is not a file rule with in, match.filetype and one where condition, "
            "applies_to"
        )
    nodes = node_types(item)
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    edges = [_read_attribute_edge(emit["edge"], shape, key) for emit in emits if "edge" in emit]
    if (
        len(nodes) + len(attributes) + len(edges) != len(emits)
        or len(nodes) > 1
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
        or (edges and (nodes or attributes))
        or (not edges and not nodes)
    ):
        raise _Unsupported(f"an {shape} rule emits one node with a type and attributes, or edges")
    parts = each.split(".") if isinstance(each, str) else []
    if each is not None and not (
        parts[-1:] == ["*"]
        and parts[:-1].count("*") <= 1
        and all(re.fullmatch(r'\*|[^.*"]+', part) for part in parts)
    ):
        raise _Unsupported(
            "match.each of an annotation rule is keys joined by dots that end in a star, as "
            "parts.inner.*, with at most one other star, which stands for any group's key"
        )
    ends = _TREE_ENDS | {key} | ({"template"} if each is not None else set())
    if shape == "annotation" and any({e.start, e.finish} - ends for e in edges):
        raise _Unsupported(
            "an annotation rule's edge runs between this_node and enclosing_class, to "
            "{from: {annotation_key: ...}}, or with match.each to {template: ...}"
        )
    block = item.get("id", {})
    source = block.get("from") if isinstance(block, Mapping) else None
    template = block.get("template") if each is not None and isinstance(block, Mapping) else None
    if "id" in item and not (
        set(block) <= {"from", "must_be"} and _argument(source, key) is not None
        or {"template"} <= set(block) <= {"template", "normalize"} and isinstance(template, str)
    ):
        raise _Unsupported(
            f"the id block of an {shape} rule is not from one {key}"
            + (", or a template with match.each" if shape == "annotation" else "")
        )
    if "id" in item and template == "":
        raise _Unsupported("the id template of an annotation rule with match.each is empty")
    normalize = _read_normalize(block["normalize"]) if template and "normalize" in block else ()
    steps = [*normalize, *(step for e in edges for step in e.normalize)]
    named = set(PLACEHOLDER.findall(template or "")) | set(_step_names(steps))
    named |= {n for e in edges for n in PLACEHOLDER.findall(e.template or "")}
    filled = _EACH_FILLED | ({"group"} if "*" in parts[:-1] else set())
    if named - filled:
        raise _Unsupported(
            f"a template or normalize step of an annotation rule with match.each names "
            f"{', '.join(sorted(named - filled))}, which is not key, value, enclosing_type, or "
            "group with a star before the last one"
        )
    if "id" not in item and (nodes or any("this_node" in (e.start, e.finish) for e in edges)):
        raise _Unsupported(f"an {shape} rule that emits a node or names this_node needs an id")
    read = [(a.get("name"), _argument(a.get("from"), key)) for a in attributes]
    if any(not isinstance(name, str) or argument is None for name, argument in read):
        raise _Unsupported(f"an attribute of an {shape} rule is not a name and an {key}")
    return Rule(
        pack=pack,
        name=str(item["rule"]),
        supported=True,
        folders=tuple(item["in"]),
        glob="*",
        filetype=match["filetype"],
        node_type=nodes[0] if nodes else "",
        confidence=item["confidence"],
        attributes=tuple((str(name), str(argument)) for name, argument in read),
        edges=tuple(edges),
        id_template=template or "",
        normalize=normalize,
        attribute=match.get("attribute", ""),
        applies_to=where[0]["applies_to"],
        id_argument=_argument(source, key) or "",
        must_be_literal=block.get("must_be") == "string_literal",
        annotation=match.get("annotation", ""),
        each=each,
    )


def _name_matches(
    where: list[Mapping[str, Any]], name_child: str | None
) -> tuple[tuple[str, re.Pattern[str], int], ...]:
    """The child, pattern and ``nth`` of each ``name_matches`` condition: a ``{child, pattern}``
    mapping with or without ``nth``, or a pattern alone, which tests ``name_child`` and so needs
    it. ``nth`` is 0 when the condition names none."""
    found = []
    for condition in (c["name_matches"] for c in where if "name_matches" in c):
        if isinstance(condition, Mapping):
            nth = condition.get("nth", 0)
            if (
                set(condition) - {"nth"} != {"child", "pattern"}
                or not isinstance(condition["child"], str)
                or "nth" in condition
                and (type(nth) is not int or nth < 1)
            ):
                raise _Unsupported(
                    "a name_matches mapping is not a child, an nth of 1 or more, and a pattern"
                )
            found.append((condition["child"], _regex(condition["pattern"]), nth))
        elif name_child is None:
            raise _Unsupported("a name_matches condition needs match.name_child")
        else:
            found.append((name_child, _regex(condition), 0))
    return tuple(found)


def _table_conditions(
    where: Iterable[Mapping[str, Any]],
    tables: Mapping[str, Mapping[str, str]],
    patterns: Iterable[re.Pattern[str]],
    kind: str,
    *,
    named: bool = True,
    fills: frozenset[str] = frozenset(),
) -> tuple[InTable, ...]:
    """Each ``in_table`` and ``not_in_table`` condition of ``where``, holding the keys of the table
    it names among ``tables``. A capture it names must be a group of one of ``patterns``, the
    ``kind`` patterns of the same ``where``; one with no capture tests the rule's name, which a rule
    that is not ``named`` lacks. A ``fill`` it names must be one of ``fills``, and its capture a
    group of its own pattern."""
    groups = {group for pattern in patterns for group in pattern.groupindex}
    found = []
    for condition in where:
        for key in _TABLE_CONDITIONS:
            if key not in condition:
                continue
            given = condition[key]
            fill, pattern = "", None
            if isinstance(given, str):
                table, capture = given, ""
            elif isinstance(given, Mapping) and set(given) == {"table", "capture"}:
                table, capture = str(given["table"]), str(given["capture"])
            elif isinstance(given, Mapping) and set(given) in (
                {"table", "fill"},
                {"table", "fill", "pattern", "capture"},
            ):
                table, fill = str(given["table"]), str(given["fill"])
                capture = str(given.get("capture", ""))
                pattern = _regex(given["pattern"]) if "pattern" in given else None
            else:
                raise _Unsupported(
                    f"{key} is not a table's name, a table and a capture, or a table and a fill "
                    "with an optional pattern and its capture"
                )
            if table not in tables:
                raise _Unsupported(
                    f"{key} names the table {table}, which no tables key of the pack or a pack it "
                    "depends on declares"
                )
            if fill and fill not in fills:
                raise _Unsupported(
                    f"{key} names the fill {fill}, which this kind of rule does not give a table "
                    "condition"
                )
            if pattern is not None and capture not in pattern.groupindex:
                raise _Unsupported(
                    f"{key} names the capture {capture}, which its pattern does not define"
                )
            if capture and not fill and capture not in groups:
                raise _Unsupported(
                    f"{key} names the capture {capture}, which no {kind} pattern of the rule's "
                    "where defines"
                )
            if not capture and not fill and not named:
                raise _Unsupported(
                    f"{key} with no capture needs a string match.name_child; with a list, test a "
                    "capture"
                )
            found.append(
                InTable(frozenset(tables[table]), capture, key == "not_in_table", fill, pattern)
            )
    return tuple(found)


def _argument(source: object, key: str = "attribute_argument") -> str | None:
    """The argument or annotation key ``{key: name or position}`` names, or ``None``."""
    if not isinstance(source, Mapping) or set(source) != {key}:
        return None
    found = source[key]
    return str(found) if isinstance(found, (str, int)) and not isinstance(found, bool) else None


def _read_attribute_edge(edge: Mapping[str, Any], shape: str, key: str) -> EdgeSpec:
    """An edge of an attribute or annotation rule: between node ends, to the id the value of an
    argument or an annotation key, ``key``, names, or, on an annotation rule, to the id
    ``{template: ...}`` fills; each of its attributes from one ``key``."""
    start, end = edge["from"], edge["to"]
    argument = (
        _argument(end.get("from"), key)
        if isinstance(end, Mapping) and set(end) == {"from"}
        else None
    )
    refused = f"an edge attribute of an {shape} rule is from one {key}"
    attributes = _edge_sources(edge, key, refused)
    template = (
        end["template"]
        if shape == "annotation"
        and isinstance(end, Mapping)
        and {"template"} <= set(end) <= {"template", "normalize"}
        else None
    )
    if (
        set(edge) - {"attributes"} != {"kind", "from", "to"}
        or not (isinstance(start, str) and start in _ATTRIBUTE_ENDS)
        or (
            argument is None
            and not isinstance(template, str)
            and not (isinstance(end, str) and end in _ATTRIBUTE_ENDS)
        )
    ):
        raise _Unsupported(
            "an edge of an attribute rule does not run from this_node, enclosing_class or "
            "enclosing_method to one of them or to {from: {attribute_argument: ...}}"
        )
    if isinstance(template, str):
        return EdgeSpec(
            edge["kind"], "", False, None, None, template, (), start, "template",
            attributes=attributes,
            normalize=_read_normalize(end["normalize"]) if "normalize" in end else (),
        )
    if argument is not None:
        return EdgeSpec(
            edge["kind"],
            argument,
            False,
            None,
            None,
            None,
            (),
            start,
            key,
            attributes=attributes,
        )
    return EdgeSpec(
        edge["kind"], "", False, None, None, None, (), start, end, attributes=attributes
    )


def _tree_id(block: Mapping[str, Any]) -> str:
    """The id block of a declaration rule as one template over its sources: a name the engine
    fills, a path value, a settings value or a field of the matched node."""
    source, template = block.get("from"), block.get("template")
    if "pattern" in block and set(block) <= {"from", "pattern", "template", "normalize"}:
        if not (isinstance(source, str) and PLACEHOLDER.fullmatch(f"{{{source}}}")):
            raise _Unsupported(
                "an id pattern reads one source, a name and not a list"
                if isinstance(source, list)
                else "an id pattern has no `from` naming the one source it reads"
                if source is None
                else "an id pattern reads one source, and its `from` is not a name"
            )
        return f"{{{source}}}" if template is None else str(template)
    if set(block) <= {"from", "template", "normalize"}:
        if isinstance(source, str) and PLACEHOLDER.fullmatch(f"{{{source}}}") and template is None:
            return f"{{{source}}}"
        gates: set[str] = set()
        if isinstance(source, list):
            found = [_docblock(s) for s in source if isinstance(s, Mapping)]
            gates = {g for d in found if d is not None for g in _groups(d[0])}
            source = [_qualified(s) if isinstance(s, Mapping) else s for s in source]
        if (
            isinstance(source, list)
            and isinstance(template, str)
            and set(PLACEHOLDER.findall(template)) | gates == set(source)
        ):
            return template
    raise _Unsupported(
        "the id block of a declaration rule is not from one source, or from several with a "
        "template naming each, and an optional normalize"
    )


def _qualified(source: Mapping[str, Any]) -> str:
    """The field a source ``{qualified: <field>}`` names, or the value a docblock source's group
    names."""
    docblock = _docblock(source)
    if docblock is not None:
        return next(iter(_groups(docblock[0])))
    if set(source) != {"qualified"} or not isinstance(source["qualified"], str):
        raise _Unsupported("a source of a declaration rule's id is a name or {qualified: <field>}")
    return source["qualified"]


def _docblock(source: Mapping[str, Any]) -> tuple[re.Pattern[str], bool] | None:
    """The pattern of a source ``{docblock: <pattern>}``, or of one wrapped in ``qualified``, and
    whether it is wrapped; ``None`` for any other source. The pattern has one named group."""
    inner = source.get("qualified")
    wrapped = isinstance(inner, Mapping) and set(source) == {"qualified"}
    found: Mapping[str, Any] = inner if wrapped and isinstance(inner, Mapping) else source
    if set(found) != {"docblock"}:
        return None
    pattern = _regex(found["docblock"])
    if len(pattern.groupindex) != 1:
        raise _Unsupported("the pattern of a docblock source has not exactly one named group")
    return pattern, wrapped


def _groups(pattern: re.Pattern[str] | None) -> tuple[str, ...]:
    """The names of the pattern's named groups; none for no pattern."""
    return tuple(pattern.groupindex) if pattern is not None else ()


def _read_tree_edge(edge: Mapping[str, Any]) -> EdgeSpec:
    """An edge of a declaration rule: from a node end to a node end or to the written names. A node
    end ``{declared: <type>}`` is the node of that type another rule declares at the match."""
    start, end = edge["from"], edge["to"]
    declared = (_declared(start), _declared(end))
    start = "declared" if declared[0] else start
    finish = "declared" if declared[1] else end if isinstance(end, str) else ""
    if end == {"from": "qualified_name"}:
        finish = "qualified_name"
    if (
        set(edge) - {"attributes"} != {"kind", "from", "to"}
        or not (declared[0] or isinstance(start, str) and start in _DECLARATION_ENDS)
        or not (declared[1] or finish in {*_DECLARATION_ENDS, "qualified_name"})
    ):
        raise _Unsupported(
            "an edge of a declaration rule does not run from this_node, enclosing_class, "
            "enclosing_file, enclosing_method or {declared: <type>} to one of them or to "
            "{from: qualified_name}"
        )
    refused = (
        "an edge attribute of a declaration rule is a template naming only the sources of its id"
    )
    attributes = _edge_templates(edge, refused)
    return EdgeSpec(
        edge["kind"],
        "",
        False,
        None,
        None,
        None,
        (),
        start,
        finish,
        declared=declared,
        attributes=attributes,
    )


def _declared(end: object) -> str:
    """The node type an end ``{declared: <type>}`` names; ``""`` for any other end."""
    if isinstance(end, Mapping) and set(end) == {"declared"} and isinstance(end["declared"], str):
        return end["declared"]
    return ""


def _read_each(path: object) -> str:
    """The key path of the mapping whose entries a rule fires on; ``""`` for the top level."""
    if not isinstance(path, str) or path.count("*") != 1 or path.split(".")[-1] != "*":
        raise _Unsupported("match.each is not a key path whose last segment alone is a star")
    return path.removesuffix("*").removesuffix(".")


def _id_template(block: Mapping[str, Any], entries: bool) -> str:
    """The id block as one template over ``{file_stem}`` and ``{key}``."""
    source, template = block.get("from"), block.get("template")
    if source == "file_stem" and template is None:
        return "{file_stem}"
    if source == "key" and template is None and entries:
        return "{key}"
    named = [source] if isinstance(source, str) else source if source is not None else []
    allowed = {"file_stem", "key"} if entries else {"file_stem"}
    # A placeholder beyond the sources must be a path value, checked once the file types are read.
    if (
        isinstance(named, list)
        and all(isinstance(name, str) for name in named)
        and set(named) <= allowed
        and isinstance(template, str)
        and set(named) <= set(PLACEHOLDER.findall(template))
    ):
        return template
    raise _Unsupported(
        "the id block is not from file_stem, from key with match.each, or a template naming its "
        "sources, file_stem, key with match.each, and path values"
    )


def _regex(
    expression: object, compiler: Callable[[str], re.Pattern[str]] = compile_pattern
) -> re.Pattern[str]:
    if not isinstance(expression, str):
        raise _Unsupported("a regular expression is not a string")
    try:
        return compiler(expression)
    except re.error as error:
        raise _Unsupported(f"the expression {expression} does not compile: {error}") from error


def _key_path(source: object) -> str:
    if not isinstance(source, dict) or set(source) != {"key"} or not isinstance(source["key"], str):
        raise _Unsupported("a source is not a single key path")
    return source["key"]


def _read_where(
    where: object, tables: Mapping[str, Mapping[str, str]] = _NO_TABLES
) -> tuple[Condition, ...]:
    conditions: list[Condition] = []
    for condition in where if isinstance(where, list) else [None]:
        name, found = (
            next(iter(condition.items()))
            if isinstance(condition, dict) and len(condition) == 1
            else (None, None)
        )
        if (
            name == "key"
            and isinstance(found, dict)
            and set(found) in ({"name", "equals"}, {"name", "not_equals"})
            and isinstance(found["name"], str)
            and not isinstance(found.get("equals", found.get("not_equals")), (dict, list))
        ):
            negate = "not_equals" in found
            value = found["not_equals" if negate else "equals"]
            conditions.append(KeyEquals(found["name"], value, negate))
        elif (
            name == "has_key"
            and isinstance(found, dict)
            and set(found) == {"path"}
            and isinstance(found["path"], str)
        ):
            conditions.append(HasKey(found["path"]))
        elif name == "id_matches":
            conditions.append(IdMatches(_regex(found)))
        elif name == "is_mapping" and isinstance(found, bool):
            conditions.append(IsMapping(found))
        elif name not in _TABLE_CONDITIONS:
            raise _Unsupported(
                "a match.where condition is not a key with name and equals or not_equals, "
                "a has_key with one path, an id_matches, an is_mapping of true or false, or an "
                "in_table or not_in_table"
            )
    listed = where if isinstance(where, list) else []
    patterns = [c.pattern for c in conditions if isinstance(c, IdMatches)]
    return (*conditions, *_table_conditions(listed, tables, patterns, "id_matches"))


def _read_normalize(normalize: object) -> tuple[tuple[re.Pattern[str], str], ...]:
    steps = []
    for step in normalize if isinstance(normalize, list) else [None]:
        if not isinstance(step, dict) or set(step) != {"replace", "with"}:
            raise _Unsupported("a normalize step is not a replace and a with")
        if not isinstance(step["with"], str):
            raise _Unsupported("a normalize step has a replacement that is not a string")
        steps.append((_regex(step["replace"]), step["with"]))
    return tuple(steps)


def _read_attribute(attribute: object) -> tuple[str, str]:
    if (
        not isinstance(attribute, dict)
        or set(attribute) != {"name", "from"}
        or not isinstance(attribute["name"], str)
    ):
        raise _Unsupported("an attribute is not a name and a key source")
    return attribute["name"], _key_path(attribute["from"])


def _read_edge(edge: object) -> EdgeSpec:
    """An edge of a data rule: between this_node and a composed end, in either direction."""
    flipped = isinstance(edge, dict) and edge.get("to") == "this_node" != edge.get("from")
    end = (edge.get("from") if flipped else edge.get("to")) if isinstance(edge, dict) else None
    marks = end if isinstance(end, dict) else {}
    if isinstance(edge, dict) and isinstance(end, dict):
        end = {key: value for key, value in end.items() if key not in ("on_miss", "boundary")}
        edge = {**edge, "from": "this_node", "to": end}
    spec = _read_forward(edge)
    if flipped:
        spec = replace(spec, start="", finish="this_node")
    return replace(spec, on_miss=marks.get("on_miss", ""), into=_read_into(marks))


def _read_forward(edge: object) -> EdgeSpec:
    spec = _read_forward_end(edge)
    given = edge if isinstance(edge, dict) else {}
    refused = "an edge attribute of a data rule is from one key"
    return _paired(replace(spec, attributes=_edge_sources(given, "key", refused)))


def _paired(spec: EdgeSpec) -> EdgeSpec:
    """The data rule's edge, refused when an attribute's key path holds a star and does not read
    inside the list item the end reads: the item of the key path, or of the list form's each
    part, cut after its last star."""
    end = spec.key if not spec.parts else next((p for m, p in spec.parts if m == "each"), "")
    item = split_item(end) if end else None
    for name, path in spec.attributes:
        own = split_item(path)
        if own is None or (item is not None and own[0] == item[0]):
            continue
        said = f"the edge attribute {name} reads {path}, "
        if item is None:
            said += (
                f"a key path with a star, and the edge's end {end or 'template'} reads no list "
                "item to pair it with"
            )
        else:
            said += (
                f"inside a list item other than the edge end's {item[0]}; a key path with a star "
                f"must start with {item[0]}"
            )
        raise _Unsupported(said)
    return spec


def _read_forward_end(edge: object) -> EdgeSpec:
    end = edge.get("to") if isinstance(edge, dict) else None
    if (
        not isinstance(edge, dict)
        or set(edge) - {"attributes"} != {"kind", "from", "to"}
        or not isinstance(edge["kind"], str)
        or edge["from"] != "this_node"
        or not isinstance(end, dict)
        or not {"from"} <= set(end) <= {"from", "each", "where", "pattern", "template", "type"}
    ):
        raise _Unsupported("an edge is not from this_node to a from end")
    template, to_type = end.get("template"), end.get("type", "")
    if template is not None and not isinstance(template, str):
        raise _Unsupported("an edge template is not a string")
    source = end["from"]
    if isinstance(source, list):
        parts = tuple(_read_part(part) for part in source) or (("file", ""),)
        where = end.get("where", [{"listed_at": None}])
        refused = "an edge end takes a key, or a list source with a template and at most one each, "
        refused += "or from: [] with a template alone, and where conditions "
        refused += "listed_at, matches (a glob on each key) and not_matches (a glob on each key)"
        listed, seen, matches, not_matches = _edge_where(where, refused)
        eaches = sum(mode == "each" for mode, _ in parts)
        if (
            eaches > 1
            or (eaches == 0 and (matches is not None or not_matches))
            or template is None
            or not {"from", "template"} <= set(end) <= {"from", "template", "where", "type"}
            or not (listed is None or (isinstance(listed, str) and listed))
        ):
            raise _Unsupported(refused)
        return EdgeSpec(
            edge["kind"],
            "",
            False,
            matches,
            None,
            template,
            parts,
            listed_at=listed,
            not_matches=tuple(not_matches),
            to_type=to_type,
        )
    refused = "an edge end that reads a key takes where conditions matches (a glob on each value, "
    refused += "once) and not_matches (a glob on each value)"
    _, seen, matches, not_matches = _edge_where(end.get("where", []), refused)
    if seen:
        raise _Unsupported(refused)
    pattern = _regex(end["pattern"]) if "pattern" in end else None
    if not isinstance(end.get("each", False), bool):
        raise _Unsupported("an edge each is not true or false")
    path = TEXT if source == "text" else _key_path(source)
    return EdgeSpec(
        edge["kind"],
        path,
        end.get("each", False),
        matches,
        pattern,
        template,
        (),
        not_matches=tuple(not_matches),
        to_type=to_type,
    )


def _edge_where(where: object, refused: str) -> tuple[object, bool, str | None, list[str]]:
    """An edge end's ``where``: its ``listed_at`` value and whether one is written, its one
    ``matches`` glob or ``None``, and its ``not_matches`` globs; ``refused`` names the forms."""
    listed: object = None
    seen = False
    matches: str | None = None
    not_matches: list[str] = []
    for condition in where if isinstance(where, list) else [None]:
        if not isinstance(condition, dict) or len(condition) != 1:
            raise _Unsupported(refused)
        ((name, value),) = condition.items()
        if name == "listed_at" and not seen:
            listed, seen = value, True
        elif name == "matches" and matches is None and isinstance(value, str):
            matches = value
        elif name == "not_matches" and isinstance(value, str):
            not_matches.append(value)
        else:
            raise _Unsupported(refused)
    return listed, seen, matches, not_matches


def _read_part(part: object) -> tuple[str, str]:
    if isinstance(part, dict) and set(part) == {"each"} and isinstance(part["each"], str):
        return "each", part["each"]
    if part == "key":
        return "entry", ""
    return "key", _key_path(part)
