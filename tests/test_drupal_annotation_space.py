"""An annotation reads the same with a space between its name and its bracket, ``@Block (``, as
without one: every fact of the module's map is the same in both."""

from pathlib import Path
from typing import Any

from test_demo_a_support import mapped, pin, plant

INFO = "name: Shop\ntype: module\ncore_version_requirement: ^10\n"
# Folder of the plugin, annotation name, body.
PLUGINS = [
    ("Block", "Block", 'id = "shop_block", admin_label = @Translation("Shop")'),
    ("Action", "Action", 'id = "shop_action", label = @Translation("Act"), type = "node"'),
    ("rest/resource", "RestResource",
     'id = "shop_rest", label = @Translation("R"), uri_paths = {"canonical" = "/shop/{id}"}'),
    ("QueueWorker", "QueueWorker",
     'id = "shop_queue", title = @Translation("Q"), provider = "shop"'),
    ("Mail", "Mail", 'id = "shop_mail"'),
    ("Field/FieldType", "FieldType",
     'id = "shop_field", label = @Translation("F"), description = @Translation("D")'),
    ("Field/FieldFormatter", "FieldFormatter", 'id = "shop_format", field_types = {"shop_field"}'),
    ("Field/FieldWidget", "FieldWidget", 'id = "shop_widget", field_types = {"shop_field"}'),
    ("media/Source", "MediaSource", 'id = "shop_media", label = @Translation("M")'),
    ("Validation/Constraint", "Constraint", 'id = "ShopRule", label = @Translation("C")'),
    ("views/field", "ViewsField", '"shop_views_field"'),
    ("views/filter", "ViewsFilter", '"shop_views_filter"'),
    ("views/style", "ViewsStyle", 'id = "shop_style", title = @Translation("S"), theme = "shop"'),
    ("Condition", "Condition",
     'id = "shop_condition", label = @Translation("C"), '
     'context_definitions = {"node" = @ContextDefinition("entity:node")}'),
    ("Derived", "Derived", 'id = "shop_derived", deriver = "Drupal\\shop\\Plugin\\Deriver"'),
    ("migrate/source", "MigrateSource", 'id = "shop_source", source_module = "shop"'),
    ("migrate/destination", "MigrateDestination", 'id = "shop_destination"'),
    ("migrate/process", "MigrateProcessPlugin", 'id = "shop_process"'),
    ("Search", "SearchPlugin", 'id = "shop_search", title = @Translation("S")'),
    ("Gadget", "Gadget", 'id = "shop_gadget"'),
    ("Element", "RenderElement", '"shop_element"'),
]
ENTITIES = [
    ("Order", "ContentEntityType",
     'id = "shop_order", label = @Translation("Order"), base_table = "shop_order", '
     'links = {"canonical" = "/order/{shop_order}"}, '
     'handlers = {"storage" = "Drupal\\shop\\OrderStorage", '
     '"route_provider" = {"html" = "Drupal\\Core\\Entity\\Routing\\DefaultHtmlRouteProvider"}}'),
    ("Rate", "ConfigEntityType", 'id = "shop_rate", config_prefix = "rate"'),
    ("Zone", "ConfigEntityType", 'id = "shop_zone"'),
]


def _class(
    space: str, folder: str, name: str, annotation: str, body: str
) -> dict[str, str | bytes]:
    body = body.replace("@Translation(", f"@Translation{space}(")
    body = body.replace("@ContextDefinition(", f"@ContextDefinition{space}(")
    namespace = "Drupal\\shop\\" + folder.replace("/", "\\")
    return {f"web/modules/custom/shop/src/{folder}/{name}.php": (
        f"<?php\n\nnamespace {namespace};\n\nuse Drupal\\other\\Annotation\\Gadget;\n\n"
        f"/**\n * A thing.\n *\n"
        f" * @{annotation}{space}(\n *   {body}\n * )\n */\nclass {name} {{}}\n"
    )}


def _facts(root: Path, space: str) -> Any:
    files: dict[str, str | bytes] = {"web/modules/custom/shop/shop.info.yml": INFO}
    for number, (folder, annotation, body) in enumerate(PLUGINS):
        where = folder if folder == "Element" else f"Plugin/{folder}"
        files |= _class(space, where, f"Shop{number}", annotation, body)
    for name, annotation, body in ENTITIES:
        files |= _class(space, "Entity", name, annotation, body)
    plant(root, files)
    pin(root, "yaml_basic@0.1.0", "twig_basic@0.1.0", "php_basic@0.5.2", "drupal_basic@0.6.2")
    document = mapped(root)
    return document["nodes"], document["edges"]


def test_a_space_before_the_bracket_changes_no_fact(tmp_path: Path) -> None:
    nodes, edges = _facts(tmp_path / "tight", "")
    spaced_nodes, spaced_edges = _facts(tmp_path / "spaced", " ")
    assert "drupal.plugin.rest_resource::shop_rest" in {node["id"] for node in nodes}
    assert [n for n in nodes if n not in spaced_nodes] == []
    assert [n for n in spaced_nodes if n not in nodes] == []
    assert [e for e in edges if e not in spaced_edges] == []
    assert spaced_edges == edges
