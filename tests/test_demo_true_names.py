"""A name a file writes ends once, at what its own import binds."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, plant


def test_a_reexported_name_ends_once_and_the_files_own_import_hides_a_star(
    tmp_path: Path,
) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
            "shop/__init__.py": "",
            "shop/base.py": "import os\n\nHOME = os.environ\n",
            "shop/live.py": "# A comment just before the import.\nimport os\n"
            "from .base import *\n\nNAME = os.environ\nPLACE = HOME\n",
            "shop/tokens/__init__.py": "from .kinds import Expect, make\n",
            "shop/tokens/kinds.py": "class Expect:\n    BODY = 1\n\ndef make():\n    pass\n",
            "shop/use.py": "from shop.tokens import Expect, make\n\nWANTED = [Expect.BODY, make]\n",
        },
    )
    assert {(s, t) for _, s, t in edges(mapped(tmp_path), "py_uses")} == {
        ("py::shop.base", "py::os.environ"),
        ("py::shop.live", "py::os.environ"),
        ("py::shop.live", "py.variable::shop.base.HOME"),
        ("py::shop.use", "py.variable::shop.tokens.kinds.Expect.BODY"),
        ("py::shop.use", "py.class::shop.tokens.kinds.Expect"),
        ("py::shop.use", "py::shop.tokens.kinds.make"),
    }


def test_a_method_several_outside_bases_may_give_ends_once(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
            "shop.py": """from abc import ABC

import cms
import cms as c
from cms import Draft, Page


class Wide(Draft, Page):
    def show(self):
        return super().show(self.make())


class One(Page):
    def show(self):
        return super().show(self.make())


class Dotted(cms.Page):
    def show(self):
        return super().show(self.make())


class Renamed(c.Page):
    def show(self):
        return super().show(self.make())


class Lone(c.other.Page):
    def show(self):
        return super().show()


class Wallet(ABC):
    def pay(self):
        return self.fetch()


class Read:
    @classmethod
    def names(cls):
        return []


class Change:
    @classmethod
    def names(cls):
        return []


class Settings(Change, Read):
    pass


def main():
    Settings.names()
    Wide.build()
""",
        },
    )
    document = mapped(tmp_path)
    calls = {(s[4:], t[4:]) for _, s, t in edges(document, "py_calls") if t != "py::builtins.super"}
    assert calls == {
        ("shop.Wide.show", "shop.Wide.super().show"),
        ("shop.Wide.show", "shop.Wide.make"),
        ("shop.One.show", "cms.Page.show"),
        ("shop.One.show", "cms.Page.make"),
        ("shop.Dotted.show", "cms.Page.show"),
        ("shop.Dotted.show", "cms.Page.make"),
        ("shop.Renamed.show", "cms.Page.show"),
        ("shop.Renamed.show", "cms.Page.make"),
        ("shop.Lone.show", "shop.Lone.super().show"),
        ("shop.Wallet.pay", "shop.Wallet.fetch"),
        ("shop.main", "shop.Change.names"),
    }
    ids = nodes(document)
    for name in ("shop.Wide.super().show", "shop.Wide.make", "shop.Wallet.fetch"):
        assert (ids[f"py::{name}"]["type"], ids[f"py::{name}"]["state"]) == (
            "py.unread",
            "unresolved",
        )


def test_an_imported_variable_read_as_a_value_ends_at_the_variable(tmp_path: Path) -> None:
    plant(
        tmp_path,
        {
            ".periplus/settings.yml": "periplus_version: 0\npacks: [python_basic@0.1.3]\n",
            "conf/__init__.py": "from .kinds import LIMIT, Kind\n",
            "conf/kinds.py": "LIMIT = 3\n\n\nclass Kind:\n    DENY = 1\n",
            "shop.py": """from conf import LIMIT, Kind
from conf.kinds import LIMIT as most


def show():
    print(LIMIT)
    print(most)
    print(Kind.DENY)
    print(Kind.ALLOW)


def other(LIMIT):
    print(LIMIT)
""",
        },
    )
    document = mapped(tmp_path)
    limit, deny = "py.variable::conf.kinds.LIMIT", "py.variable::conf.kinds.Kind.DENY"
    assert {
        (e["to"], place["line"])
        for e in document["edges"]
        if e["kind"] == "py_uses"
        for place in e["locations"]
    } == {
        (limit, 6),
        (limit, 7),
        (deny, 8),
        ("py.class::conf.kinds.Kind", 8),
        ("py.class::conf.kinds.Kind", 9),
    }
