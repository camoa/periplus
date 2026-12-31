"""A quoted text equal to an id names the thing only where the framework takes that id."""

from pathlib import Path

from test_demo_a_support import mapped, pin, plant

CODE = r"""<?php
use Drupal\Core\Lock\LockBackendInterface;

function shop_run(LockBackendInterface $lock) {
  $lock->acquire('shop.export_queue');
  \Drupal::moduleHandler()->moduleExists('shop.export_queue');
  \Drupal::moduleHandler()->moduleExists('shop.mailer');
  \Drupal::service('shop.mailer');
}
"""


def test_a_text_equal_to_a_service_or_a_queue_is_no_edge_outside_a_listed_position(
    tmp_path: Path,
) -> None:
    base = "web/modules/custom/shop/"
    plant(tmp_path, {
        base + "shop.info.yml": "name: Shop\ntype: module\n",
        base + "shop.services.yml": "services:\n  shop.mailer:\n    class: Drupal\\shop\\Mailer\n",
        base + "shop.module": CODE,
        base + "src/Mailer.php": "<?php\nnamespace Drupal\\shop;\nclass Mailer {}\n",
        base + "src/Plugin/QueueWorker/Export.php": "<?php\n"
        "namespace Drupal\\shop\\Plugin\\QueueWorker;\n"
        "use Drupal\\Core\\Queue\\QueueWorkerBase;\n"
        "/**\n * @QueueWorker(\n *   id = \"shop.export_queue\",\n *   title = @Translation(\"E\")"
        "\n * )\n */\nclass Export extends QueueWorkerBase {}\n",
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "twig_basic@0.1.0", "drupal_basic@0.6.2")
    document = mapped(tmp_path)
    ids = {n["id"] for n in document["nodes"]}
    queue, service = "drupal.plugin.queue_worker::shop.export_queue", "drupal.service::shop.mailer"
    assert {queue, service} <= ids
    ends = [
        (e["kind"], e["to"]) for e in document["edges"]
        if e["from"] == "php.function::shop_run" and e["to"] in (queue, service)
    ]
    assert ends == [("uses_service", service)]
