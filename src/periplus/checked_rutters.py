"""The bundled rutters that pass the schema check, shipped as a list of fingerprints.

Each map build checks every rutter it loads against the manifest and rule-file schemas, and for
the bundled rutters that check gives the same answer on every run: their files ship with the
package. A rutter whose fingerprint is in ``checked-rutters.json`` skips that one check; every
other check still runs. The fingerprint is the sha256 of the two schemas and of every file in the
rutter's folder, so a changed file or schema is never on the list, and a list that falls behind
makes a run slower, never different.

Run ``python -m periplus.checked_rutters`` to write the list again after a bundled rutter or a
schema changes. ``tests/test_checked_rutters.py`` fails until it is.
"""

from __future__ import annotations

import hashlib
import importlib.resources
import json
from functools import cache
from importlib.resources.abc import Traversable
from pathlib import Path

from periplus.packs import PACKS_DIRECTORY, folder_digest, parse_pack_name

__all__ = ["LIST_FILE", "computed", "fingerprint", "shipped"]

#: The list, beside the bundled rutters' folder in the installed package.
LIST_FILE = "checked-rutters.json"


@cache
def _schemas_digest() -> str:
    """The sha256 of the manifest schema and the rule-file schema, in that order."""
    from periplus.validate import MANIFEST_SCHEMA, PACK_FILE_SCHEMA, _schema

    texts = (
        json.dumps(_schema(name), sort_keys=True) for name in (MANIFEST_SCHEMA, PACK_FILE_SCHEMA)
    )
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()


def fingerprint(directory: Traversable) -> str:
    """The fingerprint of one rutter folder: its files and the schemas that check them."""
    return hashlib.sha256(f"{_schemas_digest()}\0{folder_digest(directory)}".encode()).hexdigest()


@cache
def shipped() -> frozenset[str]:
    """The fingerprints the installed package lists; empty when it lists none."""
    node = importlib.resources.files("periplus") / LIST_FILE
    if not node.is_file():
        return frozenset()
    return frozenset(json.loads(node.read_text(encoding="utf-8"))["fingerprints"])


def computed() -> list[str]:
    """The fingerprint of each bundled rutter that passes the schema check now, sorted."""
    from periplus.manifest import LoadedPack, load_manifest
    from periplus.validate import _validated

    found = []
    for directory in importlib.resources.files("periplus").joinpath(PACKS_DIRECTORY).iterdir():
        name = parse_pack_name(directory.name)
        if name is None or not directory.is_dir():
            continue
        pack = LoadedPack(name, directory, directory.name, load_manifest(directory))
        _, errors, unread = _validated(pack)
        if not errors and not unread:
            found.append(fingerprint(directory))
    return sorted(found)


def main() -> None:
    """Write the list into the package folder this module was loaded from."""
    target = Path(__file__).with_name(LIST_FILE)
    document = {
        "about": "Bundled rutters that pass the schema check; see periplus/checked_rutters.py.",
        "fingerprints": computed(),
    }
    target.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(document['fingerprints'])} fingerprints to {target}")


if __name__ == "__main__":
    main()
