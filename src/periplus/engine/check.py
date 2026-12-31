"""Step one and a half: refuse what the loaded packs say about themselves and cannot honour.

The checks read the packs' own documents, not only the rules the engine supports, so a rule of a
shape the engine does not execute is still checked for what it declares. Nothing here opens a
source file.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from periplus.engine.emit import TYPE_CONFLICT, _boundary_type, type_chain
from periplus.engine.packload import (
    PLACEHOLDER,
    EdgeKind,
    NodeRules,
    Rule,
    RuleSet,
    declared_values,
    load_rules,
    namespace_of,
    node_rules,
    node_types,
    twin_type,
    unexecuted,
)
from periplus.engine.select import _REFERENCE, FileTypes, extended, folder_values, reachable
from periplus.engine.source import DATA_READERS
from periplus.engine.tree import grammar_problems
from periplus.errors import ExitCode, HarnessError, Problem
from periplus.manifest import MANIFEST_FILENAME, LoadedPack
from periplus.validate import SchemaError, _check_directory, pack_files

__all__ = ["blind_withholds", "check_packs", "checked", "dead_globs", "reachable"]


def checked(
    packs: Sequence[LoadedPack],
    values: Mapping[str, str] | None = None,
    origins: Mapping[str, str] | None = None,
    *,
    require_values: bool = True,
) -> tuple[RuleSet | None, list[Problem]]:
    """The packs' rules and every problem ``periplus map`` refuses them for before it reads a
    source file; ``None`` in place of the rules when a rule file cannot be read. ``values`` are the
    project's settings values, and ``origins`` the settings file of each. With ``require_values``
    off, as ``periplus validate`` runs it for a pack no project pins, a value a pack declares and
    ``values`` lacks is no problem.

    A pack that fails its schema does not hide the problems of the packs that do not depend on it.
    """
    schema, failed = _schema_problems(packs)
    sound = [pack for pack in packs if not reachable(pack, packs) & failed]
    try:
        rule_set = load_rules(sound, values, origins)
    except HarnessError as error:
        return None, [*schema, error.problem()]
    omitted = _omitted_values(sound, values or {}, rule_set) if require_values else []
    return rule_set, [*schema, *rule_set.conflicts, *check_packs(sound, rule_set), *omitted]


def blind_withholds(rule_set: RuleSet) -> list[Problem]:
    """A problem for each withhold rule whose ``follow``, or an ``unless`` chain, walks an edge
    kind that only map rules make. A withhold rule runs once, before every map rule, over the map
    the file rules made, so such a step never reaches an edge. ``map`` runs the rule all the same;
    ``validate`` names it."""
    rules = [rule for rule in rule_set.rules if rule.supported]
    by_files = {spec.kind for rule in rules if not rule.matches_type for spec in rule.edges}
    by_map: dict[str, set[str]] = {}
    for rule in rules:
        for spec in rule.edges if rule.matches_type else ():
            by_map.setdefault(spec.kind, set()).add(f"{rule.pack}/{rule.name}")
    problems = []
    for rule in rules:
        if not rule.withholds:
            continue
        chains = (rule.follow, *rule.unless, *rule.unless_matched)
        kinds = {
            value
            for chain in chains
            for name, value in chain
            if name in ("edge", "incoming_edge") and value in by_map and value not in by_files
        }
        for kind in sorted(kinds):
            message = (
                f"{rule.pack}/{rule.name} follows {kind} edges, which only map rules make "
                f"({', '.join(sorted(by_map[kind]))}); a withhold rule runs before every map "
                "rule, so it never reaches one"
            )
            detail = {"pack": rule.pack, "rule": rule.name, "kind": kind}
            problems.append(Problem(ExitCode.RULE_NOT_EXECUTABLE, message, detail))
    return problems


def dead_globs(rule_set: RuleSet) -> list[Problem]:
    """A problem for each file rule whose file pattern holds a ``/``: a name is matched without its
    folder, so the pattern selects no file. ``map`` runs without the rule; ``validate`` names it."""
    return [
        Problem(
            ExitCode.RULE_NOT_EXECUTABLE,
            f"{rule.pack}/{rule.name}: the file pattern '{rule.glob}' holds a /, and names are "
            "matched without their folder, so it selects no file: name the folder with in",
            {"pack": rule.pack, "rule": rule.name, "file": rule.glob},
        )
        for rule in rule_set.rules
        if rule.supported and not rule.matches_type and "/" in rule.glob
    ]


def _omitted_values(
    packs: Sequence[LoadedPack], values: Mapping[str, str], rule_set: RuleSet
) -> list[Problem]:
    """Each settings value a pack declares that ``values`` does not give, but one that only a path
    value's ``root_name`` names: without it the path is searched as it is. A ``{name}`` in any
    text of a loaded pack's files reads the value too."""
    roots = {v.root_name for info in rule_set.files.values() for v in info.path_values}
    roots -= {None, *(name for pack in packs for name in _braced(pack))}
    return [
        Problem(
            ExitCode.RULE_NOT_EXECUTABLE,
            f"{pack.name.pack}/{MANIFEST_FILENAME}: the rutter {pack.name.pack} reads the settings "
            f"value {name}, which the project settings do not give",
            {"pack": pack.name.pack, "value": name},
        )
        for pack in packs
        for name in declared_values(pack)
        if name not in values and name not in roots
    ]


def _braced(pack: LoadedPack) -> set[str]:
    """Each name a ``{name}`` holds in any text of the pack's manifest and rule files."""
    found: set[str] = set()
    stack: list[object] = [document for _, document, _, _ in pack_files(pack)]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.update(PLACEHOLDER.findall(item))
        elif isinstance(item, Mapping):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


def _schema_problems(packs: Sequence[LoadedPack]) -> tuple[list[Problem], set[str]]:
    """Each loaded pack checked as ``periplus validate`` checks it, one problem per error.

    The second value names the packs that failed.
    """
    problems: list[Problem] = []
    failed: set[str] = set()
    for pack in packs:
        found: list[Problem] = []
        _, errors = _check_directory(pack, found)
        problems.extend(found)
        problems.extend(schema_problem(pack.name.pack, error) for error in errors)
        if found or errors:
            failed.add(pack.name.pack)
    return problems, failed


def schema_problem(pack: str, error: SchemaError) -> Problem:
    """One schema error of ``pack`` as the problem ``map`` reports it."""
    return Problem(
        ExitCode.SCHEMA_INVALID,
        f"{pack}/{error.file} {error.pointer}: {error.message}"
        + (f"; {error.best}" if error.best else "")
        + (f"; {error.hint}" if error.hint else ""),
        {"pack": pack, "file": error.file, "pointer": error.pointer},
    )


def check_packs(packs: Sequence[LoadedPack], rule_set: RuleSet) -> list[Problem]:
    """Every problem the loaded packs have, sorted by code and message; empty when none.

    A type or an edge kind must be declared by the pack that names it or by a pack it depends on,
    directly or not. An edge rule whose ``this_node`` end has a twin node rule must give that end a
    type its kind allows. Rule names are unique within a pack, every rule is one the engine can
    execute, no folder name has two values across the packs that neither pack's dependency settles,
    a ``files.extends`` beside ``add_extensions`` names one pack, no ending or whole file name is
    claimed for two file types read the same way, a type read as a tree belongs to a pack that
    pins a grammar, every grammar pin is met, and no two rules enter one into node as different
    types.
    """
    documents = {pack.name.pack: _documents(pack) for pack in packs}
    reach = {pack.name.pack: reachable(pack, packs) for pack in packs}
    declared_types = {
        name: {t for _, document in documents[name] for t in _declared(document, "node_types")}
        | {t for _, document in documents[name] for t in _declared(document, "roles")}
        for name in documents
    }
    kinds = {
        name: {
            k for _, document in documents[name] for k in _declared(document, "edge_kinds", "kind")
        }
        for name in documents
    }
    attributes = {
        name: {a for _, document in documents[name] for a in _declared(document, "attributes")}
        for name in documents
    }
    edge_attributes = {
        name: {a for _, document in documents[name] for a in _declared(document, "edge_attributes")}
        for name in documents
    }
    rule_files = {
        (owner, str(rule.get("rule"))): file
        for owner, found in documents.items()
        for file, document in found
        for rule in _rules(document)
    }
    problems: list[Problem] = []
    for pack in packs:
        name = pack.name.pack
        visible = reach[name]
        types = set().union(*(declared_types[p] for p in visible))
        known_kinds = set().union(*(kinds[p] for p in visible))
        orders = set().union(*(edge_attributes[p] for p in visible))
        files_of: dict[str, list[str]] = {}
        twins = node_rules(rule for _, document in documents[name] for rule in _rules(document))
        for file, document in documents[name]:
            for rule in _rules(document):
                files_of.setdefault(str(rule.get("rule")), []).append(file)
            problems.extend(_undeclared(name, file, document, types, known_kinds, orders))
            problems.extend(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{name}/{file}: the {noun} {reserved} is declared, and the name is "
                    "reserved for the engine",
                    {"pack": name, "file": file, "attribute": reserved},
                )
                for section, noun in (("attributes", "attribute"), ("edge_attributes", _EDGE))
                for reserved in _declared(document, section)
                if reserved in _RESERVED
            )
            problems.extend(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{name}/{file}: the edge attribute {entry.get('name')} lists {on} in on, "
                    f"which neither {name} nor a rutter it depends on declares",
                    {"pack": name, "file": file, "attribute": entry.get("name"), "kind": on},
                )
                for entry in _entries(document, "edge_attributes")
                for on in _strings(entry.get("on"))
                if on not in known_kinds
            )
            problems.extend(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{name}/{file}: the attribute {entry.get('name')} lists {on} in on, which "
                    f"neither {name} nor a rutter it depends on declares",
                    {"pack": name, "file": file, "attribute": entry.get("name"), "type": on},
                )
                for entry in _entries(document, "attributes")
                for on in _strings(entry.get("on"))
                if on not in types
            )
            problems.extend(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{name}/{file}: units lists {unit}, which neither {name} nor a rutter it "
                    "depends on declares",
                    {"pack": name, "file": file, "type": unit},
                )
                for unit in _strings(document.get("units"))
                if unit not in types
            )
            problems.extend(_spreads_along(name, file, document, known_kinds))
            problems.extend(_unexecuted_keys(name, file, document, "file."))
            problems.extend(_illegal_ends(name, file, document, twins, rule_set))
            problems.extend(_table_end_types(name, file, document, types, rule_set, packs))
        problems.extend(
            _unexecuted_keys(name, MANIFEST_FILENAME, pack.manifest.document, "manifest.")
        )
        problems.extend(_undeclared_folders(pack, visible, packs))
        seen = set().union(*(attributes[p] for p in visible))
        problems.extend(
            _attribute_writes(name, seen, set().union(*attributes.values()), rule_set, rule_files)
        )
        problems.extend(
            _edge_attribute_writes(
                name,
                orders,
                set().union(*edge_attributes.values()),
                rule_set,
                rule_files,
            )
        )
        abstract = {
            str(entry.get("name"))
            for _, document in documents[name]
            for entry in _entries(document, "node_types")
            if entry.get("abstract") is True
        }
        # Only a node is refused: an edge end may be typed by an abstract type, which any of its
        # descendants then meets.
        problems.extend(
            Problem(
                ExitCode.PACK_RULES_UNREADABLE,
                f"{rule.pack}/{rule_files.get((rule.pack, rule.name), rule.name)}: the rule "
                f"{rule.name} emits the abstract type {rule.node_type}, which {name} declares "
                "abstract",
                {"pack": rule.pack, "rule": rule.name, "type": rule.node_type, "declared_by": name},
            )
            for rule in rule_set.rules
            if rule.supported and rule.node_type in abstract
        )
        problems.extend(
            Problem(
                ExitCode.RULE_DUPLICATED,
                f"{name}: the rule {rule} is written {len(files)} times, in {', '.join(files)}",
                {"pack": name, "rule": rule},
            )
            for rule, files in files_of.items()
            if len(files) > 1
        )
        problems.extend(
            Problem(
                ExitCode.RULE_NOT_EXECUTABLE,
                f"{name}/{', '.join(files_of.get(rule.name, [rule.name]))}: the rule {rule.name} "
                f"cannot be executed: {rule.reason}",
                {"pack": name, "rule": rule.name},
            )
            for rule in rule_set.rules
            if rule.pack == name and not rule.supported
        )
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{rule.pack}/{rule_files.get((rule.pack, rule.name), rule.name)}: the rule "
            f"{rule.name} emits the boundary type {rule.node_type}, which "
            f"{rule_set.types[rule.node_type].pack} declares boundary: true; a node of a "
            "boundary type is one no rule finds",
            {"pack": rule.pack, "rule": rule.name, "type": rule.node_type},
        )
        for rule in rule_set.rules
        if rule.supported
        and rule.node_type in rule_set.types
        and _boundary_type(rule_set.types, rule.node_type)
    )
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{rule.pack}/{rule_files.get((rule.pack, rule.name), rule.name)}: the rule "
            f"{rule.name} writes the attribute {TYPE_CONFLICT}, which only the engine writes, on "
            "a node rules type as conflicting types",
            {"pack": rule.pack, "rule": rule.name, "attribute": TYPE_CONFLICT},
        )
        for rule in rule_set.rules
        if rule.supported
        and TYPE_CONFLICT in {name for name, _ in (*rule.attributes, *rule.templates)}
    )
    problems.extend(_into_collisions(rule_set, rule_files))
    problems.extend(_folder_conflicts(packs))
    problems.extend(_extends_ambiguous(packs))
    problems.extend(_type_conflicts(packs))
    problems.extend(grammar_problems(packs))
    return sorted(problems, key=lambda problem: (int(problem.code), problem.message))


def _spreads_along(
    pack: str, file: str, document: Mapping[str, Any], kinds: set[str]
) -> list[Problem]:
    """Each attribute of the file that lists ``spreads_along`` without ``spreads: true``, and each
    kind it lists that is not in ``kinds``, the kinds the pack and the packs it depends on
    declare."""
    problems: list[Problem] = []
    for entry in _entries(document, "attributes"):
        along = entry.get("spreads_along")
        if not isinstance(along, list):
            continue
        attribute = entry.get("name")
        if entry.get("spreads") is not True:
            problems.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{pack}/{file}: the attribute {attribute} lists spreads_along, which needs "
                    "spreads: true",
                    {"pack": pack, "file": file, "attribute": attribute},
                )
            )
        problems.extend(
            Problem(
                ExitCode.PACK_RULES_UNREADABLE,
                f"{pack}/{file}: the attribute {attribute} spreads along the edge kind {kind}, "
                f"which neither {pack} nor a rutter it depends on declares",
                {"pack": pack, "file": file, "attribute": attribute, "kind": kind},
            )
            for step in along
            if isinstance(step, Mapping) and (kind := step.get("kind")) not in kinds
        )
    return problems


#: The attributes the engine gives their meaning, which no pack declares.
_RESERVED = (TYPE_CONFLICT, "resolution")
_EDGE = "edge attribute"


def _edge_attribute_fault(
    pack: str,
    name: str,
    kind: str,
    matches_type: str,
    visible: set[str],
    declared: set[str],
    rule_set: RuleSet,
) -> str | None:
    """The end of the message for a rule writing the edge attribute ``name`` on an edge of
    ``kind``, or None when the write is allowed."""
    if name in _RESERVED:
        return ", and the name is reserved for the engine"
    if name not in visible and (matches_type or name in declared):
        return f", which neither {pack} nor a rutter it depends on declares"
    if name in visible and kind not in rule_set.edge_attributes[name].on:
        on = ", ".join(rule_set.edge_attributes[name].on)
        return f" on {kind}, which the declaration of {name} does not list in on: {on}"
    return None


def _edge_attribute_writes(
    pack: str,
    visible: set[str],
    declared: set[str],
    rule_set: RuleSet,
    rule_files: Mapping[tuple[str, str], str],
) -> list[Problem]:
    """Each edge attribute a supported rule of the pack writes that is reserved, or that
    ``visible``, the names the pack and the packs it depends on declare, lacks: every one a map
    rule writes, and one a text rule writes that some pack ``declared``. And each declared one it
    writes on an edge of a kind the declaration's ``on`` does not list."""
    problems: list[Problem] = []
    for rule in rule_set.rules:
        if rule.pack != pack or not rule.supported:
            continue
        where = f"{pack}/{rule_files.get((pack, rule.name), rule.name)}"
        for spec in rule.edges:
            for name, _ in spec.attributes:
                said = f"{where}: the rule {rule.name} writes the {_EDGE} {name}"
                fault = _edge_attribute_fault(
                    pack, name, spec.kind, rule.matches_type, visible, declared, rule_set
                )
                if fault is None:
                    continue
                said += fault
                detail = {"pack": pack, "rule": rule.name, "attribute": name}
                problems.append(Problem(ExitCode.PACK_RULES_UNREADABLE, said, detail))
    return problems


def _attribute_write_problem(
    pack: str,
    where: str,
    rule: Rule,
    name: str,
    target: str,
    visible: set[str],
    declared: set[str],
    rule_set: RuleSet,
) -> Problem | None:
    """The problem with ``rule`` writing the attribute ``name`` on ``target``, or None when the
    write is allowed."""
    # The run-time mark is the engine's, written undeclared by any rule the loader keeps.
    if name not in visible and name != "resolution" and (rule.matches_type or name in declared):
        return Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{where}: the rule {rule.name} writes the attribute {name}, which "
            f"neither {pack} nor a rutter it depends on declares",
            {"pack": pack, "rule": rule.name, "attribute": name},
        )
    on = rule_set.attributes[name].on if name in visible else ()
    node_type = rule.matches_type or rule.node_type
    chain = set(type_chain(rule_set.types, node_type))
    if on and target == "this_node" and not set(on) & chain:
        return Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{where}: the rule {rule.name} writes the attribute {name} on "
            f"{node_type}, which is not at or below a type the declaration of {name} "
            f"lists in on: {', '.join(on)}",
            {"pack": pack, "rule": rule.name, "attribute": name},
        )
    return None


def _attribute_writes(
    pack: str,
    visible: set[str],
    declared: set[str],
    rule_set: RuleSet,
    rule_files: Mapping[tuple[str, str], str],
) -> list[Problem]:
    """Each attribute a supported rule of the pack writes that ``visible``, the names the pack and
    the packs it depends on declare, lacks: every one a map rule writes, and one a file rule writes
    that some pack ``declared``. And each declared attribute a rule writes on its own node of a
    type not at or below a type the declaration's ``on`` lists."""
    problems: list[Problem] = []
    for rule in rule_set.rules:
        if rule.pack != pack or not rule.supported:
            continue
        where = f"{pack}/{rule_files.get((pack, rule.name), rule.name)}"
        writes = [(n, t) for n, _, t in rule.writes] or [
            (n, "this_node") for n, _ in (*rule.attributes, *rule.templates)
        ]
        for name, target in writes:
            problem = _attribute_write_problem(
                pack, where, rule, name, target, visible, declared, rule_set
            )
            if problem is not None:
                problems.append(problem)
    return problems


def _undeclared_folders(
    pack: LoadedPack, visible: set[str], packs: Sequence[LoadedPack]
) -> list[Problem]:
    """Each folder name the manifest's ``folder_candidates``, ``optional_folders`` or detector paths
    name, as a key, an item or in braces, that no pack in ``visible``, the pack and those it
    depends on, declares under ``folders``."""
    document = pack.manifest.document
    declared = {
        str(folder)
        for other in packs
        if other.name.pack in visible
        and isinstance(folders := other.manifest.document.get("folders"), Mapping)
        for folder in folders
    }
    named: list[tuple[str, str]] = []
    candidates = document.get("folder_candidates")
    for folder, paths in candidates.items() if isinstance(candidates, Mapping) else ():
        named.append(("folder_candidates", str(folder)))
        for path in _strings(paths):
            named.extend(("folder_candidates", ref) for ref in _REFERENCE.findall(path))
    optional = document.get("optional_folders")
    named.extend(("optional_folders", str(folder)) for folder in _strings(optional))
    detect = document.get("detect")
    signals = detect.get("any_of") if isinstance(detect, Mapping) else None
    for signal in signals if isinstance(signals, list) else ():
        written = signal.get("path") if isinstance(signal, Mapping) else None
        named.extend(("the detector path", ref) for ref in _REFERENCE.findall(str(written or "")))
    name = pack.name.pack
    return [
        Problem(
            ExitCode.FOLDER_UNRESOLVED,
            f"{name}/{MANIFEST_FILENAME}: {where} names the folder {folder}, which neither "
            f"{name} nor a rutter it depends on declares",
            {"pack": name, "folder": folder},
        )
        for where, folder in dict.fromkeys(named)
        if folder not in declared
    ]


def _documents(pack: LoadedPack) -> list[tuple[str, Mapping[str, Any]]]:
    """Each rule file of the pack, as its relative path and its parsed mapping."""
    found: list[tuple[str, Mapping[str, Any]]] = []
    for relative, document, _, _ in pack_files(pack):
        if relative != MANIFEST_FILENAME and isinstance(document, Mapping):
            found.append((relative, document))
    return found


def _unexecuted_keys(
    pack: str, file: str, document: Mapping[str, Any], prefix: str
) -> list[Problem]:
    """Each key the document holds that the schemas accept and nothing executes."""
    return [
        Problem(
            ExitCode.RULE_NOT_EXECUTABLE,
            f"{pack}/{file}: the key {key} is accepted and not executed",
            {"pack": pack, "file": file, "key": key},
        )
        for key in unexecuted(document, prefix)
    ]


def _entries(document: Mapping[str, Any], section: str) -> list[Mapping[str, Any]]:
    entries = document.get(section)
    return [e for e in (entries if isinstance(entries, list) else []) if isinstance(e, Mapping)]


def _declared(document: Mapping[str, Any], section: str, key: str = "name") -> list[str]:
    entries = document.get(section)
    return [
        entry[key]
        for entry in (entries if isinstance(entries, list) else [])
        if isinstance(entry, Mapping) and isinstance(entry.get(key), str)
    ]


def _rules(document: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    rules = document.get("rules")
    return [r for r in (rules if isinstance(rules, list) else []) if isinstance(r, Mapping)]


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    return [item for item in (value if isinstance(value, list) else []) if isinstance(item, str)]


def _steps(chain: object) -> list[Mapping[str, Any]]:
    """Each step of a chain of follow steps, and each step inside its ``try`` and ``not`` steps at
    any depth."""
    listed = chain if isinstance(chain, list) else []
    steps = [step for step in listed if isinstance(step, Mapping)]
    return [
        s
        for step in steps
        for s in (
            step,
            *_steps(step.get("try")),
            *_steps(step.get("not")),
            *(s for chain in _first_ancestor(step).get("until", []) for s in _steps(chain)),
        )
    ]


def _first_ancestor(step: Mapping[str, Any]) -> Mapping[str, Any]:
    value = step.get("first_ancestor")
    return value if isinstance(value, Mapping) else {}


def _emits(rule: Mapping[str, Any], key: str) -> list[Any]:
    emits = rule.get("emits")
    return [e[key] for e in (emits if isinstance(emits, list) else []) if _has(e, key)]


def _has(emit: object, key: str) -> bool:
    return isinstance(emit, Mapping) and key in emit


def _named_types(document: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Each type the file's needs, node types and edge kinds name, with where it is named."""
    named: list[tuple[str, str]] = []
    needs = document.get("needs")
    for section in ("types", "roles"):
        listed = needs.get(section) if isinstance(needs, Mapping) else None
        named.extend((f"needs.{section}", t) for t in _strings(listed))
    for section in ("node_types", "edge_kinds"):
        entries = document.get(section)
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, Mapping):
                own = entry.get("own_name")
                label = f"{section[:-1]} {entry.get('name', entry.get('kind'))}"
                ends = (
                    (
                        entry.get("parent"),
                        *(own.get(k) for k in ("of", "type") if isinstance(own, Mapping)),
                    )
                    if section == "node_types"
                    else (
                        entry.get("from"),
                        entry.get("to"),
                    )
                )
                named.extend((label, t) for end in ends for t in _strings(end))
    return named


def _rule_undeclared(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    types: set[str],
    kinds: set[str],
    edge_attributes: set[str],
) -> list[Problem]:
    """The types and edge kinds one rule emits, matches or follows that no reachable pack
    declares."""
    problems: list[Problem] = []
    rule_name = rule.get("rule")
    used = node_types(rule)
    used += [t for key in ("type", "role") for t in _strings(_emits(rule, key))]
    used += [
        edge[side]["declared"]
        for edge in _emits(rule, "edge")
        for side in ("from", "to")
        if isinstance(edge, Mapping) and _has(edge.get(side), "declared")
    ]
    used += [
        edge[side]["on_miss_type"]
        for edge in _emits(rule, "edge")
        for side in ("from", "to")
        if isinstance(edge, Mapping) and _has(edge.get(side), "on_miss_type")
    ]
    intos = [into for edge in _emits(rule, "edge") for into in _intos(edge)]
    used += [into["into"]["type"] for into in intos]
    problems.extend(
        Problem(
            ExitCode.UNDECLARED_TYPE,
            f"{pack}/{file}: the rule {rule_name} emits the type {name}, which neither "
            f"{pack} nor a rutter it depends on declares",
            {"pack": pack, "file": file, "rule": str(rule_name), "type": name},
        )
        for name in used
        if isinstance(name, str) and name not in types
    )
    problems.extend(
        Problem(
            ExitCode.UNDECLARED_EDGE_KIND,
            f"{pack}/{file}: the rule {rule_name} emits the edge kind {edge['kind']}, which "
            f"neither {pack} nor a rutter it depends on declares",
            {"pack": pack, "file": file, "rule": str(rule_name), "kind": str(edge["kind"])},
        )
        for edge in [*_emits(rule, "edge"), *intos]
        if isinstance(edge, Mapping) and edge.get("kind") not in kinds
    )
    found = rule.get("match")
    match: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
    problems.extend(
        Problem(
            ExitCode.UNDECLARED_TYPE,
            f"{pack}/{file}: the rule {rule_name} matches the type {name}, which neither "
            f"{pack} nor a rutter it depends on declares",
            {"pack": pack, "file": file, "rule": str(rule_name), "type": name},
        )
        for name in _strings(match.get("node_type"))
        if name not in types
    )
    blocks = [match.get(key) for key in ("unless", "unless_matched")]
    chains = [match.get("follow"), *(c for b in blocks if isinstance(b, list) for c in b)]
    steps = [step for chain in chains for step in _steps(chain)]
    problems.extend(
        Problem(
            ExitCode.UNDECLARED_EDGE_KIND,
            f"{pack}/{file}: the rule {rule_name} follows the edge kind {kind}, which "
            f"neither {pack} nor a rutter it depends on declares",
            {"pack": pack, "file": file, "rule": str(rule_name), "kind": kind},
        )
        for step in steps
        for key in ("edge", "incoming_edge", "ancestors")
        for kind in _strings(step.get(key))
        + (_strings(_first_ancestor(step).get("kinds")) if key == "ancestors" else [])
        if kind not in kinds
    )
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"{pack}/{file}: the rule {rule_name} orders first_ancestor by the edge attribute "
            f"{order}, which neither {pack} nor a rutter it depends on declares",
            {"pack": pack, "file": file, "rule": str(rule_name), "attribute": order},
        )
        for step in steps
        for order in _strings(_first_ancestor(step).get("order"))
        if order not in edge_attributes
    )
    return problems


def _undeclared(
    pack: str,
    file: str,
    document: Mapping[str, Any],
    types: set[str],
    kinds: set[str],
    edge_attributes: set[str],
) -> list[Problem]:
    """The types and edge kinds this file names that no reachable pack declares."""
    named = _named_types(document)
    problems = [
        Problem(
            ExitCode.UNDECLARED_TYPE,
            f"{pack}/{file}: {where} names the type {name}, which neither {pack} nor a rutter it "
            "depends on declares",
            {"pack": pack, "file": file, "type": name},
        )
        for where, name in named
        if name not in types
    ]
    for rule in _rules(document):
        problems.extend(_rule_undeclared(pack, file, rule, types, kinds, edge_attributes))
    return problems


def _illegal_to_types(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    edge: Mapping[str, Any],
    kind: EdgeKind | None,
    rule_set: RuleSet,
) -> list[Problem]:
    """A problem for each type the edge's to end names that the kind does not allow there."""
    problems: list[Problem] = []
    end = edge["to"] if isinstance(edge.get("to"), Mapping) else {}
    for named in [end["type"]] if end.get("type") else _strings(end.get("types")):
        # A map rule's type from a table value is checked row by row in _table_end_types.
        if (
            not kind
            or (rule.get("reads") == "map" and PLACEHOLDER.fullmatch(named))
            or set(kind.to_types) & set(type_chain(rule_set.types, named))
        ):
            continue
        problems.append(
            Problem(
                ExitCode.EDGE_ILLEGAL,
                f"{pack}/{file}: the rule {rule.get('rule')} names its to end a {named}, "
                f"and the edge {kind.name} allows {', '.join(kind.to_types)} there",
                {"pack": pack, "file": file, "rule": str(rule.get("rule"))},
            )
        )
    return problems


def _illegal_declared_ends(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    edge: Mapping[str, Any],
    kind: EdgeKind | None,
    rule_set: RuleSet,
) -> list[Problem]:
    """A problem for each ``declared`` end of the edge that names a type the kind does not allow
    at that side."""
    problems: list[Problem] = []
    for side, allowed in (("from", kind.from_types), ("to", kind.to_types)) if kind else ():
        end = edge[side] if isinstance(edge.get(side), Mapping) else {}
        named = end.get("declared")
        # A type no pack declares is refused as undeclared instead.
        if (
            not isinstance(named, str)
            or named not in rule_set.types
            or set(allowed) & set(type_chain(rule_set.types, named))
        ):
            continue
        problems.append(
            Problem(
                ExitCode.EDGE_ILLEGAL,
                f"{pack}/{file}: the rule {rule.get('rule')} names its {side} end "
                f"{{declared: {named}}}, and the edge {edge['kind']} allows "
                f"{', '.join(allowed)} there",
                {"pack": pack, "file": file, "rule": str(rule.get("rule"))},
            )
        )
    return problems


def _illegal_twin_ends(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    edge: Mapping[str, Any],
    kind: EdgeKind | None,
    twins: NodeRules,
    rule_set: RuleSet,
) -> list[Problem]:
    """A problem for each ``this_node`` end of the edge whose twin has a type the kind does not
    allow there."""
    problems: list[Problem] = []
    twin = twin_type(rule, twins)
    if kind is None or twin is None:
        return problems
    allowed_by_end = (("from", kind.from_types), ("to", kind.to_types))
    for end, allowed in allowed_by_end:
        chain = set(type_chain(rule_set.types, twin))
        if edge.get(end) == "this_node" and not set(allowed) & chain:
            problems.append(
                Problem(
                    ExitCode.EDGE_ILLEGAL,
                    f"{pack}/{file}: the rule {rule.get('rule')} has an illegal end: "
                    f"the edge {kind.name} runs {end} this_node, a {twin}, and the kind "
                    f"allows {', '.join(allowed)} there",
                    {"pack": pack, "file": file, "rule": str(rule.get("rule"))},
                )
            )
    return problems


def _illegal_ends(
    pack: str,
    file: str,
    document: Mapping[str, Any],
    twins: NodeRules,
    rule_set: RuleSet,
) -> list[Problem]:
    """The edge rules whose ``this_node`` end has a twin of a type the kind does not allow there,
    or whose to end, or ``declared`` end at either side, names a type the kind does not allow
    there. ``twins`` is ``node_rules`` of every rule entry of the pack."""
    problems: list[Problem] = []
    for rule in _rules(document):
        for edge in _emits(rule, "edge"):
            kind = rule_set.edge_kinds.get(str(edge.get("kind"))) if _has(edge, "kind") else None
            problems.extend(_illegal_to_types(pack, file, rule, edge, kind, rule_set))
            problems.extend(_illegal_declared_ends(pack, file, rule, edge, kind, rule_set))
            problems.extend(_illegal_into(pack, file, rule, edge, rule_set))
            problems.extend(_illegal_twin_ends(pack, file, rule, edge, kind, twins, rule_set))
    return problems


def _table_row_problems(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    side: str,
    table: str,
    rows: Mapping[str, str],
    kind: str,
    allowed: Sequence[str],
    types: set[str],
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
) -> list[Problem]:
    """A problem for each row of the table, one end of the rule's edge takes its type from, whose
    value is no type in ``types`` or a type the edge kind does not allow at that end."""
    problems: list[Problem] = []
    for key, value in sorted(rows.items()):
        adders = [p.name.pack for p in packs if _added_row(p, table, key, value)]
        row = f"{key}: {value}" + (
            f", added by {adders[0]} under add_table_rows," if adders else ""
        )
        said = (
            f"{pack}/{file}: the rule {rule.get('rule')} takes the type of its {side} "
            f"end from the table {table}, whose row {row}"
        )
        detail = {"pack": pack, "file": file, "rule": str(rule.get("rule"))}
        if value not in types:
            problems.append(
                Problem(
                    ExitCode.UNDECLARED_TYPE,
                    f"{said} names a type neither {pack} nor a rutter it depends on declares",
                    {**detail, "table": table, "key": key},
                )
            )
        elif not set(allowed) & set(type_chain(rule_set.types, value)):
            problems.append(
                Problem(
                    ExitCode.EDGE_ILLEGAL,
                    f"{said} is a type the edge {kind} does not allow there; it "
                    f"allows {', '.join(allowed)}",
                    {**detail, "table": table, "key": key},
                )
            )
    return problems


def _edge_table_problems(
    pack: str,
    file: str,
    rule: Mapping[str, Any],
    edge: Mapping[str, Any],
    given: Mapping[str, str],
    types: set[str],
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
) -> list[Problem]:
    """The table row problems of each end of the edge whose one type is a placeholder for the
    value of an ``in_table`` step in ``given``; none when the edge kind is undeclared."""
    problems: list[Problem] = []
    tables = rule_set.tables.get(pack, {})
    kind = rule_set.edge_kinds.get(str(edge.get("kind"))) if _has(edge, "kind") else None
    if kind is None:
        return problems
    for side in ("from", "to"):
        end = edge.get(side)
        listed = _strings(end.get("types")) if isinstance(end, Mapping) else []
        capture = PLACEHOLDER.fullmatch(listed[0]) if len(listed) == 1 else None
        table = given.get(capture[1]) if capture else None
        if table is None or table not in tables:
            continue
        allowed = kind.to_types if side == "to" else kind.from_types
        problems.extend(
            _table_row_problems(
                pack,
                file,
                rule,
                side,
                table,
                tables[table],
                kind.name,
                allowed,
                types,
                rule_set,
                packs,
            )
        )
    return problems


def _table_end_types(
    pack: str,
    file: str,
    document: Mapping[str, Any],
    types: set[str],
    rule_set: RuleSet,
    packs: Sequence[LoadedPack],
) -> list[Problem]:
    """A problem for each row of a table a map rule's end takes its type from, through the value
    of an ``in_table`` follow step, whose value is no type in ``types``, those the pack may name,
    or a type the edge kind does not allow at that end. The table is the one the pack sees, with
    the rows the loaded ``packs`` add; a row one of them adds names that pack."""
    problems: list[Problem] = []
    for rule in _rules(document):
        found = rule.get("match")
        match: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
        given = {
            str(step["in_table"].get("value")): str(step["in_table"].get("table"))
            for step in _steps(match.get("follow"))
            if isinstance(step.get("in_table"), Mapping)
        }
        for edge in _emits(rule, "edge"):
            problems.extend(
                _edge_table_problems(pack, file, rule, edge, given, types, rule_set, packs)
            )
    return problems


def _added_row(pack: LoadedPack, table: str, key: str, value: str) -> bool:
    """Whether the pack's ``add_table_rows`` gives the key that value in a table of that name."""
    found = pack.manifest.document.get("add_table_rows")
    return any(
        isinstance(tables, Mapping)
        and isinstance(tables.get(table), Mapping)
        and tables[table].get(key) == value
        for tables in (found.values() if isinstance(found, Mapping) else ())
    )


def _intos(edge: object) -> list[Mapping[str, Any]]:
    """The ``boundary`` of each end of an emitted edge that has one."""
    ends = [edge.get(side) for side in ("from", "to")] if isinstance(edge, Mapping) else []
    return [end["boundary"] for end in ends if isinstance(end, Mapping) and "boundary" in end]


def _into_reasons(
    said: str,
    side: str,
    end: Mapping[str, Any],
    into: str,
    kind: EdgeKind,
    outer: EdgeKind | None,
    rule_set: RuleSet,
) -> list[str]:
    """The reasons the end's boundary into that type by that kind is illegal, each starting with
    ``said``; none when it is legal."""
    if not _boundary_type(rule_set.types, into):
        return [f"{said}, which no rutter declares boundary: true"]
    if not set(kind.to_types) & set(type_chain(rule_set.types, into)):
        return [f"{said}, and the edge {kind.name} allows {', '.join(kind.to_types)} there"]
    named = [end["type"]] if end.get("type") else _strings(end.get("types"))
    if not named and outer is not None:
        named = list(outer.to_types if side == "to" else outer.from_types)
    return [
        f"{said} by the edge {kind.name}, which allows {', '.join(kind.from_types)} at "
        f"its from end, and the end is a {t}"
        for t in named
        if t in rule_set.types and not set(kind.from_types) & set(type_chain(rule_set.types, t))
    ]


def _illegal_into(
    pack: str, file: str, rule: Mapping[str, Any], edge: Mapping[str, Any], rule_set: RuleSet
) -> list[Problem]:
    """Each end of the edge whose ``boundary`` enters a type no pack declares boundary, or whose
    into kind does not allow the into type at its to end or the end's types at its from end. An
    undeclared type or kind is refused as undeclared instead."""
    problems: list[Problem] = []
    outer = rule_set.edge_kinds.get(str(edge.get("kind")))
    for side in ("from", "to"):
        end = edge.get(side)
        if not isinstance(end, Mapping) or "boundary" not in end:
            continue
        into = end["boundary"]["into"]["type"]
        kind = rule_set.edge_kinds.get(end["boundary"]["kind"])
        if into not in rule_set.types or kind is None:
            continue
        said = (
            f"{pack}/{file}: the rule {rule.get('rule')} marks its {side} end a boundary into "
            f"{into}"
        )
        reasons = _into_reasons(said, side, end, into, kind, outer, rule_set)
        problems.extend(
            Problem(
                ExitCode.EDGE_ILLEGAL,
                reason,
                {"pack": pack, "file": file, "rule": str(rule.get("rule"))},
            )
            for reason in reasons
        )
    return problems


def _into_collisions(rule_set: RuleSet, rule_files: Mapping[tuple[str, str], str]) -> list[Problem]:
    """Each into node two rules enter as different types, named by the first two by pack and
    rule."""
    entered: dict[str, set[tuple[str, str, str]]] = {}
    for rule in rule_set.rules:
        for spec in rule.edges if rule.supported else ():
            if spec.into is not None:
                name, kind, _ = spec.into
                into = f"{namespace_of(rule_set.types, kind)}::{name}"
                entered.setdefault(into, set()).add((rule.pack, rule.name, kind))
    problems: list[Problem] = []
    for into, rows in sorted(entered.items()):
        if len({kind for _, _, kind in rows}) < 2:
            continue
        first = min(rows)
        second = min(row for row in rows if row[2] != first[2])
        files = [f"{p}/{rule_files.get((p, r), r)}" for p, r, _ in (first, second)]
        problems.append(
            Problem(
                ExitCode.TYPE_COLLISION,
                f"{files[0]}: the rule {first[1]} enters {into} as a {first[2]}, and the rule "
                f"{second[0]}/{second[1]} in {files[1]} enters it as a {second[2]}; one into "
                "node takes one type",
                {"pack": first[0], "rule": first[1], "node": into},
            )
        )
    return problems


def _folder_conflicts(packs: Sequence[LoadedPack]) -> list[Problem]:
    """Each folder name two loaded packs give different values, settings or no settings, where
    neither pack depends on the other and no pack below both gives the folder a value."""
    values, settled = folder_values(packs)
    return [
        Problem(
            ExitCode.FOLDER_UNRESOLVED,
            f"folder {name} has different values in the loaded rutters: "
            + "; ".join(
                f"{', '.join(value)} in "
                + ", ".join(f"{p}/{MANIFEST_FILENAME}" for p in sorted(owners))
                for value, owners in sorted(seen.items())
            ),
            {"folder": name},
        )
        for name, seen in values.items()
        if settled[name] is None
    ]


def _extends_ambiguous(packs: Sequence[LoadedPack]) -> list[Problem]:
    """Each pack whose ``files.extends`` names several packs beside ``add_extensions``."""
    problems = []
    for pack in packs:
        files = pack.manifest.document.get("files")
        if isinstance(files, Mapping) and "add_extensions" in files and len(extended(files)) > 1:
            problems.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{pack.name.pack}/{MANIFEST_FILENAME}: files.extends names "
                    f"{', '.join(sorted(extended(files)))} beside add_extensions, which does not "
                    "say which rutter's extension list grows",
                    {"pack": pack.name.pack},
                )
            )
    return problems


def _type_conflicts(packs: Sequence[LoadedPack]) -> list[Problem]:
    """Each ending or whole file name claimed for file types of different names read the same way,
    whichever form each pack writes, each data type whose format no reader reads, and each type
    read as a tree whose pack pins no grammar. Two types of different readers may share an ending,
    as a tree type and a text type do. A short-form ``files.extensions`` list claims each of its
    endings for the type named by that ending, so two short lists sharing an ending agree."""
    pinned = {p.name.pack for p in packs if isinstance(p.manifest.document.get("grammar"), Mapping)}
    claims: dict[tuple[str, str], dict[frozenset[str], set[str]]] = {}
    problems = []
    for kind in FileTypes.build(packs, {}).types:
        for ending in kind.endings:
            # An ending another pack's add_extensions gave a short-form type keeps its names.
            named = {n for n in kind.names if n.removeprefix(".") == ending}
            names = kind.names if kind.declared or not named else frozenset({ending})
            claim = (f"ending {ending}", kind.reader)
            claims.setdefault(claim, {}).setdefault(names, set()).add(kind.pack)
        for whole in kind.whole:
            claim = (f"name {whole}", kind.reader)
            claims.setdefault(claim, {}).setdefault(kind.names, set()).add(kind.pack)
        if kind.reader == "data" and kind.format not in DATA_READERS:
            problems.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{kind.pack}/{MANIFEST_FILENAME}: the file type "
                    f"{', '.join(sorted(kind.names))} is read as data in the format "
                    f"{kind.format}, which no reader of the engine reads",
                    {
                        "pack": kind.pack,
                        "type": ", ".join(sorted(kind.names)),
                        "format": kind.format,
                    },
                )
            )
        if kind.reader == "tree" and kind.pack not in pinned:
            problems.append(
                Problem(
                    ExitCode.PACK_RULES_UNREADABLE,
                    f"{kind.pack}/{MANIFEST_FILENAME}: the file type "
                    f"{', '.join(sorted(kind.names))} is read as a tree, and the rutter pins no "
                    "grammar",
                    {"pack": kind.pack},
                )
            )
    problems.extend(
        Problem(
            ExitCode.PACK_RULES_UNREADABLE,
            f"the file {claim} is claimed for different file types read as {reader}: "
            + "; ".join(
                f"{', '.join(sorted(names))} in "
                + ", ".join(f"{p}/{MANIFEST_FILENAME}" for p in sorted(owners))
                for names, owners in sorted(seen.items(), key=lambda item: sorted(item[0]))
            )
            # The first entry is the type the first pack in load order declared: a dependency's.
            + f"; keep one type: a rule reads these files as filetype: {min(next(iter(seen)))}",
            {"claim": claim, "reader": reader},
        )
        for (claim, reader), seen in sorted(claims.items())
        if len(seen) > 1
    )
    return problems
