"""Parse a source file with the grammar its pack pins, and read full names from the tree.

The engine knows no language. The grammar's distribution, module and function names come from a
pack's ``grammar`` block, built from its ``language`` value where the block leaves them out, and
every tree node type read here comes from a pack.
"""

from __future__ import annotations

import importlib
import re
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from tree_sitter import Language, Node, Parser, Tree

from periplus.engine.flow import Flow
from periplus.engine.pattern import reshape
from periplus.errors import ExitCode, Problem
from periplus.manifest import MANIFEST_FILENAME, LoadedPack

__all__ = [
    "AnnotationSyntax",
    "Grammar",
    "GrammarName",
    "ImportRule",
    "STEPS",
    "ParsedFile",
    "Step",
    "argument_of",
    "column_of",
    "grammar_problems",
    "line_of",
    "literal_of",
    "named_grammar",
    "parse_file",
    "resolve_name",
    "text_of",
]

#: Each byte of a comment but a line break.
_NOT_A_BREAK = re.compile(rb"[^\n]")

#: A resolution step as a rutter declares it: its kind, and its argument or ``""``.
Step = tuple[str, str]

#: Each step kind, and whether it takes an argument.
STEPS = {
    "full_if_prefixed": True,
    "bound_first_segment": False,
    "prefix_with": True,
    "prefix_bare_with": True,
    "lookup_last_segment_in": True,
    "as_written": False,
}


def _bound_first_segment(written: str, separator: str, bindings: Mapping[str, str]) -> str | None:
    """The bound target of the name's first segment joined with the rest; ``None`` when unbound."""
    first, _, rest = written.partition(separator) if separator else (written, "", "")
    if first in bindings:
        return separator.join(part for part in (bindings[first], rest) if part)
    return None


def _last_segment_value(written: str, separator: str, table: Mapping[str, str]) -> str | None:
    """The value ``table`` holds for the name's last segment; ``None`` when it holds none."""
    segment = written.split(separator)[-1] if separator else written
    if segment in table:
        return table[segment]
    return None


def _apply_step(
    kind: str,
    argument: str,
    written: str,
    separator: str,
    bindings: Mapping[str, str],
    values: Mapping[str, str],
    tables: Mapping[str, Mapping[str, str]],
) -> str | None:
    """The name one step gives; ``None`` when the step does not hold."""
    if kind == "full_if_prefixed" and written.startswith(argument):
        return written.removeprefix(argument)
    if kind == "bound_first_segment":
        bound = _bound_first_segment(written, separator, bindings)
        if bound is not None:
            return bound
    if kind == "lookup_last_segment_in":
        looked_up = _last_segment_value(written, separator, tables.get(argument, {}))
        if looked_up is not None:
            return looked_up
    bare = kind == "prefix_bare_with" and not (separator and separator in written)
    if (kind == "prefix_with" or bare) and argument in values:
        return separator.join(part for part in (values[argument], written) if part)
    if kind == "as_written":
        return written
    return None


def resolve_name(
    written: str,
    steps: Sequence[Step],
    separator: str,
    bindings: Mapping[str, str],
    values: Mapping[str, str],
    *,
    tables: Mapping[str, Mapping[str, str]],
) -> str | None:
    """The name the first step that holds gives; ``None`` when none holds.

    ``full_if_prefixed`` holds when the name starts with its text and gives the rest.
    ``bound_first_segment`` holds when ``bindings`` holds the name's first segment and gives the
    bound target joined with the remaining segments. ``prefix_with`` holds when ``values`` holds
    the value it names and gives that value joined with the name, an empty part left out.
    ``prefix_bare_with`` does the same for a name that does not hold the separator.
    ``lookup_last_segment_in`` holds when the name's last segment is a key of the table of
    ``tables`` it names and gives that key's value alone. ``as_written`` always holds.
    """
    for kind, argument in steps:
        name = _apply_step(kind, argument, written, separator, bindings, values, tables)
        if name is not None:
            return name
    return None


@dataclass(frozen=True, slots=True)
class ImportRule:
    """One ``imports`` entry of a pack file.

    ``declaration`` and ``group`` are the tree node types of an import and of its grouped form,
    and ``clause`` the node that binds one name. ``facts`` pairs a fact's name with the tree field
    it names, read on the clause or else on the declaration. The rest is the entry's ``bind``:
    ``names`` are the sources of the bound name, tried in order, each a fact, ``last_segment`` or
    ``path``; ``normalize`` reshapes the name; a fact whose text is in ``unbound_aliases`` binds
    nothing; ``prefix_from_group`` joins a clause of the grouped form to the declaration's written
    prefix; ``strip_prefix`` is stripped from the path's front; and a declaration or clause where
    the field of the fact ``skip_when`` is set binds nothing. With ``keep_when``, a fact and a
    pattern, a clause binds only when the whole text of the fact's field fits the pattern. A fact
    of ``leading``, which an import without a group writes once, is read on its first clause for
    each later one. ``table`` names the import table the entry binds into, ``""`` for the default
    one. ``source`` names the pack and the file that declare the entry, as ``pack/file``.
    """

    declaration: str
    group: str | None
    clause: str
    facts: tuple[tuple[str, str], ...]
    names: tuple[str, ...] = ()
    prefix_from_group: bool = False
    strip_prefix: str = ""
    skip_when: str = ""
    keep_when: tuple[str, re.Pattern[str]] | None = None
    leading: frozenset[str] = frozenset()
    normalize: tuple[tuple[re.Pattern[str], str], ...] = ()
    unbound_aliases: frozenset[str] = frozenset()
    table: str = ""
    source: str = ""


@dataclass(frozen=True, slots=True)
class AnnotationSyntax:
    """How a pack writes an annotation in a comment, compiled from its ``identity.annotation``.

    ``start`` finds an annotation at the start of a comment line, with its name in group
    ``name_group``. ``quoted`` reads a quoted text whole and ``nested`` a nested annotation whose
    body is one quoted text, each giving that text in group 1. ``arguments`` and ``groups`` are
    each an opening and a closing mark; ``quote``, ``key_value`` and ``entry_separator`` are one
    mark each; ``margin`` holds the characters stripped around a key or a value.
    """

    start: re.Pattern[str]
    name_group: int
    quoted: re.Pattern[str]
    nested: re.Pattern[str]
    arguments: str
    groups: str
    quote: str
    key_value: str
    entry_separator: str
    margin: str


@dataclass(frozen=True, slots=True)
class GrammarName:
    """How a pinned grammar is loaded: ``language`` as a message names it, the ``module`` imported,
    and the ``functions`` of the module tried in order for the language."""

    language: str
    module: str
    functions: tuple[str, ...]

    @classmethod
    def of(cls, grammar: Mapping[str, object]) -> GrammarName:
        """The names of a pack's ``grammar`` block, each left out taken as ``named_grammar`` gives
        it; the default function falls back to ``language`` when the module lacks it."""
        named = named_grammar(grammar)
        language, function = str(named["language"]), str(named["function"])
        functions = (function, "language") if function == f"language_{language}" else (function,)
        return cls(language, str(named["module"]), functions)


def named_grammar(grammar: Mapping[str, object]) -> dict[str, object]:
    """The ``grammar`` block with ``distribution``, ``module`` and ``function`` each given: one it
    leaves out is ``<provider>-<language>``, ``tree_sitter_<language>`` or
    ``language_<language>``."""
    language = grammar["language"]
    defaults = {
        "distribution": f"{grammar['provider']}-{language}",
        "module": f"tree_sitter_{language}",
        "function": f"language_{language}",
    }
    return {**grammar, **{key: value for key, value in defaults.items() if key not in grammar}}


@dataclass(frozen=True, slots=True)
class Grammar:
    """What the pack that owns a file type says about its tree and its names.

    ``parts`` and ``separator`` build a full name, and ``resolve`` holds the steps that turn a
    written name into a full one. ``namespace`` is the node type that declares a
    namespace and ``namespace_name`` the field holding its name; ``namespace_value`` names instead
    the value of the file's table that is its one namespace. ``written`` holds the node types
    of a name written in source.

    ``attribute`` is the node type of an attribute and ``attribute_list`` the node that holds it on
    a declaration; ``arguments`` is the field of its arguments, ``argument`` the node type of one,
    and ``argument_name`` the field of a named argument's name. ``literals`` are the node types of
    a text literal and ``literal_content`` the node type of its text. Each is empty when the pack
    declares no attribute. ``comment`` is the node type of a comment, empty when none is declared.
    ``annotation`` is how an annotation is written, ``None`` when none is declared, and
    ``comment_run`` the pattern each comment of a docblock written as a run of comments fits,
    ``None`` when a docblock is one comment.
    ``call_arguments`` is the field of a call's arguments, or the node type of the child holding
    them on a call without that field. ``call_argument`` is the node type of
    one, and each named child that is not an extra is one when it is empty; ``call_argument_name``
    is the field of a named argument's name. ``call_literals`` are the node types of a call's text
    literal, ``call_literal_content`` those of its text, and ``call_literal_delimiters`` those of
    its children that are skipped.

    ``flow`` is how the language writes a test, a branch and a binding, ``None`` when the block
    does not say.
    ``constant_access`` is the node type of a class constant access, ``constant_scope`` the types
    its first named child, the scope, may have, and ``constant_name`` those of its last, the name.
    ``constant_enclosing`` holds the scope texts that stand for the enclosing class; any other
    scope that is not a written name stands for no class, and the argument for no text.
    ``constant_names_scope`` holds the constant names whose access stands for its scope's name.
    ``constant_declaration`` is the node type of one class constant declaration, and
    ``constant_declared_name`` and ``constant_value`` the types of its first and last named child.
    """

    name: GrammarName
    parts: tuple[str, ...]
    separator: str
    namespace: str
    namespace_name: str
    written: frozenset[str]
    imports: tuple[ImportRule, ...]
    attribute: str = ""
    attribute_list: str = ""
    arguments: str = ""
    argument: str = ""
    argument_name: str = ""
    literals: frozenset[str] = frozenset()
    literal_content: str = ""
    comment: str = ""
    resolve: tuple[Step, ...] = ()
    namespace_value: str = ""
    call_arguments: str = ""
    call_argument: str = ""
    call_argument_name: str = ""
    call_literals: frozenset[str] = frozenset()
    call_literal_content: frozenset[str] = frozenset()
    call_literal_delimiters: frozenset[str] = frozenset()
    constant_access: str = ""
    constant_scope: frozenset[str] = frozenset()
    constant_name: frozenset[str] = frozenset()
    constant_enclosing: frozenset[str] = frozenset()
    constant_names_scope: frozenset[str] = frozenset()
    constant_declaration: str = ""
    constant_declared_name: frozenset[str] = frozenset()
    constant_value: frozenset[str] = frozenset()
    annotation: AnnotationSyntax | None = None
    comment_run: re.Pattern[str] | None = None
    flow: Flow | None = None

    def join(self, values: Mapping[str, str]) -> str | None:
        """The full name: each part's value that is not empty, joined by the separator; ``None``
        when a part is absent."""
        if any(part not in values for part in self.parts):
            return None
        return self.separator.join(values[part] for part in self.parts if values[part])


@dataclass(frozen=True, slots=True)
class ParsedFile:
    """One parsed file: whether its tree holds an error, its nodes by type, and its names."""

    broken: bool
    by_type: Mapping[str, tuple[Node, ...]]
    namespaces: tuple[tuple[int, str], ...]
    #: The import table of each namespace block, keyed by the block's index in ``namespaces``;
    #: ``-1`` is the code before the first namespace declaration.
    imports: Mapping[int, Mapping[str, str]]
    #: The same for each named import table, by its name.
    named_imports: Mapping[str, Mapping[int, Mapping[str, str]]] = field(default_factory=dict)
    #: The file's value table: its path values and the project's settings values.
    values: Mapping[str, str] = field(default_factory=dict)
    #: The run's class constants with a text value, by the full name of their class and their
    #: name; one mapping shared by every file the run parses.
    constants: Mapping[tuple[str, str], str] = field(default_factory=dict)
    #: Whether a tree node has a child of one of a set of types, by the node's id and the set.
    children_of: dict[tuple[int, frozenset[str]], bool] = field(default_factory=dict)
    #: The walk up to a node's holder (``rules._holder_walk``), by the node's id and the holder
    #: rules' identity, with the types of the nodes it passed; each entry holds those rules, so
    #: that identity stays theirs.
    holder_walks: dict[tuple[int, int], tuple[Any, list[Node], tuple[Any, ...], frozenset[str]]] = (
        field(default_factory=dict)
    )
    #: One object for each node a walk passed, by the node's id.
    passed: dict[int, Node] = field(default_factory=dict)
    #: The bindings ``flow`` read in the file, once, under one key.
    flow_bindings: dict[str, Any] = field(default_factory=dict)
    #: The start and end bytes of each comment of the type the grammar declares, in order.
    comments: tuple[tuple[int, int], ...] = ()

    def code_of(self, node: Node) -> str:
        """The node's source text with each byte of a comment inside it as a space, line breaks
        kept, and none for a comment at its end: a comment states nothing. A comment itself keeps
        its text."""
        if not self.comments:
            return text_of(node)
        begin, end = node.start_byte, node.end_byte
        at = bisect_left(self.comments, (begin, 0))
        if at == len(self.comments) or self.comments[at][0] >= end:
            return text_of(node)
        text = bytearray(node.text or b"")
        while at < len(self.comments) and self.comments[at][0] < end:
            first, last = (place - begin for place in self.comments[at])
            if (first, last) == (0, len(text)):
                return text_of(node)
            text[first:last] = _NOT_A_BREAK.sub(b" ", text[first:last])
            at += 1
        if last == len(text):
            text = text.rstrip()
        return text.decode("utf-8", "replace")

    def has_child_of(self, node: Node, types: frozenset[str]) -> bool:
        """Whether one of the node's children is of one of the types; found once per node."""
        key = (node.id, types)
        if key not in self.children_of:
            self.children_of[key] = any(child.type in types for child in node.children)
        return self.children_of[key]

    def parent_of(self, node: Node) -> Node | None:
        """The node's parent, the same object for each child: ``Node.parent`` makes a new one on
        every call, which the walks kept would hold."""
        parent = node.parent
        return None if parent is None else self.passed.setdefault(parent.id, parent)

    def namespace_at(self, node: Node) -> str:
        """The name of the last namespace declaration that starts before the node, or ``""``."""
        block = self.block_at(node.start_byte)
        return self.namespaces[block][1] if block >= 0 else ""

    def block_at(self, start: int) -> int:
        """The index of the last namespace declaration that starts before the byte, or ``-1``."""
        found = -1
        for index, (begins, _) in enumerate(self.namespaces):
            if begins >= start:
                break
            found = index
        return found

    def bindings_at(self, start: int, table: str = "") -> Mapping[str, str]:
        """The imports of the namespace block the byte is in, from the import table ``table``
        names, the default one for ``""``."""
        tables = self.named_imports.get(table, {}) if table else self.imports
        return tables.get(self.block_at(start), {})

    def resolve(
        self, written: Node, grammar: Grammar, text: str | None = None, table: str = ""
    ) -> str | None:
        """The full name a written name stands for, by the grammar's resolution steps; ``None``
        when no step holds, and the name as written when the grammar declares none.

        The bindings are the imports of the name's namespace block in the import table ``table``
        names, and the value ``namespace`` is the namespace in force. ``text`` stands for the name
        when it is not the node's own text, as a name matched inside a comment node.
        """
        return resolve_name(
            text_of(written) if text is None else text,
            grammar.resolve or (("as_written", ""),),
            grammar.separator,
            self.bindings_at(written.start_byte, table),
            {"namespace": self.namespace_at(written)},
            tables={},
        )


def text_of(node: Node) -> str:
    """The node's source text."""
    return (node.text or b"").decode("utf-8", "replace")


def argument_of(attribute: Node, key: str, grammar: Grammar, call: bool = False) -> Node | None:
    """The value of the attribute's argument named ``key``, or at position ``key`` when it is a
    whole number; ``None`` when the attribute has no such argument. ``call`` reads a call's
    arguments by the grammar's call keys: the child in the ``call_arguments`` field, else the first
    named child of that node type. A wrapped or named argument's value is its last named child."""
    field, wrapper, named = (
        (grammar.call_arguments, grammar.call_argument, grammar.call_argument_name)
        if call
        else (grammar.arguments, grammar.argument, grammar.argument_name)
    )
    holder = attribute.child_by_field_name(field)
    if holder is None and call:
        holder = next((c for c in attribute.named_children if c.type == field), None)
    found = [
        c
        for c in (holder.named_children if holder else ())
        if (c.type == wrapper if wrapper else not c.is_extra)
    ]
    for position, argument in enumerate(found):
        name = argument.child_by_field_name(named)
        if text_of(name) == key if name is not None else key == str(position):
            return argument.named_children[-1] if wrapper or name is not None else argument
    return None


def literal_of(node: Node, grammar: Grammar, call: bool = False) -> str | None:
    """The text of a text literal; ``None`` for any other node, or a literal holding more.
    ``call`` reads it by the grammar's call keys."""
    literals, content, delimiters = (
        (grammar.call_literals, grammar.call_literal_content, grammar.call_literal_delimiters)
        if call
        else (grammar.literals, frozenset({grammar.literal_content}), frozenset())
    )
    parts = [p for p in node.named_children if p.type not in delimiters]
    if node.type not in literals or any(p.type not in content for p in parts):
        return None
    return "".join(text_of(part) for part in parts)


def line_of(node: Node) -> int:
    """The node's 1-based start line."""
    # Indexed, not ``.row``: tree-sitter 0.26.0's ``Point.row`` drops a reference to the row on
    # each read, which frees a row above 256 while it is still in use and crashes the process.
    return node.start_point[0] + 1


def column_of(node: Node) -> int:
    """The node's 1-based start column, counted in bytes from the start of its line."""
    return node.start_point[1] + 1


def _nodes_by_type(tree: Tree) -> dict[str, list[Node]]:
    """Each node of the tree by its type, in the order of the source, a node before its children.
    A cursor takes the walk: ``Node.children`` would keep a list of its children on every node."""
    by_type: dict[str, list[Node]] = {}
    cursor = tree.walk()
    while True:
        node = cursor.node
        if node is not None:
            by_type.setdefault(node.type, []).append(node)
        if cursor.goto_first_child():
            continue
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return by_type


def parse_file(
    source: bytes,
    grammar: Grammar,
    values: Mapping[str, str],
    constants: Mapping[tuple[str, str], str],
) -> ParsedFile:
    """The file parsed with the grammar, indexed by node type, with its namespaces, import tables
    and value table, and the run's constants. With ``namespace_value``, the value of that name is
    one namespace over the whole file, and the file has none when the value is absent."""
    tree = _parser(grammar.name.module, grammar.name.functions).parse(source)
    by_type = _nodes_by_type(tree)
    namespaces = tuple(
        (node.start_byte, text_of(name) if name is not None else "")
        for node in by_type.get(grammar.namespace, [])
        for name in [node.child_by_field_name(grammar.namespace_name)]
    )
    if grammar.namespace_value:
        found = values.get(grammar.namespace_value)
        namespaces = ((-1, found),) if found is not None else ()
    parsed = ParsedFile(
        broken=tree.root_node.has_error,
        by_type={name: tuple(nodes) for name, nodes in by_type.items()},
        namespaces=namespaces,
        imports={},
        values=values,
        constants=constants,
        comments=tuple((c.start_byte, c.end_byte) for c in by_type.get(grammar.comment, [])),
    )
    tables: dict[str, dict[int, dict[str, str]]] = {"": {}}
    for rule in grammar.imports:
        imports = tables.setdefault(rule.table, {})
        for declaration in by_type.get(rule.declaration, []):
            block = parsed.block_at(declaration.start_byte)
            imports.setdefault(block, {}).update(_bound(declaration, rule, grammar, values))
    default = tables.pop("")
    return replace(parsed, imports=default, named_imports=tables)


def _bound_name(
    rule: ImportRule, named: Mapping[str, Node | None], path: str, grammar: Grammar
) -> str | None:
    """The name the first of the rule's name sources gives a clause; ``None`` when none gives one
    or the name is an unbound alias."""
    for source in rule.names:
        node = named.get(source)
        if node is not None:
            return None if text_of(node) in rule.unbound_aliases else text_of(node)
        if source in ("last_segment", "path"):
            return path if source == "path" else path.rsplit(grammar.separator, 1)[-1]
    return None


def _binds(clause: Node, declaration: Node, first: Node | None, rule: ImportRule) -> bool:
    """Whether ``skip_when`` and ``keep_when`` let the clause bind. The field of a fact is read on
    the clause, else on the declaration, else, for a fact of ``leading``, on ``first``, the first
    clause of an import without a group."""
    facts = dict(rule.facts)

    def read(fact: str) -> Node | None:
        lead = first if fact in rule.leading else None
        for node in (clause, declaration, *([lead] if lead is not None else [])):
            found = node.child_by_field_name(facts[fact])
            if found is not None:
                return found
        return None

    if rule.skip_when and read(rule.skip_when) is not None:
        return False
    if rule.keep_when is None:
        return True
    kept = read(rule.keep_when[0])
    return kept is not None and rule.keep_when[1].fullmatch(text_of(kept)) is not None


def _clause_binding(
    clause: Node,
    declaration: Node,
    rule: ImportRule,
    grammar: Grammar,
    values: Mapping[str, str],
    prefix: str | None,
) -> tuple[str, str] | None:
    """The normalized name one import clause binds and its path; ``None`` when the clause writes no
    path or gets no name. ``prefix`` is the group's prefix, or ``None``."""
    facts = dict(rule.facts)
    named = {
        s: clause.child_by_field_name(facts[s]) or declaration.child_by_field_name(facts[s])
        for s in rule.names
        if s in facts
    }
    path = next(
        (
            text_of(c)
            for c in clause.children
            if c.type in grammar.written and c not in named.values()
        ),
        None,
    )
    if path is None:
        return None
    if prefix is not None:
        path = grammar.separator.join((prefix, path))
    path = path.removeprefix(rule.strip_prefix)
    name = _bound_name(rule, named, path, grammar)
    if name is None:
        return None
    return reshape(name, rule.normalize, values=values), path


def _bound(
    declaration: Node, rule: ImportRule, grammar: Grammar, values: Mapping[str, str]
) -> dict[str, str]:
    """Each name one import declaration binds, to the path it is written with, as the rule's
    ``bind`` says; a clause no name source gives a name binds nothing. ``values`` fill the
    normalize steps."""
    groups = [child for child in declaration.children if child.type == rule.group]
    prefix = next((text_of(c) for c in declaration.children if c.type in grammar.written), "")
    clauses = [
        clause
        for holder in groups or [declaration]
        for clause in holder.children
        if clause.type == rule.clause
    ]
    group_prefix = prefix if groups and rule.prefix_from_group else None
    bound: dict[str, str] = {}
    for clause in clauses:
        if not _binds(clause, declaration, None if groups else clauses[0], rule):
            continue
        binding = _clause_binding(clause, declaration, rule, grammar, values, group_prefix)
        if binding is not None:
            bound[binding[0]] = binding[1]
    return bound


@cache
def _parser(module_name: str, functions: tuple[str, ...]) -> Parser:
    """A parser for the language the first of the functions the module has gives."""
    module = importlib.import_module(module_name)
    function = next((getattr(module, f) for f in functions if hasattr(module, f)), None)
    if function is None:
        raise AttributeError(f"module {module_name} has no function {' or '.join(functions)}")
    return Parser(Language(function()))


def grammar_problems(packs: Sequence[LoadedPack]) -> list[Problem]:
    """Each pin of a loaded pack's grammar that the installed distributions do not meet, and each
    pinned grammar that is installed at its version and cannot be imported."""
    problems: list[Problem] = []
    for pack in packs:
        grammar = pack.manifest.document.get("grammar")
        if not isinstance(grammar, Mapping):
            continue
        runtime = str(grammar["provider"])
        for distribution, pinned in (
            (runtime, str(grammar["provider_version"])),
            (str(named_grammar(grammar)["distribution"]), str(grammar["grammar_version"])),
        ):
            problem = _pin_problem(pack.name.pack, grammar, distribution, pinned, runtime)
            if problem is not None:
                problems.append(problem)
    return problems


def _pin_problem(
    pack: str, grammar: Mapping[str, object], distribution: str, pinned: str, runtime: str
) -> Problem | None:
    """The problem of one pinned distribution of ``pack``'s grammar block: installed at another
    version or not at all, or the grammar installed at its version and not importable."""
    try:
        found = version(distribution)
    except PackageNotFoundError:
        found = "none"
    if found == pinned and distribution != runtime:
        try:
            name = GrammarName.of(grammar)
            _parser(name.module, name.functions)
        except Exception as error:  # noqa: BLE001 - any failure of a grammar's import
            return Problem(
                ExitCode.GRAMMAR_MISMATCH,
                f"{pack}/{MANIFEST_FILENAME} pins the grammar "
                f"{distribution} {pinned}, and it cannot be imported: {error}",
                {"pack": pack, "distribution": distribution},
            )
        return None
    if found == pinned:
        return None
    return Problem(
        ExitCode.GRAMMAR_MISMATCH,
        f"{pack}/{MANIFEST_FILENAME} pins {distribution} {pinned}, "
        f"and the version found is {found}"
        + ("" if distribution == runtime else "; run periplus grammars install"),
        {"pack": pack, "distribution": distribution, "pinned": pinned, "found": found},
    )
