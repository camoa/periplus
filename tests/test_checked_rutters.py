"""A bundled rutter that the package lists as checked skips the schema check, and nothing else."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import periplus.validate as validate_module
from periplus.checked_rutters import computed, fingerprint, shipped
from periplus.manifest import LoadedPack, load_manifest
from periplus.packs import parse_pack_name

BUNDLED = Path(validate_module.__file__).parent / "packs"
RUTTER = "go_basic@0.1.0"


def _pack(directory: Path) -> LoadedPack:
    name = parse_pack_name(directory.name)
    assert name is not None
    return LoadedPack(name, directory, str(directory), load_manifest(directory))


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The files the schema validator is asked to check, one entry per file."""
    seen: list[str] = []
    real = validate_module.Draft202012Validator.iter_errors

    def iter_errors(self, instance, *args, **kwargs):
        seen.append(type(instance).__name__)
        return real(self, instance, *args, **kwargs)

    monkeypatch.setattr(validate_module.Draft202012Validator, "iter_errors", iter_errors)
    return seen


def test_the_shipped_list_is_the_bundled_rutters_that_pass_the_schema_check() -> None:
    """When a bundled rutter or a schema changes, write the list again with
    ``.venv/bin/python -m periplus.checked_rutters``."""
    assert sorted(shipped()) == computed()
    assert len(computed()) == len(list(BUNDLED.iterdir()))


def test_a_listed_rutter_is_not_validated_and_reports_what_a_check_reports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _counted(monkeypatch)
    checked, errors = validate_module._check_directory(_pack(BUNDLED / RUTTER), [])
    assert seen == []
    assert errors == ()
    monkeypatch.setattr("periplus.checked_rutters.shipped", lambda: frozenset())
    assert validate_module._check_directory(_pack(BUNDLED / RUTTER), []) == (checked, ())
    assert seen


def test_a_copy_with_one_byte_changed_is_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = tmp_path / RUTTER
    shutil.copytree(BUNDLED / RUTTER, copy)
    assert fingerprint(copy) in shipped()
    with (copy / "pack.yaml").open("a") as manifest:
        manifest.write("# changed\n")
    assert fingerprint(copy) not in shipped()
    seen = _counted(monkeypatch)
    validate_module._check_directory(_pack(copy), [])
    assert seen


def test_a_schema_error_in_a_changed_copy_is_still_reported(tmp_path: Path) -> None:
    copy = tmp_path / RUTTER
    shutil.copytree(BUNDLED / RUTTER, copy)
    (copy / "extra.yaml").write_text("rules:\n  - not_a_key: 1\n")
    _, errors = validate_module._check_directory(_pack(copy), [])
    assert errors
    assert {error.file for error in errors} == {"extra.yaml"}
