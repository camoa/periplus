"""``periplus update``: move a project's pins to the rutter versions that are installed.

The installed version of a name is read off the same roots and candidates ``resolve`` builds, so
what this command writes is what ``map`` loads. When more than one root ships the name, the first
root in ``resolve_pack_roots`` order that holds it supplies the version: project, user config,
bundled, then ``pack_paths``. That is this module's rule, stated here; the resolver's order never
decides an outcome. A name the project root holds is kept, because the project copy is what is
installed for that project. A pin moves downward as well as upward, and the report says so, because
a pin nothing on the search path ships cannot be mapped at all. A ``<name>@latest`` pin already
follows the installed version, so it is kept and the report names the version it resolves to.

``resolve`` reports a stale pin as ``PIN_UNMATCHED``, the case this command serves, so that code
is not carried into its report. Every other resolution problem is, ``PIN_DUPLICATED`` included, and
ends the run before the file is touched.

The file is read and written through ruamel's round-trip loader so its comments survive. That is
the one thing the safe loader in ``settings.py`` cannot do.

``check_own`` then loads each rutter the project root ships as ``periplus validate`` loads it, so
a rule the installed engine refuses shows here and not first at ``periplus map``. Validate checks
every pinned pack together; a problem whose detail names another pinned pack is that pack's, and is
left out. A problem that names no pack, such as another pack's unreadable manifest, is kept: map
refuses the project for it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from periplus.errors import ExitCode, Problem
from periplus.layout import PROJECT_MARKER, SETTINGS_FILENAME
from periplus.packs import LATEST, PackCandidate, parse_pack_name, version_key
from periplus.preflight import DependencyStatus
from periplus.report import _escape, _json_problem
from periplus.resolution import resolve

__all__ = [
    "RENDERERS",
    "Change",
    "Checked",
    "Kept",
    "UpdateReport",
    "check_own",
    "render_checked",
    "render_json",
    "render_text",
    "update_pins",
]

#: Where in the file the pin list sits, read off the text so the rewrite keeps the file's own
#: indentation of ``- `` rather than imposing one.
_FIRST_ITEM = re.compile(r"^packs:[^\n]*\n(?:[ \t]*(?:#[^\n]*)?\n)*?( *)- ", re.MULTILINE)

_OWN = "shipped from the project's own packs"


@dataclass(frozen=True, slots=True)
class Change:
    """A pin moved: the rutter's name, the version it was pinned at, and the version now."""

    name: str
    old: str
    new: str
    also_available: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Kept:
    """A pin left as it was, and why."""

    pin: str
    reason: str


@dataclass(frozen=True, slots=True)
class Checked:
    """A project rutter loaded by the installed engine, and its problems; none when it loads."""

    pin: str
    problems: tuple[Problem, ...]


@dataclass(frozen=True, slots=True)
class UpdateReport:
    changed: tuple[Change, ...]
    kept: tuple[Kept, ...]
    problems: tuple[Problem, ...]
    #: Each duplicated pin's roots as separate names, because ``detail["roots"]`` joins them with
    #: ``, `` and a root name may hold that.
    duplicate_roots: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    checked: tuple[Checked, ...] = ()

    @property
    def exit_code(self) -> ExitCode:
        """The lowest code among the problems and the checked rutters' problems, or ``OK``."""
        found = [*self.problems, *(p for c in self.checked for p in c.problems)]
        return min((problem.code for problem in found), default=ExitCode.OK)


def _pin_outcome(
    pin: str, followed: Mapping[str, str], candidates: tuple[PackCandidate, ...]
) -> Change | Kept:
    """The move one pin makes to the installed version, or the reason it is kept as it is."""
    name = parse_pack_name(pin)
    if name is not None and name.version == LATEST and pin in followed:
        return Kept(pin, f"follows the latest installed, {followed[pin]}")
    holders = [
        (candidate.root.kind, candidate.name.version)
        for candidate in candidates
        if candidate.status == "named"
        and candidate.name is not None
        and name is not None
        and candidate.name.pack == name.pack
    ]
    if name is None or not holders:
        return Kept(pin, "not shipped by any rutter on the search path")
    if holders[0][0] in ("project", "configured"):
        return Kept(pin, _OWN if holders[0][0] == "project" else "shipped from a pack_paths root")
    if holders[0][1] == name.version:
        return Kept(pin, "already current")
    new = holders[0][1]
    others = tuple(sorted({version for _, version in holders[1:] if version != new}))
    return Change(name.pack, name.version, new, others)


def update_pins(
    start: Path, env: Mapping[str, str], dependencies: tuple[DependencyStatus, ...]
) -> UpdateReport:
    """Rewrite each pin whose name an installed rutter ships, and report every pin either way."""
    resolution = resolve(start=start, env=env, dependencies=dependencies)
    carried = tuple(
        problem for problem in resolution.problems if problem.code is not ExitCode.PIN_UNMATCHED
    )
    path = (
        resolution.project_root / PROJECT_MARKER / SETTINGS_FILENAME
        if resolution.project_root is not None
        else None
    )
    if carried:
        duplicate_roots = {
            problem.detail["pin"]: tuple(
                candidate.root.display
                for candidate in resolution.candidates
                if candidate.name is not None and candidate.entry == problem.detail["pin"]
            )
            for problem in carried
            if problem.code is ExitCode.PIN_DUPLICATED
        }
        return UpdateReport((), (), carried, duplicate_roots)
    if path is None or not path.is_file():
        message = f"no {PROJECT_MARKER}/{SETTINGS_FILENAME} found for this project"
        return UpdateReport((), (), (Problem(ExitCode.NO_SETTINGS, message, {}),))

    text = path.read_text(encoding="utf-8")
    yaml = YAML(typ="rt")
    yaml.preserve_quotes = True
    match = _FIRST_ITEM.search(text)
    offset = len(match.group(1)) if match else 0
    yaml.indent(mapping=2, sequence=offset + 2, offset=offset)
    try:
        document = yaml.load(text)
    except YAMLError as error:
        problem = Problem(ExitCode.UNREADABLE_SETTINGS, f"{path} is not valid YAML: {error}", {})
        return UpdateReport((), (), (problem,))
    pins = document.get("packs") if hasattr(document, "get") else None
    if not isinstance(pins, list):
        return UpdateReport((), (), ())

    changed: list[Change] = []
    kept: list[Kept] = []
    followed = {match.pin: match.name.version for match in resolution.packs}
    for index, item in enumerate(pins):
        outcome = _pin_outcome(str(item), followed, resolution.candidates)
        if isinstance(outcome, Change):
            pins[index] = type(item)(f"{outcome.name}@{outcome.new}")
            changed.append(outcome)
        else:
            kept.append(outcome)
    if changed:
        with path.open("w", encoding="utf-8") as handle:
            yaml.dump(document, handle)
    return UpdateReport(tuple(changed), tuple(kept), ())


def check_own(
    report: UpdateReport,
    start: Path,
    env: Mapping[str, str],
    dependencies: tuple[DependencyStatus, ...],
    install: bool,
) -> UpdateReport:
    """``report`` with each kept pin the project's own packs ship loaded as ``validate`` loads it,
    ``install`` passed on to it.

    ``PIN_UNMATCHED`` is left out, as ``update_pins`` leaves it out. Without ``install``, so is a
    grammar mismatch of a grammar ``periplus map`` would install, since map installs it when
    ``automatic`` allows.
    """
    # Imported here: `periplus.engine.check` imports `periplus.validate`.
    from periplus.engine.check import schema_problem
    from periplus.grammars import automatic, grammar_folder, missing, needed
    from periplus.manifest import resolve_pack_order
    from periplus.validate import validate

    installable: set[tuple[str, str]] = set()
    if not install and automatic(env):
        resolution = resolve(start=start, env=env, dependencies=dependencies)
        if not resolution.problems:
            packs, _ = resolve_pack_order(resolution.packs, resolution.candidates)
            installable = set(missing(needed(packs), grammar_folder(env)))

    pinned = {kept.pin.partition("@")[0] for kept in report.kept}
    pinned |= {change.name for change in report.changed}
    checked = []
    for kept in report.kept:
        if kept.reason != _OWN:
            continue
        found = validate(
            start=start, env=env, dependencies=dependencies, requested=kept.pin, install=install
        )
        name = kept.pin.partition("@")[0]
        problems = [schema_problem(name, error) for error in found.errors] + [
            problem
            for problem in found.problems
            if problem.code is not ExitCode.PIN_UNMATCHED
            and problem.detail.get("pack", name) not in pinned - {name}
            and not (
                problem.code is ExitCode.GRAMMAR_MISMATCH
                and (problem.detail.get("distribution"), problem.detail.get("pinned"))
                in installable
            )
        ]
        checked.append(Checked(kept.pin, tuple(problems)))
    return UpdateReport(
        changed=report.changed,
        kept=report.kept,
        problems=report.problems,
        duplicate_roots=report.duplicate_roots,
        checked=tuple(checked),
    )


def _newer(change: Change) -> bool:
    return version_key(change.new) >= version_key(change.old)


def render_text(report: UpdateReport) -> str:
    """One line per changed pin as ``name: old -> new``, one per kept pin with its reason, then the
    lines of ``render_checked``."""
    lines: list[str] = []
    for change in report.changed:
        line = f"{_escape(change.name)}: {_escape(change.old)} -> {_escape(change.new)}"
        if not _newer(change):
            line += " (a lower version than the pin)"
        if change.also_available:
            line += f" (also available: {_escape(', '.join(change.also_available))})"
        lines.append(line)
    lines += [f"kept {_escape(kept.pin)}: {_escape(kept.reason)}" for kept in report.kept]
    for problem in report.problems:
        lines.append(_escape(problem.message))
        if problem.code is ExitCode.PIN_DUPLICATED:
            lines += [
                f"  {_escape(root)}" for root in report.duplicate_roots[problem.detail["pin"]]
            ]
    return ("\n".join(lines) + "\n" if lines else "") + render_checked(report)


def render_checked(report: UpdateReport) -> str:
    """One line per checked rutter that loads, one per problem of a rutter that does not."""
    lines: list[str] = []
    for checked in report.checked:
        pin = _escape(checked.pin)
        lines += [
            f"checked {pin}: {int(p.code)}  {_escape(p.message)}" for p in checked.problems
        ] or [f"checked {pin}: loads"]
    return "".join(f"{line}\n" for line in lines)


def render_json(report: UpdateReport) -> str:
    """The report as one JSON document, keys sorted, ``ensure_ascii=True``."""
    payload = {
        "changed": [
            {
                "name": change.name,
                "old": change.old,
                "new": change.new,
                "downward": not _newer(change),
                "also_available": list(change.also_available),
            }
            for change in report.changed
        ],
        "kept": [{"pin": kept.pin, "reason": kept.reason} for kept in report.kept],
        "problems": [_json_problem(p) for p in report.problems],
        "checked": [
            {"pin": c.pin, "problems": [_json_problem(p) for p in c.problems]}
            for c in report.checked
        ],
    }
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


#: The formats ``update --format`` offers. ``cli.build_parser`` writes the same two names as a
#: literal, because ``cli`` may not import this module.
RENDERERS: Mapping[str, Callable[[UpdateReport], str]] = {
    "text": render_text,
    "json": render_json,
}
