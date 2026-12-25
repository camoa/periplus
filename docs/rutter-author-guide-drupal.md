# Reading the Drupal rutters

Read [Writing a rutter](rutter-author-guide.md) first. Each block below is copied from the file
its fence names, in src/periplus/packs; each test named is a file in tests. The Drupal
map states what a site declares: configuration, services, routes, plugins, hooks, templates and
libraries, and the PHP classes behind them. `php_basic` is the language half: classes, interfaces,
traits, enums, functions, methods and their edges. `drupal_basic` is the framework half. It depends
on `yaml_basic`, `php_basic` and `twig_basic`, so its rules may name their types and file types.
A bundled path value that misreads a path is fixed in its own pack, never shadowed by a second value.

## The manifest of php_basic

`grammar` pins the parser exactly, because the rules name tree node types and those change across
releases. `folders` names where the rules read. `files` claims the endings and excludes folders.

```yaml php_basic@0.5.1/pack.yaml
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"

# The whole project at any depth; a dependent pack or the project settings narrows it.
folders:
  source: ./**
```

`identity` says how a full name is built. `qualified_name` joins the namespace and the declared
name. `namespace` names the tree node that declares one. `written_names` lists the node types of a
written name. `resolve` turns a written name into a full one. The next two keys, `attribute` and
`comment`, name the tree nodes of an attribute and a docblock; the plugin rules below read them.

```yaml php_basic@0.5.1/pack.yaml
identity:
  qualified_name:
    parts: [namespace, declared_name]
    separator: "\\"
  namespace:
    declaration: namespace_definition
    name_child: name
  written_names: [name, qualified_name, namespace_name]
  # How a written name becomes a full one, the first step that holds giving it: a name with a
  # leading backslash is full without it; a name whose first segment a use of its namespace block
  # binds takes the used path in place of that segment; any other name takes the namespace.
  resolve:
  - full_if_prefixed: "\\"
  - bound_first_segment
  - prefix_with: namespace
```

## The rules of php_basic

An import rule names the tree nodes of a `use` statement. Its `bind` names a clause by its alias,
which must be a field of the clause, else by its path's last segment; a grouped use joins its
prefix; a function or const use binds nothing. A second entry, not shown, binds every use into
the table `function`, which only a plain function call reads ([Named import
tables](rutter-author-guide-imports.md#named-import-tables)). Segments split on the `qualified_name` separator only, so with Go's dot
separator `"a/b"` binds whole; [`path` and `normalize`](rutter-author-guide-imports.md) bind b.

```yaml php_basic@0.5.1/imports/imports.yaml
imports:
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts:
    alias: alias
    use_kind: type
  bind:
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\"
    skip_when_field_set: use_kind
```

A declaration rule fires once per tree node of the named type. `name_child` holds the name and
`body_child` the methods; the id is the full name.

```yaml php_basic@0.5.1/types/find_declarations.yaml
- rule: find_class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: php.class}}]
  confidence: declared
```

A structure rule makes one edge per name written in a clause, from the enclosing class to the
name's full form.

```yaml php_basic@0.5.1/edges/find_structure.yaml
- rule: inherits_from_base_clause
  reads: file
  in: [source]
  match: {declaration: base_clause, filetype: php}
  emits: [{edge: {kind: inherits, from: enclosing_class, to: {from: qualified_name}}}]
  confidence: declared
```

## The folders of drupal_basic

A pack that depends on another narrows that pack's folder by naming it again. `drupal_basic` names
`source` once more, so php_basic's rules read only the custom modules and themes, not core or
contrib. `custom_module` is `./web/modules/custom`; `module_root` is each folder at any depth
below it. Each plugin kind reads its own folder below a module's `src`: `block_plugin_classes` is
`{module_root}/src/Plugin/Block/**`. A class outside that folder is not a plugin.

```yaml drupal_basic@0.6.1/pack.yaml
# php_basic's source, narrowed to the custom modules and themes at any depth.
source:
- "{custom_module}/**"
- "{custom_theme}/**"
```

## Three rules of drupal_basic

An attribute rule matches a PHP attribute by its class name, on a class. `must_be` refuses a
constant id, which goes under `skipped`.

```yaml drupal_basic@0.6.1/block_plugin/block_plugin_attribute.yaml
- rule: block_plugin_from_attribute
  reads: file
  in:
  - block_plugin_classes
  match:
    attribute: Drupal\Core\Block\Attribute\Block
    filetype: php
    where:
    - applies_to: class_declaration
  id:
    from:
      attribute_argument: id
    must_be: string_literal
```

An annotation rule, `block_plugin_from_annotation`, reads the docblock before a class. It
differs from the attribute rule in its match and id: it takes the id from the `id` key, and also
records `admin_label` on the node. Probe `annotation_key` before reading a docblock key as text on
the guess that the grammar cannot reach it.

```yaml drupal_basic@0.6.1/block_plugin/block_plugin_annotation.yaml
match:
  annotation: Block
  filetype: php
  where:
  - applies_to: class_declaration
id:
  from:
    annotation_key: id
  must_be: string_literal
```

A data rule reads a YAML file as data, here the custom modules' `*.services.yml` files. `each`
fires once per key under `services`. `where` lists
conditions that must all hold: `id_matches` tests that key against a pattern, here no leading
underscore, and `key` tests a value below it, here that `alias` is set. `id` with `from: key` takes
the key itself, the service's name. YAML read as text to reshape a value, or to take a list's first
and second item, misreads this: `route_definition.yaml` reshapes a key's value with `pattern` and
`template`, and `each` walks every item.

```yaml drupal_basic@0.6.1/service/service_definition.yaml
- rule: service_alias_from_services_file
  reads: file
  in:
  - module_root
  match:
    file: '*.services'
    filetype: yaml
    each: services.*
    where:
    - id_matches: ^[^_]
    - key:
        name: alias
        not_equals: null
  id:
    from: key
  emits:
  - node:
      type: drupal.service
  confidence: declared
```

## What the framework defines, written in the rutter

A map holds the project's own code, and no rule reads a file of the framework. What the
framework defines, and the project's code uses, is written in the rutter itself. `drupal_basic`
lists each service and alias of Drupal core twice in its `pack.yaml`. A `boundary` group names
each id, so an edge from the project's code to a listed id ends at a boundary node with no
location. Tables give each service its class and each alias the service it names, for the map
rules that join a call to a method. Each edge to a service id carries `on_miss: unresolved`.
Boundary beats unresolved, so an id the rutter lists is a boundary node, and any other id no
services file declares is unresolved:

```yaml drupal_basic@0.6.1/pack.yaml
tables:
  core_service_class:
    config.factory: Drupal\Core\Config\ConfigFactory
  core_service_alias:
    Drupal\Core\Config\ConfigFactoryInterface: config.factory
boundary:
  core_services:
    type: drupal.service
    ancestry: [extends_service]
    names:
      config.factory: ~
      Drupal\Core\Config\ConfigFactoryInterface: ~
```

A map rule reads a table with `in_table`. It reads the table only when no services file of the
project declares the id, so a custom service under a core id keeps its own class:

```yaml drupal_basic@0.6.1/service/service_chain_calls.yaml
- rule: calls_through_core_service_chain
  reads: map
  match:
    node_type: php.call_site
    where: [{id_matches: '^php\.call_site::(?<site>.+::(?:\\?Drupal::service|\$container->get|\$this->container->get)\(\s*[''"](?<service>[\w.-]+)[''"]\s*\)\??->(?<method>\w+))$'}]
    follow:
    - not: [{node: 'drupal.service::{service}'}, {edge: in_services_file}]
    - in_table: {table: core_service_class, capture: service, value: declarer}
    - edge: call_site_in
  emits: [{edge: {kind: calls, from: matched_node, to: {template: '{declarer}::{method}', types: [php.method], on_miss: unresolved}}}]
  confidence: inferred
```

The excerpts show one row of each table; the rutter lists 1,364 ids. Core's hooks and event names
are listed the same way: the tables `hook_names` and `core_event_names`, and the boundary groups
`core_hooks` and `core_events`. Each edge to an event, and the `named_like_hook` edge of a
function only named like a hook, carries `on_miss: unresolved`.

Some text rules name the service as `this_node`, the node their id gives, and such an end takes
no `on_miss`. They read `X::class` in `\Drupal::service()` or an `#[Autowire]` attribute, and a
service provider's calls on `$container`. An id they name that nothing declares would stay
`referenced`. `service/service_unlisted.yaml` walks each such edge with `place: edge`, keeps an
id no services file declares and no table lists, and emits the same edge again with
`on_miss: unresolved`. The two edges merge, and the mark beats `referenced`. An id a services file
declares stays mapped, and one a table lists stays a boundary node.

What a contributed module defines belongs to that module's rutter, written the same way and read
once from the module's source, never from its files when the map runs. Its hooks are those the
module's `*.api.php` files document and those its code invokes by a written name, as
`alterInfo('webform_exporter_info')` for `webform_exporter_info_alter`. `webform_basic` adds
Webform's hooks to `hook_names` and lists its services and hooks in groups of its own:

```yaml webform_basic@0.0.3/pack.yaml
add_table_rows:
  drupal_basic:
    hook_names:
      webform_element_access: webform_element_access
boundary:
  webform_services:
    type: drupal.service
    ancestry: [extends_service]
    names:
      webform.request: ~
  webform_hooks:
    type: drupal.hook
    ancestry: [instance_of_hook]
    names:
      webform_element_access: ~
```

`salesforce_basic` adds its event names to `core_event_names` and lists each constant in a
`drupal.event` group. A module with no rutter, or a name its rutter does not list, ends
unresolved: the gap shows in the map.

## A rule read on one ending

`drupal_basic` claims the endings module, install, inc, theme, profile and engine for PHP. `match.ending`
narrows a rule to the files of one ending, or of any in a list, written without the dot. With no
`ending`, every file the type claims passes. The rule for a theme's include files reads `.inc` and
`.theme` files. The theme's own `.theme` file has no `theme_name`, so there it leaves one skipped row:

```yaml drupal_basic@0.6.1/hook/hook_theme_include.yaml
- rule: hook_from_theme_include
  reads: file
  in:
  - theme_root
  match: {declaration: function_definition, name_child: name, filetype: php, ending: [inc, theme]}
  id: {from: declared_name, pattern: '^{theme_name}_(?<hook>\w+)$', template: '{hook}'}
  emits:
  - node:
      type: drupal.hook
  confidence: inferred
```

`match.file` globs the stem, the name less its ending, so it cannot tell two endings apart.
A declaration, text or reference rule takes `ending`. An ending that no loaded pack claims refuses
the map with exit 26, and the problem lists the endings that are claimed. `periplus validate`
checks this too. An ending that only another file type claims passes the
check and reads nothing.

## From a library to a behavior, and between templates

`drupal_js_basic` joins three things that Drupal joins at run time. A libraries file lists a
script under `js:`; the rule `library_script` makes a `library_includes_script` edge from the
library to the script's `js.file` node, and skips a key that starts `/`, `http:` or `https:`.
Its second edge reads a key that starts with one `/` from the path value `drupal_root`, the
folder above the first `modules`, `themes` or `profiles` folder.
`js_basic` makes that node for every script and a `script_declares_function` edge to each function
in it; `behavior_from_assignment_in_file` makes a `script_declares_behavior` edge to each
`Drupal.behaviors.name = {...}`. So `periplus` follows library, script, behavior.

A library attachment or a `drupalSettings` key in the array form, `'#attached' => ['library' =>
[...], 'drupalSettings' => [...]]`, is read as text. `drupal_js_basic` declares, on
`php_text`, the spans `function_body`, whose `name` is the function's name, and
`settings_list`, the array after `'drupalSettings' =>`. A rule reads the function's name as
`fn_name` from `{enclosing: function_body, capture: name}` and the class's mark as `in_class` from
`{enclosing: class_body, capture: mark}`. It empties `fn` through `normalize` when a class holds
the function, so a method makes no edge. It starts its edge at `{template: '{fn}', types:
[php.function]}`, so a hook in a `.module` file attaches the library or provides the key. In a
class file under `src`, `library_attached_in_array_method` reads the named method around the list
from the span `named_function` and starts its edge at `{template: '{psr4_class}::{method}', types:
[php.method]}`.

`drupal_basic` links a template to what it names: an include, extends, embed, import or from of a
`.html.twig` file is a `template_includes` edge, and `theme:name` in an include or embed is a
`template_includes_component` edge to the component's name. A Twig file not named `.html.twig`
that defines a macro, as `misc/macros.twig`, is a template named by its stem, and an import or
from of it is a `template_includes` edge too. A call in a Twig comment gives
nothing. Two themes with a template or component of one name
meet at one node. A third party gets the same links from a project-local pack
([Tree references](rutter-author-guide-references.md#an-edge-from-the-file-enclosing_file)).

## Configuration owners, theme hooks, stylesheets, forms, entity hooks and paths

Each relation below is an edge kind `drupal_basic@0.6.1` or `drupal_js_basic@0.3.0` declares.
The pack's `pack.yaml` lists what each one misses and where it is wrong. The list is partial:
`drupal_basic` also maps plugin types and their managers (`plugin_of_type`,
`manages_plugin_type`), entity handlers (`has_access_handler` and its siblings), constraint
validators (`validated_by`), route access checks (`access_checked_by_service`,
`access_checked_by`), route alters (`alters_route`, and `alters_routes` for a subscriber that picks
routes at run time), the views plugins a view uses
(`view_uses_field_plugin` and its siblings) and `has_attribute`. [Bundled rutters](rutters.md)
names each rutter's reach, and the head of its `pack.yaml` lists it in full.
Each entity handler edge sits at the line that names the class: an internal
`drupal.entity_type_entry` node at that line has an `entry_names_class` edge to the class, and a
map rule joins it to the entity type. A `has_form_handler`, `has_route_provider` or
`has_entity_handler` edge holds, in the edge attribute `entry`, the key that names the class, as
`edit`, `html` or `views_data`. A class named under two keys holds both, under `differs`. A
`tagged_as` edge holds its own tag's `applies_to` and `priority`.
A `subscribed_by` edge holds the listener's `priority` as written, as `100` or `self::LATE`, and
`0` when none is written, the priority Symfony gives it: from a `getSubscribedEvents()` key, an
`#[AsEventListener]` attribute or a `kernel.event_listener` tag. An exception handler holds the
value `getPriority()` returns, as the next list says, or `computed` when that method computes it. A tag's or attribute's `dispatcher`, when it
names one, is the edge attribute `dispatcher`, as written; an edge without it is on the main
`event_dispatcher`. A registration by `->addListener()` or `->addSubscriber()`, and a
`->dispatch()`, on an object whose type the map does not show holds `receiver: not known to be an
event dispatcher`, and one on a known event dispatcher `receiver: an event dispatcher`, so an edge
two calls share holds each place's value under `differs`.

- `config_provided_by` and `config_provided_by_theme`, from a configuration object to a module
  or a theme: each simple configuration file, one with no top-level `uuid`, names the extension
  its file name starts with, as `mymod.settings` to `mymod`. A configuration entity file has none.
  The file rule's end is
  [from the file's path alone](rutter-author-guide-references.md#an-edge-end-from-the-files-path-alone-from-),
  on an internal `drupal.config_owner` node. The map rule `simple_config_provided_by_theme` ends
  it at a theme of that name the map holds, mapped or referenced, as `core.extension`'s
  `installs_theme` edges reference each installed theme; `simple_config_provided_by_module` at a
  module of that name the map holds; and `simple_config_provided_by_guess`, inferred, at a
  referenced module when the map holds neither. The guess tests that neither node exists with a
  `try` step and an `id_matches` whose alternation captures a name only on the path where the
  `try` reached nothing; the edge's template names that capture.
- `drupal.theme_hook`, a node for each entry of a `hook_theme` function; `renders_theme_hook`,
  inferred, from the method of a class under `src` whose render array gives
  `'#theme' => 'name'`, or from the function around it in a module, install, inc, theme or profile
  file; `theme_hook_template`, from a hook to its template, declared by its `template` key, or
  its last part when the key holds a folder, or inferred from its name with underscores written
  as dashes; `suggests_bundle`, inferred from a template
  named `node--article--teaser` to the bundle `node.article`.
- `library_includes_stylesheet`, from a library to a `css.file` node for each stylesheet its `css:`
  groups list, joined with the libraries file's folder or, for a key that starts with `/`, with
  the Drupal root, as scripts are.
- `drupal.form_id`, a node for each literal a form class's `getFormId()` returns; `form_has_id`,
  from that class to it; `config_names_form`, from a configuration object that switches a form's
  protection on, such as a CAPTCHA point, to its form id, and `config_names_form_off` from one that
  names the form and leaves it off. Two edges join a configuration file to a form class. With
  honeypot's `protect_all_forms: true`, the map rule `honeypot_protects_every_form` gives
  `config_names_form` to each form id a mapped class returns, less those `unprotected_forms` lists.
- `registers_form_handler`, inferred, from the method or function that adds a `#validate` or
  `#submit` handler, as `$form['#submit'][] = '::save'` or each item of
  `'#submit' => ['::save', 'mymod_extra_submit']`, to the function or method it names, joined in
  the map through the internal `drupal.form_handler_site` node. A list may be written `array(...)`,
  and `[Foo::class, 'm']` follows an import under another name through the internal
  `drupal.class_alias` node of the handler's file. A handler held in a variable, as
  `$form['#submit'][] = $handler`, or written as another expression, as
  `'#validate' => self::handlers()`, ends at a `drupal.runtime_form_handler` node marked resolution
  `runtime`. `registers_element_callback` is the same edge for the element callback keys core
  calls: `#element_validate`, `#process`, `#after_build`, `#pre_render`, `#post_render`,
  `#entity_builders`, `#date_date_callbacks`, `#date_time_callbacks`, `#file_value_callbacks`,
  `#value_callback`, `#access_callback`, the `callback` of `#ajax`, the `exists` of
  `#machine_name` and the first item of `#lazy_builder`; a `'service:method'` callable reaches the
  method on the service's class, and the unresolved `<service>::<method>` when the map holds no
  class for the service. A `'::method'` in a form class whose `getFormId()` returns no literal
  reaches the class's own method when the class descends from a core form base or interface; in
  an alter of a form id no mapped class returns, it ends at the unresolved `<form id>::<method>`.
  Anywhere else, as in a generic `hook_form_alter` or a class that is no form class, it ends at a
  `drupal.runtime_form_handler` node marked resolution `runtime`: a file rule gives that node for
  every `'::method'`, and a withholding map rule takes it back wherever a rule names the form.
  The site id holds the key, and each map rule's twin for these keys
  reads the rule through a YAML merge. Both edges hold the key in the edge attribute `key`, as the
  code writes it (`#submit`, `#process`, `#ajax` for its callback); an edge registered under two
  keys at two places holds each key at its place. The map rule `form_handler_function_is_no_hook` withholds
  the hook a function's name would give it when it is added under any of these keys.
- `hook_acts_on_entity_type`, inferred from a hook named `<extension>_<type>_<operation>`, such as
  `mymod_node_presave`, to the entity type `node`.
- `hook_known`, an attribute with the mark `hook by name only`, from `hook/hook_known.yaml`. A
  hook a function's name gives is known when the table `hook_names` lists it, every hook of
  core's `*.api.php` files and each hook core invokes by a written name that none documents;
  when it fits one of core's placeholder forms, such as
  `form_FORM_ID_alter`, with `ENTITY_TYPE` bound to an entity type the table `entity_type_ids`
  lists or the map holds; when a custom `*.api.php` file defines it, a name with a
  placeholder in capitals, such as `hook_mymodule_TYPE_alter`, read as a pattern; when custom
  code invokes or alters it by a quoted name, the deprecated and Drupal 7 forms included; or when
  a Hook attribute names it. A contributed module's code is never read: its hooks are known when
  its rutter adds them to `hook_names`, as `webform_basic` adds Webform's. The map also knows a
  hook that an `invokes_hook`, `registers_alter_hook` or `documents_hook` edge reaches, and one
  that a function's docblock names as `Implements hook_NAME().` Any other hook is no hook node:
  the rule `hook_by_name_only` takes back its `implements_hook` edges, and the map rule
  `function_named_like_hook` gives each function a `named_like_hook` edge to an unresolved hook,
  confidence `mentioned`, and writes `hook_known: no` on the function. A rutter for a contributed
  module or a tool adds its hooks to `hook_names` under `add_table_rows`, as `drush_basic` adds
  `deploy_NAME`. A placeholder hook it lists as written, as `webform_element_ELEMENT_TYPE_alter`,
  equals no implementation's name, so the rutter adds two small rules of its own
  (`webform_basic`'s `hook/webform_placeholder_hook.yaml`): a text rule that gives the internal
  `drupal.hook_name` `webform_element_|_alter` at each function of that shape, the name a custom
  `*.api.php` file's pattern gives, and a map rule that links each hook of the shape to the listed
  hook by `instance_of_hook`.
- `drupal.manager_call`, a node for each `getStorage`, `getViewBuilder`, `getListBuilder`,
  `getFormObject` or `getAccessControlHandler` call on a property of `$this`, whose id carries the
  call's argument text, as `Drupal\mymod\Typed::run::$this->etm->getStorage('node')`;
  `manager_call_in`, from that node to the method around it. The map rule
  `entity_call_through_typed_manager` reads the property's declared type, and when it is
  `EntityTypeManager` or `EntityTypeManagerInterface` gives an inferred `uses_entity_type` edge from
  the method to the entity type the quoted first argument names.
- `drupal.url_path`, a node for each path as written; `route_serves_path`, from a route to its
  `path`; `links_to_path`, from the method or function around `Url::fromUserInput('/x')` or
  `Url::fromUri('internal:/x')` to that path. A route and a link meet only on the same text.
  Two text rules add links from a path written whole. `path_in_template_attribute` gives
  `links_to_path` from a template whose attribute value is a path, as `data-endpoint="/x"`.
  `path_in_script_string` gives `script_links_to_path` from a script's `js.file` node to a path
  it holds in a quoted string, as `"/x"`. Only a path written whole counts: it starts with one
  `/` and holds no space. A path joined to another value with `+` on either side, as `"/x/" + id`
  or `base + "/x/y"`, links nothing, and `/x/{{ id }}` links to no path node. `drupal_url_in_script`
  links `Drupal.url('x')` to `/x`, and `path_in_script_template` a template literal that starts
  with one `/`, with each `${...}` kept as written.
- `shape_of_route`, from an internal `drupal.path_shape` node to each route whose path has that
  shape, each `{x}` written as `*`. The map rule `template_links_to_route_by_shape` gives an
  inferred `template_links_route` edge from a template whose attribute path has the shape, each
  `{{ ... }}` written as `*`, and `drupal_js_basic`'s `script_links_to_route_by_shape` an inferred
  `script_links_to_route` edge from a script whose template literal has it, each `${...}` written
  as `*`. A query string and a fragment are cut first; a literal value in a placeholder slot meets
  no route.
- `script_requests_url`, from a script to a `js.url_call` node marked `resolution: runtime`, for
  `fetch`, `$.ajax`, `$.get`, `$.getJSON`, `$.post` or `Drupal.url` whose first argument is no
  quoted text, template literal or object: the URL is built at run time.
- `links_to_route`, from the method or function around `Url::fromRoute('x')`,
  `Link::createFromRoute('t', 'x')`, `new Url('x')`, `$this->redirect('x')` or `->setRedirect('x')`
  to the route `x`: declared for the two static calls and `new Url`, inferred for
  `$this->redirect` and `->setRedirect`. A route name held in a variable in a method keeps the
  call as a `php.call_site` marked `resolution: runtime`. Another name that is not a text literal
  goes under skipped. A call in a trait or an enum links from its method, and
  `$other->redirect('x')` links nothing.
- `drupal.event`, a node for each event constant of a class that descends from `Event` or is
  named `*Events`, made by map rules from an internal node per constant and named by the text the
  constant holds. An event constant holds a text or a string built from one, never an integer, a
  float, a boolean, null or an array; of a class that documents some of its constants with
  `@Event`, only those and the ones a dispatch, a key, an attribute or a registration call names
  are events, with a `drupal.event_constant` node and a `names_event` edge for each constant
  of that text; `subscribed_by`, from the event to each listener a key of `getSubscribedEvents`
  names, on the class or its nearest mapped ancestor that declares it, else to the unresolved
  method as written. Each key is read as text, through the spans `subscribed_events` and
  `named_function` and the bindings of `event/use_binding.yaml`, a grouped `use` among them, into
  an internal `drupal.event_use` node at its line, and map rules give its edge from the event of
  the constant's text, else of the constant `<class>::<NAME>`. `X::NAME` that no `use` binds is the
  constant of the file's own namespace, as PHP reads it, unresolved when no mapped file declares
  it, and `parent::NAME` the constant on the class's written parent; with no written parent, in a
  trait or a class that extends nothing, `parent::NAME` and `parent::class`, as a key or in
  `$events[...]`, are a `drupal.runtime_subscription` with the runtime mark. A constant read
  through a class that
  inherits it is the declaring class's, found by walking `inherits` and `implements` from the
  class the key names, and a text is read as PHP reads the literal, so `'A\B'` and `'A\\B'` both
  hold `A\B`. A contributed module's constants are not read: a key names its event by the
  constant, a boundary node when the module's rutter lists it and unresolved when none does. Each
  listener of a list of lists,
  `X::NAME => [['a', 10], ['b']]`, is read inside the span `listener_list`. A method named
  `on<status>` or `on<digit>xx` of a class that descends from `HttpExceptionSubscriberBase` gets
  an inferred `subscribed_by` edge from `KernelEvents::EXCEPTION`, read from its name, holding
  the priority of the nearest class of its line that declares `getPriority()` with a literal
  `return`, `computed` when that one computes it, or core's `0` when none declares it. A priority
  written as a constant, `self::LATE` or `X::FIRST`, holds the integer a mapped file declares the
  constant with, found on the class or its ancestors through the internal `use_priority_constant`
  edge, and stays as written when no mapped file gives one an integer.
- `dispatched_by`, from an event to the method around a `->dispatch()` call, or
  `dispatched_by_function` to the function around it (`event/event_dispatch.yaml`). The event is
  the second argument: the call is read whole from `->dispatch` to its closing parenthesis, each
  argument at the call's own level of brackets up to six levels deep, whatever line breaks and
  comments stand between its parts, and a call nested in another's arguments is read on its own;
  the edge sits at the line of `->dispatch`. The event is a constant, read as a subscriber's key
  is, `parent::NAME` on the class's parent, a quoted name, or a class, `X::class`, `self::class` or
  `parent::class`. With no second argument, Symfony names the event by the object's class:
  `new X(...)`, `new self` or `new parent`, a variable a `new X` is assigned to once in the method
  or function, a parameter typed with a class, a property of `$this` typed with one or assigned
  once from such a parameter, as `php_basic` maps them, or `$this`, the class the call is written
  in. A typed parameter or property and `$this` give the declared class, and their edge holds
  `event_from: declared type`, since an object of a subclass names its own class when the code
  runs; a `new X` or `X::class` holds `event_from: written class`, so an edge both give holds
  `differs`. A name written first, the order of Symfony before 4.3, is read too. A name in a
  variable or an expression, an object whose class the map does not show and `$this` in a trait
  end at a `drupal.runtime_event` with the runtime mark, and so does a call whose arguments are not
  read, `(unread)`, as one with a third argument; a call with no argument gives nothing. The object the call runs on is checked as for `->addListener()`. The
  method may belong to a class under `src` or to a class kept in a module, install, inc, theme,
  profile or plain `.php` file, named by the file's namespace. A call in a method of an anonymous
  class, which no rule of these maps, starts at the named method or function that creates the class, read
  through the span `function_scope`, which reads the class's arguments with their parentheses
  balanced, so a closure or an array among them is not taken for its body; there `self::`,
  `static::`, `parent::`, `$this`, a property, a variable and the object the call runs on get the
  runtime mark. An anonymous class whose arguments that span cannot read, nested more than four
  levels or holding a quoted line break, opens no span: its methods are named methods inside the
  method that creates the class, which the rules read as methods of an anonymous class, so nothing
  in them is read against the class around it. `parent::NAME` and `parent::class` in a trait or a
  class that extends nothing get the mark too.
- In a method of a trait, `self::` and `static::` name the class that uses the trait, which the
  trait's code never shows (`event/event.yaml`). A key, an attribute event, an `addListener()` or
  `addTag()` event or a dispatch written `self::NAME` or `static::NAME` names the trait's own
  constant only when the trait declares it, as PHP 8.2 allows, and is otherwise a runtime
  registration or a `drupal.runtime_event` with the text as written. `self::class`,
  `static::class`, `new self`, `new static`, `addSubscriber($this)` and
  `->register('id', self::class)` always name the using class, so they always get the mark. A
  callable `[$this, 'm']`, `[self::class, 'm']`, `[static::class, 'm']` or `$this->m(...)` is the
  trait's `m()` when the trait declares it, else a `drupal.runtime_listener`. `$this` as the object
  a call runs on is of no known type. None of these is resolved to a class that uses the trait,
  even when one mapped class does: another class may use the trait too, mapped or not, and the
  edge would change meaning when a file elsewhere adds a `use`. A rule reads each such form both
  ways, against the trait and as the mark, and an internal site
  `trait‖<reading against the trait>‖<mark>‖<constant or method>` lets two withholding map rules
  keep one before the passes. In a class, `->register('id', self::class)` and
  `new Definition(static::class)` are that class.
- `subscribed_by` from Symfony's `#[AsEventListener]`, on a method or a class, and from a
  `kernel.event_listener` tag in a services file (`event/event_listener.yaml`). The event is a
  class constant, read as a subscriber's key is, a quoted name, or, with none, the class that
  types the method's first parameter, each class of a union of any length, or a class, `X::class`,
  the event of the class's full name, as Symfony names an event dispatched as an object. A tag's
  event written as a container parameter, `'%name%'`, is the value a mapped `parameters` block
  gives it, else a `drupal.runtime_subscription` with the runtime mark: Symfony passes the text to
  the dispatcher's `addListener()` call, which the built container gives the value, and, with no
  method, derives the method from the text as written, so from the parameter's name. In double
  quotes, `\\`, `\"` and `\/` read as a backslash, a quote and a slash; a name with any other
  escape is a runtime registration, and so is a name, quoted or plain, that goes on past its line,
  which YAML folds: its text as written, each line break and the blanks around it one space. An
  attribute is read across lines, its `A\B::NAME` through the `use` statement of `A`, and
  `parent::NAME` or `parent::class` in it is the constant on, or the class of, the parent the class
  `extends`, through the span `attributed_class` for an attribute on the class itself, and a
  runtime registration in a trait or a class that extends nothing. A `dispatcher` key stays the service id as written: the pack has no
  edge kind for a listener added to another dispatcher, and the text finds that service's node,
  `drupal.service::<id>`, as it stands. A name the table
  `core_event_names` lists, as `kernel.request`, is the event of its core constant,
  `KernelEvents::REQUEST`, which keeps its constant's name since core is outside the map; any
  other name is the event of that name. With no method, the name Symfony derives, `on<Event>`, then
  `__invoke`, then the unresolved derived name; for a constant or a class, the name is derived
  from the constant's text or the class's full name, which a file rule reads beside each constant
  and class (`event/event_name.yaml`) into an internal `drupal.derived_listener`, since a map rule
  cannot reshape text; when no mapped file gives that text, the edge ends at a
  `drupal.runtime_listener` marked as an unknown boundary. A tag's method is looked up on the
  service's class and its mapped ancestors. A
  method an attribute registers holds `listens_by_attribute`, marked
  `AsEventListener, not wired by core`, since Drupal core registers no listener from the attribute.
- `subscribed_by` and `subscribed_by_function` from a listener registered by a call or by a key the
  subscriber rules do not read (`event/listener_registration.yaml`): `->addListener()`,
  `->addTag('kernel.event_listener', [...])` in PHP, its event a container parameter read as a
  tag's is, and a `getSubscribedEvents()` key written as a name or with its namespace;
  `registers_subscriber` from `->addSubscriber()`. A call in a method of a class kept in a module,
  install, inc, theme, profile or plain `.php` file is read as one in a class under `src`. A call
  in a method of an anonymous class is owned by the named method or function that creates the
  class, and its `self::`, `static::`, `parent::` and `$this` forms get the runtime mark.
  `parent::class` is the class the class `extends`, as written there, and `parent::NAME` the
  constant on it; in a trait or a class that extends nothing, each is a runtime registration. A
  tag's definition may be `(new Definition(Foo::class))`, in parentheses, and a definition held in
  a variable, as in `->setDefinition('id', $def)->addTag(...)`, is a runtime listener. Two registrations of one
  callable in one method keep apart by their event, whichever of them a `use` statement binds. A
  call is read whatever line breaks and comments stand between its name, its
  parenthesis and its arguments. Each is one
  internal `drupal.event_use` site with edges to its event and its listener's class, joined in the
  map. The map rules read the type of the object a call runs on from the parameter and property
  types `php_basic` maps: an object whose known type is not an event dispatcher gives nothing, and
  one of no known type, as a call's result, keeps the edge with the `receiver` attribute. A
  subclass inherits the keys of a mapped base and, from data the rutter holds, of the core bases
  that key their subclasses' events (`event/inherited_subscription.yaml`), unless a class between
  them overrides `getSubscribedEvents()` without the parent's. What only the running code names, as
  a key in a variable, a closure, or an argument, key or value written as an expression such as
  `'a' . 'b'`, is a `drupal.runtime_subscription` or a `drupal.runtime_listener` with the runtime
  mark, by `registers_listener_at_runtime` or `subscribed_by`; an expression is never cut down to
  a name.
- `twig.filter` and `twig.function`, from `new TwigFilter('x')` and `new TwigFunction('x')`,
  written by the short name or as `\Twig\TwigFilter` and `\Twig\TwigFunction`, with or without
  the leading backslash, in a
  class that descends from `AbstractExtension`, with `twig_filter_provided_by` and
  `twig_function_provided_by` to the class; `template_uses_twig_filter` and
  `template_uses_twig_function`, from a template that calls the name inside the span
  `twig_expression`. A name no extension provides, such as `|t`, stays on an internal node.
- `accesses_field`, from a method, function or template that names a field, to a field storage,
  joined through the internal hub `drupal.field_name`. A template read whose variable, through
  the table `twig_entity_variables`, or whose suggestion's hook, through `template_entity_hooks`,
  names an entity type reaches that entity type's storage. Any other read reaches the one storage
  of its name; when storages on two or more entity types share the name, it is an
  `accesses_shared_field_name` edge to the visible `drupal.shared_field_name` node, whose
  `shared_field_name_of` edges reach each storage. The map rule `field_name_shared` marks such a
  hub in the first pass, and the rules that need a name not to be shared read the hub's
  `field_name_ready` edge first, so they run in the second pass. A `field_` name with no storage
  ends at the unresolved `field.storage.<name>`. A call on a config factory or a config object
  names a hub of its own, `<object><name>`, which no map rule joins.
- `suggests_block_plugin`, `suggests_block_placement`, `suggests_theme_hook` and
  `suggests_field`, inferred from a suggestion template's file name to a node the map holds.
- `checks_role` and `changes_role`, from the method or function around `->hasRole('x')`, or
  `->addRole('x')` and `->removeRole('x')`, to the role `user.role.x`, joined through the internal
  hub `drupal.role_name`; an unmapped role ends at an unresolved one, and a variable role keeps
  the call as a `php.call_site` marked `resolution: runtime`. `in_array('x', $account->getRoles())`
  gives the same `checks_role` edge. `in_array('x', $roles)` gives an inferred one through the
  internal `names_role_in_variable` edge, which holds the variable's name as an edge attribute: a
  map rule follows `php_basic`'s local variable of that name, and joins only when every value
  the method or function assigns it is a `getRoles()` call. A role held in a class constant,
  `in_array(self::X, $account->getRoles())`, `in_array(Owner::X, $account->getRoles())` or
  `in_array(self::X, $roles)`, gives an inferred `checks_role` to the role the constant's text
  names; `self::X` is read from the nearest class or interface up the parents that declares it.
- `mentions_role`, from a method, function or class that holds a string literal equal to a role's
  name, through `mention/php_literal.yaml`'s internal literal site at the text's line, with
  confidence `mentioned`. A
  literal the same method, function or class writes as an array key, `$x['k']` or `'k' => value`,
  is an internal `names_literal_key` edge and gives no mention.
- `creates_entity_type`, inferred, from the method or function around `X::create([...])` on an
  entity class to its entity type, beside the `uses_entity_type` edge of the same call. The same
  edge from `create()` on a storage: `->getStorage('x')->create(`, a local variable assigned
  `getStorage('x')` in the same function and not assigned again before the call, and a property
  of `$this` that the class or a parent sets once to `getStorage('x')`. `?->create(` is read for
  the chained and local variable forms. An entity type that is not a text literal gives no edge.
- `runs_form_method`, inferred, from a form class to the `buildForm`, `validateForm` and
  `submitForm` it declares itself, and from an entity form also to its `form` and `save`. A form
  class is one that descends from a core form base or interface, or that has a `form_has_id`
  edge.
- `drupal.theme_variable`, a node for each key of a hook entry's `variables` array, with
  `variable_of_theme_hook` to its hook; the span `quoted_key_array` gives the keys around a match, so a
  key of a default value's own array is no variable. `template_reads_variable`, inferred, from a
  template that writes the variable's name inside `{{ }}` or `{% %}` to a variable of a hook that
  renders it, except a name a `{% for %}` loop or a `{% macro %}` around it binds, which the spans
  `for_loop` and `macro_body` give; `passes_theme_variable`, inferred, from a method or function
  that renders the hook and writes the key `'#name'`.
- `drupal.theme_loop_variable`, a kind of `drupal.theme_variable`, for each key of the `variables`
  array of an entry `$items[$name] = [...]` that hook_theme writes in a `foreach` over a class
  constant `X::NAMES`, or over a variable assigned it before the loop; the node is
  `<class>::NAMES|<name>`, one variable for every hook the list names. The spans `foreach_body`,
  `assigned_constant` and `keyed_entry` give the loop, and `constant_array` the internal
  `lists_constant` edge from the list to each `self::X` it holds. `variable_of_theme_hook`,
  inferred, to each hook a listed constant's text names; `template_reads_variable`, inferred, from
  a module template named for such a hook.
- A method whose `'#theme'` is one of its parameters, as `respond($request, $data, $hook)`: the
  internal `drupal.theme_parameter` node holds the parameter's place, read from the span
  `named_function`'s `params`, and the internal `drupal.theme_argument` node each quoted name or
  class constant a call passes, at its place. `renders_theme_hook`, inferred, from each caller that
  passes a hook at that place, a quoted name or a class constant's text; `passes_theme_variable`
  from the method, for each `'#name'` it writes, inferred, or mentioned when the caller passes the
  hook in a variable and reads the class constant that names it elsewhere in its body.
- `drupal.template_set_variable`, a kind of `drupal.template_variable`, for each
  `{% set x = ... %}` outside a macro, as `<template>|x`. `template_variable_from` to
  the hook variable, passed variable or earlier set name a value `y` or `y.z` starts with; from an
  include's variable whose value starts with a name set above the include, which the span
  `set_scope` gives, to the end of the template: a set inside an `{% if %}` that does not run, or
  inside a `{% for %}` loop that has ended, still counts.
- `template_reads_context_variable`, mentioned, from a template to a variable of a template that
  includes it with no hash and no `only`, as `{% include 'x.html.twig' %}`, when the included
  template reads that name and no hook, loop or include hands it to the template by name: the
  including template's passed variable, set name, hook variable or loop variable of that name. One
  bare include away; whether the name is set above the include is not read.
- `drupal.template_variable`, a node for each top-level key of the hash an include hands a template,
  in `{% include 'x.html.twig' with {...} %}`, `include('x.html.twig', {...})` or
  `{% embed 'x.html.twig' with {...} %}`, with `passes_template_variable` from the including
  template. `template_variable_from`, inferred, to the including template's hook variable or
  passed variable that the value starts with; `template_reads_passed_variable`, inferred, from the
  included template that writes the name. An include with no hash names no variable.
- `theme_overrides_template`, inferred, from a theme to a template that both it and a module ship
  under one file name.
- `reads_config_object` and `edits_config_object`, from the method or function around
  `\Drupal::config('x')`, `$this->config('x')`, or `get('x')` and `getEditable('x')` on a config
  factory, to the configuration object `x`, unresolved when no file declares it.
- `uses_queue`, from the method or function around `\Drupal::queue('x')` or `get('x')` on a queue
  factory, to the queue worker plugin `x`, so a worker's queue writers are one edge away.
- `alters_form`, inferred by a map rule from each method or function that implements a hook
  `form_<id>_alter` to the form id `<id>`.
- `has_constant_text`, from the internal `drupal.class_constant` node of `<class>::<CONST>` to an
  internal node of the text it is declared with. A queue, role, configuration or field name given
  as `self::X` or `static::X` is joined in the map from the class to its parents and interfaces,
  through `ancestors`, to the nearest that declares `X`, and gives the edge its text would.
- `built_by_service` and `built_by_class`, from a service to the factory its `factory` key names,
  as `['@other.service', 'create']`, `['Class', 'create']` or `'Class::create'`; and
  `built_by_method`, joined in the map through the internal hub `drupal.factory_method`, to the
  factory's method on the factory service's class or on the class written.
- `drupal.local_task` and `drupal.contextual_link`, a node for each entry of a `links.task` or
  `links.contextual` file, with `links_to_route` to its `route_name`; `task_base_route` and
  `child_of_task` from a local task's `base_route` and `parent_id`; and `link_class` and
  `link_deriver` from a local task, a local action or a contextual link to the class or deriver
  it names.
- `route_in_module`, `service_in_module`, `library_in_module`, `library_in_theme`,
  `class_in_module`, `template_in_module` and `template_in_theme`, from a route, service, library,
  class or template to the module or theme that holds it. A route or service is read from its
  file, a library by its name's first part and a class by the part after `Drupal\`, both in the
  map, and a template by its folder's name, inferred.
- `builds_form`, inferred, from the method around `->getForm(X::class)`, or the function around it
  in a module file, to the form class `X`, resolved through the file's namespace and imports.
- `route_from_view`, from the route `view.<view>.<display>` of each page display of a view that
  has a path, to the view's configuration object. The route also gets its `route_serves_path`
  edge, and a `shape_of_route` edge from its path's shape, each `%` argument written as `*`. The
  edges to the view and the shape are read as text, at the indentation Drupal exports.

## Where to look when the map misses a thing

Run these in a Drupal project that names `drupal_basic` in its settings:

```
$ periplus validate drupal_basic
$ periplus status
$ periplus map --output map.json --format json >report.json
```

`periplus status` shows which rutters the project matched. In the map report, `not_executed` names
the rules the engine cannot run. `unread` names the files no rule read, and `unlisted` the folders
not listed. `skipped` names matches that made nothing. An `unresolved` node is an end no rule maps.

## What the parse-tree side cannot say today

- A method call on an object, `$x->m()`, whose class no parameter type, `new`, return type or
  property states; plain and static calls are stated, and so are a call on `$this` and a call
  through a variable or a property whose class the code states. A call on a method parameter
  that no code could type keeps its call site marked `resolution: runtime`.
  [Tree references](rutter-author-guide-references.md) lists the other calls not stated.
- The tree layout. A rule names node types and fields; how the engine walks the tree, finds the
  enclosing class and nests namespace blocks is engine code. A text rule on PHP names its own
  file type, a second one claiming the ending php and read as text; then both readers run.
- A resolution or a token exclusion. The pack-file keys `resolution` and `excluded_tokens` pass
  the schemas and do not run. One in a rutter refuses the map: a problem names the key and its
  file, and the run exits with no map. The manifest's
  `boundary` block runs; [Tree references](rutter-author-guide-references.md) shows it.
