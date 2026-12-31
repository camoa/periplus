"""Go's predeclared names and its standard library end at boundary nodes."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

MAIN = """\
package shop

import (
	"encoding/json"
	"os"
	"time"
)

var stat = os.Stat

func max(a int) int { return a }

func Run(b []byte, close func()) string {
	max(len(b))
	close()
	stat("x")
	json.Unmarshal(b, nil)
	now := time.Now
	_ = time.UTC
	_ = now
	return string(b)
}
"""


def _map(root: Path) -> dict:
    plant(root, {"go.mod": "module example.com/shop\n", "shop.go": MAIN})
    pin(root, "go_basic@0.1.2")
    settings = root / ".periplus/settings.yml"
    settings.write_text(settings.read_text() + "values:\n  go_module: example.com/shop\n")
    return mapped(root)


def test_a_builtin_ends_at_the_language_and_an_own_name_at_the_package(tmp_path: Path) -> None:
    document = _map(tmp_path)
    ends = {t for _, f, t in edges(document, "go_calls") if f.endswith("shop.Run")}
    ids = nodes(document)
    assert {"go.function::builtin.len", "go.name::builtin.string"} <= ends
    assert "go.function::example.com/shop.max" in ends
    assert not [t for t in ends if t.endswith("builtin.max") or t.endswith("builtin.close")]
    assert ids["go.function::builtin.len"]["state"] == "boundary"
    assert ids["go.name::builtin.string"]["state"] == "boundary"
    assert not [i for i in ids if i.startswith("go.name::example.com")]


def test_the_standard_library_is_a_boundary(tmp_path: Path) -> None:
    ids = nodes(_map(tmp_path))
    std = {i: n["state"] for i, n in ids.items()
           if n["state"] != "mapped" and i.split("::")[1].startswith(("os", "time", "encoding"))}
    assert set(std.values()) == {"boundary"}, std
    assert {"go.package::os", "go.function::os.Stat", "go.function::time.Now",
            "go.function::encoding/json.Unmarshal"} <= set(std), std
