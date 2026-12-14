<?php

namespace Drupal\shop\Controller;

class ItemController {

  public function list() {
    return $this->load('');
  }

  protected function load($name) {
    $storage = \Drupal::entityTypeManager()->getStorage('node');
    $found = \Drupal::database()->query("SELECT nid FROM {node_field_data} WHERE title = '" . $name . "'");
    return $storage->loadMultiple($found->fetchCol());
  }

  public function roles() {
    return user_roles(TRUE);
  }

}
