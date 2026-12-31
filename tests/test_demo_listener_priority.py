"""A listener's priority is on its edge only when the code writes one."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import mapped, pin, plant


def test_a_symfony_subscriber_gives_a_priority_only_where_it_writes_one(tmp_path: Path) -> None:
    pin(tmp_path, "php_basic@0.5.2", "symfony_basic@0.1.1")
    plant(
        tmp_path,
        {
            "src/Sub.php": r"""<?php

namespace App;

class Sub implements \Symfony\Component\EventDispatcher\EventSubscriberInterface {

    public static function getSubscribedEvents() {
        return [
            'shop.paid' => 'onPaid',
            'shop.sent' => ['onSent'],
            'shop.lost' => ['onLost', 12],
        ];
    }

    public function onPaid() {}
    public function onSent() {}
    public function onLost() {}
}
"""
        },
    )
    found = {
        e["to"].rpartition("::")[2]: e.get("attributes")
        for e in mapped(tmp_path)["edges"]
        if e["kind"] == "symfony_subscribed_by"
    }
    assert found == {"onPaid": None, "onSent": None, "onLost": {"listener_priority": "12"}}
