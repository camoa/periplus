"""A static call on a project's facade ends at the class its accessor names."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

FACADE = r"""<?php
namespace App\Facades;
use App\Logger;
use Illuminate\Support\Facades\Facade;
class %s extends Facade {
  protected static function getFacadeAccessor() { return %s; }
}
"""
PROVIDER = r"""<?php
namespace App\Providers;
use App\Logger;
use Illuminate\Support\ServiceProvider;
class AppServiceProvider extends ServiceProvider {
  public array $singletons = ['activity' => Logger::class];
}
"""
CALLER = r"""<?php
namespace App;
use App\Facades\Activity;
use App\Facades\Log;
class Shop {
  public function run() {
    Activity::add('x');
    Log::add('x');
    Activity::absent();
  }
}
"""


def test_a_facade_call_ends_at_the_method_of_the_class_behind_it(tmp_path: Path) -> None:
    plant(tmp_path, {
        "app/Facades/Activity.php": FACADE % ("Activity", "'activity'"),
        "app/Facades/Log.php": FACADE % ("Log", "Logger::class"),
        "app/Providers/AppServiceProvider.php": PROVIDER,
        "app/Logger.php": "<?php\nnamespace App;\nclass Logger {\n"
        "  public function add($x) {}\n}\n",
        "app/Shop.php": CALLER,
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "laravel_basic@0.1.2")
    document = mapped(tmp_path)
    run = "php.method::App\\Shop::run"
    assert {end for _, start, end in edges(document, "calls") if start == run} == {
        "php.method::App\\Logger::add", "php.method::App\\Facades\\Activity::absent"
    }
    add, = (e for e in document["edges"] if e["to"].endswith("Logger::add") and e["from"] == run)
    assert [place["line"] for place in add["locations"]] == [7, 8]
    assert not [n for n in document["nodes"] if n["id"].endswith(("Activity::add", "Log::add"))]
