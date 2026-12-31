"""Compare two Periplus maps: the counts that changed, what was added, and what one rule made.

Run it as ``measure.py BEFORE_MAP AFTER_MAP [PACK/RULE]``. It prints ``Measured``, one line per
changed count of ``counts.nodes_by_state``, ``counts.nodes_by_type`` and ``counts.edges_by_kind``,
the number of nodes and edges added and, with a rule, the nodes and edges whose provenance names it.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def _read(path: Path) -> Any:
    """The JSON at ``path``. A cover, written for a map with two or more units, is read through
    ``periplus single``, which prints the one map it and its sheets hold."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "periplus_cover_version" not in data:
        return data
    try:
        done = subprocess.run(  # noqa: S603 - a fixed command; the path is an argument
            ["periplus", "single", "--map", str(path)],  # noqa: S607 - the skills need it on PATH
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except OSError as error:
        raise ValueError(f"periplus single cannot run: {error}") from error
    if done.returncode != 0:
        raise ValueError(done.stderr.strip() or f"periplus single exited {done.returncode}")
    return json.loads(done.stdout)


def _load(path: str) -> dict[str, Any]:
    data = _read(Path(path))
    if not isinstance(data, dict) or not {"counts", "nodes", "edges"} <= data.keys():
        raise ValueError("not a Periplus map")
    return data


def _named(item: dict[str, Any], pack: str, rule: str) -> bool:
    return any(p.get("pack") == pack and p.get("rule") == rule for p in item["provenance"])


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) not in (2, 3):
        print("usage: measure.py BEFORE_MAP AFTER_MAP [RUTTER/RULE]", file=sys.stderr)
        return 2
    try:
        before, after = _load(args[0]), _load(args[1])
    except (OSError, ValueError) as error:
        print(f"cannot read a map: {error}", file=sys.stderr)
        return 2
    print("Measured")
    for group, key in (
        ("state", "nodes_by_state"),
        ("type", "nodes_by_type"),
        ("kind", "edges_by_kind"),
    ):
        was, now = before["counts"].get(key, {}), after["counts"].get(key, {})
        for name in sorted(set(was) | set(now)):
            a, b = was.get(name, 0), now.get(name, 0)
            if a != b:
                print(f"{group}  {name}  {a}  {b}  {b - a:+d}")
    old_nodes = {n["id"] for n in before["nodes"]}
    old_edges = {(e["from"], e["kind"], e["to"]) for e in before["edges"]}
    added_nodes = [n for n in after["nodes"] if n["id"] not in old_nodes]
    added_edges = [e for e in after["edges"] if (e["from"], e["kind"], e["to"]) not in old_edges]
    print("added nodes ", len(added_nodes))
    print("added edges ", len(added_edges))
    if len(args) == 3:
        pack, _, rule = args[2].partition("/")
        for node_id in sorted(n["id"] for n in after["nodes"] if _named(n, pack, rule)):
            print(f"node  {node_id}")
        made = [e for e in after["edges"] if _named(e, pack, rule)]
        for row in sorted((e["from"], e["kind"], e["to"]) for e in made):
            print("edge  " + "  ".join(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
