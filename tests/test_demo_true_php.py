"""A PHP call ends at the one method its written types give, and never at one nothing declares."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant


def test_a_call_ends_once_and_an_undeclared_method_says_so(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2")
    plant(
        tmp_path,
        {
            "Shop.php": r"""<?php
namespace Shop;
class Entity { function name() {} }
class Book extends Entity { function pages() {} }
class Page extends \Out\Model {
    use Throttles;
    public Entity $held;
    function login() {}
    function inside(Entity $e) {
        if ($e instanceof Book) {
            $e->pages();
        }
        $e->name();
    }
    function after(Entity $e) {
        if (!$e instanceof Book) {
            return;
        }
        $e->pages();
    }
    function both(Entity $e) {
        if ($e instanceof Book) {
            $e->name();
        }
        $e->name();
    }
    function held() {
        if ($this->held instanceof Book) {
            $this->held->pages();
        }
    }
    function caught() {
        try {
            $this->login();
        } catch (\Throwable $e) {
            if ($e instanceof \Out\Loud) {
                $e->shout();
            }
        }
    }
    function made() {
        $page = new Page();
        $page->save();
        return self::DONE;
    }
}
trait Throttles {
    function key() { return $this->login() . $this->missing(); }
}
""",
        },
    )
    document = mapped(tmp_path)
    ids = nodes(document)
    m = "php.method::"
    ends = {(s[len(m) + 5 :], t[len(m) :]) for _, s, t in edges(document, "calls")}
    assert ends == {
        ("Page::inside", r"Shop\Book::pages"),
        ("Page::inside", r"Shop\Entity::name"),
        ("Page::after", r"Shop\Book::pages"),
        ("Page::both", r"Shop\Entity::name"),
        ("Page::held", r"Shop\Book::pages"),
        ("Page::caught", r"Shop\Page::login"),
        ("Page::caught", r"Out\Loud::shout"),
        ("Page::made", r"Shop\Page::save"),
        ("Throttles::key", r"Shop\Page::login"),
        ("Throttles::key", r"Shop\Throttles::missing"),
    }
    own = {
        i: (n["type"], n["state"])
        for i, n in ids.items()
        if n["state"] == "unresolved" and "::" in i[12:]
    }
    assert own == {
        m + r"Out\Loud::shout": ("php.method", "unresolved"),
        m + r"Shop\Page::save": ("php.undeclared_method", "unresolved"),
        m + r"Shop\Throttles::missing": ("php.undeclared_method", "unresolved"),
        r"php.class_constant::Shop\Page::DONE": ("php.undeclared_constant", "unresolved"),
    }
    assert not any(kind == "guard_leaves_call" for kind, _, _ in edges(document))
