"""``python -m periplus`` runs the installed command's entry and exits with its code."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

from periplus.cli import main


def test_python_m_periplus_exits_with_the_code_main_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    args = ["diff", "old.json", "new.json"]
    expected = main(args)
    assert expected != 0
    capsys.readouterr()
    monkeypatch.setattr("sys.argv", ["periplus", *args])

    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("periplus", run_name="__main__")

    assert stopped.value.code == expected
    assert capsys.readouterr().out.startswith("periplus diff\n")
