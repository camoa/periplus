"""Setup shared across the test files."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

import periplus.manifest as manifest_module
from periplus.checked_rutters import fingerprint

BUNDLED = str(Path(manifest_module.__file__).parent / "packs")


def pytest_report_header() -> str:
    """The machine's load when the run starts, so a timing on the record carries its load."""
    return "load average at start: " + " ".join(f"{x:.2f}" for x in os.getloadavg())


@pytest.fixture(autouse=True, scope="session")
def _bundled_rutters_load_once() -> Iterator[None]:
    """Each bundled rutter is read once per test process and the same one is given to every run
    after, so a test pays for its own files and not for parsing the bundled rutters again. The
    whole run still happens in each test. A copy whose files differ has another fingerprint and is
    read on its own; a rutter that fails to load is read again each time."""
    real = manifest_module._load
    loaded: dict[tuple[str, str, str], manifest_module.LoadedPack] = {}

    def load_once(entry, problems):
        if not str(entry.directory).startswith(BUNDLED):
            return real(entry, problems)
        key = (entry.path, str(entry.directory), fingerprint(entry.directory))
        if key not in loaded:
            before = len(problems)
            pack = real(entry, problems)
            if pack is None or len(problems) != before:
                return pack
            loaded[key] = pack
        return loaded[key]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(manifest_module, "_load", load_once)
        _real_load.append(real)
        yield


_real_load: list = []


@pytest.fixture(autouse=True)
def _fresh_rutters(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A test marked ``fresh_rutters`` reads every rutter itself, as one ``periplus map`` does."""
    if request.node.get_closest_marker("fresh_rutters"):
        monkeypatch.setattr(manifest_module, "_load", _real_load[0])
