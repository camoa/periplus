"""A PHP name counts by the import, the class or the trait rule the code writes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, plant

TRAITS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [php_basic@0.5.2]
folders: {source: ./src/**}
""",
    "src/a.php": """\
<?php
namespace A;
trait T1 { public function m() {} }
trait T2 { public function m() {} }
class C { use T1, T2 { T2::m insteadof T1; T1::m as am; }
  private $p, $q; private const X = 1, Y = 2;
  public function go() { $this->m(); $this->am(); } }
class Base { use T1; public function m() {} }
class Kid extends Base { public function m() {} }
""",
}

LARAVEL: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [laravel_basic@0.1.2]
folders: {routes: "./routes/**"}
""",
    "app/Http/Controllers/BookController.php": r"""<?php
namespace App\Http\Controllers;
use Illuminate\Routing\Controller;
use App\Jobs\{Job, Other};
use function Lib\config;
class BookController extends Controller {
  public function __construct() { $this->middleware('auth', ['only' => ['show']]); $this->middleware('guest')->except('index'); $this->middleware('all'); }
  public function show() { event(new Job(new Other)); dispatch(foo(new Other)); dispatch((new Job)->onQueue('x')); return view('books/show'); }
  public function index() { return config('app.name'); }
  public function cl() { dispatch(function () { (new Other)->run(); }); return \config('app.name'); }
}
class Job2 { protected $table = 'x'; }
""",  # noqa: E501
    "app/Jobs/Job.php": r"""<?php
namespace App\Jobs;
function view($x) {}
class Job { public function a() { view('books.show'); } }
class Other {}
""",
    "config/app.php": """\
<?php
return ['name' => 'x', 'k' => ['a' => ['b' => ['c' => ['d' => 1]]]][$i], 's' => ['z' => ']', 'w' => 1][$i], 'ok' => ['in' => ['deep' => 1]]];
""",  # noqa: E501
    "resources/views/books/show.blade.php": """\
hi
""",
    "routes/admin/web.php": """\
<?php
Route::get('/x', 'y');
""",
    "routes/web.php": r"""<?php
use Illuminate\Support\Facades\Route;
use App\Http\Controllers\{BookController, Admin\UserController as UC};
Route::get('/plain/', [BookController::class, 'show']);
Route::prefix('admin')->name('admin.')->group(function () {
  Route::get('/users/', [UC::class, 'index'])->name('users');
  Route::group(['prefix' => 'deep/{id}', 'as' => 'deep.', 'middleware' => ['auth', 'throttle:3']], function () {
    Route::get('/', [BookController::class, 'show'])->name('home');
    Route::middleware('web')->group(function () { Route::get('/in', fn () => 1); });
  });
});
Route::middleware(Authorize::using('x'))->prefix(self::P)->name($n)->group(function () {
  Route::get('/stats', 'x')->name('stats');
});
Route::controller(BookController::class)->as('c.')->group(function () { Route::get('/c', 'show')->name('show'); });
Route::group([], function () { Route::get('/none', 'x'); });
""",  # noqa: E501
}

WORDPRESS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [wordpress_basic@0.1.3]
folders: {wp_own_plugins: [acme]}
""",
    "wp-content/plugins/acme/acme.php": r"""<?php
namespace Acme;
use Acme\Lib\Foo;
use Acme\{Deep\Bar, Deep\Baz as Bz};
class Own { public static function o() {} }
class Boot { public function go() {
  add_action('init', [Foo::class, 'run']);
  add_action('a1', [Bar::class, 'run']);
  add_filter('a2', array(Bz::class, 'gone'));
  add_action('a3', [Own::class, 'o']);
  add_action('a4', [\Acme\Lib\Foo::class, 'run']);
  add_shortcode('sc', [Foo::class, 'run']);
  add_action('in', function () { add_action('x', fn() => 1); add_action('y', fn() => 2); });
  add_action('out', function () {
    add_action('z', fn() => 1);
  });
  do_action('x'); do_action('y'); do_action('z'); do_action('a2');
} }
""",
    "wp-content/plugins/acme/src/Bar.php": r"""<?php
namespace Acme\Deep;
class Base0 { public static function run() {} }
class Bar extends Base0 {}
class Baz {}
""",
    "wp-content/plugins/acme/src/Foo.php": r"""<?php
namespace Acme\Lib;
class Foo { public static function run() {} }
""",
}

OLD: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [php_basic@0.5.2, php_bad_code@0.1.1]
folders: {source: ./src/**}
""",
    "src/a.php": r"""<?php
namespace A;
function strftime($x) {}
class C {
  function m() { strftime('x'); extract($a); }
  function n() { \strftime('x'); each($a); mysql_query('x'); }
}
""",
    "src/b.php": r"""<?php
namespace B;
use function A\strftime;
use function A\utf8_encode;
function g() { strftime('x'); utf8_encode('x'); extract($a); assert('x > 1'); }
""",
    "src/c.php": """\
<?php
function each($x) {}
function extract2() {}
function h() { strftime('x'); assert('$x'); }
""",
}


def _edges(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["kind"], edge["from"], edge["to"]) for edge in document["edges"]}


def _of(root: Path, files: dict[str, str | bytes]) -> set[tuple[str, str, str]]:
    plant(root, files)
    return _edges(mapped(root))


def test_insteadof_and_overrides_follow_the_written_trait(tmp_path: Path) -> None:
    edges = _of(tmp_path, TRAITS)
    assert ("aliases_method", r"php.method::A\C::m", r"php.method::A\T2::m") in edges
    assert ("aliases_method", r"php.method::A\C::am", r"php.method::A\T1::m") in edges
    assert ("calls", r"php.method::A\C::go", r"php.method::A\C::m") in edges


def test_laravel_helpers_count_as_the_function_the_file_binds(tmp_path: Path) -> None:
    edges = _of(tmp_path, LARAVEL)
    show = r"php.method::App\Http\Controllers\BookController::show"
    dispatched = {end for kind, _, end in edges if kind == "laravel_dispatches"}
    assert dispatched == {r"php.type::App\Jobs\Job"}
    assert {(start, end) for kind, start, end in edges if kind == "renders"} == {
        (show, "laravel.view::books.show")
    }
    reads = {start for kind, start, _ in edges if kind == "reads_config"}
    assert reads == {r"php.method::App\Http\Controllers\BookController::cl"}


def test_a_group_use_binds_a_controller_and_a_callback(tmp_path: Path) -> None:
    (tmp_path / "laravel").mkdir()
    (tmp_path / "wordpress").mkdir()
    laravel = _of(tmp_path / "laravel", LARAVEL)
    users = r"php.method::App\Http\Controllers\Admin\UserController::index"
    assert ("route_handled_by", "laravel.route::web:GET admin/users", users) in laravel
    wordpress = _of(tmp_path / "wordpress", WORDPRESS)
    run = r"php.method::Acme\Deep\Base0::run"
    assert ("wp_runs_callback", "wp.hook::a1", run) in wordpress
    gone = r"php.method::Acme\Deep\Baz::gone"
    assert ("wp_runs_callback", "wp.hook::a2", gone) in wordpress


def test_a_project_function_is_not_the_deprecated_one(tmp_path: Path) -> None:
    marked = {
        (start, end.split("::", 1)[1])
        for kind, start, end in _of(tmp_path, OLD)
        if kind in ("php_uses_deprecated", "php_uses_bad_practice")
    }
    assert marked == {
        (r"php.function::B\g", "assert() with a text argument"),
        (r"php.function::B\g", "extract()"),
        ("php.function::h", "assert() with a text argument"),
        ("php.function::h", "function strftime()"),
        (r"php.method::A\C::m", "extract()"),
        (r"php.method::A\C::n", "function mysql_query()"),
        (r"php.method::A\C::n", "function strftime()"),
    }


IMPORTS: dict[str, str | bytes] = {
    ".periplus/settings.yml": """\
periplus_version: 0
packs: [php_basic@0.5.2, php_bad_code@0.1.1]
folders: {source: ./src/**}
""",
    "src/a.php": r"""<?php
namespace Lib;
function Foo() {}
function bar() {}
function strftime() {}
const E_STRICT = 1;
class bar {}
""",
    "src/b.php": r"""<?php
namespace App;
use Lib\Foo;
use const Lib\bar;
use function Lib\one, Lib\Foo as two, Lib\strftime;
use Lib\{function utf8_encode, const FILE_TEXT};
function calls() { Foo(); bar(); two(); strftime(); utf8_encode('x'); }
function reads() { $a = E_STRICT; $b = FILE_TEXT; }
""",
    "src/c.php": r"""<?php
namespace App;
use const Lib\other, Lib\E_STRICT;
function imported() { $a = E_STRICT; }
function phps() { $b = \E_STRICT; }
""",
    "src/d.php": r"""<?php
namespace Lib;
function own() { $a = E_STRICT; }
""",
    "src/e.php": r"""<?php
use const Lib\{E_STRICT};
function grouped() { $a = E_STRICT; }
function bare() { $a = FILE_TEXT; }
""",
}


def test_a_plain_call_resolves_through_function_imports_alone(tmp_path: Path) -> None:
    """use Lib\\Foo; imports a class and use const Lib\\bar; a constant, so Foo() and bar() are
    global functions, and a list writes the keyword function once for all its names."""
    calls = {
        end
        for kind, start, end in _of(tmp_path, IMPORTS)
        if kind == "calls" and start == r"php.function::App\calls"
    }
    assert calls == {
        "php.function::Foo",
        "php.function::bar",
        r"php.function::Lib\Foo",
        r"php.function::Lib\strftime",
        r"php.function::Lib\utf8_encode",
    }


def test_an_imported_or_own_constant_is_not_the_deprecated_one(tmp_path: Path) -> None:
    marked = {
        (start, end)
        for kind, start, end in _of(tmp_path, IMPORTS)
        if kind == "php_uses_deprecated"
    }
    assert marked == {
        (r"php.function::App\phps", "php_bad_code.pattern::constant E_STRICT"),
        (r"php.function::App\reads", "php_bad_code.pattern::constant E_STRICT"),
        ("php.function::bare", "php_bad_code.pattern::constant FILE_TEXT"),
    }


def test_a_list_of_class_imports_binds_each_name(tmp_path: Path) -> None:
    files = {
        **LARAVEL,
        "routes/web.php": r"""<?php
use Illuminate\Support\Facades\Route;
use App\Jobs\Job, App\Http\Controllers\BookController as BC;
Route::get('/plain/', [BC::class, 'show']);
""",
    }
    show = r"php.method::App\Http\Controllers\BookController::show"
    assert ("route_handled_by", "laravel.route::web:GET /plain/", show) in _of(tmp_path, files)
