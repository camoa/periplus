"""Step one: read every rule file of the loaded packs into typed records and the type table."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from types import MappingProxyType
from typing import Any, NamedTuple

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from tree_sitter import Query, QueryError

from periplus.engine.flow import (
    FLOW_KINDS,
    FLOW_TESTS,
    SHAPES,
    Flow,
    FlowTest,
    flow_names,
    read_flow,
)
from periplus.engine.pattern import compile_pattern, compile_unfilled, value_names
from periplus.engine.select import FileTypes, FolderUnresolved, holds_double_star
from periplus.engine.source import split_item
from periplus.engine.tree import (
    STEPS,
    AnnotationSyntax,
    Grammar,
    GrammarName,
    ImportRule,
    Step,
    _parser,
    named_grammar,
)
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.manifest import MANIFEST_FILENAME, LoadedPack
from periplus.validate import MANIFEST_SCHEMA, PACK_FILE_SCHEMA, _schema, pack_files

__all__ = [
    "FIRE_INDEX",
    "FIRE_LINE",
    "PLACEHOLDER",
    "Section",
    "TEXT",
    "Attribute",
    "Boundary",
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
    "FieldStep",
    "Rule",
    "RuleSet",
    "PlaceInId",
    "TypeInfo",
    "Value",
    "declared_values",
    "part_name",
    "load_rules",
    "namespace_of",
    "namespaces",
    "node_types",
    "twin_type",
    "unexecuted",
]

#: The prefix of a rule's key paths.
_RULE = "file.rules.*."

#: Key paths a message names, of a rule and of a rutter's manifest.
_NAME_CHILD = "match.name_child"
#: A reference rule's ``name_child`` that names the matched node, for a name with no node around it
#: that is the same everywhere it is written, such as a type.
ITSELF = "itself"
_EACH_CHILD = "match.each.child"
_NAMESPACE = "identity.namespace"
_ATTRIBUTE = "identity.attribute"

#: Key path segments that several entries of the key tables below share.
_KEY_NAME = ".name"
_KEY_PATTERN = ".pattern"
_KEY_RESOLVE = ".resolve"
_KEY_TYPES = ".types"
_KEY_NORMALIZE = ".normalize"
_EACH_NAME = ".*.name"
_EACH_TEMPLATE = ".*.template"
_EACH_FROM = ".*.from"

#: The JSON Schema keyword that holds a schema's shared definitions.
_DEFS = "$defs"

#: The key paths, below their holder, of resolution steps and the separator beside them.
_RESOLVE = (
    *(_KEY_RESOLVE, ".resolve.*.full_if_prefixed", ".resolve.*.prefix_with"),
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


def _flow_entry_keys(key: str) -> tuple[str, ...]:
    """The key paths of a ``grammar.flow`` list of entries."""
    must, may = SHAPES[key]
    bind = ("after", "only", "outer", "around") if key == "binds" else ()
    own = ("type", "with", "with.field", "with.text", *must, *may, *bind)
    return "", *(f".*.{name}" for name in own)


#: A ``within`` or ``not_within`` entry with a field: a tree node type, the field of it the climb
#: arrives from, whether the match must be that field's child itself, and the ``with`` test on
#: another child of that node: its field, the node kind it must be, ``""`` for any, and the
#: pattern its whole text must match, ``None`` for any; ``None`` for no test. A text that names a
#: capture as ``{name}`` stays an expression, filled for each match.
FieldStep = tuple[str, str, bool, tuple[str, str, re.Pattern[str] | str | None] | None]

#: The keys a data rule's edge end takes.
_DATA_END = ("boundary", "each", "from", "on_miss", "pattern", "template", "type", "where")

#: The key paths of a ``prefixes`` step's ``rest``.
_PREFIXES_REST = ("rest", "rest.as", "rest.each_part")

#: The key paths of a ``first_ancestor`` step.
_FIRST_ANCESTOR = tuple(f"first_ancestor.{k}" for k in ("kinds", "order", "until"))

#: The steps of a map rule's follow.
_FOLLOW_STEPS = (
    "edge",
    "incoming_edge",
    "edge_attribute",
    "place",
    "ancestors",
    "first_ancestor",
    "node",
    "id_matches",
    "try",
    "in_table",
    "not",
    "prefixes",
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
        *("manifest.boundary.*.members", "manifest.boundary.*.members.*.type"),
        *("manifest.boundary.*.members.*.separator", "manifest.boundary.*.names_from"),
        *(f"manifest.identity.call_{k}" for k in ("arguments", "argument", "argument_name")),
        *(f"manifest.identity.{k}" for k in ("written_names", "comment", "attribute", "resolve")),
        "manifest.identity.comment_run",
        *(
            f"manifest.identity.annotation{k}"
            for k in ("", ".line_prefix", ".sigil", ".arguments", ".groups", ".quote")
        ),
        *(f"manifest.identity.annotation.{k}" for k in ("key_value", "entry_separator", "margin")),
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
        *(f"manifest.grammar.{k}" for k in ("distribution", "module", "function")),
        *(
            f"manifest.grammar.constant_access{k}"
            for k in ("", ".node", ".scope", _KEY_NAME, ".enclosing", ".names_scope")
        ),
        *(f"manifest.grammar.constant_declaration{k}" for k in ("", ".node", _KEY_NAME, ".value")),
        "manifest.grammar.flow",
        *(f"manifest.grammar.flow.{k}" for k in FLOW_KINDS),
        *(f"manifest.grammar.flow.{k}{e}" for k in SHAPES for e in _flow_entry_keys(k)),
        *(
            f"manifest.files{k}"
            for k in (
                *("", ".extends", ".extensions", ".add_extensions", ".exclude", ".add_excludes"),
                ".supporting",
                *(_KEY_TYPES, ".types.*.endings", ".types.*.names", ".types.*.reader"),
                ".types.*.format",
                *(f".types.*.path_values{k}" for k in ("", ".*.pattern", _EACH_TEMPLATE)),
                ".types.*.path_values.*.relative_to",
                ".types.*.path_values.*.root_name",
                *(f".types.*.path_values.*{k}" for k in (".case", _KEY_NORMALIZE)),
                *(f".types.*.path_values.*.normalize.*{k}" for k in (".replace", ".with")),
                *(
                    f".types.*.sections{k}"
                    for k in ("", _EACH_NAME, ".*.open", ".*.close", ".*.blank", ".*.code")
                ),
                *(f".types.*.sections.*.code{k}" for k in (".open", ".balance")),
                *(f".types.*.spans{k}" for k in ("", _EACH_NAME, ".*.open", ".*.balance")),
                *(f".types.*{k}" for k in _RESOLVE),
            )
        ),
        *(f"file.needs{k}" for k in ("", _KEY_TYPES, ".roles")),
        *("file.roles", "file.roles.*.name"),
        "file.units",
        "file.withheld_words",
        "file.attributes.*.copies_value",
        *(f"file.node_types.*.place_in_id{k}" for k in ("", ".text", ".written", ".holder")),
        *(
            f"file.edge_kinds{k}"
            for k in ("", ".*.kind", _EACH_FROM, ".*.to", ".*.groups", ".*.realizes", ".*.cause")
        ),
        "file.edge_kinds.*.description",
        *(f"file.attributes{k}" for k in ("", _EACH_NAME, ".*.on", ".*.description")),
        *(f"file.attributes{k}" for k in (".*.spreads", ".*.mark")),
        *(f"file.edge_attributes{k}" for k in ("", _EACH_NAME, ".*.on", ".*.description")),
        *(f"file.attributes.*.spreads_along{k}" for k in ("", ".*.kind", ".*.to")),
        *(
            f"file.node_types{k}"
            for k in ("", _EACH_NAME, ".*.parent", ".*.abstract", ".*.id_namespace", ".*.internal")
        ),
        *("file.node_types.*.boundary", "file.node_types.*.description"),
        *(f"file.node_types.*.own_name{k}" for k in ("", ".of", ".separator", ".type", ".along")),
        *(f"file.imports{k}" for k in ("", ".*.ast", ".*.group_ast", ".*.clause", ".*.facts")),
        *(
            f"file.imports.*.bind{k}"
            for k in ("", _KEY_NAME, ".prefix_from_group", ".strip_prefix")
        ),
        *(f"file.imports.*.bind{k}" for k in (".skip_when_field_set", ".table")),
        *(f"file.imports.*.bind{k}" for k in (".from_first_clause", ".unbound_aliases")),
        f"file.imports.*.bind{_KEY_NORMALIZE}",
        *(f"file.imports.*.bind.keep_when_field_matches{k}" for k in ("", ".fact", _KEY_PATTERN)),
        *(f"file.imports.*.bind.normalize.*{k}" for k in (".replace", ".with")),
        "file.rules",
        *(f"{_RULE}{k}" for k in ("rule", "reads", "in", "confidence", "match", "id", "emits")),
        f"{_RULE}yields_to",
        *(f"{_RULE}line{k}" for k in ("", ".capture")),
        *(f"{_RULE}values{k}" for k in ("", _EACH_FROM, ".*.from.capture", _EACH_TEMPLATE)),
        *(f"{_RULE}values.*{k}" for k in (".from.enclosing", ".from.excluding_own", ".join")),
        *(
            f"{_RULE}values.*{k}"
            for k in (_KEY_NORMALIZE, ".normalize.*.replace", ".normalize.*.with")
        ),
        f"{_RULE}values.*.case",
        *(
            f"{_RULE}match.{k}"
            for k in (
                *("file", "ending", "filetype", "each", "where", "declaration", "name_child"),
                *("reference", "skip_names", "whole_written"),
                *("each.child", "each.of", "each.pattern", "each.through"),
                *("body_child", "outside_body", "holder", "attribute", "annotation", "text"),
                "reads_sections",
                *("encloses_for", "split", "split.group", "split.on", "split.item"),
                *("docblock_across", "docblock_across.*.type", "docblock_across.*.pattern"),
                *("node_type", "follow", "unless", "unless_matched"),
            )
        ),
        *(f"{_RULE}match.follow.*.{k}" for k in (*_FOLLOW_STEPS, *_FIRST_ANCESTOR)),
        *(
            f"{_RULE}match.{key}.*.*.{k}"
            for key in ("unless", "unless_matched")
            for k in (*_FOLLOW_STEPS, *_FIRST_ANCESTOR)
        ),
        *(
            f"{_RULE}match.{key}.in_table.{k}"
            for key in ("follow.*", "unless.*.*", "unless_matched.*.*")
            for k in ("table", "capture", "value")
        ),
        *(
            f"{_RULE}match.{key}.prefixes.{k}"
            for key in ("follow.*", "unless.*.*", "unless_matched.*.*")
            for k in (*("of", "on", "as", "node", "every", "join"), *_PREFIXES_REST)
        ),
        f"{_RULE}match.skip_names.*.table",
        *(
            f"{_RULE}match.where.*.{k}"
            for k in ("key", "has_key", "id_matches", "is_mapping", "applies_to", "has_child")
        ),
        *(
            f"{_RULE}match.where.*.{k}{p}"
            for k in ("within", "not_within")
            for p in (
                *("", ".*.type", ".*.field", ".*.direct"),
                *(".*.with", ".*.with.field", ".*.with.kind", ".*.with.text"),
            )
        ),
        *(f"{_RULE}match.where.*.name_matches{k}" for k in ("", ".child", ".nth", _KEY_PATTERN)),
        *(f"{_RULE}match.where.*.{c}" for c in FLOW_TESTS),
        *(f"{_RULE}match.where.*.{c}.{k}" for c, keys in FLOW_TESTS.items() for k in keys),
        *(
            f"{_RULE}match.where.*.{c}{k}"
            for c in _TABLE_CONDITIONS
            for k in ("", ".table", ".capture", ".fill", _KEY_PATTERN)
        ),
        *(
            f"{_RULE}id.{k}"
            for k in (
                *("from", "from.capture", "from.attribute_argument", "from.annotation_key"),
                *("from.argument", "from.key", "from.*.qualified", "from.*.docblock"),
                "from.qualified",
                *("from.*.qualified.docblock", "from.*.each", "from.*.qualified.each", "pattern"),
                *(
                    f"from.*.{q}split{k}"
                    for q in ("", "qualified.")
                    for k in ("", ".group", ".on", ".item")
                ),
                *("template", "must_be", "normalize", "normalize.*.replace", "normalize.*.with"),
            )
        ),
        *(f"{_RULE}id{k}" for k in (*_RESOLVE, *_TABLE_STEPS)),
        *(f"{_RULE}emits.*.binding{k}" for k in ("", _KEY_NAME, ".target")),
        f"{_RULE}emits.*.withhold",
        *(f"{_RULE}emits.*.{k}" for k in ("node", "node.type", "attribute", "attribute.name")),
        *(f"{_RULE}emits.*.{k}" for k in ("attribute.from", "attribute.template", "edge")),
        f"{_RULE}emits.*.attribute.target",
        f"{_RULE}emits.*.edge.kind",
        *(f"{_RULE}emits.*.edge.attributes{k}" for k in ("", _EACH_TEMPLATE, _EACH_FROM)),
        *(
            f"{_RULE}emits.*.edge.attributes.*.from.{k}"
            for k in ("key", "attribute_argument", "annotation_key")
        ),
        f"{_RULE}emits.*.edge.to.from.attribute_argument",
        f"{_RULE}emits.*.edge.to.from.annotation_key",
        f"{_RULE}emits.*.edge.to.from.argument",
        f"{_RULE}emits.*.edge.to.from.qualified",
        *(f"{_RULE}emits.*.edge.to.normalize{k}" for k in ("", ".*.replace", ".*.with")),
        *(
            f"{_RULE}emits.*.edge.{end}{k}"
            for end in ("from", "to")
            for k in (
                *("", ".from", ".template", ".type", ".each", _KEY_PATTERN, ".where", ".on_miss"),
                *(".where.*.matches", ".where.*.listed_at", ".from.key", ".from.capture"),
                *(".on_miss_name", ".on_miss_type"),
                *(".boundary", ".boundary.kind", ".boundary.into"),
                *(".boundary.into.template", ".boundary.into.type"),
                ".where.*.not_matches",
                *(".from.*.key", ".from.*.each", _KEY_TYPES, ".declared", *_RESOLVE),
                ".imports_table",
                *_TABLE_STEPS,
                *(
                    k.replace(_KEY_RESOLVE, ".fallback", 1)
                    for k in (*_RESOLVE, *_TABLE_STEPS)
                    if k.startswith(_KEY_RESOLVE)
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
        return _schema_paths(schema, schema[_DEFS][node["$ref"].rsplit("/", 1)[-1]], path)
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
    *("encloses_for", "each", "docblock_across", "outside_body"),
}

#: The names the engine fills for a declaration rule's id. Any other name its template holds is a
#: path value, a settings value or a field of the matched node.
_TREE_FILLED = {
    *("declared_name", "namespace", "qualified_name", "enclosing_type", "enclosing_method"),
}

#: The names the engine writes into a fire beside the values of its sources: the line the fire sits
#: at, which a template of any rule but a map rule may name, and with a docblock source's ``each``,
#: the match's number. No source of a tree rule's id and no group of a docblock source may take
#: them.
FIRE_LINE, FIRE_INDEX = "line", "index"

#: The 1-based column, in bytes, of the place a declaration rule's ``line`` is read at, which only
#: that rule's id template may name. No source of its id and no group of a docblock source may
#: take it.
FIRE_COLUMN = "column"

#: The values a reference rule gives its edge ends' templates, beside its name_matches groups.
_REFERENCE_VALUES = {"enclosing_type", "enclosing_method", FIRE_LINE}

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
class PlaceInId:
    """A type's ``place_in_id``: the part of an id that states a line or column, what the map
    writes in its place, and the edge kinds that lead to the holder ``{holder}`` names."""

    text: re.Pattern[str]
    written: str
    holder: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TypeInfo:
    """One node type: its id namespace, its parent type, the pack that declared it, and whether
    it is marked internal, boundary or abstract."""

    name: str
    id_namespace: str | None
    parent: str | None
    pack: str
    internal: bool = False
    boundary: bool = False
    abstract: bool = False
    #: The pack's one-line text of what a node of this type is; ``""`` for none.
    description: str = ""
    #: ``own_name``: the type whose mapped nodes give the project's own first parts, the separator,
    #: and the type a missed end that starts with such a part takes in place of this one.
    own_name: tuple[str, str, str] | None = None
    #: ``own_name.along``: the edge kinds a node takes over names along.
    own_name_along: tuple[str, ...] = ()
    place_in_id: PlaceInId | None = None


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


class Section(NamedTuple):
    """One section of a file type: its name, its opening pattern, its closing template, and the
    opening pattern and the two balanced tokens of the parts of it that are code, or nothing."""

    name: str
    opening: re.Pattern[str]
    close: str
    code: tuple[re.Pattern[str], ...] = ()


@dataclass(frozen=True, slots=True)
class FileInfo:
    """What a declared file type says about its files: the values its path gives, and its
    sections, each a name, an opening pattern and a closing template; and the resolution steps,
    with their separator, an edge end of a text rule takes when it declares none. Last its spans,
    each the pack that declares it, a name, an opening pattern, and the opening and closing tokens
    it balances."""

    path_values: tuple[Value, ...] = ()
    sections: tuple[Section, ...] = ()
    resolve: tuple[Step, ...] = ()
    separator: str = ""
    spans: tuple[tuple[str, str, re.Pattern[str], re.Pattern[str], re.Pattern[str]], ...] = ()
    #: The sections a rule that does not read them reads as spaces.
    blank: frozenset[str] = frozenset()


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
    #: A data rule: the key path whose value names the fire, read in the entry or in the whole
    #: file, which ``id_template`` names ``{value}``; ``""`` for none.
    id_key: str = ""
    #: A declaration rule: the pattern searched in the text of the source ``id_source``, its named
    #: captures joining the values ``id_template`` may name; ``""`` for none.
    id_pattern: str = ""
    id_source: str = ""
    declaration: str = ""
    name_child: str = ""
    #: A declaration rule: the children walked from the match to its name, each by field or node
    #: type, when ``name_child`` is a list; ``name_child`` is then ``""``.
    name_path: tuple[str, ...] = ()
    #: A declaration or reference rule's ``match.each``: the field, or else the path of children
    #: each by field or node type, that reaches the node whose children the rule fires on; the
    #: types it walks through to any depth, in place of one level; the types of the children it
    #: fires on; and the pattern a child's whole text fits, whose one
    #: named group joins the values with ``index``. ``each_pattern`` is ``None`` without it.
    each_child: str = ""
    each_path: tuple[str, ...] = ()
    each_through: frozenset[str] = frozenset()
    each_of: frozenset[str] = frozenset()
    each_pattern: re.Pattern[str] | None = None
    #: A declaration rule: the pattern of its id's docblock source, whose one named group is the
    #: value, whether that value is resolved through the file's imports and namespace, and whether
    #: the rule fires once per match, with ``index``, in place of on the first match only.
    docblock: re.Pattern[str] | None = None
    docblock_qualified: bool = False
    docblock_each: bool = False
    #: A text rule or a declaration rule's docblock source: the group whose value is a list and the
    #: separator between its items; the rule fires once per item, with ``index``.
    split: tuple[str, re.Pattern[str]] | None = None
    #: A text rule's split: the pattern each item fits, read from the value's start, item and
    #: separator in turn; its named group, if any, is the value each item gives.
    split_pattern: re.Pattern[str] | None = None
    #: A declaration rule with a docblock source, or an annotation rule: the tree node types the
    #: walk from the declaration back to its docblock passes, each with the pattern its text must
    #: fit or ``None``; empty, the docblock is the comment right before.
    docblock_across: tuple[tuple[str, re.Pattern[str] | None], ...] = ()
    body_child: str = ""
    #: A holder rule: the types of its children that are written where it stands, not in its body,
    #: so what they hold belongs to the holder around it.
    outside_body: frozenset[str] = frozenset()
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
    #: ``not_within`` conditions, none of which may. An entry with a field is met by the climb
    #: only through that field.
    within: tuple[frozenset[str | FieldStep], ...] = ()
    not_within: frozenset[str | FieldStep] = frozenset()
    #: A declaration rule: the fields its id reads resolved through the file's imports.
    qualified: tuple[str, ...] = ()
    #: A declaration or reference rule: each child, by field or node type, the pattern its whole
    #: text must match, and its place among the children of that node type, 0 when unnamed.
    name_matches: tuple[tuple[str, re.Pattern[str], int], ...] = ()
    #: A reference rule: its conditions on what the code writes about a child at the match.
    flow_tests: tuple[FlowTest, ...] = ()
    attribute: str = ""
    applies_to: str = ""
    id_argument: str = ""
    #: A declaration rule: ``id_argument`` is read as the full name of the scope its constant names.
    id_qualified: bool = False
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
    #: A map rule: the withhold rules, each as ``<pack>/<rule>``, whose taking out of a node its
    #: walks name gives no ``withheld_walks`` row.
    yields_to: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    """One edge a rule emits. ``parts`` is the list form of the end's source.

    A part is ``("key", path)``, ``("each", path)`` or ``("entry", "")`` for the entry's own key;
    ``from: []`` is the one part ``("file", "")``, a template over what the id may name alone;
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
    #: The composed end's candidate types, in order. ``to_type`` is then the type the end takes
    #: when no rule finds it, set by ``_check_edges`` from ``miss_type``, the end's
    #: ``on_miss_type``, or the nearest parent the types share.
    types: tuple[str, ...] = ()
    miss_type: str = ""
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
    #: A reference rule's argument end: read as the full name of the scope its constant names.
    qualified: bool = False
    #: A reference rule's end: the import table its names resolve through, ``""`` for the default.
    imports_table: str = ""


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
    #: The pack that declared the kind first in load order, which the pin order does not change.
    pack: str = field(default="", compare=False)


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
    #: Whether it copies a value, which no thing named with a withheld word holds.
    copies_value: bool = False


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
class BoundaryGroup:
    """What a boundary group lists beside its own names: ``listed``, the entry of a name itself
    and its id namespace; ``members``, the entry, the id namespace and the separator of each kind
    of member; and ``names_from``, the node types whose found nodes give further names."""

    listed: tuple[BoundaryEntry, str]
    names: frozenset[str]
    members: tuple[tuple[BoundaryEntry, str, str], ...]
    names_from: tuple[str, ...]


class Boundary(dict[str, tuple[BoundaryEntry, ...]]):
    """The boundary listings by node id. Iterating gives the names the groups write; a lookup also
    finds a member, a name that starts with a listed one and its group's separator."""

    def __init__(
        self,
        listed: Mapping[str, tuple[BoundaryEntry, ...]] = {},
        groups: Sequence[BoundaryGroup] = (),
    ) -> None:
        super().__init__(listed)
        self.groups = tuple(groups)
        self._members: dict[str, tuple[BoundaryEntry, ...]] = {}

    def given(self, found: Mapping[str, Mapping[str, Any]]) -> Boundary:
        """This boundary with the names the found nodes of each group's ``names_from`` types
        give."""
        if not any(group.names_from for group in self.groups):
            return self
        by_type: dict[str, set[str]] = {}
        for node_id, node in found.items():
            by_type.setdefault(str(node["type"]), set()).add(node_id.partition("::")[2])
        listed: dict[str, tuple[BoundaryEntry, ...]] = dict(self)
        groups = []
        for group in self.groups:
            names = {name for kind in group.names_from for name in by_type.get(kind, ())}
            entry, space = group.listed
            for name in names - group.names:
                key = f"{space}::{name}"
                rows = {*listed.get(key, ()), entry}
                listed[key] = tuple(sorted(rows, key=lambda e: (e.pack, e.group)))
            groups.append(replace(group, names=group.names | names))
        return Boundary(listed, groups)

    def _inside(self, node_id: str) -> tuple[BoundaryEntry, ...]:
        """The entries of the groups that list a name this id's name is a member of."""
        if node_id not in self._members:
            space, _, name = node_id.partition("::")
            self._members[node_id] = tuple(
                sorted(
                    {
                        entry
                        for group in self.groups
                        for entry, spaced, separator in group.members
                        if spaced == space
                        and any(
                            name[: cut.start()] in group.names
                            for cut in re.finditer(re.escape(separator), name)
                        )
                    },
                    key=lambda e: (e.pack, e.group),
                )
            )
        return self._members[node_id]

    def __contains__(self, node_id: object) -> bool:
        return super().__contains__(node_id) or bool(self._inside(str(node_id)))

    def __missing__(self, node_id: str) -> tuple[BoundaryEntry, ...]:
        if entries := self._inside(node_id):
            return entries
        raise KeyError(node_id)

    def get(self, node_id: str, default: Any = None) -> Any:
        return super().get(node_id) or self._inside(node_id) or default


@dataclass(frozen=True, slots=True)
class RuleSet:
    """Every rule in load order, the table of declared types and the table of edge kinds.

    ``grammars`` holds, for each file type a supported tree rule reads, the grammar of its pack.
    ``values`` holds the project's settings values, which every template may name.
    ``tables`` holds, for each pack, the tables its table steps may name.
    ``boundary`` holds, by node id, each listing of a name by a boundary group of a loaded pack,
    sorted by pack and group. ``attributes`` holds each declared attribute by name, and
    ``edge_attributes`` each declared edge attribute. ``within`` holds, for each pack, its name
    and the name of every pack it depends on, directly or not. ``units`` holds each node type a
    pack file lists under ``units``, once, sorted.
    """

    rules: tuple[Rule, ...]
    types: Mapping[str, TypeInfo]
    edge_kinds: Mapping[str, EdgeKind]
    conflicts: tuple[Problem, ...] = ()
    grammars: Mapping[str, Grammar] = field(default_factory=dict)
    files: Mapping[str, FileInfo] = field(default_factory=dict)
    values: Mapping[str, str] = field(default_factory=dict)
    tables: Mapping[str, Mapping[str, Mapping[str, str]]] = field(default_factory=dict)
    boundary: Boundary = field(default_factory=Boundary)
    attributes: Mapping[str, Attribute] = field(default_factory=dict)
    edge_attributes: Mapping[str, EdgeAttribute] = field(default_factory=dict)
    within: Mapping[str, frozenset[str]] = field(default_factory=dict)
    units: tuple[str, ...] = ()
    #: The ``withheld_words`` of every loaded pack, lower case, sorted.
    withheld_words: tuple[str, ...] = ()


@dataclass(slots=True)
class _Loading:
    """What the rule files of the loaded packs declare, as they are read: the types, edge kinds
    and attributes, the conflicts between them, and each rule with its item, its file and its
    pack's other items."""

    types: dict[str, TypeInfo] = field(default_factory=dict)
    kinds: dict[str, EdgeKind] = field(default_factory=dict)
    attributes: dict[str, Attribute] = field(default_factory=dict)
    edge_attributes: dict[str, EdgeAttribute] = field(default_factory=dict)
    conflicts: list[Problem] = field(default_factory=list)
    declared_at: dict[str, tuple[str, str]] = field(default_factory=dict)
    rules: list[Rule] = field(default_factory=list)
    items: list[Mapping[str, Any]] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    siblings: dict[str, list[Mapping[str, Any]]] = field(default_factory=dict)
    imports: dict[str, list[tuple[str, Mapping[str, Any]]]] = field(default_factory=dict)
    units: set[str] = field(default_factory=set)
    withheld: dict[str, set[str]] = field(default_factory=dict)


def _read_rule_file(
    name: str,
    relative: str,
    document: Mapping[str, Any],
    tables: Mapping[str, Mapping[str, str]],
    loading: _Loading,
) -> None:
    """Read one rule file of the pack ``name`` into ``loading``."""
    conflicts = loading.conflicts
    _read_types(name, document.get("node_types"), loading.types)
    _read_kinds(
        name, relative, document.get("edge_kinds"), loading.kinds, conflicts, loading.declared_at
    )
    _read_attributes(name, relative, document.get("attributes"), loading.attributes, conflicts)
    _read_edge_attributes(
        name, relative, document.get("edge_attributes"), loading.edge_attributes, conflicts
    )
    loading.imports.setdefault(name, []).extend(
        (f"{name}/{relative}", entry) for entry in document.get("imports", [])
    )
    loading.units.update(document.get("units", []))
    if words := document.get("withheld_words"):
        loading.withheld.setdefault(name, set()).update(word.lower() for word in words)
    for item in document.get("rules", []):
        loading.rules.append(_read_rule(name, item, tables))
        loading.items.append(item)
        loading.sources.append(relative)
        loading.siblings.setdefault(name, []).append(item)


def _read_rule_files(
    packs: Sequence[LoadedPack],
    tables: Mapping[str, Mapping[str, Mapping[str, str]]],
    loading: _Loading,
) -> None:
    """Read every rule file of the packs, in load order. Raises ``PackRulesUnreadable`` for one
    that cannot be read as a rule file."""
    for pack in packs:
        name = pack.name.pack
        for relative, document, readable, _ in pack_files(pack):
            if relative == MANIFEST_FILENAME:
                continue
            if not readable or not isinstance(document, Mapping):
                raise PackRulesUnreadable(
                    f"{name}/{relative} cannot be read as a rule file",
                    {"pack": name, "file": relative},
                )
            _read_rule_file(name, relative, document, tables[name], loading)


def _reads_call(rule: Rule) -> bool:
    """Whether the rule reads an argument of a call."""
    return bool(rule.declaration and rule.id_argument) or bool(
        rule.reference and any(spec.key for spec in rule.edges)
    )


def _undeclared_part(rule: Rule, grammars: Mapping[str, Grammar]) -> str | None:
    """The reason the rule cannot run, when its file type's grammar declares no part the rule
    reads; ``None`` when it declares each."""
    filetype = rule.filetype
    if rule.attribute and not grammars[filetype].attribute:
        return f"the grammar for {filetype} declares no identity.attribute block"
    scoped = rule.id_qualified or any(spec.qualified for spec in rule.edges)
    if scoped and not grammars[filetype].constant_names_scope:
        return f"the grammar for {filetype} declares no constant_access.names_scope"
    reads_comment = rule.annotation or rule.docblock is not None
    if reads_comment and not grammars[filetype].comment:
        return (
            f"the grammar for {filetype} declares no identity.comment; a rutter that "
            "depends on a rutter that declares the grammar may declare it in its own identity "
            "block"
        )
    if rule.annotation and grammars[filetype].annotation is None:
        return f"the grammar for {filetype} declares no identity.annotation block"
    if rule.flow_tests and grammars[filetype].flow is None:
        return f"the grammar for {filetype} declares no grammar.flow"
    if _reads_call(rule) and not grammars[filetype].call_arguments:
        return f"the grammar for {filetype} declares no identity.call_arguments"
    return None


def _annotation_name_reason(rule: Rule, grammar: Grammar) -> str | None:
    """The reason the rule's annotation name cannot be read, or ``None``."""
    syntax = grammar.annotation
    separator = grammar.separator if syntax else ""
    named = rule.annotation not in ("", "*")
    if syntax and named and not re.fullmatch(rf"[\w{re.escape(separator)}]+", rule.annotation):
        return (
            f"match.annotation {rule.annotation} is neither '*' nor a name of word "
            f"characters and those of the separator {separator}"
        )
    return None


def _import_names_reason(
    rule: Rule, grammar: Grammar, files: Mapping[str, FileInfo], known: Mapping[str, str]
) -> str | None:
    """The reason the imports the rule reads cannot be read, when a normalize step of one names
    what is no path value or settings value; ``None`` otherwise."""
    paths = {value.name for value in files.get(rule.filetype, FileInfo()).path_values}
    given = paths | set(known)
    unknown: dict[str, set[str]] = {}
    for entry in grammar.imports:
        absent = set(_step_names(entry.normalize)) - given
        if absent:
            unknown.setdefault(entry.source, set()).update(absent)
    if not unknown:
        return None
    return "; ".join(
        f"the imports of {source} have a normalize step naming "
        f"{', '.join(sorted(names))}, which is no path value or settings value"
        for source, names in sorted(unknown.items())
    )


def _imports_table_reason(rule: Rule, grammar: Grammar) -> str | None:
    """The reason the rule cannot run, when an end's ``imports_table`` names a table no imports
    entry of its file type's grammar binds into; ``None`` otherwise."""
    declared = {"", *(entry.table for entry in grammar.imports)}
    unknown = sorted({s.imports_table for s in rule.edges if s.imports_table not in declared})
    if not unknown:
        return None
    return (
        f"an end's imports_table {', '.join(unknown)} names no table an imports entry of the "
        f"grammar for {rule.filetype} binds into with bind.table"
    )


def _grammar_reason(
    rule: Rule,
    grammars: Mapping[str, Grammar],
    files: Mapping[str, FileInfo],
    known: Mapping[str, str],
) -> str | None:
    """The first reason a supported rule cannot run on its file type's grammar, or ``None``."""
    tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
    if tree and (unknown_kinds := _unknown_kinds(rule, grammars)):
        return unknown_kinds
    reason = _undeclared_part(rule, grammars)
    if reason is None and tree:
        reason = _annotation_name_reason(rule, grammars[rule.filetype])
    if reason is None and tree and _reads_imports(rule, grammars[rule.filetype]):
        reason = _import_names_reason(rule, grammars[rule.filetype], files, known)
    if reason is None and tree:
        reason = _imports_table_reason(rule, grammars[rule.filetype])
    return reason


def _load_grammar(
    rule: Rule,
    packs: Sequence[LoadedPack],
    imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]],
    grammars: dict[str, Grammar],
) -> str | None:
    """Load the grammar of a tree rule's file type into ``grammars``, once; the reason, when it
    cannot be loaded."""
    tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
    if not tree or rule.filetype in grammars:
        return None
    try:
        grammars[rule.filetype] = _grammar(rule.filetype, packs, imports)
    except _Unsupported as unsupported:
        return str(unsupported)
    return None


def _check_grammars(
    rules: list[Rule],
    sources: Sequence[str],
    packs: Sequence[LoadedPack],
    imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]],
    files: Mapping[str, FileInfo],
    known: Mapping[str, Mapping[str, str]],
    conflicts: list[Problem],
) -> dict[str, Grammar]:
    """The grammar of each file type a supported tree rule reads. A rule in ``rules`` that its
    grammar cannot serve is replaced by one not supported, with the reason; a field a declaration
    rule names that the grammar lacks is added to ``conflicts``."""
    grammars: dict[str, Grammar] = {}
    for index, rule in enumerate(rules):
        if not rule.supported:
            continue
        reason = _load_grammar(rule, packs, imports, grammars)
        if reason is None and rule.declaration:
            conflicts.extend(_unknown_fields(rule, sources[index], grammars[rule.filetype]))
        if reason is None:
            reason = _grammar_reason(rule, grammars, files, known[rule.pack])
        if reason is not None:
            rules[index] = replace(rule, supported=False, reason=reason)
    return grammars


def _check_docblock_across(rules: Sequence[Rule]) -> list[Rule]:
    """The rules, each one not supported when its ``docblock_across`` lists a node type a
    declaration rule of its file type matches."""
    owners: dict[str, set[str]] = {}
    for rule in rules:
        owners.setdefault(rule.filetype, set()).update(
            {rule.declaration, rule.applies_to, rule.holder} - {""}
        )
    checked = list(rules)
    for index, rule in enumerate(rules):
        passed = sorted({t for t, _ in rule.docblock_across} & owners[rule.filetype])
        if rule.supported and passed:
            why = (
                f"match.docblock_across lists {', '.join(passed)}, a node type a declaration rule "
                f"of {rule.filetype} files matches; the walk back would pass that declaration and "
                "read its docblock"
            )
            checked[index] = replace(rule, supported=False, reason=why)
    return checked


def _require_namespaces(rules: Sequence[Rule], types: Mapping[str, TypeInfo]) -> None:
    """Raise ``PackRulesUnreadable`` for a supported rule that emits a type no loaded pack
    declares with an id namespace."""
    for rule in rules:
        if (
            rule.supported
            and rule.node_type in types
            and namespace_of(types, rule.node_type) is None
        ):
            raise PackRulesUnreadable(
                f"rule {rule.name} of {rule.pack} emits {rule.node_type}, "
                "which no loaded rutter declares with an id_namespace",
                {"pack": rule.pack, "rule": rule.name, "type": rule.node_type},
            )


def load_rules(
    packs: Sequence[LoadedPack],
    values: Mapping[str, str] | None = None,
    origins: Mapping[str, str] | None = None,
) -> RuleSet:
    """Read each pack's rule files, in pack order and then file order, and check the types.

    Raises ``PackRulesUnreadable`` for an unreadable file, a type entry with no string name, a
    type declared twice, an ``own_name`` of another id namespace, and a supported rule that emits a
    type with no id namespace. An edge kind declared twice with different ends is left in
    ``RuleSet.conflicts``, so the run can report it
    beside the other problems of the packs, and so is a name the settings ``values`` and a pack
    both give, a path value template or normalize step naming a value nothing gives, and a
    declaration rule's id naming a name that is no field of its grammar and no value, and so is a
    boundary group whose type, classifying type or ancestry kind the run cannot use. ``origins``
    names the settings file of each settings value. Every pack given has passed its schema.
    """
    values = dict(values or {})
    loading = _Loading()
    types, kinds, conflicts = loading.types, loading.kinds, loading.conflicts
    attributes, edge_attributes = loading.attributes, loading.edge_attributes
    rules, items, sources = loading.rules, loading.items, loading.sources
    siblings, imports = loading.siblings, loading.imports
    tables = _tables(packs, conflicts)
    _read_rule_files(packs, tables, loading)
    _check_own_names(types, kinds)
    _check_places(types, kinds)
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
    conflicts.extend(_grammar_clashes(packs, imports))
    conflicts.extend(_unread_grammar_keys(packs, imports))
    grammars = _check_grammars(rules, sources, packs, imports, files, known, conflicts)
    rules = _check_docblock_across(rules)
    visible = _visible_packs(packs)
    conflicts.extend(_values_not_withheld(attributes, loading.withheld, visible))
    rules = [
        _check_encloses(rule, rules, types, kinds, visible[rule.pack][1:])
        if rule.supported and rule.encloses_for
        else rule
        for rule in rules
    ]
    rules = [_check_within_holders(rule, rules, visible[rule.pack]) for rule in rules]
    rules = [
        _check_yields(rule, rules, visible[rule.pack])
        if rule.supported and rule.yields_to
        else rule
        for rule in rules
    ]
    _require_namespaces(rules, types)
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
        within={pack: frozenset(walk) for pack, walk in visible.items()},
        units=tuple(sorted(loading.units)),
        withheld_words=tuple(sorted(set().union(*loading.withheld.values()))),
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


def _gather_rows(
    pack: LoadedPack,
    walks: dict[str, list[str]],
    declared: dict[str, dict[str, Mapping[str, str]]],
    added: dict[tuple[str, str], dict[str, list[tuple[str, str]]]],
) -> list[Problem]:
    """Record the rows ``pack`` adds to ``added``, by owner and table, and return the problem of
    each row group naming a pack it does not depend on or a table that pack does not declare."""
    problems: list[Problem] = []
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
    return problems


def _grow_tables(
    declared: dict[str, dict[str, Mapping[str, str]]],
    added: dict[tuple[str, str], dict[str, list[tuple[str, str]]]],
) -> list[Problem]:
    """Put the ``added`` rows into the tables in ``declared``, and return the problem of each key
    given a value other than the owner's or, without one, the first adding pack's."""
    problems: list[Problem] = []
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
        problems.extend(_gather_rows(pack, walks, declared, added))
    problems.extend(_grow_tables(declared, added))
    return problems


def _check_within_holders(rule: Rule, rules: Sequence[Rule], visible: Sequence[str]) -> Rule:
    """The rule, marked not executed when two of its ``within`` conditions name only holder types,
    the types a holder rule of a pack it sees fires on, and share none: the climb from a match
    reads one holder, its nearest."""
    if not rule.supported or len(rule.within) < 2:
        return rule
    holders = {
        other.declaration
        for other in rules
        if other.supported
        and other.body_child
        and other.node_type
        and other.filetype == rule.filetype
        and other.pack in visible
    }
    named = [kinds for kinds in rule.within if kinds and kinds <= holders]
    for at, first in enumerate(named):
        second = next((kinds for kinds in named[at + 1 :] if not first & kinds), None)
        if second is not None:
            one, other = (", ".join(sorted(map(str, kinds))) for kinds in (first, second))
            reason = (
                f"the within conditions name only holder types, {one} and {other}, with none in "
                "common, and the climb from a match stops at its nearest holder, so no match "
                "passes both"
            )
            return replace(rule, supported=False, reason=reason)
    return rule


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


def _boundary_group_reasons(
    pack: str,
    walk: list[str],
    spec: Mapping[str, Any],
    kind: str,
    namespace: str | None,
    types: Mapping[str, TypeInfo],
    kinds: Mapping[str, EdgeKind],
) -> list[str]:
    """What one boundary group names that ``pack`` cannot see or no loaded pack declares; empty
    when the group is whole."""
    reasons: list[str] = []
    if kind not in types or types[kind].pack not in walk or namespace is None:
        reasons.append(
            f"the type {kind}, which neither {pack} nor a rutter it depends on declares "
            "with an id_namespace"
        )
    else:
        reasons.extend(
            f"the names value {value} for {name}, which neither {pack} nor a rutter it "
            "depends on declares"
            for name, value in spec["names"].items()
            if value is not None and (value not in types or types[value].pack not in walk)
        )
    reasons.extend(
        f"the ancestry kind {edge}, which no loaded rutter declares"
        for edge in spec["ancestry"]
        if edge not in kinds
    )
    for key, others in (
        ("members", [member["type"] for member in spec.get("members", ())]),
        ("names_from", spec.get("names_from", ())),
    ):
        reasons.extend(
            f"the {key} type {other}, which neither {pack} nor a rutter it depends on declares "
            "with an id_namespace"
            for other in others
            if other not in types
            or types[other].pack not in walk
            or namespace_of(types, other) is None
        )
    return reasons


def _boundary_entries(
    packs: Sequence[LoadedPack],
    types: Mapping[str, TypeInfo],
    kinds: Mapping[str, EdgeKind],
    conflicts: list[Problem],
) -> Boundary:
    """Each listing of a name by a group a loaded pack declares, by node id, sorted by pack and
    group; an id several groups list keeps each listing.

    A group whose type no pack the declaring pack sees declares with an id namespace, whose names
    value no such pack declares, or whose ancestry names a kind no pack declares is left out, with
    a problem in ``conflicts``.
    """
    declared = _boundary(packs)
    found: dict[str, list[BoundaryEntry]] = {}
    groups: list[BoundaryGroup] = []
    for pack, walk in _visible_packs(packs).items():
        for group, spec in declared[pack].items():
            kind = str(spec["type"])
            namespace = namespace_of(types, kind)
            reasons = _boundary_group_reasons(pack, walk, spec, kind, namespace, types, kinds)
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
            ancestry = tuple(spec["ancestry"])
            groups.append(
                BoundaryGroup(
                    (BoundaryEntry(pack, str(group), kind, None, ancestry), str(namespace)),
                    frozenset(str(name) for name in spec["names"]),
                    tuple(
                        (
                            BoundaryEntry(pack, str(group), str(m["type"]), None, ancestry),
                            str(namespace_of(types, m["type"])),
                            str(m["separator"]),
                        )
                        for m in spec.get("members", ())
                    ),
                    tuple(spec.get("names_from", ())),
                )
            )
            for name, value in spec["names"].items():
                found.setdefault(f"{namespace}::{name}", []).append(
                    BoundaryEntry(pack, str(group), kind, value, ancestry)
                )
    return Boundary(
        {
            node: tuple(sorted(entries, key=lambda e: (e.pack, e.group)))
            for node, entries in found.items()
        },
        [group for group in groups if group.members or group.names_from],
    )


def _file_type(pack: LoadedPack, name: str, spec: Any, packs: Sequence[LoadedPack]) -> FileInfo:
    """One pack's declaration of a file type: its path values, sections, resolution steps and
    spans, the separator left empty. Raises ``PackRulesUnreadable`` as ``_file_info`` does."""
    try:
        values = tuple(
            _read_value(str(key), value, path=True)
            for key, value in spec.get("path_values", {}).items()
        )
        sections = tuple(
            Section(
                str(s["name"]),
                _regex(s["open"]),
                _closing(s["close"], s["open"]),
                (_regex(s["code"]["open"]), *_balance(s["code"]["balance"])) if "code" in s else (),
            )
            for s in spec.get("sections", [])
        )
        steps = _read_steps(spec.get("resolve", []))
        spans = tuple(
            (pack.name.pack, str(s["name"]), _regex(s["open"]), *_balance(s["balance"]))
            for s in spec.get("spans", [])
        )
        blank = frozenset(str(s["name"]) for s in spec.get("sections", []) if s.get("blank"))
        for value in values:
            _flat_folder(value, packs)
    except _Unsupported as reason:
        raise PackRulesUnreadable(
            f"{pack.name.pack}/{MANIFEST_FILENAME}: the file type {name}: {reason}",
            {"pack": pack.name.pack, "file": MANIFEST_FILENAME, "name": str(name)},
        ) from reason
    return FileInfo(values, sections, steps, "", spans, blank)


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
            own = _file_type(pack, name, spec, packs)
            known = found.get(name, FileInfo())
            found[name] = FileInfo(
                known.path_values + own.path_values,
                known.sections + own.sections,
                known.resolve or own.resolve,
                known.separator if known.resolve else str(spec.get("separator", "")),
                known.spans + own.spans,
                known.blank | own.blank,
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
        raise _Unsupported("a balance is not two different tokens")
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


def _declaration_names(rule: Rule, known: set[str]) -> Rule:
    """The declaration rule, marked not executed when its id pattern, docblock source or each
    pattern clashes with a known name or names an unknown one, or given the fields its id names."""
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
    # A group named as a path or settings value would hide that value from the templates.
    for group in sorted(set(_groups(rule.docblock)) & known):
        reason = (
            f"a group of the docblock source is named {group}, which a path value or settings "
            "value gives"
        )
        return replace(rule, supported=False, reason=reason)
    for group in sorted(set(rule.each_pattern.groupindex if rule.each_pattern else ()) & known):
        return replace(rule, supported=False, reason=_each_taken(group))
    named = {*PLACEHOLDER.findall(rule.id_template), rule.id_source} - {""}
    named = named - _TREE_FILLED - known - captures - set(_groups(rule.docblock))
    named -= {FIRE_LINE, FIRE_COLUMN}
    named -= {FIRE_INDEX} if rule.docblock_each or rule.split else set()
    named -= {FIRE_INDEX, *rule.each_pattern.groupindex} if rule.each_pattern else set()
    if set(rule.qualified) - named:
        lacking = ", ".join(sorted(set(rule.qualified) - named))
        reason = f"the id source qualified names {lacking}, which is no field of the match"
        return replace(rule, supported=False, reason=reason)
    return replace(rule, fields=tuple(sorted(named)))


def _value_order_reason(rule: Rule, known: set[str]) -> str | None:
    """The reason a value's template names a value defined after it, or None; ``known`` gains the
    match's names and each value's name in turn."""
    if rule.text is not None:
        known |= {"file_stem", *rule.text.groupindex, *([FIRE_INDEX] if rule.split else [])}
        known |= set(rule.split_pattern.groupindex) if rule.split_pattern else set()
    else:
        known |= {"file_stem", *(("key",) if rule.each is not None else ())}
    for value in rule.values:
        later = set(PLACEHOLDER.findall(value.template or "")) - known
        if later:
            missing = ", ".join(sorted(later))
            return (
                f"the value {value.name} names {missing}, which is no capture, path value, "
                "settings value or value defined before it"
            )
        known.add(value.name)
    return None


def _template_reason(rule: Rule, known: set[str]) -> str | None:
    """The reason a template names a name the rule does not have, or None."""
    templates = [rule.id_template, *(v.template or "" for v in rule.values)]
    if rule.text is not None:
        templates += [t for _, t in rule.templates] + [e.template or "" for e in rule.edges]
        templates += [t for e in rule.edges for _, t in e.attributes]
        templates += [t for binding in rule.bindings for t in binding]
    names = {name for template in templates for name in PLACEHOLDER.findall(template)}
    names -= {"value"} if rule.id_key else set()
    for edge in rule.edges if rule.text is None else ():
        names |= set(PLACEHOLDER.findall(edge.template or "")) - _end_names(edge)
    if names - known:
        missing = ", ".join(sorted(names - known))
        return (
            f"a template names {missing}, which is "
            "no capture, value, path value or settings value the rule has"
        )
    return None


def _prefix_reason(
    rule: Rule, info: FileInfo, values: Mapping[str, str], known: set[str]
) -> str | None:
    """The reason a text rule's prefix_with step names a name the rule does not have, or None."""
    if rule.text is None:
        return None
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
        return (
            f"a prefix_with step names {', '.join(sorted(named))}, which is "
            "no capture, value, path value or settings value the rule has"
        )
    return None


def _section_reason(rule: Rule, info: FileInfo) -> str | None:
    """The reason the match reads a section, or a value names a span capture, its file type does
    not declare, or None."""
    sections = {section.name for section in info.sections}
    if set(rule.reads_sections) - sections:
        missing = ", ".join(sorted(set(rule.reads_sections) - sections))
        return f"match.reads_sections names {missing}, which its file type does not declare"
    captured = {
        (name, group) for _, name, opening, _, _ in info.spans for group in opening.groupindex
    }
    for value in rule.values:
        if value.enclosing is not None and value.enclosing not in captured:
            span, capture = value.enclosing
            return (
                f"the value {value.name} names the capture {capture} of the span {span}, which "
                "its file type does not declare"
            )
    return None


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
        return _declaration_names(rule, known)
    if rule.supported and rule.matches_type:
        return _check_map_names(rule, values)
    if not rule.supported or tree:
        return rule
    known.add(FIRE_LINE)
    found = (
        _value_order_reason(rule, known)
        or _template_reason(rule, known)
        or _prefix_reason(rule, info, values, known)
        or _section_reason(rule, info)
    )
    return replace(rule, supported=False, reason=found) if found else rule


def _map_step_taken(name: str, value: Any, inside: str, tabled: set[str]) -> str | None:
    """The reason an id_matches or edge_attribute step captures a name an in_table step before it
    gives, or None."""
    taken: set[str] = set()
    if name == "id_matches":
        taken = set(value[1].groupindex)
    elif name == "edge_attribute":
        taken = {value}
    if taken & tabled:
        shown = value[0] if name == "id_matches" else value
        return (
            f"the follow step {name} {shown}{inside} captures "
            f"{', '.join(sorted(taken & tabled))}, which an in_table step before it "
            "gives from a table"
        )
    return None


def _map_step_in_table(value: Any, inside: str, known: set[str], tabled: set[str]) -> str | None:
    """The reason an in_table step names a capture nothing before it made or gives one already
    made, or None, its given capture then added to ``known`` and ``tabled``."""
    if value[0] not in known:
        return (
            f"the follow step in_table{inside} names the capture {value[0]}, "
            "which no id_matches captures before it"
        )
    if value[1] in known:
        return (
            f"the follow step in_table{inside} gives the capture {value[1]}, "
            "which a step before it already captures"
        )
    if value[1]:
        known.add(value[1])
        tabled.add(value[1])
    return None


def _map_step_prefixes(value: Any, inside: str, known: set[str]) -> str | None:
    """The reason a prefixes step gives a capture already made or names one nothing before it
    made, or None, its given captures then added to ``known``."""
    of, _, under, template, _, _, left, _ = value
    gives = [under, *([left] if left else [])]
    taken_twice = [n for i, n in enumerate(gives) if n in known or n in gives[:i]]
    if taken_twice:
        return (
            f"the follow step prefixes {of}{inside} gives the capture "
            f"{taken_twice[0]}, which a step before it already captures"
        )
    lacking = ", ".join(
        sorted(
            (set(PLACEHOLDER.findall(of)) - known)
            | (set(PLACEHOLDER.findall(template)) - known - set(gives))
        )
    )
    if lacking:
        return (
            f"the follow step prefixes {of}{inside} names {lacking}, "
            "which no id_matches captures before it"
        )
    known.update(gives)
    return None


def _map_step_reason(
    name: str, value: Any, inside: str, known: set[str], tabled: set[str]
) -> str | None:
    """The reason one follow step names a capture nothing before it made, or captures a name an
    in_table step before it gives, or None, its captures then added to ``known``."""
    reason = _map_step_taken(name, value, inside, tabled)
    if reason is not None:
        return reason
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
    elif name == "in_table":
        return _map_step_in_table(value, inside, known, tabled)
    elif name == "prefixes":
        return _map_step_prefixes(value, inside, known)
    elif name == "first_ancestor":
        # Each until chain's captures stay inside it.
        chains = (
            _walk_map_steps(chain, " inside until", set(known), set(tabled)) for chain in value[2]
        )
        return next(filter(None, chains), None)
    elif name in ("try", "not"):
        # A not's captures stay inside it.
        inner = (known, tabled) if name == "try" else (set(known), set(tabled))
        return _walk_map_steps(value, f" inside {name}", *inner)
    elif name == "node" and set(PLACEHOLDER.findall(value)) - known:
        lacking = ", ".join(sorted(set(PLACEHOLDER.findall(value)) - known))
        return (
            f"the follow step node {value}{inside} names {lacking}, "
            "which no id_matches captures before it"
        )
    return None


def _walk_map_steps(
    steps: Sequence[tuple[str, Any]], inside: str, known: set[str], tabled: set[str]
) -> str | None:
    """The reason the first node or id_matches step names a capture nothing before it made, or
    a step captures a name an in_table step before it gives, or None; a ``try`` is walked in
    place, its captures known to the steps after it. ``tabled`` holds the names in ``known``
    an in_table step gave."""
    for name, value in steps:
        reason = _map_step_reason(name, value, inside, known, tabled)
        if reason is not None:
            return reason
    return None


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

    unless = [
        (chain, _walk_map_steps(chain, " inside unless", set(known), set()))
        for chain in rule.unless
    ]
    tabled: set[str] = set()
    followed = _walk_map_steps(rule.follow, "", known, tabled)
    hint = "; a chain that names a capture of follow goes in unless_matched"
    reasons: list[str | None] = [
        reason + (hint if _walk_map_steps(chain, "", set(known), set(tabled)) is None else "")
        for chain, reason in unless
        if reason
    ]
    reasons.append(followed)
    reasons += [
        _walk_map_steps(chain, " inside unless_matched", set(known), set(tabled))
        for chain in rule.unless_matched
    ]
    reason = next(filter(None, reasons), None)
    if reason:
        return replace(rule, supported=False, reason=reason)
    templates = [rule.id_template, *(edge.template or "" for edge in rule.edges)]
    templates += [t for edge in rule.edges for _, t in edge.attributes]
    templates += [t for _, t, _ in rule.writes]
    missing = sorted({name for t in templates for name in PLACEHOLDER.findall(t)} - known)
    if FIRE_LINE in missing:
        reason = (
            "a template names line, which a map rule does not give: its fire makes a record at "
            "each location of the node it matched, not at one line"
        )
        return replace(rule, supported=False, reason=reason)
    if FIRE_COLUMN in missing:
        reason = (
            "a template names column, which a map rule does not give: only a declaration rule's "
            "id template names it"
        )
        return replace(rule, supported=False, reason=reason)
    if missing:
        reason = f"a template names {', '.join(missing)}, which no id_matches of the rule captures"
        return replace(rule, supported=False, reason=reason)
    return rule


def _unknown_fields(rule: Rule, source: str, grammar: Grammar) -> list[Problem]:
    """A problem for each name the declaration rule's id reads as a node field that is no field of
    the grammar, naming the rule, the template and the name. A grammar that cannot be imported
    is left to the grammar check."""
    try:
        language = _parser(grammar.name.module, grammar.name.functions).language
    except Exception:  # noqa: BLE001 - any failure of a grammar's import, reported elsewhere
        language = None
    if language is None:
        return []
    head = f"{rule.pack}/{source}: the rule {rule.name} has the id template {rule.id_template}"
    found = [
        (name, f"no field of the {grammar.name.language} grammar, path value or settings value")
        if language.field_id_for_name(name) is None
        else (
            name,
            f"a field {rule.declaration} does not have in the {grammar.name.language} grammar",
        )
        for name in rule.fields
        if language.field_id_for_name(name) is None
        or _field_impossible(grammar.name, rule.declaration, name)
    ]
    return [
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{head}, which names {name}, {what}",
            {"pack": rule.pack, "file": source, "rule": rule.name, "name": name},
        )
        for name, what in found
    ]


_TYPE, _EITHER, _FIELD = "node type", "field or node type", "field"


def _undefined_names(language: Any, names: Iterable[str], what: str) -> tuple[set[str], set[str]]:
    """The names ``language`` defines as no ``what``, split into those that name nothing and
    those that name only a supertype."""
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
    return unknown, supertypes


def _undefined(grammar: GrammarName, keys: Iterable[tuple[str, Iterable[str], str]]) -> list[str]:
    """For each key, given with the names it holds and what it reads them as, ``node type``,
    ``field`` or ``field or node type``, the sentences naming those the grammar
    defines as no such thing. A supertype counts as no node type, since no node has it as its own
    type. Empty when the grammar cannot be imported: the grammar check reports that."""
    try:
        language = _parser(grammar.module, grammar.functions).language
    except Exception:  # noqa: BLE001 - any failure of a grammar's import, reported elsewhere
        return []
    if language is None:
        return []
    found = []
    for key, names, what in keys:
        unknown, supertypes = _undefined_names(language, names, what)
        head = f"{key} names {{}}, no {what} of the {grammar.language} grammar"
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
    whole = rule.reference and rule.name_child == ITSELF
    named_child = rule.each_child not in ("", ITSELF)
    children = [*rule.name_path, *([rule.name_child, rule.member_child] if rule.reference else [])]
    children = children[1:] if whole else children
    # A string name_child of a declaration rule is read as a field only.
    field = [rule.name_child] if rule.declaration and rule.name_child else []
    plain = [child for child, _, nth in rule.name_matches if not nth and child != rule.name_child]
    ancestry = (("within", set().union(*rule.within)), ("not_within", rule.not_within))
    # Each entry's node type with its with test.
    with_tests = [
        (key, [(t[0], t[3]) for t in kinds if not isinstance(t, str) and t[3] is not None])
        for key, kinds in ancestry
    ]
    keys = [
        ("match.declaration", [rule.declaration] if rule.declaration else [], _TYPE),
        ("match.reference", [rule.reference] if rule.reference else [], _TYPE),
        ("match.holder", [rule.holder] if rule.holder else [], _TYPE),
        (_NAME_CHILD, [child for child in children if child], _EITHER),
        (_NAME_CHILD, field, _FIELD),
        # A field here names no node type, so the holder's body ends no walk: used on purpose.
        ("match.body_child", [rule.body_child] if rule.body_child else [], _EITHER),
        ("match.outside_body", sorted(rule.outside_body), _TYPE),
        ("has_child", rule.has_child, _TYPE),
        ("applies_to", [rule.applies_to] if rule.applies_to else [], _TYPE),
        ("match.docblock_across", sorted({t for t, _ in rule.docblock_across}), _TYPE),
        *((test.key, [test.child], _EITHER) for test in rule.flow_tests),
        *((test.key, sorted(test.types), _TYPE) for test in rule.flow_tests),
        ("name_matches", [child for child, _, nth in rule.name_matches if nth], _TYPE),
        ("name_matches", plain, _EITHER),
        ("match.each.of", sorted(rule.each_of), _TYPE),
        ("match.each.through", sorted(rule.each_through), _TYPE),
        (_EACH_CHILD, list(rule.each_path), _EITHER),
        (_EACH_CHILD, [rule.each_child] if named_child else [], _FIELD),
        *(
            (key, sorted(t if isinstance(t, str) else t[0] for t in kinds), _TYPE)
            for key, kinds in ancestry
        ),
        *(
            (key, sorted({t[1] for t in kinds if not isinstance(t, str)}), _FIELD)
            for key, kinds in ancestry
        ),
        *((key, sorted({t[1] for _, t in tests if t[1]}), _TYPE) for key, tests in with_tests),
        *((key, sorted({t[0] for _, t in tests}), _FIELD) for key, tests in with_tests),
    ]
    named = grammars[rule.filetype].name
    language = named.language
    placed = [
        *((_NAME_CHILD, rule.declaration, name) for name in field),
        *(
            [(_EACH_CHILD, rule.declaration or rule.reference, rule.each_child)]
            if named_child
            else []
        ),
        *(
            (key, kind, name)
            for (key, kinds), (_, tests) in zip(ancestry, with_tests, strict=True)
            for kind, name in sorted(
                {(t[0], t[1]) for t in kinds if not isinstance(t, str)}
                | {(kind, t[0]) for kind, t in tests}
            )
        ),
    ]
    return "; ".join(
        [
            *_undefined(named, keys),
            *(
                f"{key} names the field {name}, which {kind} does not have in the {language} "
                "grammar"
                for key, kind, name in placed
                if _field_impossible(named, kind, name)
            ),
            *(
                f"{key} names {{{name}}} in a with text, which no name_matches pattern of the rule "
                "captures"
                for key, tests in with_tests
                for name in sorted(
                    {n for _, t in tests if isinstance(t[2], str) for n in value_names(t[2])}
                    - {g for _, pattern, _ in rule.name_matches for g in pattern.groupindex}
                )
            ),
            *(
                f"{key} names the kind {t[1]}, which the field {t[0]} of {kind} cannot hold in "
                f"the {language} grammar"
                for key, tests in with_tests
                for kind, t in sorted({(kind, t[:2]) for kind, t in tests})
                if t[1]
                and not _field_impossible(named, kind, t[0])
                and _kind_impossible(named, kind, t[0], t[1])
            ),
        ]
    )


@cache
def _field_impossible(
    grammar: GrammarName, node_type: str, field_name: str, child: str = "_"
) -> bool:
    """Whether the grammar rules out a child in that field under a node of that type, a child of
    the query form ``child``: it refuses the query for that pattern as impossible. ``False`` when
    the query fails for any other reason, such as a name the grammar lacks, which the grammar-wide
    check reports."""
    try:
        language = _parser(grammar.module, grammar.functions).language
        if language is not None:
            Query(language, f"({node_type} {field_name}: {child})")
    except QueryError as error:
        return str(error).startswith("Impossible pattern")
    except Exception:  # noqa: BLE001 - a grammar or query API this check cannot read
        return False
    return False


def _kind_impossible(grammar: GrammarName, node_type: str, field_name: str, kind: str) -> bool:
    """Whether the grammar rules out a child of that kind in that field under a node of that type:
    each form the kind has in the grammar, named or anonymous, is impossible there. ``False`` for
    a kind the grammar lacks, which the grammar-wide check reports."""
    try:
        language = _parser(grammar.module, grammar.functions).language
    except Exception:  # noqa: BLE001 - any failure of a grammar's import, reported elsewhere
        return False
    if language is None:
        return False
    quoted = kind.replace("\\", "\\\\").replace('"', '\\"')
    forms = [
        *([f"({kind})"] if language.id_for_node_kind(kind, True) is not None else []),
        *([f'"{quoted}"'] if language.id_for_node_kind(kind, False) is not None else []),
    ]
    return bool(forms) and all(
        _field_impossible(grammar, node_type, field_name, form) for form in forms
    )


def _unknown_grammar_kinds(
    packs: Sequence[LoadedPack], imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]]
) -> list[Problem]:
    """A problem for each key of a pack's grammar and identity blocks, and of the imports entries
    of its files, that names a tree node type or a field the grammar the pack pins does not
    define."""
    problems: list[Problem] = []
    file_types = FileTypes.build(packs, {}).types
    for pack in packs:
        document = pack.manifest.document
        grammar, identity = document.get("grammar"), document.get("identity")
        if not isinstance(grammar, Mapping):
            continue
        identity = identity if isinstance(identity, Mapping) else {}
        # A field is read on the node types of the identity block the file type's packs combine.
        owned = [k for k in file_types if k.pack == pack.name.pack and k.reader == "tree"]
        tree = sorted(name for kind in owned for name in kind.names)
        whole = _grammar_blocks(tree[0], packs, [])[2] if tree else identity
        access, declared = grammar.get("constant_access"), grammar.get("constant_declaration")
        attribute = identity.get("attribute")
        blocks = [
            ("grammar.constant_access", access, ("node", "scope", "name")),
            ("grammar.constant_declaration", declared, ("node", "name", "value")),
            (_NAMESPACE, identity.get("namespace"), ("declaration",)),
            (_ATTRIBUTE, attribute, ("node", "list", "argument", "literals")),
            (_ATTRIBUTE, attribute, ("literal_content",)),
            ("identity", identity, ("written_names", "comment", "call_argument", "call_literals")),
            ("identity", identity, ("call_literal_content", "call_literal_delimiters")),
        ]
        keys = [
            (f"{prefix}.{key}", _names(block, key), _TYPE)
            for prefix, block, found in blocks
            for key in found
        ]
        if isinstance(flow := grammar.get("flow"), Mapping):
            types, named_fields, either = flow_names(flow)
            keys.append(("grammar.flow", types, _TYPE))
            keys.append(("grammar.flow", named_fields, _FIELD))
            keys.append(("grammar.flow", either, _EITHER))
        # A call's arguments are its child in that field, else of that node type.
        keys.append(("identity.call_arguments", _names(identity, "call_arguments"), _EITHER))
        fields = [
            (_NAMESPACE, identity.get("namespace"), "name_child"),
            (_ATTRIBUTE, attribute, "arguments"),
            (_ATTRIBUTE, attribute, "argument_name"),
            ("identity", identity, "call_argument_name"),
        ]
        keys += [(f"{prefix}.{key}", _names(block, key), _FIELD) for prefix, block, key in fields]
        named = GrammarName.of(grammar)
        # Each field read on a node type the block names; a key with no such type is left out.
        typed = [
            (_NAMESPACE, "namespace", "name_child", "declaration"),
            (_ATTRIBUTE, "attribute", "arguments", "node"),
            (_ATTRIBUTE, "attribute", "argument_name", "argument"),
            ("identity", "", "call_argument_name", "call_argument"),
        ]
        ruled_out = [
            f"{prefix}.{key} names the field {name}, which {' or '.join(types)} does not have in "
            f"the {named.language} grammar"
            for prefix, inner, key, on in typed
            for types in [_names(whole.get(inner) if inner else whole, on)]
            for name in _names(identity.get(inner) if inner else identity, key)
            if types and all(_field_impossible(named, kind, name) for kind in types)
        ]
        problems.extend(
            Problem(
                ExitCode.RULE_NOT_EXECUTABLE,
                f"{pack.name.pack}/{MANIFEST_FILENAME}: {reason}",
                {"pack": pack.name.pack, "file": MANIFEST_FILENAME},
            )
            for reason in [*_undefined(named, keys), *ruled_out]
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
                for reason in _undefined(named, found)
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


def _template_problems(
    where: str,
    kind: str,
    value: Any,
    detail: dict[str, str],
    visible: set[str],
    settings: set[str],
) -> list[Problem]:
    """The problems of a path value's template and normalize steps: each name the template names
    that is no capture and no settings value, or both, and each name a step names that is no
    settings value."""
    problems: list[Problem] = []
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
    return problems


def _no_folder_name(folder: str) -> bool:
    """Whether a settings value cannot be the name of a folder."""
    return folder in ("", ".", "..") or any(
        c in "/\\" or c.isspace() or not c.isprintable() for c in folder
    )


def _root_problems(
    pack: str,
    where: str,
    kind: str,
    root: Any,
    detail: dict[str, str],
    visible: set[str],
    values: Mapping[str, str],
    named_roots: set[str],
    setting: Callable[[str], str],
) -> list[Problem]:
    """The problem of a path value's ``root_name`` that is no settings value, or of the given
    settings value it names that is no folder name, once per pack; adds that name to
    ``named_roots``."""
    if root is not None and root not in visible:
        message = f"{where}type {kind} has the root_name {root}, no settings value"
        return [Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail)]
    if root is not None and root in values and root not in named_roots:
        named_roots.add(root)
        folder = values[root]
        if _no_folder_name(folder):
            message = (
                f"{setting(root)}, which {pack}/{MANIFEST_FILENAME} reads "
                f"as the name of the project folder, is {folder!r}, which is no "
                "folder name"
            )
            return [Problem(ExitCode.PACK_RULES_UNREADABLE, message, {"name": root})]
    return []


def _kind_collisions(
    pack: str,
    kind: str,
    spec: object,
    tree_filled: set[str],
    settings: set[str],
    values: Mapping[str, str],
    visible: set[str],
    named_roots: set[str],
    setting: Callable[[str], str],
) -> list[Problem]:
    """The problems of the path values a pack's manifest declares on one file type."""
    problems: list[Problem] = []
    path_values = spec.get("path_values", {}) if isinstance(spec, Mapping) else {}
    tree = isinstance(spec, Mapping) and spec.get("reader") == "tree"
    for name, value in path_values.items():
        if name in (tree_filled if tree else {"file_stem", "key", FIRE_LINE}):
            problems.append(_collision(pack, MANIFEST_FILENAME, name, kind))
        where = f"{pack}/{MANIFEST_FILENAME}: the path value {name} of the file "
        detail = {"pack": pack, "file": MANIFEST_FILENAME, "name": name}
        if name in settings:
            message = f"{where}type {kind} has the name of {setting(name)}"
            problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
        problems.extend(_template_problems(where, kind, value, detail, visible, settings))
        problems.extend(
            _root_problems(
                pack,
                where,
                kind,
                value.get("root_name"),
                detail,
                visible,
                values,
                named_roots,
                setting,
            )
        )
    return problems


def _pack_collisions(
    pack: LoadedPack,
    tree_filled: set[str],
    settings: set[str],
    values: Mapping[str, str],
    known: Mapping[str, Mapping[str, str]],
    setting: Callable[[str], str],
) -> list[Problem]:
    """The problems of the path values a pack's manifest declares on its file types."""
    problems: list[Problem] = []
    named_roots: set[str] = set()
    files_block = pack.manifest.document.get("files")
    declared = files_block.get("types") if isinstance(files_block, Mapping) else None
    for kind, spec in declared.items() if isinstance(declared, Mapping) else ():
        visible = set(known[pack.name.pack])
        problems.extend(
            _kind_collisions(
                pack.name.pack,
                kind,
                spec,
                tree_filled,
                settings,
                values,
                visible,
                named_roots,
                setting,
            )
        )
    return problems


def _rule_collisions(
    rule: Rule,
    source: str,
    files: Mapping[str, FileInfo],
    settings: set[str],
    setting: Callable[[str], str],
) -> list[Problem]:
    """The problems of the names a rule captures or names that the engine, a path value or a
    settings value fills already."""
    problems: list[Problem] = []
    names = {value.name for value in files.get(rule.filetype, FileInfo()).path_values}
    given = {*(rule.text.groupindex if rule.text is not None else ())}
    given |= set(rule.split_pattern.groupindex) if rule.split_pattern else set()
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
    data = rule.text is None and not rule.matches_type
    tree = rule.declaration or rule.attribute or rule.annotation or rule.reference
    own = {value.name for value in rule.values}
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{rule.pack}/{source}: the rule {rule.name} names "
            + (
                f"the value {name}"
                if name in own
                else f"the path value {name}"
                if name in names
                else setting(name)
            )
            + f", which the end of its edge {edge.kind} also fills from the file",
            {"pack": rule.pack, "file": source, "name": name},
        )
        for edge in (rule.edges if data and not tree else ())
        for name in sorted(_end_names(edge) & (own | names | settings))
    )
    return problems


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
    """Each path value name that the engine fills already (``line`` among them, and on a tree file
    type also the names it fills for a declaration rule), that a rule on its file type captures or
    names as a value, or that a settings value gives or a pack declares; each such settings value
    name the engine fills, or a rule captures or names as a value; each path value template
    naming a name that is no capture of its pattern and no settings value, or both; each
    path value normalize step or ``root_name`` naming a name that is no settings value; and each
    given settings value a ``root_name`` names that is no folder name: a problem naming the pack,
    the file and the names, and the settings file of a settings value. A template or a normalize
    step may rely only on a value ``known`` holds for its pack: one the pack or a pack it depends
    on declares, or the settings give."""
    problems: list[Problem] = []
    tree_filled = {"file_stem", "key", FIRE_LINE, *_TREE_FILLED}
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
        problems.extend(_pack_collisions(pack, tree_filled, settings, values, known, setting))
    for rule, source in zip(rules, sources, strict=True):
        problems.extend(_rule_collisions(rule, source, files, settings, setting))
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{setting(name)} has a name the engine fills",
            {"name": name},
        )
        for name in sorted(settings & tree_filled)
    )
    return problems


def part_name(mode: str, path: str) -> str:
    """The name a source of a data rule's edge end fills from the file: ``key`` for an each or
    entry part, the last segment of a key path, and none, ``""``, for ``from: []``."""
    if mode in ("each", "entry"):
        return "key"
    return "" if mode == "file" else path.rsplit(".", 1)[-1]


def _end_names(edge: EdgeSpec) -> set[str]:
    """The names a data rule's edge end fills from the file: its sources' and its pattern's."""
    names = {part_name(mode, path) for mode, path in edge.parts or (("key", edge.key),)}
    return (names | set(edge.pattern.groupindex if edge.pattern else ())) - {""}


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
    reason = f"match.ending names {', '.join(unclaimed)}, which no rutter claims; the claimed "
    return replace(rule, supported=False, reason=reason + f"endings are {', '.join(claimed)}")


#: The list keys whose order makes one value, compared whole as a single value is.
_WHOLE_LISTS = frozenset({"identity.qualified_name.parts"})

#: The mappings of which only one form is read, each form the keys that give it.
_ALTERNATIVES = {_NAMESPACE: (("path_value",), ("declaration", "name_child"))}

#: The keys the engine reads with a default when the first pack that holds their mapping leaves
#: them out: the default, and how a message names it. A later pack may set only that value.
_DEFAULTS: Mapping[str, tuple[object, str]] = {
    "identity.call_argument": ("", "none"),
    "identity.call_argument_name": ("", "none"),
    "identity.attribute.argument": ("", "none"),
    "identity.attribute.argument_name": ("", "none"),
    "identity.resolve": (["as_written"], "as_written"),
}

#: The keys of the grammar block that pin the grammar; the others describe it.
_PIN = (
    "provider",
    "provider_version",
    "language",
    "grammar_version",
    "distribution",
    "module",
    "function",
)

#: A key two blocks set to different values: its path, the first file and its value, the second
#: file and its value.
Clash = tuple[str, str, object, str, object]


def _combined_value(
    into: dict[str, Any],
    key: str,
    value: object,
    where: str,
    pack: str,
    at: str,
    setters: dict[str, str],
    first: dict[str, str],
    clashes: list[Clash],
) -> None:
    """Sets one key of ``into`` that is not a mapping on both sides, as ``_merged`` describes; a
    value set again to a different value, or a default overridden, is appended to ``clashes``."""
    if key not in into:
        default, shown = _DEFAULTS.get(where, (value, ""))
        if first[at] != pack and value != default:
            clashes.append((where, f"the default of {first[at]}", shown, pack, value))
            return
        into[key] = value
    elif isinstance(value, list) and isinstance(into[key], list) and where not in _WHOLE_LISTS:
        into[key] = into[key] + [item for item in value if item not in into[key]]
    elif value != into[key]:
        clashes.append((where, setters[where], into[key], pack, value))


def _combine(
    into: dict[str, Any],
    block: Mapping[str, Any],
    pack: str,
    at: str,
    setters: dict[str, str],
    first: dict[str, str],
    clashes: list[Clash],
) -> None:
    """Combines one pack's block at ``at`` into ``into``, as ``_merged`` describes, recording the
    first setter of each key in ``setters`` and the first pack of each mapping in ``first``."""
    first.setdefault(at, pack)
    for key, value in block.items():
        where = f"{at}.{key}"
        setters.setdefault(where, pack)
        if isinstance(value, Mapping) and isinstance(into.get(key, {}), Mapping):
            forms = _ALTERNATIVES.get(where, ())
            had, given = _form(into.get(key, {}), forms), _form(value, forms)
            if had and given and had != given:
                clashes.append((where, setters[where], had, pack, given))
                continue
            _combine(into.setdefault(key, {}), value, pack, where, setters, first, clashes)
        else:
            _combined_value(into, key, value, where, pack, at, setters, first, clashes)


def _merged(
    blocks: Sequence[tuple[str, Mapping[str, Any]]], path: str, clashes: list[Clash]
) -> dict[str, Any]:
    """The blocks, each a pack's name and its block at ``path``, combined in the order given: a
    key the result lacks is taken, a mapping is combined key by key, a list gains the entries it
    lacks in their order, and any other value set again to a different value is appended to
    ``clashes`` and the first value kept. A mapping of ``_ALTERNATIVES`` given in another form than
    before is such a value, and so is a key of ``_DEFAULTS`` the first block's mapping leaves out,
    set later to another value than the default."""
    merged: dict[str, Any] = {}
    setters: dict[str, str] = {}
    first: dict[str, str] = {}
    for pack, block in blocks:
        _combine(merged, block, pack, path, setters, first, clashes)
    return merged


def _form(block: Mapping[str, Any], forms: Sequence[tuple[str, ...]]) -> str:
    """The first of the forms the block gives a key of, as a message names it; empty for none."""
    found = next((form for form in forms if any(key in block for key in form)), ())
    return f"the form {', '.join(found)}" if found else ""


def _import_entries(
    owned: Sequence[LoadedPack],
    imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]],
    clashes: list[Clash],
) -> list[tuple[str, Mapping[str, Any]]]:
    """The imports entries of the packs' files, each with its file, in load order: the entries of
    the first pack that reads a declaration node type, its ``ast``. A later pack's entries for
    that node type that differ from them are appended to ``clashes``."""
    taken: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    for pack in owned:
        given: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
        for source, entry in imports.get(pack.name.pack, []):
            given.setdefault(str(entry.get("ast")), []).append((source, entry))
        for ast, entries in given.items():
            first = taken.setdefault(ast, entries)
            if [e for _, e in first] != [e for _, e in entries]:
                was, value = ([e for _, e in found] for found in (first, entries))
                clashes.append((f"imports entry for {ast}", first[0][0], was, entries[0][0], value))
    return [pair for entries in taken.values() for pair in entries]


def _grammar_blocks(
    filetype: str, packs: Sequence[LoadedPack], clashes: list[Clash]
) -> tuple[list[LoadedPack], dict[str, Any], dict[str, Any]]:
    """The packs that declare the file type and pin a grammar, in load order, and their
    ``grammar`` and ``identity`` blocks combined by ``_merged``. The first grammar block's names
    left out are given by ``named_grammar``, so a later pack that names them is compared with the
    defaults."""
    owners = {kind.pack for kind in FileTypes.build(packs, {}).named(filetype)}
    owned = [
        pack
        for pack in packs
        if pack.name.pack in owners and isinstance(pack.manifest.document.get("grammar"), Mapping)
    ]
    grammars, identities = (
        [
            (f"{pack.name.pack}/{MANIFEST_FILENAME}", block)
            for pack in owned
            if isinstance(block := pack.manifest.document.get(name), Mapping)
        ]
        for name in ("grammar", "identity")
    )
    if grammars:
        grammars[0] = (grammars[0][0], named_grammar(grammars[0][1]))
    grammar = _merged(grammars, "grammar", clashes)
    return owned, grammar, _merged(identities, "identity", clashes)


def _grammar_clashes(
    packs: Sequence[LoadedPack], imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]]
) -> list[Problem]:
    """A problem for each key that two packs declaring one file type read as a tree set to
    different values in their ``grammar`` or ``identity`` blocks or their imports entries."""
    problems: list[Problem] = []
    kinds = FileTypes.build(packs, {}).types
    for filetype in sorted({n for kind in kinds if kind.reader == "tree" for n in kind.names}):
        clashes: list[Clash] = []
        owned, _, _ = _grammar_blocks(filetype, packs, clashes)
        _import_entries(owned, imports, clashes)
        for key, first, was, second, value in clashes:
            pack, file = second.split("/", 1)
            problems.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{second}: {key} is {_shown(value)}, and {first}, which also declares the "
                    f"grammar for {filetype}, sets it to {_shown(was)}; a rutter may add a "
                    "grammar key or a list entry to the rutters it shares a file type with, not "
                    "change a value one of them sets",
                    {"pack": pack, "file": file, "key": key},
                )
            )
    return problems


def _shown(value: object) -> str:
    """A value of a grammar key as a message writes it: a list as its entries, a mapping as
    JSON."""
    if isinstance(value, Mapping):
        return json.dumps(value, sort_keys=True)
    return ", ".join(map(_shown, value)) if isinstance(value, list) else str(value)


def _unread_grammar_keys(
    packs: Sequence[LoadedPack], imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]]
) -> list[Problem]:
    """A problem for each identity block, grammar key past the pin and file of imports entries of
    a pack that pins no grammar or declares no file type read as a tree: no grammar reads them."""
    tree = {kind.pack for kind in FileTypes.build(packs, {}).types if kind.reader == "tree"}
    problems: list[Problem] = []
    for pack in packs:
        name, document = pack.name.pack, pack.manifest.document
        grammar = document.get("grammar")
        if not isinstance(grammar, Mapping):
            why = "pins no grammar, so no file type's grammar reads its keys; pin the grammar and "
            why += "declare the file type read as a tree"
        elif name not in tree:
            why = "declares no file type read as a tree, so no file type's grammar reads its "
            why += "keys; declare the file type, as files.types with reader: tree"
        else:
            continue
        keys = ["identity"] if "identity" in document else []
        keys += [f"grammar.{k}" for k in (grammar if isinstance(grammar, Mapping) else {})]
        keys = [key for key in keys if key.removeprefix("grammar.") not in _PIN]
        files = dict.fromkeys(source for source, _ in imports.get(name, []))
        where = [(f"{name}/{MANIFEST_FILENAME}", key) for key in keys]
        where += [(source, "imports") for source in files]
        problems.extend(
            Problem(
                ExitCode.RULE_NOT_EXECUTABLE,
                f"{file}: the key {key} is accepted and not executed: {name} {why}",
                {"pack": name, "file": file.split("/", 1)[1], "key": key},
            )
            for file, key in where
        )
    return problems


def _grammar(
    filetype: str,
    packs: Sequence[LoadedPack],
    imports: Mapping[str, list[tuple[str, Mapping[str, Any]]]],
) -> Grammar:
    """The grammar of the file type read as a tree: the ``grammar`` and ``identity`` blocks of
    every pack that declares the file type and pins a grammar, combined in load order by
    ``_merged``; a value set twice differently keeps the first, and ``_grammar_clashes`` refuses
    it.

    The identity block gives the full-name parts and separator, the namespace declaration and its
    name field, and the written-name node types; the grammar block the class constant keys, which
    the manifest schema refuses one without the other. The imports entries are those of every
    such pack's files, combined by ``_import_entries``.
    """
    owned, grammar, identity = _grammar_blocks(filetype, packs, [])
    if owned:
        pack = owned[0]
        unread = _Unsupported(
            f"{pack.name.pack}/{MANIFEST_FILENAME} declares the grammar for {filetype}, and "
            "its identity block or an imports entry lacks a key the engine reads: "
            "qualified_name.parts and .separator, namespace.declaration and .name_child or "
            "namespace.path_value, "
            "written_names, an import's ast, clause and facts with a bind naming only its "
            "facts, last_segment or path, an optional attribute mapping, an optional comment "
            "and optional resolution steps"
        )
        try:
            qualified, namespace = identity["qualified_name"], identity["namespace"]
            attribute = identity.get("attribute", {})
            access = grammar.get("constant_access", {})
            declaration = grammar.get("constant_declaration", {})
            if "path_value" in namespace:
                namespace = {"declaration": "", "name_child": "", **namespace}
            return Grammar(
                name=GrammarName.of(grammar),
                parts=tuple(str(part) for part in qualified["parts"]),
                separator=str(qualified["separator"]),
                namespace=str(namespace["declaration"]),
                namespace_name=str(namespace["name_child"]),
                namespace_value=str(namespace.get("path_value", "")),
                written=frozenset(str(name) for name in identity["written_names"]),
                imports=tuple(
                    _import_rule(*entry) for entry in _import_entries(owned, imports, [])
                ),
                attribute=str(attribute.get("node", "")),
                attribute_list=str(attribute.get("list", "")),
                arguments=str(attribute.get("arguments", "")),
                argument=str(attribute.get("argument", "")),
                argument_name=str(attribute.get("argument_name", "")),
                literals=frozenset(str(name) for name in attribute.get("literals", [])),
                literal_content=str(attribute.get("literal_content", "")),
                comment=str(identity.get("comment", "")),
                resolve=_read_steps(identity.get("resolve", [])),
                call_arguments=str(identity.get("call_arguments", "")),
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
                constant_names_scope=frozenset(map(str, access.get("names_scope", []))),
                constant_declaration=str(declaration.get("node", "")),
                constant_declared_name=frozenset(map(str, declaration.get("name", []))),
                constant_value=frozenset(map(str, declaration.get("value", []))),
                annotation=_annotation_syntax(identity, str(qualified["separator"])),
                flow=_flow(grammar.get("flow")),
                comment_run=(
                    _identity_pattern("comment_run", identity["comment_run"])
                    if "comment_run" in identity
                    else None
                ),
            )
        except (KeyError, TypeError) as error:
            raise unread from error
    raise _Unsupported(f"no loaded rutter declares a grammar for the file type {filetype}")


def _flow(block: object) -> Flow | None:
    """The ``grammar.flow`` block, read; refuses a text that does not compile."""
    try:
        return read_flow(block)
    except re.error as error:
        raise _Unsupported(f"grammar.flow: a with text does not compile: {error}") from None


def _identity_pattern(key: str, expression: object) -> re.Pattern[str]:
    """A pattern of the identity block, ``key`` its path below it."""
    try:
        return _regex(expression)
    except _Unsupported as reason:
        raise _Unsupported(f"identity.{key}: {reason}") from None


def _annotation_syntax(identity: Mapping[str, Any], separator: str) -> AnnotationSyntax | None:
    """How the identity block's ``annotation`` says an annotation is written, its patterns
    compiled with each mark literal; ``None`` without the block. A name is word characters and
    those of the separator; space and the margin's characters may stand before its arguments."""
    block = identity.get("annotation")
    if not isinstance(block, Mapping):
        return None
    prefix = _identity_pattern("annotation.line_prefix", block["line_prefix"])
    sigil, (opening, closing) = re.escape(block["sigil"]), map(re.escape, block["arguments"])
    name, quote = rf"[\w{re.escape(separator)}]+", re.escape(block["quote"])
    quoted, margin = rf"{quote}([^{quote}]*){quote}", rf"[\s{re.escape(block['margin'])}]*"
    return AnnotationSyntax(
        start=re.compile(rf"^(?:{prefix.pattern}){sigil}({name}){margin}{opening}", re.M),
        name_group=prefix.groups + 1,
        quoted=re.compile(quoted),
        nested=re.compile(rf"{sigil}{name}{margin}{opening}{margin}{quoted}{margin}{closing}"),
        arguments=block["arguments"],
        groups=block["groups"],
        quote=block["quote"],
        key_value=block["key_value"],
        entry_separator=block["entry_separator"],
        margin=block["margin"],
    )


def _step_names(normalize: Iterable[tuple[re.Pattern[str], str]]) -> list[str]:
    """Each value the normalize steps name, in a pattern or a replacement."""
    return [n for step, made in normalize for n in (*value_names(step.pattern), *value_names(made))]


def _reads_imports(rule: Rule, grammar: Grammar) -> bool:
    """Whether a tree rule may resolve a name with ``bound_first_segment``, the one resolution
    step that reads a file's imports: among the grammar's steps or its edges' own."""
    edges = (step for spec in rule.edges for step in (*spec.resolve, *spec.fallback))
    return any(kind == "bound_first_segment" for kind, _ in (*grammar.resolve, *edges))


def _keep_when(
    bind: Mapping[str, Any], facts: Mapping[str, str], where: str
) -> tuple[str, re.Pattern[str]] | None:
    """The fact and the pattern of an imports entry's ``keep_when_field_matches``."""
    if "keep_when_field_matches" not in bind:
        return None
    fact = str(bind["keep_when_field_matches"]["fact"])
    if fact not in facts:
        raise _Unsupported(
            f"{where} names the fact {fact} under keep_when_field_matches, which its facts do not "
            "declare"
        )
    try:
        return fact, _regex(bind["keep_when_field_matches"]["pattern"])
    except _Unsupported as reason:
        raise _Unsupported(f"{where}, keep_when_field_matches: {reason}") from None


def _leading_facts(bind: Mapping[str, Any], where: str) -> frozenset[str]:
    """The facts of an imports entry's ``from_first_clause``."""
    read = {bind.get("skip_when_field_set"), bind.get("keep_when_field_matches", {}).get("fact")}
    for fact in bind.get("from_first_clause", []):
        if fact not in read:
            raise _Unsupported(
                f"{where} names the fact {fact} under from_first_clause, which neither "
                "skip_when_field_set nor keep_when_field_matches reads"
            )
    return frozenset(bind.get("from_first_clause", []))


def _import_rule(source: str, entry: Mapping[str, Any]) -> ImportRule:
    """One ``imports`` entry of the file ``source``. Raises ``KeyError`` when its ``bind`` names a
    fact it lacks."""
    bind, facts = entry.get("bind", {}), {str(k): str(v) for k, v in entry["facts"].items()}
    where = f"the bind of the imports entry for {entry['ast']} in {source}"
    rule = ImportRule(
        declaration=entry["ast"],
        group=entry.get("group_ast"),
        clause=entry["clause"],
        facts=tuple(facts.items()),
        names=tuple(str(source) for source in bind.get("name", [])),
        prefix_from_group=bind.get("prefix_from_group") is True,
        strip_prefix=str(bind.get("strip_prefix", "")),
        skip_when=str(bind.get("skip_when_field_set", "")),
        keep_when=_keep_when(bind, facts, where),
        leading=_leading_facts(bind, where),
        normalize=_read_normalize(bind["normalize"]) if "normalize" in bind else (),
        unbound_aliases=frozenset(str(alias) for alias in bind.get("unbound_aliases", [])),
        table=str(bind.get("table", "")),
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


@dataclass(frozen=True, slots=True)
class NodeRules:
    """Each rule entry of a pack that emits a node, in order, with the type of its first node, and
    the positions of those entries grouped by the text their ``match``, ``id`` and ``in`` hold."""

    entries: tuple[tuple[Mapping[str, Any], str], ...]
    by_texts: Mapping[tuple[str, ...], tuple[int, ...]]


def _texts(value: object) -> list[str]:
    """Each string a document holds, its keys included. Two documents that are equal hold the same
    strings, since a string equals only a string."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return [t for key, item in value.items() for t in (*_texts(key), *_texts(item))]
    if isinstance(value, list | tuple):
        return [t for item in value for t in _texts(item)]
    return []


def _twin_key(rule: Mapping[str, Any]) -> tuple[str, ...]:
    """The strings the rule's ``match``, ``id`` and ``in`` hold, sorted, each key apart."""
    return tuple(
        text for key in ("match", "id", "in") for text in (key, *sorted(_texts(rule.get(key))))
    )


def node_rules(entries: Iterable[Mapping[str, Any]]) -> NodeRules:
    """Each rule entry that emits a node, in order, with the type of its first node."""
    found = tuple((entry, nodes[0]) for entry in entries if (nodes := node_types(entry)))
    by_texts: dict[tuple[str, ...], list[int]] = {}
    for position, (entry, _) in enumerate(found):
        by_texts.setdefault(_twin_key(entry), []).append(position)
    return NodeRules(found, {key: tuple(places) for key, places in by_texts.items()})


def twin_type(rule: Mapping[str, Any], nodes: NodeRules) -> str | None:
    """The node type of the edge rule's twin, or ``None`` when it has none.

    The twin is the first other rule of the same pack that emits a node and whose ``match``, ``id``
    and ``in`` equal the edge rule's as documents. ``nodes`` is ``node_rules`` of every rule entry
    of that pack. Only the entries that hold the same strings are compared.
    """
    for position in nodes.by_texts.get(_twin_key(rule), ()):
        other, first = nodes.entries[position]
        if other is not rule and all(
            other.get(key) == rule.get(key) for key in ("match", "id", "in")
        ):
            return first
    return None


def _with_twin(rule: Rule, item: Mapping[str, Any], nodes: NodeRules) -> Rule:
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


def _lists_unspaced_type(rule: Rule, edge: EdgeSpec, types: Mapping[str, TypeInfo]) -> bool:
    """Whether a type the edge's end lists has no id namespace."""
    # A map rule's type from a table value is checked row by row with the packs.
    tabled = bool(rule.matches_type)
    return any(
        namespace_of(types, t) is None for t in edge.types if not (tabled and t.startswith("{"))
    )


def _foreign_namespace(edge: EdgeSpec, kind: EdgeKind, types: Mapping[str, TypeInfo]) -> str | None:
    """Why a template end that writes a whole id cannot be typed: its id namespace is not the
    one of any type the end allows, its ``type`` or ``types`` when given, else its kind's types
    at that side, or a type below one of them. A type from a table is checked row by row against
    the kind's types, so the kind's types stand for it here."""
    side, kind_types = ("to", kind.to_types) if edge.start else ("from", kind.from_types)
    allowed = edge.types or ((edge.to_type,) if edge.to_type else kind_types)
    if any(name.startswith("{") for name in allowed):
        allowed = kind_types
    spaces = set()
    for name in types:
        lineage, seen = name, set()
        while lineage in types and lineage not in allowed and lineage not in seen:
            seen.add(lineage)
            lineage = types[lineage].parent or ""
        if lineage in allowed:
            spaces.add(namespace_of(types, name))
    space = (edge.template or "").partition("::")[0]
    if space in spaces:
        return None
    return (
        f"the template at the {side} end of {edge.kind} names the id namespace {space}, which no "
        "type the end allows has"
    )


def _found_spaces(types: Mapping[str, TypeInfo], names: Sequence[str]) -> set[str]:
    """The distinct id namespaces of the types, those of the types below an abstract one in its
    place: no rule finds a node of the abstract type itself."""
    found: set[str] = set()
    for name in names:
        abstract = name in types and types[name].abstract
        below = [t for t in types if types[t].parent == name] if abstract else []
        space = namespace_of(types, name)
        found |= _found_spaces(types, below) if below else {space} if space is not None else set()
    return found


def _miss_type(edge: EdgeSpec, kind: EdgeKind, types: Mapping[str, TypeInfo]) -> str:
    """The type the edge's composed end takes when no rule finds it: its ``on_miss_type``, else
    the nearest parent with an id namespace that its several types share, else its one type.
    Raises ``_Unsupported`` when it has none."""
    side, allowed = ("to", kind.to_types) if edge.start else ("from", kind.from_types)
    listed = edge.types or ((edge.to_type,) if edge.to_type else ())
    if edge.full_id or any("{" in name for name in listed):
        if edge.miss_type:
            raise _Unsupported(
                "an end whose template writes a whole id, or whose type comes from a table, takes "
                "no on_miss_type"
            )
        return edge.to_type
    if edge.miss_type:
        chain = _lineage(types, edge.miss_type)
        if namespace_of(types, edge.miss_type) is None:
            raise _Unsupported(
                f"the {side} end of {edge.kind} names on_miss_type {edge.miss_type}, which has no "
                "id namespace"
            )
        if not any(t in chain or edge.miss_type in _lineage(types, t) for t in allowed):
            raise _Unsupported(
                f"the {side} end of {edge.kind} names on_miss_type {edge.miss_type}, and the kind "
                f"allows {', '.join(allowed)} there"
            )
        return edge.miss_type
    if len(listed) < 2:
        return edge.to_type
    lines = [_lineage(types, name) for name in listed]
    shared = (t for t in lines[0] if all(t in line for line in lines))
    found = next((t for t in shared if namespace_of(types, t) is not None), None)
    if found is None:
        raise _Unsupported(
            f"the {side} end of {edge.kind} lists {', '.join(listed[:-1])} and {listed[-1]}, which "
            "share no parent type with an id namespace, so an end no rule finds has no type: name "
            "it with on_miss_type"
        )
    return found


def _lineage(types: Mapping[str, TypeInfo], name: str) -> list[str]:
    """The type and its ancestors, nearest first."""
    line: list[str] = []
    while name in types and name not in line:
        line.append(name)
        name = types[name].parent or ""
    return line


def _end_reason(
    rule: Rule, edge: EdgeSpec, kind: EdgeKind, types: Mapping[str, TypeInfo], whole: set[str]
) -> str | None:
    """Why an end of the edge cannot be minted, or ``None`` when both ends can."""
    if _lists_unspaced_type(rule, edge, types):
        return f"a type the end of {edge.kind} lists has no id namespace"
    if edge.full_id:
        foreign = _foreign_namespace(edge, kind, types)
        if foreign is not None:
            return foreign
    from_twin = bool(rule.twin_type) and edge.start == "this_node"
    to_twin = bool(rule.twin_type) and edge.finish == "this_node"
    # A composed end that is a full id, or that names its type or types, needs no namespace of
    # its kind's types; neither does an end that takes the whole id of a node another rule found.
    composed_full = edge.full_id or bool(edge.types) or bool(edge.to_type)
    from_full = composed_full and not edge.start or edge.start in whole
    to_full = composed_full and bool(edge.start) or edge.finish in whole
    if not from_twin and not from_full and len(_found_spaces(types, kind.from_types)) != 1:
        return f"the types at the from end of {edge.kind} do not share one id namespace"
    if not to_twin and not to_full and len(_found_spaces(types, kind.to_types)) != 1:
        return f"the types at the to end of {edge.kind} do not share one id namespace"
    # The composed end, the from end when ``start`` is empty, is the one ``type`` or ``types``
    # names; a twin's end, or one that takes the whole id of a node a rule found, is none.
    side, end, twin, kind_types = (
        ("to", edge.finish, to_twin, kind.to_types)
        if edge.start
        else ("from", edge.start, from_twin, kind.from_types)
    )
    if edge.types or edge.to_type or twin or end in whole:
        return None
    return _sibling_namespace(side, edge, kind_types, types, edge.full_id)


def _sibling_namespace(
    side: str, edge: EdgeSpec, kind_types: Sequence[str], types: Mapping[str, TypeInfo], full: bool
) -> str | None:
    """Why an end that names no type cannot be typed: two of its kind's types at that side have
    the id namespace the end's id takes and lie on no one type chain, so the map would give the
    node whichever sorts first."""
    space = (
        (edge.template or "").partition("::")[0]
        if full
        else next(iter(namespaces(types, kind_types)), None)
    )
    sharing = sorted(t for t in kind_types if namespace_of(types, t) == space)
    chains: dict[str, set[str]] = {}
    for name in sharing:
        lineage = chains.setdefault(name, set())
        while name in types and name not in lineage:
            lineage.add(name)
            name = types[name].parent or ""
    for at, name in enumerate(sharing):
        for other in sharing[at + 1 :]:
            if name not in chains[other] and other not in chains[name]:
                return (
                    f"the template at the {side} end of {edge.kind} names the id namespace "
                    f"{space}, which {name} and {other} share and which lie on no one type "
                    "chain: name the end's type with type or types"
                )
    return None


def _check_edges(rule: Rule, types: Mapping[str, TypeInfo], kinds: Mapping[str, EdgeKind]) -> Rule:
    """The rule, marked not executed when an edge it emits cannot be minted."""
    # A map rule's node ends name nodes already in the map, by their whole id.
    whole = _WHOLE_ENDS | set(_MAP_ENDS) if rule.matches_type else _WHOLE_ENDS
    edges = []
    for edge in rule.edges if rule.supported else ():
        kind = kinds.get(edge.kind)
        if kind is None:
            edges.append(edge)
            continue
        reason = _end_reason(rule, edge, kind, types, whole)
        if reason is not None:
            return replace(rule, supported=False, reason=reason)
        if not {*kind.from_types, *kind.to_types, *edge.types} <= set(types):
            edges.append(edge)
            continue
        try:
            missed = _miss_type(edge, kind, types)
            listed = edge.types or ((edge.to_type,) if edge.miss_type else ())
            edges.append(replace(edge, to_type=missed, types=listed))
        except _Unsupported as unnamed:
            return replace(rule, supported=False, reason=str(unnamed))
    return replace(rule, edges=tuple(edges)) if rule.supported else rule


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
                f"match.encloses_for names the rutter {pack}, which the rule's rutter does not "
                "depend on"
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
                f"match.encloses_for names the rutter {pack}, no reference rule of which reads "
                f"{rule.filetype}, starts an edge at enclosing_declaration and has only edges of "
                f"kinds that allow {rule.node_type} at their from end"
            )
            return replace(rule, supported=False, reason=reason)
    return rule


def _check_yields(rule: Rule, rules: Sequence[Rule], visible: Sequence[str]) -> Rule:
    """The rule, marked not executed when a name its ``yields_to`` holds is no supported withhold
    rule of ``visible``, its own pack and the packs it depends on."""
    for named in rule.yields_to:
        pack, _, name = named.partition("/")
        found = [other for other in rules if other.pack == pack and other.name == name]
        if pack not in visible or not found:
            reason = (
                f"yields_to names {named}, which is no rule of {rule.pack} or of a rutter it "
                "depends on"
            )
            return replace(rule, supported=False, reason=reason)
        if not any(other.supported and other.withholds for other in found):
            reason = f"yields_to names {named}, which is no withhold rule the engine runs"
            return replace(rule, supported=False, reason=reason)
    return rule


def _kind_ends(entry: object) -> list[tuple[str, ...]]:
    """The sorted end types an ``edge_kinds`` entry names at ``from`` and ``to``; an end that is
    not a string or a list of strings is left out."""
    ends: list[tuple[str, ...]] = []
    for end in (entry.get("from"), entry.get("to")) if isinstance(entry, Mapping) else ():
        listed = [end] if isinstance(end, str) else end
        if isinstance(listed, list) and all(isinstance(t, str) for t in listed):
            ends.append(tuple(sorted(listed)))
    return ends


def _entry_kind(
    pack: str,
    file: str,
    name: str,
    ends: list[tuple[str, ...]],
    entry: Mapping[str, Any],
    conflicts: list[Problem],
) -> EdgeKind:
    """The edge kind one ``edge_kinds`` entry declares; a cause other than none on a grouping kind
    goes into ``conflicts``."""
    text = entry.get("description")
    said = text if isinstance(text, str) else ""
    realizes = {True: "from", "to": "to"}.get(entry.get("realizes"), "")
    groups = entry.get("groups") is True
    # The end that sets off the other is the one that is not the concrete form; a declaration and
    # its form are changed together.
    implied = "none" if groups else {"from": "both", "to": "from"}.get(realizes, "")
    cause = entry.get("cause", implied)
    if groups and cause != "none":
        message = (
            f"the edge kind {name} declares cause: {cause} in {pack}/{file}, but groups: true "
            "says neither end sets off the other; declare cause: none or leave it out"
        )
        detail = {"kind": name, "pack": pack, "file": file}
        conflicts.append(Problem(ExitCode.PACK_RULES_UNREADABLE, message, detail))
    return EdgeKind(name, ends[0], ends[1], groups, realizes, said, cause, pack)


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
        ends = _kind_ends(entry)
        if not isinstance(name, str) or len(ends) != 2:
            raise PackRulesUnreadable(
                f"an edge_kinds entry of {pack} is not a mapping with a string kind and its ends",
                {"pack": pack},
            )
        kind = _entry_kind(pack, file, name, ends, entry, conflicts)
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
            copies_value=entry.get("copies_value") is True,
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
            abstract=entry.get("abstract") is True,
            description=text if isinstance(text := entry.get("description"), str) else "",
            own_name=(own["of"], own["separator"], own["type"])
            if (own := entry.get("own_name"))
            else None,
            own_name_along=tuple((entry.get("own_name") or {}).get("along", ())),
            place_in_id=_place_in_id(name, pack, entry.get("place_in_id")),
        )


def _place_in_id(name: str, pack: str, declared: Mapping[str, Any] | None) -> PlaceInId | None:
    """The type's ``place_in_id``; ``PackRulesUnreadable`` for one the engine cannot write."""
    if not declared:
        return None
    where, detail = f"the place_in_id of {name} in {pack}", {"pack": pack, "type": name}
    holder, written = tuple(declared.get("holder", ())), declared["written"]
    try:
        text = compile_pattern(declared["text"])
    except re.error as error:
        raise PackRulesUnreadable(
            f"{where} has the text {declared['text']}, which does not compile: {error}", detail
        ) from error
    named = PLACEHOLDER.findall(written)
    for other in named:
        if other not in ("holder", "ordinal"):
            raise PackRulesUnreadable(
                f"{where} names {other} in written, which takes holder and ordinal alone", detail
            )
    if ("holder" in named) != bool(holder):
        raise PackRulesUnreadable(
            f"{where} "
            + (
                "lists a holder, and its written does not name holder"
                if holder
                else "names holder, and lists no holder"
            ),
            detail,
        )
    return PlaceInId(text, written, holder)


def _check_places(types: Mapping[str, TypeInfo], kinds: Container[str]) -> None:
    """Raise ``PackRulesUnreadable`` for a ``place_in_id`` that lists an edge kind no pack declares,
    or that sits on a type with no id namespace of its own, whose ids another type's would share."""
    for name, info in types.items():
        if info.place_in_id is None:
            continue
        detail = {"pack": info.pack, "type": name}
        if info.id_namespace is None:
            raise PackRulesUnreadable(
                f"{name} in {info.pack} has a place_in_id and no id_namespace, and the place is "
                "read in every id of the namespace: declare it on the type that names the "
                "namespace",
                detail,
            )
        for other, info_other in types.items():
            if (
                other != name
                and info_other.place_in_id
                and info_other.id_namespace == info.id_namespace
            ):
                raise PackRulesUnreadable(
                    f"{name} and {other} both declare a place_in_id for the id namespace "
                    f"{info.id_namespace}",
                    detail,
                )
        for kind in info.place_in_id.holder:
            if kind not in kinds:
                raise PackRulesUnreadable(
                    f"the place_in_id of {name} in {info.pack} lists the edge kind {kind}, which "
                    "no rutter declares",
                    {**detail, "kind": kind},
                )


def _values_not_withheld(
    attributes: Mapping[str, Attribute],
    withheld: Mapping[str, set[str]],
    visible: Mapping[str, Sequence[str]],
) -> list[Problem]:
    """One problem per ``copies_value`` attribute whose pack sees no ``withheld_words``."""
    return [
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"the attribute {name} of {a.pack} copies a value, and neither {a.pack} nor a rutter "
            "it depends on lists withheld_words, so a password in it would reach the map",
            {"pack": a.pack, "file": a.file, "attribute": name},
        )
        for name, a in sorted(attributes.items())
        if a.copies_value and not any(pack in withheld for pack in visible[a.pack])
    ]


def _check_own_names(types: Mapping[str, TypeInfo], kinds: Container[str]) -> None:
    """Raise ``PackRulesUnreadable`` for an ``own_name`` whose type mints ids in another namespace,
    since the end keeps its id, or whose ``along`` lists an edge kind no pack declares."""
    for name, info in types.items():
        for kind in info.own_name_along:
            if kind not in kinds:
                raise PackRulesUnreadable(
                    f"the own_name of {name} in {info.pack} lists the edge kind {kind}, which no "
                    "rutter declares",
                    {"pack": info.pack, "type": name, "kind": kind},
                )
        if info.own_name is None or info.own_name[2] not in types:
            continue
        space, other = namespace_of(types, name), namespace_of(types, info.own_name[2])
        if space != other:
            raise PackRulesUnreadable(
                f"the own_name of {name} in {info.pack} names the type {info.own_name[2]}, whose "
                f"id namespace is {other} and not {space}, so an end could not keep its id",
                {"pack": info.pack, "type": name},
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


def _refuse_tree_only_keys(item: Any) -> None:
    """Refuses match.holder and match.encloses_for outside a tree declaration rule, and
    attribute.target outside a map rule."""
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


def _file_rule_emits(emits: list[Any], shape: _Unsupported) -> tuple[list[Any], ...]:
    """The nodes, attributes and edges a file rule emits; raises ``shape`` unless each emit is
    one of them, edges come alone, and without edges there is one node with only a type."""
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
    return nodes, attributes, edges


def _build_file_rule(pack: str, item: Any, tables: Mapping[str, Mapping[str, str]]) -> Rule:
    """The rule a plain file rule makes; refuses one whose keys, values, match, id or emits do
    not make a file rule."""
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
    given = {"file_stem", "key", FIRE_LINE, *(["value"] if _id_key(item["id"]) else [])}
    for name in sorted(given & set(map(str, values))):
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
    nodes, attributes, edges = _file_rule_emits(emits, shape)
    each = _read_each(match["each"]) if "each" in match else None
    id_key = _id_key(item["id"])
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
        id_key=id_key,
        values=read_values,
    )


#: The match keys that make a file rule other than a data rule.
_NOT_DATA = ("text", "declaration", "reference", "attribute", "annotation")


def _build_rule(pack: str, item: Any, tables: Mapping[str, Mapping[str, str]]) -> Rule:
    _refuse_tree_only_keys(item)
    source = item["id"].get("from") if isinstance(item.get("id"), Mapping) else None
    if (
        isinstance(source, Mapping)
        and "key" in source
        and (item.get("reads") == "map" or {*_NOT_DATA} & set(item["match"]))
    ):
        raise _Unsupported("only the id of a data rule is read from a key of the document")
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
    return _build_file_rule(pack, item, tables)


def _refuse_resolution_value(pack: str, kind: str, templates: Iterable[tuple[str, str]]) -> None:
    """The resolution mark takes the one value the map schema allows, whatever rule sets it."""
    if any(name == "resolution" and template != "runtime" for name, template in templates):
        raise PackRulesUnreadable(
            f"a {kind} rule of {pack} gives the resolution attribute a template other "
            "than runtime, the only value the map schema allows",
            {"pack": pack},
        )


def _text_block(item: Mapping[str, Any], bindings: list[Any]) -> Any:
    """The id block of a text rule, or an empty template when the rule emits bindings; refuses a
    rule whose keys, match or id do not make a text rule."""
    match, emits, block = item["match"], item["emits"], item.get("id")
    if bindings:
        if "id" in item or len(bindings) != len(emits):
            raise _Unsupported("a text rule with a binding emits only bindings and has no id")
        block = {"template": ""}
    if (
        not _RULE_KEYS - {"id"} <= set(item) <= {*_RULE_KEYS, "values", "line"}
        or item["reads"] != "file"
        or not {"file", "filetype", "text"} <= set(match)
        or not set(match) <= {"file", "ending", "filetype", "text", "reads_sections", "split"}
        or not isinstance(block, Mapping)
        or not set(block) <= {"from", "template", "normalize", "resolve", "separator"}
        or len({"from", "template"} & set(block)) != 1
        or not isinstance(block.get("template", ""), str)
        or not isinstance(match.get("reads_sections", []), list)
    ):
        raise _Unsupported(
            "a text rule is not a file rule with in, an id from one capture or a template, and "
            "match.file, match.filetype and match.text, with optional ending, reads_sections, "
            "split, values and line"
        )
    return block


def _refuse_text_emits(
    emits: list[Any], nodes: Any, attributes: list[Any], edges: list[Any], bindings: list[Any]
) -> None:
    """Refuses text rule emits that are not one node with a type and attributes, edges, or
    bindings."""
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


def _read_text_attributes(
    pack: str,
    attributes: list[Any],
    named: list[str],
    read: list[tuple[str, str]],
    templates: list[tuple[str, str]],
    captures: list[str],
) -> None:
    """Adds each attribute of a text rule to ``read`` or ``templates``, and each capture it names
    to ``captures``; refuses one that is not a name and a capture, a value or a template."""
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


def _text_edge(edge: Any, tables: frozenset[str]) -> tuple[str, EdgeSpec]:
    """The capture an edge of a text rule names, empty for a template, and its spec; refuses an
    edge that does not run between this_node and a capture or a template."""
    flipped = edge.get("to") == "this_node" != edge.get("from")
    end = edge.get("from") if flipped else edge.get("to")
    if (
        set(edge) - {"attributes"} != {"kind", "from", "to"}
        or "this_node" not in (edge.get("from"), edge.get("to"))
        or not isinstance(end, Mapping)
        or not set(end)
        <= {
            *("from", "template", "type", "types", "on_miss", "on_miss_name", "resolve"),
            *("fallback", "separator", "boundary", "on_miss_type"),
        }
        or not {"from", "template"} & set(end)
        or not isinstance(end.get("template", ""), str)
        or not _types_ok(end)
    ):
        raise _Unsupported(
            "an edge of a text rule does not run between this_node and a capture or a template"
        )
    key = _capture(end["from"]) if "from" in end else ""
    return key, EdgeSpec(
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
        miss_type=_read_miss_type(end),
        attributes=_edge_templates(edge),
    )


def _refuse_text_captures(pattern: Any, split: Any, named: list[str], captures: list[str]) -> None:
    """Refuses a text rule whose split item, captures or values clash with match.text, each other
    or a name the engine gives."""
    item_groups = set(split[2].groupindex) if split and split[2] is not None else set()
    for group in sorted(item_groups & {*named, *pattern.groupindex, FIRE_INDEX, "file_stem"}):
        raise _Unsupported(
            f"the group of a split's item is named {group}, which match.text, a value or the "
            "engine gives"
        )
    if any(capture not in {*pattern.groupindex, *item_groups} for capture in captures):
        raise _Unsupported("a capture a text rule names is not a named group of match.text")
    if set(named) & set(pattern.groupindex):
        raise _Unsupported("a value of a text rule has the name of a capture")
    for name in sorted({"file_stem", FIRE_LINE} & set(named)):
        raise _Unsupported(f"the value {name} of a text rule has a name the engine gives")
    if split and FIRE_INDEX in {*named, *pattern.groupindex}:
        raise _Unsupported(
            "with split, the rule gives index, so no capture of match.text and no value is named "
            "index"
        )


def _build_text(pack: str, item: Mapping[str, Any], tables: frozenset[str]) -> Rule:
    """A rule that reads its file as text and fires on each match of ``match.text``. The id comes
    from one capture or a template; each attribute from one capture, one value or a template; each
    edge runs between this_node and an end from one capture or a template, in either direction.
    A template names captures, path values and the rule's ``values``. A rule that emits bindings
    emits nothing else and has no id; the id and an edge end may hold resolution steps."""
    match, emits = item["match"], item["emits"]
    bindings = [emit["binding"] for emit in emits if "binding" in emit]
    block = _text_block(item, bindings)
    pattern = _regex(match["text"])
    values = item.get("values", {})
    if not isinstance(values, Mapping):
        raise _Unsupported("the values of a text rule are not a mapping")
    read_values = tuple(_read_value(str(name), spec) for name, spec in values.items())
    nodes = node_types(item)
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    edges = [emit["edge"] for emit in emits if "edge" in emit]
    _refuse_text_emits(emits, nodes, attributes, edges, bindings)
    read: list[tuple[str, str]] = []
    templates: list[tuple[str, str]] = []
    captures = [_capture(block["from"])] if "from" in block else []
    named = [value.name for value in read_values]
    _read_text_attributes(pack, attributes, named, read, templates, captures)
    specs = []
    for edge in edges:
        key, spec = _text_edge(edge, tables)
        captures += [key] if key else []
        specs.append(spec)
    captures += [value.capture for value in read_values if value.capture]
    line = _capture(item["line"]) if "line" in item else ""
    captures += [line] if line else []
    split = _read_split(match["split"], pattern) if "split" in match else None
    _refuse_text_captures(pattern, split, named, captures)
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
        split=split[:2] if split else None,
        split_pattern=split[2] if split else None,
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
                f"the resolution step {kind} names {text}, which no tables key of the rutter or a "
                "rutter it depends on declares"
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


def _read_miss_type(end: Mapping[str, Any]) -> str:
    """An end's ``on_miss_type``, or ``""`` without the key."""
    if "on_miss_type" in end and not {"type", "types"} & set(end):
        raise _Unsupported("on_miss_type needs type or types in the same end")
    return str(end.get("on_miss_type", ""))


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


def _check_declaration_keys(item: Mapping[str, Any], match: Mapping[str, Any]) -> None:
    """Refuse a declaration rule that is not a file rule with match.filetype and known match
    keys."""
    if (
        set(item) | {"id"} != _RULE_KEYS
        or item["reads"] != "file"
        or not set(match) <= _DECLARATION_MATCH
        or "filetype" not in match
        or not isinstance(match.get("name_child", ""), (str, list))
    ):
        raise _Unsupported(
            "a declaration rule is not a file rule with in, match.filetype and no match keys "
            "beyond declaration, name_child, body_child, holder, encloses_for, each, where, file, "
            "ending and docblock_across"
        )


def _declaration_where(match: Mapping[str, Any]) -> Any:
    """The match.where of a declaration rule; refuses a condition it does not hold."""
    where = match.get("where", [])
    if not isinstance(where, list) or not all(
        isinstance(c, Mapping)
        and len(c) == 1
        and set(c) <= {"has_child", "name_matches", *_ANCESTRY, *_TABLE_CONDITIONS}
        and (isinstance(next(iter(c.values())), str) or "has_child" not in c)
        and all(
            isinstance(c[k], list) and c[k] and all(_within_entry(t) is not None for t in c[k])
            for k in _ANCESTRY & set(c)
        )
        for c in where
    ):
        raise _Unsupported(
            "the match.where of a declaration rule holds only has_child, name_matches, within, "
            "not_within, in_table and not_in_table conditions, within and not_within each a list "
            "of tree node types, each alone or as {type, field} with an optional direct: true and "
            "an optional with of a field and a kind, a text or both"
        )
    return where


def _check_declaration_emits(
    match: Mapping[str, Any],
    emits: Any,
    nodes: list[str],
    edges: list[EdgeSpec],
    attributes: list[Any],
) -> None:
    """Refuse emits that are not one node with a type, or edges only, and an encloses_for
    without a node."""
    if (
        len(nodes) + len(edges) + len(attributes) != len(emits)
        or len(nodes) > 1
        or (attributes and not nodes)
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
    ):
        raise _Unsupported("a declaration rule emits one node with a type, or edges only")
    if "encloses_for" in match and not nodes:
        raise _Unsupported("match.encloses_for needs a rule that emits a node")


def _id_listed(block: Any) -> list[Any]:
    """The sources an id without a pattern lists in its ``from``, a lone one as a list."""
    source = block.get("from") if isinstance(block, Mapping) and "pattern" not in block else None
    listed = source if isinstance(source, list) else []
    if isinstance(source, str):
        listed = [source]
    return listed


def _declaration_children(match: Mapping[str, Any], each: bool, split: object) -> _Children | None:
    """The match.each children; refuses them beside a docblock source that gives index."""
    children = _read_children(match)
    if children is not None and (each or split):
        raise _Unsupported(_ONE_INDEX)
    return children


def _id_fields(listed: list[Any], groups: set[str]) -> set[Any]:
    """The names the id's sources and docblock groups give; refuses one the engine gives."""
    fields = {s for s in listed if isinstance(s, str)} | groups
    fields |= {
        s["qualified"]
        for s in listed
        if isinstance(s, Mapping) and isinstance(s.get("qualified"), str)
    }
    taken = sorted(fields & {FIRE_LINE, FIRE_COLUMN} | groups & _TREE_FILLED)
    if taken:
        raise _Unsupported(
            f"a group of the docblock source or a source of the id is named {', '.join(taken)}, "
            "which the engine gives"
        )
    return fields


def _check_declaration_index(
    block: Any,
    attributes: list[Any],
    edges: list[EdgeSpec],
    each: bool,
    split: object,
    given: set[str],
    fields: set[Any],
) -> None:
    """Refuse an index the docblock source gives that another source names, and a template
    naming index with nothing to give it."""
    if (each or split) and FIRE_INDEX in fields:
        raise _Unsupported(
            f"with {'each' if each else 'split'}, the docblock source gives index, so no other "
            "source of the id and no group of its pattern is named index"
        )
    templates = [block.get("template")]
    templates += [a.get("template") for a in attributes if isinstance(a, Mapping)]
    templates += [t for e in edges for _, t in e.attributes]
    if not (each or split or given or FIRE_INDEX in fields or "pattern" in block) and any(
        FIRE_INDEX in PLACEHOLDER.findall(t) for t in templates if isinstance(t, str)
    ):
        raise _Unsupported(
            "a template naming index needs match.each, a docblock source with each: true, or a "
            "split"
        )


def _check_declaration_templates(
    listed: list[Any],
    written: object,
    each: bool,
    split: object,
    given: set[str],
    edges: list[EdgeSpec],
    attributes: list[Any],
) -> None:
    """Refuse an edge attribute or attribute template naming more than the sources of the id
    and line."""
    read = {_qualified(s) if isinstance(s, Mapping) else s for s in listed} if written else set()
    read |= {FIRE_INDEX} if (each or split) and written else set()
    read |= {FIRE_LINE} if written else set()
    read |= given if written else set()
    if any(not set(PLACEHOLDER.findall(t)) <= read for e in edges for _, t in e.attributes):
        raise _Unsupported(
            "an edge attribute of a declaration rule is a template naming only the sources of its "
            "id and line"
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
            "a declaration rule's attribute template names only the sources of its id and line"
        )


def _declaration_argument(
    block: Any, match: Mapping[str, Any], children: object
) -> tuple[str | None, str | None]:
    """The call argument an id comes from and its qualified form; refuses one combined with
    keys it cannot take."""
    origin = block.get("from") if isinstance(block, Mapping) else None
    scope_at = _qualified_argument(origin)
    argument = _argument(origin, "argument") or scope_at
    if argument is not None and not set(block) <= {"from", "normalize"}:
        raise _Unsupported("an id from a call's argument takes only an optional normalize")
    if argument is not None and children is not None:
        raise _Unsupported(
            "an id from a call's argument cannot be combined with match.each: the argument is the "
            "matched node's, so every child would give the same id"
        )
    if argument is not None and "body_child" in match:
        raise _Unsupported("an id from a call's argument cannot be combined with match.body_child")
    if "outside_body" in match and "body_child" not in match:
        raise _Unsupported("match.outside_body without match.body_child, so the rule holds nothing")
    return argument, scope_at


def _declaration_id(
    item: Mapping[str, Any],
    block: Any,
    match: Mapping[str, Any],
    given: set[str],
    argument: str | None,
    nodes: list[str],
    edges: list[EdgeSpec],
) -> tuple[str, Any]:
    """The id template and its pattern; refuses a rule that needs an id and has none, and a
    declared name without match.name_child."""
    template = _tree_id(item["id"], given) if "id" in item and argument is None else ""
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
    return template, pattern


def _declaration_docblocks(
    block: Any, template: str, match: Mapping[str, Any]
) -> tuple[
    list[Any],
    list[tuple[re.Pattern[str], bool, bool, tuple[str, re.Pattern[str]] | None]],
    tuple[tuple[str, re.Pattern[str] | None], ...],
]:
    """The id's mapping sources, its docblock sources and match.docblock_across; refuses more
    than one docblock, and docblock_across without one."""
    sources = [s for s in block.get("from", ()) if isinstance(s, Mapping)] if template else []
    docblocks = [d for d in map(_docblock, sources) if d is not None]
    if len(docblocks) > 1:
        raise _Unsupported("a declaration rule's id has one docblock source")
    across = _docblock_across(match)
    if across and not docblocks:
        raise _Unsupported("match.docblock_across needs a docblock source of the id")
    return sources, docblocks, across


def _build_declaration(
    pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]
) -> Rule:
    """A rule that reads a parse tree: it fires on each tree node of the ``declaration`` type."""
    match, emits = item["match"], item["emits"]
    _check_declaration_keys(item, match)
    where = _declaration_where(match)
    nodes = node_types(item)
    edges = [_read_tree_edge(emit["edge"]) for emit in emits if "edge" in emit]
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    _check_declaration_emits(match, emits, nodes, edges, attributes)
    block = item.get("id", {})
    listed = _id_listed(block)
    written = attributes or any(edge.attributes for edge in edges)
    found = [d for s in listed if isinstance(s, Mapping) and (d := _docblock(s)) is not None]
    each = any(d[2] for d in found)
    split = next((d[3] for d in found if d[3]), None)
    children = _declaration_children(match, each, split)
    groups = {g for d in found for g in _groups(d[0])}
    fields = _id_fields(listed, groups)
    given = _each_given(children, fields | groups | _TREE_FILLED)
    _check_declaration_index(block, attributes, edges, each, split, given, fields)
    _check_declaration_templates(listed, written, each, split, given, edges, attributes)
    _refuse_resolution_value(pack, "declaration", ((a["name"], a["template"]) for a in attributes))
    argument, scope_at = _declaration_argument(block, match, children)
    template, pattern = _declaration_id(item, block, match, given, argument, nodes, edges)
    if each and FIRE_COLUMN in PLACEHOLDER.findall(template):
        raise _Unsupported(
            "with a docblock source's each, the line is the match's line in the comment, so the "
            "id template names no column"
        )
    sources, docblocks, across = _declaration_docblocks(block, template, match)
    name_child = match.get("name_child", "")
    path = tuple(name_child) if isinstance(name_child, list) else ()
    name_matches = _name_matches(where, name_child or None, path=bool(path))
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
        docblock_each=each,
        split=split,
        docblock_across=across,
        normalize=_read_normalize(item["id"].get("normalize", [])) if "id" in item else (),
        declaration=match["declaration"],
        endings=_read_ending(match),
        name_child="" if path else name_child,
        name_path=path,
        **_each_fields(children),
        body_child=match.get("body_child", ""),
        outside_body=frozenset(match.get("outside_body", ())),
        holder=match.get("holder", ""),
        encloses_for=tuple(match.get("encloses_for", ())),
        has_child=tuple(c["has_child"] for c in where if "has_child" in c),
        within=tuple(_within_entries(c["within"]) for c in where if "within" in c),
        not_within=_within_entries([t for c in where for t in c.get("not_within", ())]),
        id_argument=argument or "",
        id_qualified=scope_at is not None,
        name_matches=name_matches,
        where=_table_conditions(
            where, tables, patterns, "name_matches", named=named, fills=_TABLE_FILLS
        ),
    )


def _check_map_match(item: Mapping[str, Any], match: Mapping[str, Any]) -> None:
    """Refuses a map rule whose match keys or ``in`` a map rule does not take."""
    if (
        "in" in item
        or not set(match) <= {"node_type", "where", "follow", "unless", "unless_matched"}
        or "node_type" not in match
    ):
        raise _Unsupported(
            "a map rule is not a rule with match.node_type, optional where, follow, unless and "
            "unless_matched, and no in"
        )
    if {"line", "values"} & set(item):
        raise _Unsupported("a map rule takes no line and no values")
    if "unless_matched" in match and "follow" not in match:
        raise _Unsupported("match.unless_matched needs match.follow")


def _check_map_withholds(
    emits: list[Mapping[str, Any]], withholds: list[Any], follow: list[tuple[str, Any]]
) -> None:
    """Refuses a withholding map rule that emits more than one withhold of a known end."""
    if withholds and (
        len(emits) != 1
        or withholds[0] not in _MAP_ENDS
        or ("matched_node" in withholds and not follow)
    ):
        raise _Unsupported(
            "a map rule that withholds emits one withhold, this_node or matched_node, and nothing "
            "else; matched_node needs match.follow"
        )


def _check_map_edge_type(edge: EdgeSpec, given: set[Any], tried: set[str]) -> None:
    """Refuses an edge end whose type is a placeholder no in_table step outside a try gives."""
    typed = [t for t in (edge.to_type, *edge.types) if "{" in t]
    found = PLACEHOLDER.fullmatch(edge.types[0]) if len(edge.types) == 1 else None
    end = "to" if edge.start else "from"
    if typed and found is not None and found[1] in tried:
        raise _Unsupported(
            f"the {end} end's type {typed[0]} comes from an "
            "in_table step inside a try, which can leave it unset; an end takes a type only "
            "from an in_table step outside any try"
        )
    if typed and found is not None and edge.into is not None:
        # The boundary check reads the end's types at load, which a table value is not.
        raise _Unsupported(
            f"the {end} end's type {typed[0]} comes from a table, and such an end takes no boundary"
        )
    if typed and (found is None or found[1] not in given):
        raise _Unsupported(
            f"the {end} end's type {typed[0]} is not one {{name}} "
            "that an in_table step's value gives, as the one item of types; an end takes a "
            "type from a capture only through a table"
        )


def _map_marks(attributes: list[Mapping[str, Any]], nodes: list[str]) -> list[Mapping[str, Any]]:
    """The attributes a map rule writes beside its node; refuses any but a resolution there."""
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
    return marks


def _check_map_emits(
    emits: list[Mapping[str, Any]],
    nodes: list[str],
    edges: list[EdgeSpec],
    attributes: list[Mapping[str, Any]],
    withholds: list[Any],
    block: Any,
) -> None:
    """Refuses a map rule that emits other than one typed node with a template id, or edges and
    attributes with no id."""
    if (
        len(nodes) + len(edges) + len(attributes) + len(withholds) != len(emits)
        or len(nodes) > 1
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
        or (nodes and edges)
        or (not nodes and block is not None)
        or (nodes and not (isinstance(block, Mapping) and set(block) == {"template"}))
    ):
        raise _Unsupported(
            "a map rule emits one node with a type and an id from one template, or edges and "
            "attributes and no id"
        )


def _map_writes(
    attributes: list[Mapping[str, Any]], nodes: list[str]
) -> tuple[tuple[str, Any, Any], ...]:
    """The attributes a map rule with no node writes, each with its target end; refuses one
    that is not a name and a template with an optional known target."""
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
    return writes


def _build_map(pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]) -> Rule:
    """A rule that reads the map: it fires on each node of ``match.node_type`` or a type below it
    that its ``where`` holds for and no ``unless`` chain reaches a node from, once for each node
    its ``follow`` steps reach that no ``unless_matched`` chain reaches a node from."""
    match, emits = item["match"], item["emits"]
    _check_map_match(item, match)
    where = _read_where(match.get("where", []), tables)
    if not all(isinstance(condition, IdMatches | InTable) for condition in where):
        raise _Unsupported(
            "the match.where of a map rule holds only id_matches, in_table and not_in_table "
            "conditions"
        )
    withholds = [emit["withhold"] for emit in emits if "withhold" in emit]
    unplaced = "a map rule that withholds takes no place step" if withholds else ""
    follow = _read_follow(match.get("follow", []), unplaced, tables)
    _check_map_withholds(emits, withholds, follow)
    nodes = node_types(item)
    edges = [_read_map_edge(emit["edge"], bool(follow)) for emit in emits if "edge" in emit]
    given = {value[1] for name, value in follow if name == "in_table" and value[1]}
    tried = _table_values(follow) - given
    for edge in edges:
        _check_map_edge_type(edge, given, tried)
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    marks = _map_marks(attributes, nodes)
    block = item.get("id")
    _check_map_emits(emits, nodes, edges, attributes, withholds, block)
    templates = tuple((str(a["name"]), str(a["template"])) for a in marks)
    writes = _map_writes(attributes, nodes)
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
        yields_to=tuple(item.get("yields_to", ())),
    )


def _read_in_table(value: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]) -> Any:
    """An ``in_table`` step's capture, the name its value goes under or ``""``, and the table it
    names among ``tables``; refuses a table no pack declares."""
    if value["table"] not in tables:
        raise _Unsupported(
            f"the follow step in_table names the table {value['table']}, which no tables "
            "key of the rutter or a rutter it depends on declares"
        )
    return (value["capture"], value.get("value", ""), tables[value["table"]])


def _read_prefixes(value: Mapping[str, Any]) -> Any:
    """A ``prefixes`` step's values in order; refuses a node template that does not name its
    ``as``."""
    if value["as"] not in PLACEHOLDER.findall(value["node"]):
        raise _Unsupported(
            f"the node template of the follow step prefixes does not name {{{value['as']}}}"
        )
    rest = value.get("rest", {"as": "", "each_part": ""})
    return (
        *(value["of"], value["on"], value["as"], value["node"]),
        bool(value.get("every", False)),
        value.get("join", value["on"]),
        *(rest["as"], rest["each_part"]),
    )


def _check_inner_steps(name: str, value: Any) -> None:
    """Refuses a ``try`` or ``not`` that is not a list of follow steps the pack schema allows."""
    if not isinstance(value, list) or not value:
        raise _Unsupported(f"{name} is not a list of follow steps")
    # The schema checks a step in follow or a chain; one inside try or not only here.
    for inner in value:
        error = best_match(_follow_step_schema().iter_errors(inner))
        if error is not None:
            where = "".join(f"[{k}]" if isinstance(k, int) else f".{k}" for k in error.path)
            raise _Unsupported(
                f"a step inside {name} is not a follow step the rutter schema allows: "
                f"{where.lstrip('.') or 'the step'}: {error.message}"
            )


def _read_follow_value(
    name: str, value: Any, unplaced: str, tables: Mapping[str, Mapping[str, str]], walked: bool
) -> Any:
    """The value one follow step named ``name`` is kept with, as ``_read_follow`` describes it.
    ``walked`` is whether the step before it leaves an edge to read."""
    if name == "id_matches":
        value = (value, _regex(value, compile_unfilled))
    elif name == "ancestors":
        value = tuple(value)
    elif name == "in_table":
        value = _read_in_table(value, tables)
    elif name == "prefixes":
        value = _read_prefixes(value)
    elif name == "first_ancestor":
        for chain in value["until"]:
            _check_inner_steps(f"{name}.until", chain)
        chains = tuple(tuple(_read_follow(c, _UNPLACED_UNTIL, tables)) for c in value["until"])
        value = (tuple(value["kinds"]), value["order"], chains)
    elif name in ("try", "not"):
        _check_inner_steps(name, value)
        inside = unplaced or (_UNPLACED_NOT if name == "not" else "")
        value = tuple(_read_follow(value, inside, tables, walked and name == "try"))
    return value


def _read_follow(
    steps: list[Mapping[str, Any]],
    unplaced: str = "",
    tables: Mapping[str, Mapping[str, str]] = _NO_TABLES,
    walked: bool = False,
) -> list[tuple[str, Any]]:
    """A map rule's follow steps, each as its name and value; a ``try`` holds its own steps, an
    ``id_matches`` its expression and that expression compiled before its values are known, and an
    ``in_table`` its capture, the name its value goes under or ``""``, and the table it names among
    ``tables``. ``unplaced``, when given, is the reason a ``place`` step at any depth is refused.
    ``walked`` is whether the steps are those of a ``try`` right after a step that walks or reads an
    edge, whose first step may be an ``edge_attribute`` on that edge."""
    follow: list[tuple[str, Any]] = []
    for step in steps:
        ((name, value),) = step.items()
        first = walked and name == "edge_attribute"
        on_edge = follow[-1][0] in (*_WALKS, *_ON_EDGE) if follow else first
        if name in _ON_EDGE and not on_edge:
            raise _Unsupported(f"the follow step {name} comes right after an edge step")
        if name == "place" and unplaced:
            raise _Unsupported(unplaced)
        follow.append((name, _read_follow_value(name, value, unplaced, tables, on_edge)))
    return follow


@cache
def _follow_step_schema() -> Draft202012Validator:
    """A validator of one follow step, as the pack schema gives it at the top of follow."""
    schema = _schema(PACK_FILE_SCHEMA)
    return Draft202012Validator({_DEFS: schema[_DEFS], "$ref": "#/$defs/followStep"})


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

#: Why a ``place`` step inside a ``not`` is refused: a side walk places nothing.
_UNPLACED_NOT = "the follow step place sits outside not"
#: The same inside an ``until`` chain, which only tests an ancestor.
_UNPLACED_UNTIL = "the follow step place sits outside until"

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
            not {"template"}
            <= set(c)
            <= {"template", "type", "types", "on_miss", "on_miss_type", "boundary"}
            or not isinstance(c["template"], str)
            or not _types_ok(c)
            for c in composed
        )
    ):
        raise _Unsupported(
            "an edge of a map rule does not run between this_node or matched_node and one of them "
            "or a template with type or types, on_miss, on_miss_type and boundary; matched_node "
            "needs match.follow"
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
        miss_type=_read_miss_type(part),
        attributes=attributes,
    )


def _edge_templates(
    edge: Mapping[str, Any],
    refused: str = "an edge's attributes are not each a name and a template",
) -> tuple[tuple[str, str], ...]:
    """An edge's attributes, each its name and its template, by name."""
    given = edge.get("attributes", {})
    if not isinstance(given, Mapping) or not all(
        isinstance(name, str)
        and isinstance(value, Mapping)
        and set(value) == {"template"}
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
    if (
        not isinstance(given, Mapping)
        or len(read) != len(given)
        or any(not isinstance(name, str) or source is None for name, source in read)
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


def _reference_fields(item: Mapping[str, Any], match: Mapping[str, Any]) -> list[str]:
    """A reference rule's ``name_child`` fields, one or a name and a member; refuses a rule that is
    not a file rule with edges only."""
    child = match.get("name_child")
    fields = child if isinstance(child, list) else []
    if isinstance(child, str):
        fields = [child]
    if (
        set(item) != _RULE_KEYS - {"id"}
        or item["reads"] != "file"
        or not set(match)
        <= {
            *("reference", "name_child", "filetype", "file", "ending"),
            *("skip_names", "whole_written", "where", "each"),
        }
        or "filetype" not in match
        or not fields
        or not all(isinstance(field, str) for field in fields)
        or any("edge" not in emit for emit in item["emits"])
    ):
        raise _Unsupported(
            "a reference rule is not a file rule with in, match.reference, match.name_child, "
            "match.filetype and edges only, and no id"
        )
    if len(fields) > 2:
        raise _Unsupported(
            "the name_child of a reference rule is one field, or a name and a member"
        )
    if ITSELF in fields and len(fields) > 1:
        raise _Unsupported(f"name_child: {ITSELF} is the whole matched node, so it stands alone")
    return fields


def _reference_where(match: Mapping[str, Any]) -> Any:
    """A reference rule's ``match.where``; refuses a condition other than name_matches, within,
    not_within, in_table and not_in_table."""
    where = match.get("where", [])
    if not isinstance(where, list) or not all(
        isinstance(c, Mapping)
        and len(c) == 1
        and set(c) <= {"name_matches", *_ANCESTRY, *_TABLE_CONDITIONS, *FLOW_TESTS}
        and all(
            isinstance(c[k], list) and c[k] and all(_within_entry(t) is not None for t in c[k])
            for k in _ANCESTRY & set(c)
        )
        for c in where
    ):
        raise _Unsupported(
            "the match.where of a reference rule holds only name_matches, within, not_within, "
            "tested, not_tested, bound_by, maybe_bound_by, ever_bound_by, in_table and "
            "not_in_table conditions, "
            "within and not_within each a list of tree "
            "node types, each alone or as {type, field} with an optional direct: true and an "
            "optional with of a field and a kind, a text or both"
        )
    return where


def _reference_argument(edge: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """A reference edge's argument and its qualified argument, each ``None`` when not given;
    refuses an edge whose ends a reference rule does not take."""
    end = edge.get("to")
    source = end.get("from") if isinstance(end, Mapping) else None
    scope_at = _qualified_argument(source)
    argument = _argument(source, "argument") or scope_at
    start = edge.get("from")
    if (
        set(edge) - {"attributes"} != {"kind", "from", "to"}
        or (start != "enclosing_declaration" and not _template_end(start))
        or not isinstance(end, Mapping)
        or not set(end)
        <= {
            *("type", "types", "on_miss", "on_miss_name", "resolve", "fallback", "separator"),
            *("from", "template", "boundary", "imports_table", "on_miss_type"),
        }
        or ("from" in end and argument is None)
        or not _types_ok(end)
    ):
        raise _Unsupported(
            "an edge of a reference rule does not run from enclosing_declaration or a template "
            "to an end of type or types, resolve, separator, on_miss, on_miss_type, boundary and "
            "imports_table, and from a call's argument or a template"
        )
    stepless = not {"resolve", "fallback"} & set(end)
    if "imports_table" in end and {"template", "from"} & set(end) and stepless:
        raise _Unsupported(
            "an end's imports_table names the table resolve and fallback read, and a template or "
            "argument end without them reads no table"
        )
    return argument, scope_at


def _reference_templates(
    edge: Mapping[str, Any], children: Any, groups: set[str]
) -> tuple[Any, Any, tuple[tuple[str, str], ...]]:
    """A reference edge's to template, from template and attributes; refuses a template naming a
    value the rule does not give."""
    end, start = edge["to"], edge["from"]
    to_template = end.get("template")
    from_template = start["template"] if isinstance(start, Mapping) else None
    names = set(PLACEHOLDER.findall(f"{to_template or ''}{from_template or ''}"))
    given = edge.get("attributes")
    written = {
        name
        for value in (given.values() if isinstance(given, Mapping) else ())
        if isinstance(value, Mapping) and isinstance(value.get("template"), str)
        for name in PLACEHOLDER.findall(value["template"])
    }
    if children is None and FIRE_INDEX in names | written:
        raise _Unsupported("a template naming index needs match.each")
    if (
        to_template is not None and ("from" in end or not isinstance(to_template, str))
    ) or not names <= _REFERENCE_VALUES | groups:
        raise _Unsupported(
            "a template end of a reference rule names only enclosing_type, enclosing_method, "
            "line, the named groups of its name_matches conditions, the captures of its tested "
            "and bound_by conditions, and with match.each its pattern's group and index"
        )
    refused = (
        "an edge attribute of a reference rule is a template naming only enclosing_type, "
        "enclosing_method, line, the named groups of its name_matches conditions, and with "
        "match.each its pattern's group and index"
    )
    attributes = _edge_templates(edge, refused)
    named = _REFERENCE_VALUES | groups
    if any(not set(PLACEHOLDER.findall(t)) <= named for _, t in attributes):
        raise _Unsupported(refused)
    return to_template, from_template, attributes


def _reference_edge(
    edge: Mapping[str, Any],
    children: Any,
    groups: set[str],
    tables: Mapping[str, Mapping[str, str]],
) -> EdgeSpec:
    """The edge spec of one edge of a reference rule; refuses an edge the rule does not take."""
    argument, scope_at = _reference_argument(edge)
    to_template, from_template, attributes = _reference_templates(edge, children, groups)
    end = edge["to"]
    return EdgeSpec(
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
        miss_type=_read_miss_type(end),
        from_template=from_template,
        attributes=attributes,
        qualified=scope_at is not None,
        imports_table=str(end.get("imports_table", "")),
    )


def _build_reference(
    pack: str, item: Mapping[str, Any], tables: Mapping[str, Mapping[str, str]]
) -> Rule:
    """A rule that fires on each tree node of the ``reference`` type: an edge from the node the
    nearest enclosing declaration was given to the name its ``name_child`` writes."""
    match, emits = item["match"], item["emits"]
    fields = _reference_fields(item, match)
    where = _reference_where(match)
    name_matches = _name_matches(where, fields[0])
    groups = {group for _, pattern, _ in name_matches for group in pattern.groupindex}
    flow_tests = _flow_tests(where, groups)
    groups |= {test.fills for test in flow_tests if test.fills}
    children = _read_children(match)
    groups |= _each_given(children, groups | _REFERENCE_VALUES)
    specs = [_reference_edge(emit["edge"], children, groups, tables) for emit in emits]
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
        **_each_fields(children),
        skip_names=_skip_names(match.get("skip_names", ()), tables),
        whole_written=match.get("whole_written") is True,
        name_matches=name_matches,
        flow_tests=flow_tests,
        within=tuple(_within_entries(c["within"]) for c in where if "within" in c),
        not_within=_within_entries([t for c in where for t in c.get("not_within", ())]),
        where=_table_conditions(
            where, tables, (p for _, p, _ in name_matches), "name_matches", fills=_REFERENCE_FILLS
        ),
    )


def _flow_tests(where: Iterable[Mapping[str, Any]], groups: set[str]) -> tuple[FlowTest, ...]:
    """Each condition of a reference rule that reads ``grammar.flow``; refuses a capture another
    condition or the engine makes."""
    found: list[FlowTest] = []
    for key, given in ((k, c[k]) for c in where for k in FLOW_TESTS if k in c):
        fills = str(given.get("as", ""))
        if fills and fills in {*groups, *_REFERENCE_VALUES, *(t.fills for t in found)}:
            raise _Unsupported(f"{key} gives the capture {fills}, which the rule already has")
        found.append(FlowTest(key, given["child"], frozenset(given.get("types", ())), fills))
    return tuple(found)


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
                f"skip_names names the table {entry['table']}, which no tables key of the rutter "
                "or a rutter it depends on declares"
            )
    return frozenset(names)


def _check_attribute_keys(item: Mapping[str, Any], shape: str, each: Any) -> None:
    """Refuse an attribute or annotation rule that is not a file rule with ``in``,
    ``match.filetype`` and one ``applies_to`` condition, or whose ``match`` holds another key."""
    match = item["match"]
    where = match.get("where")
    if (
        set(item) | {"id"} != _RULE_KEYS
        or item["reads"] != "file"
        or not set(match)
        <= {
            *(shape, "filetype", "where"),
            *(("each",) if each is not None else ()),
            *(("docblock_across",) if shape == "annotation" else ()),
        }
        or "filetype" not in match
        or not (isinstance(where, list) and len(where) == 1 and set(where[0]) == {"applies_to"})
    ):
        raise _Unsupported(
            f"an {shape} rule is not a file rule with in, match.filetype and one where condition, "
            "applies_to"
        )


def _check_attribute_emits(
    emits: Sequence[Mapping[str, Any]],
    nodes: Sequence[str],
    attributes: Sequence[Any],
    edges: Sequence[EdgeSpec],
    shape: str,
) -> None:
    """Refuse a rule that does not emit one node with a type and attributes, or edges."""
    if (
        len(nodes) + len(attributes) + len(edges) != len(emits)
        or len(nodes) > 1
        or any(emit["node"].keys() != {"type"} for emit in emits if "node" in emit)
        or (edges and (nodes or attributes))
        or (not edges and not nodes)
    ):
        raise _Unsupported(f"an {shape} rule emits one node with a type and attributes, or edges")


def _each_parts(each: Any) -> list[str]:
    """The keys of ``match.each``, refused unless they end in a star with at most one other."""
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
    return parts


def _check_annotation_ends(shape: str, edges: Sequence[EdgeSpec], key: str, each: Any) -> None:
    """Refuse an annotation rule's edge whose ends are not ones an annotation rule may name."""
    ends = _TREE_ENDS | {key} | ({"template"} if each is not None else set())
    if shape == "annotation" and any({e.start, e.finish} - ends for e in edges):
        raise _Unsupported(
            "an annotation rule's edge runs between this_node and enclosing_class, to "
            "{from: {annotation_key: ...}}, or with match.each to {template: ...}"
        )


def _id_block_read(
    block: Any, source: Any, key: str, each: Any, template: Any, wrapped: bool
) -> bool:
    """Whether the id block is from one key, a template with ``match.each``, or a template around
    one key."""
    keyed = _argument(source, key) is not None
    if set(block) <= {"from", "must_be"} and keyed:
        return True
    templated = isinstance(template, str)
    if each is not None and {"template"} <= set(block) <= {"template", "normalize"} and templated:
        return True
    return wrapped and set(block) <= {"from", "template", "normalize"} and keyed and templated


def _attribute_template(
    item: Mapping[str, Any], block: Any, source: Any, key: str, each: Any, shape: str
) -> Any:
    """The id template of the rule, ``None`` when it has none; refused unless the id block is from
    one key, a template with ``match.each``, or a template around one ``annotation_key``."""
    annotation_id = shape == "annotation" and isinstance(block, Mapping)
    template = block.get("template") if annotation_id else None
    wrapped = "from" in block and template is not None if isinstance(block, Mapping) else False
    if each is not None and wrapped:
        raise _Unsupported(
            "with match.each, the id of an annotation rule is from one annotation_key or a "
            "template, not both"
        )
    if "id" in item and not _id_block_read(block, source, key, each, template, wrapped):
        raise _Unsupported(
            f"the id block of an {shape} rule is not from one {key}"
            + (
                ", or a template with match.each or around one annotation_key"
                if shape == "annotation"
                else ""
            )
        )
    if "id" in item and template == "":
        raise _Unsupported(
            "the id template of an annotation rule"
            + (" with match.each" if each is not None else "")
            + " is empty"
        )
    return template


def _check_template_names(
    template: Any,
    steps: Sequence[Any],
    edges: Sequence[EdgeSpec],
    match: Mapping[str, Any],
    parts: Sequence[str],
    each: Any,
) -> None:
    """Refuse a template or normalize step that names what the rule cannot fill."""
    named = set(PLACEHOLDER.findall(template or "")) | set(_step_names(steps))
    named |= {n for e in edges for n in PLACEHOLDER.findall(e.template or "")}
    any_name = {"annotation"} if match.get("annotation") == "*" else set()
    filled = _EACH_FILLED | ({"group"} if "*" in parts[:-1] else set()) | any_name | {FIRE_LINE}
    if each is not None and named - filled:
        raise _Unsupported(
            f"a template or normalize step of an annotation rule with match.each names "
            f"{', '.join(sorted(named - filled))}, which is not key, value, enclosing_type, line, "
            "or group with a star before the last one"
        )
    filled = {"value", "enclosing_type", FIRE_LINE} | any_name
    if each is None and named - filled:
        raise _Unsupported(
            f"a template or normalize step of an annotation rule names "
            f"{', '.join(sorted(named - filled))}, which is not value, enclosing_type, line, or "
            "annotation with annotation: '*'"
        )


def _attribute_reads(
    item: Mapping[str, Any],
    attributes: Sequence[Any],
    nodes: Sequence[str],
    edges: Sequence[EdgeSpec],
    key: str,
    shape: str,
) -> list[tuple[Any, str | None]]:
    """Each attribute's name and the key it reads; refused when a rule that needs an id has none,
    or an attribute is not a name and a key."""
    if "id" not in item and (nodes or any("this_node" in (e.start, e.finish) for e in edges)):
        raise _Unsupported(f"an {shape} rule that emits a node or names this_node needs an id")
    read = [(a.get("name"), _argument(a.get("from"), key)) for a in attributes]
    if any(not isinstance(name, str) or argument is None for name, argument in read) or any(
        "template" in a for a in attributes
    ):
        raise _Unsupported(f"an attribute of an {shape} rule is not a name and an {key}")
    return read


def _check_positions(
    source: Any,
    read: Sequence[tuple[Any, str | None]],
    edges: Sequence[EdgeSpec],
    key: str,
    shape: str,
) -> None:
    """Refuse an annotation key written as a position with a sign or a leading zero."""
    keys = [_argument(source, key), *(a for _, a in read)]
    keys += [e.key for e in edges if e.finish == key]
    keys += [a for e in edges for _, a in e.attributes]
    # A position is written as the reader counts it: no sign and no leading zero.
    odd = sorted(
        k
        for k in set(keys)
        if k is not None and re.fullmatch(r"(?:-?\d+)?", k) and not re.fullmatch(r"0|[1-9]\d*", k)
    )
    if shape == "annotation" and odd:
        raise _Unsupported(
            f"annotation_key '{odd[0]}' is neither a key name nor a position written 0, 1, 2 and on"
        )


def _build_attribute(pack: str, item: Mapping[str, Any]) -> Rule:
    """A rule that fires on each attribute of one class, or each docblock annotation of one name,
    written on one kind of declaration."""
    match, emits = item["match"], item["emits"]
    shape = "annotation" if "annotation" in match else "attribute"
    key = "annotation_key" if shape == "annotation" else "attribute_argument"
    each = match.get("each") if shape == "annotation" else None
    _check_attribute_keys(item, shape, each)
    nodes = node_types(item)
    attributes = [emit["attribute"] for emit in emits if "attribute" in emit]
    edges = [_read_attribute_edge(emit["edge"], shape, key) for emit in emits if "edge" in emit]
    _check_attribute_emits(emits, nodes, attributes, edges, shape)
    parts = _each_parts(each)
    _check_annotation_ends(shape, edges, key, each)
    block = item.get("id", {})
    source = block.get("from") if isinstance(block, Mapping) else None
    template = _attribute_template(item, block, source, key, each, shape)
    normalize = _read_normalize(block["normalize"]) if template and "normalize" in block else ()
    steps = [*normalize, *(step for e in edges for step in e.normalize)]
    _check_template_names(template, steps, edges, match, parts, each)
    read = _attribute_reads(item, attributes, nodes, edges, key, shape)
    _check_positions(source, read, edges, key, shape)
    where = match["where"]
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
        docblock_across=_docblock_across(match),
    )


def _docblock_across(match: Mapping[str, Any]) -> tuple[tuple[str, re.Pattern[str] | None], ...]:
    """Each entry ``match.docblock_across`` lists: a tree node type, alone or as ``{type,
    pattern}`` with the pattern its text must fit; ``()`` when the key is absent."""
    across = match.get("docblock_across", [])
    if "docblock_across" in match and not (
        isinstance(across, list)
        and across
        and all(
            isinstance(e, str)
            and e
            or isinstance(e, Mapping)
            and set(e) == {"type", "pattern"}
            and isinstance(e["type"], str)
            and e["type"]
            and isinstance(e["pattern"], str)
            for e in across
        )
    ):
        raise _Unsupported(
            "match.docblock_across is a list of tree node types, each alone or as {type, pattern}"
        )
    return tuple(
        (e, None) if isinstance(e, str) else (e["type"], _regex(e["pattern"])) for e in across
    )


def _within_entry(entry: object) -> str | FieldStep | None:
    """A ``within`` or ``not_within`` entry read: a tree node type, or a field step from a mapping
    of ``type``, ``field``, an optional ``direct`` and an optional ``with`` of ``field`` and a
    ``kind``, a ``text`` or both; ``None`` for any other value."""
    if isinstance(entry, str):
        return entry or None
    if (
        not isinstance(entry, Mapping)
        or not {"type", "field"} <= set(entry) <= {"type", "field", "direct", "with"}
        or not all(isinstance(entry[k], str) and entry[k] for k in ("type", "field"))
        or not isinstance(entry.get("direct", False), bool)
    ):
        return None
    test = entry.get("with")
    if test is None:
        return entry["type"], entry["field"], entry.get("direct", False), None
    if (
        not isinstance(test, Mapping)
        or not {"field"} < set(test) <= {"field", "kind", "text"}
        or not all(isinstance(v, str) and v for v in test.values())
    ):
        return None
    text = test.get("text")
    pattern: re.Pattern[str] | str | None = None
    if text is not None:
        # A text naming a capture is compiled once its value is known; here only checked.
        pattern = text if value_names(text) else _regex(text)
        if value_names(text):
            _regex(text, compile_unfilled)
    with_test = (test["field"], test.get("kind", ""), pattern)
    return entry["type"], entry["field"], entry.get("direct", False), with_test


def _within_entries(entries: Sequence[object]) -> frozenset[str | FieldStep]:
    """The entries ``_within_entry`` reads, each already checked."""
    return frozenset(p for p in map(_within_entry, entries) if p is not None)


def _name_matches(
    where: list[Mapping[str, Any]], name_child: str | None, path: bool = False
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
        elif path:
            raise _Unsupported(
                "a name_matches condition written as a pattern alone tests a name_child of one "
                "field or node type, and this name_child is a path; write it as {child, pattern}"
            )
        elif name_child is None:
            raise _Unsupported("a name_matches condition needs match.name_child")
        else:
            found.append((name_child, _regex(condition), 0))
    return tuple(found)


def _table_given(key: str, given: object) -> tuple[str, str, str, re.Pattern[str] | None]:
    """The table, capture, fill and pattern of one ``key`` condition's value, ``given``; refuses a
    value of any other shape."""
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
    return table, capture, fill, pattern


def _check_table_given(
    key: str,
    read: tuple[str, str, str, re.Pattern[str] | None],
    tables: Mapping[str, Mapping[str, str]],
    fills: frozenset[str],
    groups: set[str],
    kind: str,
    named: bool,
) -> None:
    """Refuses a ``key`` condition read as ``read`` whose table, fill or capture the rule cannot
    give."""
    table, capture, fill, pattern = read
    if table not in tables:
        raise _Unsupported(
            f"{key} names the table {table}, which no tables key of the rutter or a rutter it "
            "depends on declares"
        )
    if fill and fill not in fills:
        raise _Unsupported(
            f"{key} names the fill {fill}, which this kind of rule does not give a table condition"
        )
    if pattern is not None and capture not in pattern.groupindex:
        raise _Unsupported(f"{key} names the capture {capture}, which its pattern does not define")
    if capture and not fill and capture not in groups:
        raise _Unsupported(
            f"{key} names the capture {capture}, which no {kind} pattern of the rule's "
            "where defines"
        )
    if not capture and not fill and not named:
        raise _Unsupported(
            f"{key} with no capture needs a string match.name_child; with a list, test a capture"
        )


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
            read = _table_given(key, condition[key])
            _check_table_given(key, read, tables, fills, groups, kind, named)
            table, capture, fill, pattern = read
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


def _qualified_argument(source: object) -> str | None:
    """The position a source ``{argument: N, qualified: true}`` names, or ``None``."""
    if not isinstance(source, Mapping) or source.get("qualified") is not True:
        return None
    return _argument({k: v for k, v in source.items() if k != "qualified"}, "argument")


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
        and {"template"} <= set(end) <= {"template", "normalize", "type"}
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
            edge["kind"],
            "",
            False,
            None,
            None,
            template,
            (),
            start,
            "template",
            to_type=end.get("type", ""),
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


def _pattern_tree_id(source: Any, template: Any) -> str:
    """The id of a pattern id block: its template, or its one source as a placeholder; refuses a
    `from` that is a list, missing or not a name."""
    if not (isinstance(source, str) and PLACEHOLDER.fullmatch(f"{{{source}}}")):
        if isinstance(source, list):
            raise _Unsupported("an id pattern reads one source, a name and not a list")
        if source is None:
            raise _Unsupported("an id pattern has no `from` naming the one source it reads")
        raise _Unsupported("an id pattern reads one source, and its `from` is not a name")
    return f"{{{source}}}" if template is None else str(template)


def _listed_tree_id(source: Any, template: Any, each: set[str] | None) -> str | None:
    """The template of an id block over a list of sources, or over one source beside what
    ``each``, the line or the column gives; ``None`` when the template does not name exactly
    those."""
    gates: set[str] = set()
    given: set[str] = set()
    # With match.each, or a template naming line or column, one source and a template naming
    # what each, the line or the column gives beside it.
    placed = {FIRE_LINE, FIRE_COLUMN}
    lined = isinstance(template, str) and bool(placed & set(PLACEHOLDER.findall(template)))
    source = [source] if (each or lined) and isinstance(source, str) else source
    if isinstance(source, list):
        found = [_docblock(s) for s in source if isinstance(s, Mapping)]
        gates = {g for d in found if d is not None for g in _groups(d[0])}
        given = {FIRE_INDEX} if any(d is not None and (d[2] or d[3]) for d in found) else set()
        source = [_qualified(s) if isinstance(s, Mapping) else s for s in source]
    if (
        isinstance(source, list)
        and isinstance(template, str)
        and set(PLACEHOLDER.findall(template)) - given - placed - (each or set()) | gates
        == set(source)
    ):
        return template
    return None


def _tree_id(block: Mapping[str, Any], each: set[str] | None = None) -> str:
    """The id block of a declaration rule as one template over its sources: a name the engine
    fills, a path value, a settings value or a field of the matched node; ``each`` holds the names
    the rule's ``match.each`` gives, which its template may name unlisted."""
    source, template = block.get("from"), block.get("template")
    if "pattern" in block and set(block) <= {"from", "pattern", "template", "normalize"}:
        return _pattern_tree_id(source, template)
    if set(block) <= {"from", "template", "normalize"}:
        if isinstance(source, str) and PLACEHOLDER.fullmatch(f"{{{source}}}") and template is None:
            return f"{{{source}}}"
        listed = _listed_tree_id(source, template, each)
        if listed is not None:
            return listed
    raise _Unsupported(
        "the id block of a declaration rule is not from one source, or from a list with a "
        "template naming each and maybe line and column, and an optional normalize"
    )


#: Each of these gives ``index``, one fire per item; a rule takes at most one.
_ONE_INDEX = (
    "a rule takes at most one of match.each, a docblock source with each: true, and a split"
)

_EACH_SHAPE = (
    "match.each of a declaration or reference rule is {child: <field or path>, of: [<node "
    "types>], pattern: <pattern>}, and maybe through: [<node types>]"
)

#: What ``match.each`` reads: the field or path, the node types, the pattern and the types it
#: walks through.
_Children = tuple[str | list[str], list[str], re.Pattern[str], list[str]]


def _read_children(
    match: Mapping[str, Any],
) -> _Children | None:
    """A declaration or reference rule's ``match.each``: the field or path it reads, the node
    types it fires on, its pattern, which has one named group, and the types it walks through;
    ``None`` without it."""
    if "each" not in match:
        return None
    each = match["each"]
    child, of = (each.get("child"), each.get("of")) if isinstance(each, Mapping) else (None, None)
    steps = child if isinstance(child, list) else [child]
    through = each.get("through", []) if isinstance(each, Mapping) else []
    if not (
        isinstance(each, Mapping)
        and set(each) - {"through"} == {"child", "of", "pattern"}
        and steps
        and all(isinstance(step, str) and step for step in steps)
        and isinstance(of, list)
        and of
        and isinstance(through, list)
        and all(isinstance(kind, str) and kind for kind in [*of, *through])
    ):
        raise _Unsupported(_EACH_SHAPE)
    pattern = _regex(each["pattern"])
    if len(pattern.groupindex) != 1:
        raise _Unsupported("the pattern of match.each has not exactly one named group")
    read: str | list[str] = [str(step) for step in steps] if isinstance(child, list) else str(child)
    return read, [str(kind) for kind in of], pattern, [str(kind) for kind in through]


def _each_given(children: _Children | None, taken: set[str]) -> set[str]:
    """The names ``match.each`` gives: its pattern's group and ``index``; none without it. A group
    named as one of ``taken``, the line or the index is refused."""
    if children is None:
        return set()
    [group] = children[2].groupindex
    if group in {*taken, FIRE_LINE, FIRE_INDEX}:
        raise _Unsupported(_each_taken(group))
    return {group, FIRE_INDEX}


def _each_taken(group: str) -> str:
    """Why ``match.each``'s group may not take that name."""
    return (
        f"the group of match.each's pattern is named {group}, which the engine or another source "
        "of the rule gives"
    )


def _each_fields(
    children: _Children | None,
) -> dict[str, Any]:
    """The rule's fields that hold its ``match.each``."""
    if children is None:
        return {}
    child, of, pattern, through = children
    path = isinstance(child, list)
    return {
        "each_child": "" if path else child,
        "each_path": tuple(child) if path else (),
        "each_through": frozenset(through),
        "each_of": frozenset(of),
        "each_pattern": pattern,
    }


def _qualified(source: Mapping[str, Any]) -> str:
    """The field a source ``{qualified: <field>}`` names, or the value a docblock source's group
    names."""
    docblock = _docblock(source)
    if docblock is not None:
        return next(iter(_groups(docblock[0])))
    if set(source) != {"qualified"} or not isinstance(source["qualified"], str):
        raise _Unsupported("a source of a declaration rule's id is a name or {qualified: <field>}")
    return source["qualified"]


def _refuse_stray_docblock_keys(found: Mapping[str, Any]) -> None:
    """Refuse an ``each`` or a ``split`` in a source that is no docblock source."""
    if "each" in found:
        raise _Unsupported(
            "each belongs in a docblock source, as {docblock: <pattern>, each: true} or that "
            "wrapped in qualified"
        )
    if "split" in found:
        raise _Unsupported(
            "split belongs in a docblock source, as {docblock: <pattern>, split: {group, on}} "
            "or that wrapped in qualified"
        )


def _docblock(
    source: Mapping[str, Any],
) -> tuple[re.Pattern[str], bool, bool, tuple[str, re.Pattern[str]] | None] | None:
    """The pattern of a source ``{docblock: <pattern>}``, or of one wrapped in ``qualified``,
    whether it is wrapped, its ``each`` and its ``split``; ``None`` for any other source. The
    pattern has one named group."""
    inner = source.get("qualified")
    wrapped = isinstance(inner, Mapping) and set(source) == {"qualified"}
    found: Mapping[str, Any] = inner if wrapped and isinstance(inner, Mapping) else source
    if set(found) - {"each", "split"} != {"docblock"}:
        _refuse_stray_docblock_keys(found)
        return None
    each = found.get("each", False)
    if not isinstance(each, bool):
        raise _Unsupported("the each of a docblock source is true or false")
    pattern = _regex(found["docblock"])
    if len(pattern.groupindex) != 1:
        raise _Unsupported("the pattern of a docblock source has not exactly one named group")
    split = _read_split(found["split"], pattern) if "split" in found else None
    if split and split[2] is not None:
        raise _Unsupported(
            "the item of a split belongs to a text rule; a docblock source's split cuts at on alone"
        )
    if each and split:
        raise _Unsupported(_ONE_INDEX)
    return pattern, wrapped, each, split[:2] if split else None


def _read_split(
    split: object, pattern: re.Pattern[str]
) -> tuple[str, re.Pattern[str], re.Pattern[str] | None]:
    """The group of ``pattern`` a ``split`` names, its separator, and its item pattern or
    ``None``."""
    if not (
        isinstance(split, Mapping)
        and set(split) in ({"group", "on"}, {"group", "on", "item"})
        and all(isinstance(split[k], str) for k in split)
    ):
        raise _Unsupported(
            "a split is one mapping {group: <name>, on: <pattern>} with an optional item: "
            "<pattern>; a rule splits one group"
        )
    if split["group"] not in pattern.groupindex:
        raise _Unsupported(
            f"the split names {split['group']}, which is no named group of the pattern"
        )
    on = _regex(split["on"])
    if on.fullmatch(""):
        raise _Unsupported(
            "the on of a split matches empty text, so write one that takes at least one character"
        )
    if re._parser.parse(on.pattern).getwidth()[1] == 0:  # type: ignore[attr-defined]
        raise _Unsupported(
            "the on of a split takes no character anywhere, so write one that takes at least one "
            "character"
        )
    item = _regex(split["item"]) if "item" in split else None
    if item is not None and len(item.groupindex) > 1:
        raise _Unsupported("the item of a split has more than one named group")
    if item is not None and item.fullmatch(""):
        raise _Unsupported(
            "the item of a split matches empty text, so write one that takes at least one character"
        )
    if item is not None and re._parser.parse(item.pattern).getwidth()[1] == 0:  # type: ignore[attr-defined]
        raise _Unsupported(
            "the item of a split takes no character anywhere, so write one that takes at least one "
            "character"
        )
    return split["group"], on, item


def _groups(pattern: re.Pattern[str] | None) -> tuple[str, ...]:
    """The names of the pattern's named groups; none for no pattern."""
    return tuple(pattern.groupindex) if pattern is not None else ()


def _read_tree_edge(edge: Mapping[str, Any]) -> EdgeSpec:
    """An edge of a declaration rule: from a node end to a node end or to the written names. A node
    end ``{declared: <type>}`` is the node of that type another rule declares at the match."""
    start, end = edge["from"], edge["to"]
    declared = (_declared(start), _declared(end))
    start = "declared" if declared[0] else start
    finish = end if isinstance(end, str) else ""
    if declared[1]:
        finish = "declared"
    if (
        isinstance(end, Mapping)
        and end.get("from") == "qualified_name"
        and set(end) <= {"from", "type", "on_miss"}
    ):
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
        to_type=end.get("type", "") if finish == "qualified_name" else "",
        on_miss=end.get("on_miss", "") if finish == "qualified_name" else "",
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


def _id_key(block: Mapping[str, Any]) -> str:
    """The key path a data rule's id is read from, or ``""`` when its source is no key path."""
    source = block.get("from")
    if not isinstance(source, Mapping):
        return ""
    path = _key_path(source)
    if "value" not in PLACEHOLDER.findall(block.get("template", "{value}")):
        raise _Unsupported("the template of an id from a key does not name {value}, the key's text")
    if "*" in path.split("."):
        raise _Unsupported(f"an id from a key names one key: {path} holds a star")
    return path


def _id_template(block: Mapping[str, Any], entries: bool) -> str:
    """The id block as one template over ``{file_stem}``, ``{key}`` and, for a source that is a
    key of the document, ``{value}``."""
    source, template = block.get("from"), block.get("template")
    if _id_key(block):
        return template or "{value}"
    if source == "file_stem" and template is None:
        return "{file_stem}"
    if source == "key" and template is None and entries:
        return "{key}"
    named = source if source is not None else []
    if isinstance(source, str):
        named = [source]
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


def _where_condition(condition: object) -> Condition | None:
    """The condition one match.where entry names; ``None`` for an in_table or not_in_table, which
    is read with the tables. Refuses any other entry."""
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
        return KeyEquals(found["name"], value, negate)
    if (
        name == "has_key"
        and isinstance(found, dict)
        and set(found) == {"path"}
        and isinstance(found["path"], str)
    ):
        return HasKey(found["path"])
    if name == "id_matches":
        return IdMatches(_regex(found))
    if name == "is_mapping" and isinstance(found, bool):
        return IsMapping(found)
    if name not in _TABLE_CONDITIONS:
        raise _Unsupported(
            "a match.where condition is not a key with name and equals or not_equals, "
            "a has_key with one path, an id_matches, an is_mapping of true or false, or an "
            "in_table or not_in_table"
        )
    return None


def _read_where(
    where: object, tables: Mapping[str, Mapping[str, str]] = _NO_TABLES
) -> tuple[Condition, ...]:
    conditions: list[Condition] = []
    for condition in where if isinstance(where, list) else [None]:
        read = _where_condition(condition)
        if read is not None:
            conditions.append(read)
    listed = where if isinstance(where, list) else []
    patterns = [c.pattern for c in conditions if isinstance(c, IdMatches)]
    return (*conditions, *_table_conditions(listed, tables, patterns, "id_matches"))


#: A group reference as regex tools write one in a replacement: ``$1``, ``${a}``, ``\1`` or
#: ``\g<a>``. ``$$`` is no reference, so ``$$1`` stays as written.
_GROUP_REFERENCE = re.compile(r"\$\$|\$(\d+)|\$\{(\w+)\}|\\(\d+)|\\g<(\w+)>")


def _group_reference(made: str, pattern: re.Pattern[str]) -> str | None:
    """The first reference in ``made`` to a group the pattern has, by number, 0 the whole match,
    or by name; ``None`` when there is none, so other text, as ``$5.00``, stays literal."""
    for found in _GROUP_REFERENCE.finditer(made):
        name = next((g for g in found.groups() if g is not None), None)
        if name is None:
            continue
        if name.isdigit() and int(name) <= pattern.groups or name in pattern.groupindex:
            return found.group()
    return None


def _read_normalize(normalize: object) -> tuple[tuple[re.Pattern[str], str], ...]:
    steps = []
    for step in normalize if isinstance(normalize, list) else [None]:
        if not isinstance(step, dict) or set(step) != {"replace", "with"}:
            raise _Unsupported("a normalize step is not a replace and a with")
        if not isinstance(step["with"], str):
            raise _Unsupported("a normalize step has a replacement that is not a string")
        pattern = _regex(step["replace"])
        reference = _group_reference(step["with"], pattern)
        if reference is not None:
            raise _Unsupported(
                f"a normalize step's with '{step['with']}' holds the group reference "
                f"{reference} to a group of its pattern, and with is literal text where only "
                "{name} is filled; capture the part in the rule's pattern and write it as "
                "{name}, or split the step"
            )
        steps.append((pattern, step["with"]))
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
    end = None
    if isinstance(edge, dict):
        if "this_node" not in (edge.get("from"), edge.get("to")):
            raise _Unsupported("an edge of a data rule joins this_node to one other end")
        end = edge.get("from") if flipped else edge.get("to")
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


def _read_list_end(
    kind: str, end: dict[str, Any], source: list[object], template: str | None, to_type: Any
) -> EdgeSpec:
    """The data rule's edge whose end reads a list source; refused unless it has a template, at
    most one each part and where conditions the list form takes."""
    parts = tuple(_read_part(part) for part in source) or (("file", ""),)
    where = end.get("where", [{"listed_at": None}])
    refused = "an edge end takes a key, or a list source with a template and at most one each, "
    refused += "or from: [] with a template alone, and where conditions "
    refused += "listed_at, matches (a glob on each key) and not_matches (a glob on each key)"
    listed, _, matches, not_matches = _edge_where(where, refused)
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
        kind,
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


def _read_key_end(
    kind: str, end: dict[str, Any], source: object, template: str | None, to_type: Any
) -> EdgeSpec:
    """The data rule's edge whose end reads a key, or text; refused on a listed_at condition or
    an each that is not true or false."""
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
        kind,
        path,
        end.get("each", False),
        matches,
        pattern,
        template,
        (),
        not_matches=tuple(not_matches),
        to_type=to_type,
    )


def _read_forward_end(edge: object) -> EdgeSpec:
    end = edge.get("to") if isinstance(edge, dict) else None
    # on_miss and boundary were taken off by _read_edge; the author wrote them on this end.
    extra = sorted(set(end) - set(_DATA_END)) if isinstance(end, dict) else []
    if extra and isinstance(edge, dict) and edge.get("from") == "this_node":
        raise _Unsupported(
            f"an edge end of a data rule does not take {', '.join(extra)}; it takes "
            f"{', '.join(_DATA_END[:-1])} and {_DATA_END[-1]}"
        )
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
        return _read_list_end(edge["kind"], end, source, template, to_type)
    return _read_key_end(edge["kind"], end, source, template, to_type)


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
