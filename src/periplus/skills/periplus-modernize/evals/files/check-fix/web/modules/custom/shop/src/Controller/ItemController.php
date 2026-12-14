<?php

namespace Drupal\shop\Controller;

use Drupal\user\Entity\Role;

class ItemController {

  public function list() {
    return $this->load();
  }

  protected function load() {
    $storage = \Drupal::entityTypeManager()->getStorage('node');
    return $storage->loadMultiple();
  }

  public function roles() {
    return Role::loadMultiple();
  }

}
