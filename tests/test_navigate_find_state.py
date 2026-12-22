"""``periplus find --state``: keep the nodes in a state, such as referenced or unresolved."""

from __future__ import annotations

from pathlib import Path

import pytest
from _find_site import site

from periplus.cli import main
from periplus.navigate import find


def test_a_state_alone_lists_every_node_in_it(tmp_path: Path) -> None:
    report = find.run(
        tmp_path, {}, find.FindOptions("", (), 0, site(tmp_path), states=["unresolved"])
    )

    assert [row.id for row in report.matches.items] == ["fn::login_check"]
    assert report.warnings == ()
    assert "fn::login_check  t.function  unresolved" in find.render_text(report)


def test_a_state_narrows_the_words(tmp_path: Path) -> None:
    where = site(tmp_path)
    every = find.run(tmp_path, {}, find.FindOptions("login", (), 0, where))
    mapped = find.run(tmp_path, {}, find.FindOptions("login", (), 0, where, states=["mapped"]))

    assert "fn::login_check" in [row.id for row in every.matches.items]
    assert [row.id for row in mapped.matches.items] == [
        row.id for row in every.matches.items if row.state == "mapped"
    ]


def test_a_state_no_node_is_in_warns_with_the_states_the_map_holds(tmp_path: Path) -> None:
    report = find.run(
        tmp_path, {}, find.FindOptions("", (), 0, site(tmp_path), states=["referenced"])
    )

    assert report.matches.items == ()
    assert report.warnings == (
        "no node is in the state 'referenced'; the map's states: mapped, unresolved",
    )


def test_main_takes_repeated_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    map_path = site(tmp_path)
    monkeypatch.chdir(tmp_path)

    argv = ["find", "--state", "unresolved", "--state", "referenced", "--map", str(map_path)]
    assert main([*argv, "--ids"]) == 0
    assert capsys.readouterr().out == "fn::login_check\n"


def test_an_edge_is_kept_only_when_an_end_is_in_the_state(tmp_path: Path) -> None:
    where = site(tmp_path)

    assert (
        find.run(tmp_path, {}, find.FindOptions("lockout", (), 0, where, states=["mapped"])).edges
        != ()
    )
    assert (
        find.run(
            tmp_path, {}, find.FindOptions("lockout", (), 0, where, states=["unresolved"])
        ).edges
        == ()
    )
