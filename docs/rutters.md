# Bundled rutters

A rutter is a folder of YAML files that tells Periplus how to find one stack's things in real files. To pin one, name it as `<name>@<version>` under `packs:` in `.periplus/settings.yml`; the README's [Pin a rutter](../README.md#2-pin-a-rutter) section shows how. To stop using one, delete its line. The list is yours to change, whatever `periplus init` wrote.

Each entry below gives the rutter, its version, what it maps and the rutters it depends on. A pinned rutter loads its dependencies too, so you pin only the one you want.

A rutter is one of three kinds:

- **Ships with the package.** It loads by its pin alone. These are the tables down to Bad code.
  Each language rutter's entry says whether it reads a parse tree or text. A rutter that reads a
  parse tree pins a grammar, which `periplus map` installs when it is missing, as
  [Settings and exit codes](settings-and-exit-codes.md#grammars) says.
- **An example in the repository.** It is not in the package. You copy it into a project, as
  [Example rutters](#example-rutters) says. `python_text`, a smaller Python rutter that reads
  text, is one of these.
- **Any other stack.** You write a rutter, as [Write a new rutter](#write-a-new-rutter) says.

The bundled rutters are in `src/periplus/packs`. The manifest of each, except `yaml_basic`,
`twig_basic`, `typescript`, `react`, `nextjs`, `drupal_more` and `drupal_next`, opens with a list of
what it does not map yet.

Periplus does not try to ship rules for every stack. [What a rule can do today](extending-periplus.md#what-a-rule-can-do-today)
lists what a rutter can say without an engine change. The bundled rutters show what the rule format
makes possible, and each one is marked by its job:

- **Deep**: a whole stack, mapped in detail.
- **Starting point**: a whole stack or language, main things only. Add the rules your code needs,
  as [Extending Periplus](extending-periplus.md) says.
- **Add-on**: one module, or one link between stacks. It is small because its job is small.

`drupal_basic`, and `php_basic` under it, are the deep ones. Drupal was chosen because one Drupal
site mixes PHP, YAML configuration, templates and plugins. `yaml_basic` and `twig_basic` only
claim a file type for the rutters that depend on them, so they carry no mark.

## Base languages and file types

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `php_basic@0.5.1` | deep | PHP classes, interfaces, traits, enums, functions and methods. Inheritance, interface use, trait use, containment, properties and parameters with their types, and call sites. Plain and static calls, calls on `self`, `static`, `parent` and `$this`, and method calls through a typed or assigned property. Method calls on a variable, in a method or a function, joined through a typed parameter, a local assigned `new Foo()` or `$this->m()`, or a property assigned `new Foo()`, and calls on what `$this->m()` returns, written on one line or one call per line; a call on any other call's result keeps a call site named `()->m`. A trait's `$this->m()` joined in each class that uses it, and `overrides` from a method to the inherited one it replaces. A `$this->m()` no mapped class declares lands unresolved under the nearest ancestor outside the map, else under its own class. The classes a `new` creates, as `instantiates`, and a `Foo::class` or `\A\B\Foo::class`, as `references_class`. A call on a method parameter that no code could type, in a class with no parent, interface or trait, keeps its call site marked `resolution: runtime`. A `class_alias('A', 'B')` call, as a `php.class_alias` node that inherits from `A`. Class constants, interface constants and enum cases as nodes of their type, global constants from `const X` and `define('X', ...)`, and each read of `Foo::X`, `self::X`, `static::X` or `parent::X` as `reads_constant` to the nearest declaration, and a trait's `self::X` also to the `X` of each class that uses it. Closures and arrow functions as `php.closure` nodes their method or function holds, and at file scope, as in a routes file, named by their file. Code at file scope, inside a file-scope closure too, makes none of these edges, since no node stands for the file. An anonymous class written in a class-like as a `php.class` with its members. A plain function call through `use function` and its alias, unresolved under the imported name when the map lacks it; a function imported under a builtin's name makes nothing. A call to a PHP builtin, also written `\strlen()`, makes nothing. Reads a parse tree. | none |
| `js_basic@0.0.3` | starting point | JavaScript scripts, and the functions that have a name of their own, each under its script's path. Functions assigned to a dotted name, `A.b.c = function () {}`, under the dotted name when `A` is a global object such as `window`, else under its script's path, and functions written in an object literal assigned to one, the same way. Calls written `f(x)`, and member calls such as `A.b.c()` to a mapped member function, from the function or the script that holds them, as `js_calls`, at the call's line for a call on a shared object. A member call on a shared object that is not a browser one, which no script assigns, ends at one unresolved member function. A call to a JavaScript or browser global, such as `parseInt` or `fetch`, makes nothing. It reads `.js` and `.mjs` files. Reads a parse tree. | none |
| `go_basic@0.1.1` | starting point | Go packages, under their import paths, and in each its functions, methods, structs, interfaces, named types, aliases, type parameters, and package-level constants and variables. Imports, as edges from package to package, aliased, dot and blank ones too. Struct fields with their types, embedded structs and interfaces, an interface's method set, and the methods of each receiver type, marked pointer or value. Function literals, held by the function around them. Calls written `f(x)` inside one package, and `pkg.F(x)` through an import, to another package of the module or to an unresolved function outside it, and `c.M()` on a method's receiver to `M` on the receiver type or a struct it embeds, as `go_calls`. A call `x.M()` on a parameter, a local, a field, a package-level variable or what a function returns, to `M` on the type the code writes for `x`, its embedded struct's or its interface's method. A call of a local function variable or a parameter to a `go.func_value`, an unknown boundary, or, when the local holds one function literal, to that literal. The calls in a package-level variable's value, held by that variable, and the conversions in a package-level constant's value, held by that constant. Each `//go:embed` pattern above a package-level variable, as a `go.embed` joined to the variable. A call on a parameter of a function literal, in a function or in a package-level variable's value, typed as one on a function's parameter, and a call through a receiver's field of a type outside the map. A call on a `:=` local whose type no rule reads, as `sess.Close()` after `sess := db.NewSession()`, to a `go.value_method`, an unknown boundary. `err.Error()` to `error.Error`, a boundary node, by the name `err`. A function used as a value, as an argument, in a composite literal or on the right of an assignment, as `go_references`. A receiver call of a method promoted from an embedded type outside the map, to that type's method. Each struct field's tag as its `go_tag` attribute, and each file's `//go:build` line as a `go.build_constraint`. Structural interface satisfaction is not mapped. It skips test files and `vendor`, and needs the module path in the settings as `values.go_module`. Reads a parse tree, and text for the `//go:build` lines. | none |
| `yaml_basic@0.1.0` | – | Claims `.yml` and `.yaml` files for the rutters that depend on it. It has no rules of its own. | none |
| `twig_basic@0.1.0` | – | Claims `.twig` files for the rutters that depend on it. It has no rules of its own. | none |
| `typescript@0.3.0` | starting point | TypeScript modules, imports, packages and functions in `.ts` and `.tsx` files, and calls from one function to a function the file binds by name. It reads the files as text; the project sets the folder the `@/` alias points at as `typescript_alias_root`. | none |
| `react@0.2.0` | starting point | React components and hooks, named by convention, the components a function renders, the hooks it uses, and the `use client` or `use server` directive. It reads the files as text. | `typescript` |
| `nextjs@0.2.2` | starting point | Next.js App Router pages, layouts, route handlers with their HTTP methods, middleware and special files under `app`. A `fetch` of a route, a link to a page, and a name whose assigned value is a route URL, or a prop given one. It reads the files as text. | `react` |

To map a Go module, run Periplus at the module's root. Give the module path in the settings,
because Periplus does not read `go.mod`:

```yaml
periplus_version: 0
packs:
  - go_basic@0.1.1
values:
  go_module: example.com/app
```

## Drupal core

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `drupal_basic@0.6.1` | deep | Configuration, modules, themes, services, routes, permissions, libraries, templates, hooks, entity types, fields, displays, forms, roles, block placements, migrations, configuration schema and plugins of any type, such as blocks, actions, field widgets and formatters, queue workers and REST resources. The services and entity types that PHP code names in calls such as `\Drupal::service('x')`, `$container->get('x')`, `\Drupal::entityQuery('x')`, an entity type manager's `getStorage('x')` or a static `load()` on a module's own entity class, the routes and paths a method or function links to, the method a call on a service reaches, the service a call on an injected service reaches, as `calls_service`, the route each page display of a view serves, as `route_from_view`, and the views plugins a view uses. Plugin types with their plugins, managers, derivers and alter hooks, an entity type's handler classes, link templates and the routes built from them, a constraint's validator, and the service that answers a custom route requirement. Events with their subscribers and dispatchers, the Twig filters and functions a module's extension provides and the templates that call them, the field storages that code and templates name, and the block, theme hook or field a suggestion template's name points to. Hooks from `Hook` attributes, and from procedural functions named by their file's name, such as `mymod_cron` in `mymod.module`, with a function only named like a hook kept apart as `named_like_hook`. The code that invokes a hook, and the `*.api.php` function that documents it. The roles that code checks, changes or names as text, through `hasRole`, `addRole`, `removeRole` or `in_array` on `getRoles()`, with the role as text or a class constant, the configuration objects that `\Drupal::config('x')`, a config factory and a config form read or edit, the queue workers whose queues it gets, and the forms a `form_<id>_alter` hook alters. The factory that builds a service, its autowired arguments, decorators and container parameters, the services and aliases, hooks and event names of Drupal core that the project's code names, as boundary nodes listed in the rutter, with no file of core or of a contributed module read, local tasks, local actions and contextual links with their routes and classes, entity and confirm forms as forms, and the macro files templates import. The variables a theme hook declares, also in a loop over a constant list of names, the templates that read them and the code that passes them, also through a method that takes the hook as a parameter, the variables an include hands a template with its hash, a template's `{% set %}` names, the names a template reads from one that includes it with no hash, and the theme template that overrides a module's template of the same name. Each PHP attribute with the class, method, function, property or parameter it sits on, each route a route subscriber alters by name, a subscriber that picks routes at run time as a route alter marked `resolution: runtime`, and the themes `core.extension` installs. The module or theme that holds each route, service, library, class and template, the form class a `getForm(X::class)` builds, and the route a template's path reaches by its shape. | `php_basic`, `yaml_basic`, `twig_basic` |
| `drupal_js_basic@0.3.0` | add-on | Drupal JavaScript behaviors, the behaviors they attach and the calls written in them, the `drupalSettings` keys that PHP attaches and behaviors read, the libraries that PHP, templates and components attach, the library scripts and stylesheets, and the paths that script strings, template literals and `Drupal.url()` write, with the route a template literal's path reaches by its shape. A request whose URL is built at run time is a node marked `resolution: runtime`. | `js_basic`, `drupal_basic` |
| `drupal_more@0.1.2` | add-on | Base fields an entity class defines and the entity type a reference field targets, the PHP class or trait that reads or writes a field by name, a `has_handler` edge from an entity class to each handler class of the `Drupal` namespace its annotation names, `Job::create('type')` calls, and `->hasPermission('literal')` checks. | `drupal_basic`, `advancedqueue_basic` |

## Drupal contributed modules

Pin one of these beside `drupal_basic` when the site uses the module.

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `ai_basic@0.0.2` | add-on | The AI module's agent plugins and function call plugins, declared by attribute, each joined to its class. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic` |
| `advancedqueue_basic@0.0.3` | add-on | The Advanced Queue module's job type plugins, by attribute or annotation, each joined to its class. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic` |
| `config_pages_basic@0.0.2` | add-on | Each Config Pages type, from its config file, as a bundle of the entity type `config_pages`. The services and hooks the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `crop_basic@0.0.2` | add-on | Each Crop API crop type, from its config file, as a bundle of the entity type `crop`. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `ctools_basic@0.0.4` | add-on | The Chaos Tools wizard routes, `_wizard` and `_entity_wizard`, with their wizard classes, the tempstore id a route names, the form wizard classes and the step forms each one names. The services, hook and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `drupal_next@0.1.3` | add-on | The next module's sites, per-bundle settings and four plugin kinds, the site's preview and revalidate handlers in the Next.js app, Drupal endpoints with their HTTP methods from routing files and REST resources, where a route with no `methods:` line, or with `methods: []`, serves each method a call uses, the TypeScript calls to an endpoint, JSON:API resources and OAuth scopes. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic`, `typescript`, `react`, `nextjs` |
| `drush_basic@0.1.2` | add-on | Drush commands in the custom modules, from the `Command` attribute or the `@command` tag, each joined to its method, its class and the service that registers that class. Each command's aliases, options and arguments, from the attribute or the docblock, the hook methods that name it, and the services a command class takes through Drush's `AutowireTrait`. | `drupal_basic`, `php_basic` |
| `eca_basic@0.0.3` | add-on | Each ECA model, from its config file, with the event, condition and action plugins it names, a custom module's ECA event and condition plugins joined to their classes, the events its event plugins react to, its entries and their successors, and the field storages, roles, bundles and entity types its configuration names. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic` |
| `eck_basic@0.0.2` | add-on | Each Entity Construction Kit entity type and each of its bundles, from their config files, and the entity type a static `EckEntityType::load()` names. The services the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `migrate_plus_basic@0.0.3` | add-on | Each Migrate Plus migration kept as configuration, with the same edges as a migration in a module's `migrations` folder, and each migration group with the migrations in it. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `paragraphs_basic@0.0.2` | add-on | Each paragraph type, as a bundle of the entity type `paragraph`, the entity type a static `load()` on `Paragraph` or `ParagraphsType` names, and the paragraph field storage a template reads as `paragraph.field_x`, or as `content.field_x` in a `paragraph--` template. The services and hooks the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `profile_basic@0.0.2` | add-on | Each Profile type, as a bundle of the entity type `profile`, and the entity type a static `load()` on `Profile` or `ProfileType` names. The services and event name the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `salesforce_basic@0.0.4` | add-on | Salesforce mapping field plugins, each mapping with its Salesforce object and the bundle, entity type and fields it maps, the field storages its tokens name and the webform elements its webform submission tokens and `WebformElements` rows name, the Salesforce events that subscribers name, and the entity type a static `load()` on `MappedObject` or `SalesforceMapping` names. The services, hooks and event names the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic`, `webform_basic` |
| `salesforce_eca_basic@0.0.2` | add-on | The ECA event plugins of the Salesforce ECA module, added to `eca_basic`'s table of event plugins, so a model that reacts to one links to the Salesforce event a subscriber subscribes to. No rules of its own. The one service the module defines is listed in the rutter, so the project's code reaches it as a boundary node. | `eca_basic`, `salesforce_basic` |
| `twig_tweak_basic@0.0.2` | add-on | The block plugins, menus, entity types, entity forms and field storages that Twig Tweak functions such as `drupal_block('x')` name in templates. The services and hooks the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic` |
| `webform_basic@0.0.3` | add-on | Webform handler plugins declared by annotation, each joined to its class, each webform, from its config file, as a bundle of `webform_submission` with the handlers it runs and its elements, the entity type a static `load()` on `Webform` or `WebformSubmission` names, and each implementation of one of Webform's four placeholder hooks, as `mymod_webform_element_textfield_alter`, as a known hook joined to the placeholder hook. The services and hooks the module defines are listed in the rutter, so the project's code reaches them as boundary nodes. | `drupal_basic`, `php_basic` |

## Laravel

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `laravel_basic@0.1.1` | starting point | Routes in every route file, with the prefixes and names of `Route::prefix()->name()->group()` groups, each joined to its controller method, its invokable controller's `__invoke`, its resource controller or the view it renders, `Route::view()` or an arrow function that returns `view()`. A `Route::match()` route whose verbs or URI the code builds is named as written and marked as decided at run time. Route groups, and the middleware each group and route names, joined to the aliases, groups and global stack `bootstrap/app.php` or an HTTP kernel's arrays register and to their classes, the middleware a controller names in `$this->middleware()`, and the route file a route service provider wraps in a middleware group. Controllers, models, middleware, service providers, events, listeners, jobs, policies, form requests, mailables, observers, notifications, factories and seeders, typed by their folders, and by the Laravel base class or trait they descend from in any folder. The providers `bootstrap/providers.php` and `config/app.php` list, the class aliases of `config/app.php`, what a provider binds in the container, by class or by a text name, and its `$bindings` and `$singletons`. Event-listener pairs from a `$listen` array, `event(new X)` and `dispatch(new X)` calls, a static `X::dispatch()` on a job, `Event::listen()`, and notifications sent with `notify()`. The classes a model names in Eloquent attributes such as `#[ObservedBy]` and `#[UseEloquentBuilder]`, the class or container name a facade's `getFacadeAccessor()` returns, each model's factory by name, and broadcast channels. Each policy's model, Eloquent relations between models, a `morphTo()` relation marked as decided at run time, the aliases of a morph map, the methods that take a form request, mail sent with `Mail::to()`, artisan commands by their signature, and `Schedule::job()` entries. Migrations with the tables each creates, changes, renames or drops, and each model's table by `$table`, its parent's or Laravel's name convention. Blade views outside `resources/views/vendor` with their includes, extends and component tags, each `@yield` and `@stack` and the `@section` and `@push` that fill them, configuration files with the text keys of the array each returns, and translation files with their keys. The views and configuration keys that PHP code names in `view()`, `response()->view()`, `View::composer()`, `config()` and `config()->get()` calls and `#[Config]` parameters, the configuration keys that views and anonymous-class migrations name in `config()`, and the translation keys that PHP and views name in `trans()`, `__()` and `@lang`. A call to one of Laravel's global helper functions ends at a boundary node. It reads the standard Laravel folders. Reads text, and a parse tree for the calls. | `php_basic` |

To map a Laravel application, run Periplus at the application's root. `periplus init` pins
`laravel_basic@0.1.1` when `composer.json` requires `laravel/framework`, and `php_basic` loads
with it. The default Laravel folders need no settings. To move the templates,
set `views_root` under `folders`; a template is named by its path below `views_root`. To move the
migrations, set `migration_files` under `folders`; the other folders, such as `laravel_jobs` or
`laravel_bootstrap`, move the same way. `php_basic` skips every vendor folder, so the views in
`resources/views/vendor` get no node; `re_include: ['**/resources/views/vendor/**']` in the
settings maps them. Translations are read from `lang/<locale>/<group>.php`, every locale;
an application that keeps them in `resources/lang` sets `laravel_lang`, and one that wants one
locale sets `laravel_lang_files`, such as `./lang/en/**`. An HTTP kernel is read from
`app/Http/Kernel.php`; `laravel_http_kernel` moves its folder. A route joins its controller method by the edge
kind `route_handled_by`. Before 0.13.0 the folder key was `migrations` and the kind was
`handled_by`; a settings file or a rule that names the old ones needs the new names.

`laravel_basic` reads PHP in every folder, as `php_basic` does. Beside `drupal_basic`, which reads
only the custom modules and themes, the two values add up to every folder, Drupal core and
contributed code included. A project that pins both sets `source` under `folders`, as
[Settings and exit codes](settings-and-exit-codes.md#the-settings-file) shows.

## WordPress

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `wordpress_basic@0.1.2` | starting point | A site's own plugins and themes, never WordPress core or a plugin or theme installed from elsewhere. The hooks the site's code fires, and the function, method, closure or run-time callback each `add_action` and `add_filter` adds to a hook, a closure at the top of a file or nested in another closure included. Post types, taxonomies, shortcodes, admin pages, REST routes with their methods and callbacks, AJAX actions, cron hooks, options, script and style handles with their dependencies, a theme file's own reads of an option and enqueues of a script or style outside every function, and `wp-config.php` constants with the code that reads them by `defined()` or `constant()`. Block types from `block.json` with their scripts, styles and render file, and `register_block_type` by name or by folder. Plugin headers and theme `style.css` headers. Each theme file by its place in the template hierarchy, custom page templates, block templates and template parts, and the templates each file loads with `get_template_part`, `get_header`, `get_footer`, `get_sidebar`, `locate_template`, `load_template` or an include. The blocks, template parts and patterns in block markup, `theme.json` presets, per-block settings and styles, custom templates and template parts, and ACF Local JSON field groups and fields with the code that reads them. A call to core, a hook core fires, and a core class, constant, post type, taxonomy, script, style, option or block type end at a boundary node named after it. Reads a parse tree, and text for the rest. | `php_basic` |
| `elementor_basic@0.1.0` | add-on | The Elementor extensions in a site's own plugins and themes: widgets by their `get_name()`, with their title, class, categories and the script and style handles they need, dynamic tags, custom controls, Elementor Pro form actions, widget categories, the controls and control sections a class adds, and what a method registers with `register()` or `register_widget_type()`. Saved templates and kit documents as JSON, each joined to the widgets its `widgetType` keys name. Elementor's own classes, hooks, script and style handles, widgets and widget categories end at boundary nodes. Reads text, and a parse tree for the calls. | `wordpress_basic`, `php_basic` |

To map a WordPress site, run Periplus at the folder that holds `wp-config.php` or `wp-content`.
`periplus init` pins `wordpress_basic@0.1.2` when `wp-config.php` names `ABSPATH` or
`wp-content/index.php` exists, and `php_basic` loads with it. Nothing is mapped until the settings
name the site's own plugin and theme folders, below `wp-content/plugins` and `wp-content/themes`:

```yaml
periplus_version: 0
packs:
  - wordpress_basic@0.1.2
folders:
  wp_own_plugins: [acme-shop]
  wp_own_themes: [acme-theme]
```

To map a repository that holds one plugin or one theme, run Periplus at a folder that holds the
plugin's or theme's folder and set `wp_plugins_root` or `wp_themes_root` to that folder, as `./`.
The rules follow the API WordPress core exposes and have not been run against a real site's own
plugins and themes yet. `wordpress_basic` narrows `php_basic`'s `source` to the own plugins and
themes; beside `laravel_basic`, which reads PHP in every folder, the two values add up, so set
`source` under `folders`.

`periplus init` pins `elementor_basic@0.1.0` beside `wordpress_basic` when a plugin's main file has
a `Requires Plugins: elementor` header or extends `\Elementor\Widget_Base`, a file in a plugin's
`widgets` folder extends `Widget_Base`, or a theme's `functions.php` names an `elementor/` hook. It
needs no settings of its own and reads the plugins and themes `wp_own_plugins` and
`wp_own_themes` name:

```yaml
periplus_version: 0
packs:
  - wordpress_basic@0.1.2
  - elementor_basic@0.1.0
folders:
  wp_own_plugins: [acme-widgets]
  wp_own_themes: [acme-theme]
```

Elementor itself is the boundary and is not read; leave its folder out of `wp_own_plugins`.

## Symfony

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `symfony_basic@0.1.0` | starting point | Routes from `Route` attributes, with the class prefix joined to each method's path, their name or Symfony's default name and their methods, each joined to its controller method or an invokable controller's `__invoke`. Routes and route imports in `config/routes.yaml`, `config/routes/*.yaml` and the older `routing.yml`, with their `when@dev`, `when@test` and `when@prod` blocks, joined to the controller method or the template they render. Services in `services.yaml` with their class, the services their arguments name, aliases, decorated services, resource blocks, parameters and the event a listener tag names; a framework service such as `logger` is a boundary end. Configuration files with the files their `imports` name and the templates `twig.form_themes` lists. `security.yaml`'s `access_control` roles with each path, its `role_hierarchy`, and firewalls with the routes their login, two-factor and logout paths name. Events a subscriber's `getSubscribedEvents()` or an `AsEventListener` attribute names, by their name, with each listening method and its priority, and the event a method dispatches through an event dispatcher. Console commands from `AsCommand`, `$defaultName` and `setName()`. Doctrine entities from `Entity` attributes, with their repository and their `ManyToOne`, `OneToMany`, `ManyToMany` and `OneToOne` relations, a `Column` attribute's name and type on its property, and a method called on `getRepository(Entity::class)` joined to the repository's method. A form type's `data_class`, and the templates, routes, form types and controllers a controller renders, links to, creates and forwards to. Permissions an `IsGranted` attribute, Symfony's or Sensio's, or an `isGranted()` call checks, and the voter that names them in its constants or its `supports()` list. Message handlers from `AsMessageHandler` with the message each handles, and the Twig functions, filters and tests an extension provides, with each template that calls one. Templates with what they extend, include, embed and import, and the routes, controllers and permissions they name. Controllers, form types, voters, commands, subscribers, repositories, Twig extensions and Doctrine migrations, typed by their parent class, and a class with a `Route` attribute typed as a controller. Reads text, YAML, and a parse tree for the calls. | `php_basic`, `yaml_basic`, `twig_basic` |

To map a Symfony application, run Periplus at the application's root. `periplus init` pins
`symfony_basic@0.1.0` when `composer.json` requires `symfony/framework-bundle` or
`config/bundles.php` exists, and `php_basic`, `yaml_basic` and `twig_basic` load with it:

```yaml
periplus_version: 0
packs:
  - php_basic@0.5.1
  - yaml_basic@0.1.0
  - twig_basic@0.1.0
  - symfony_basic@0.1.0
```

The default Symfony folders need no settings. `symfony_basic` narrows `php_basic`'s `source` to
`src`, `tests` and `migrations`, so `var` and `vendor` are not read. To move the configuration,
set `symfony_config` under `folders`, and `symfony_routes` for the route files below it; `periplus init` writes `app/config` for the older layout. `symfony_packages`, `config/packages` by default, is where `security.yaml` and `twig.yaml` are read beside it. To move
the templates, set `templates_root`; a template is named by its path below it, as
`blog/index.html.twig`. Beside `laravel_basic`, which reads PHP in every folder, the two `source`
values add up, so set `source` under `folders`. The list of what it does not map yet opens its
`pack.yaml`.

## Python

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `python_basic@0.1.2` | starting point | Python modules and packages, under their dotted names, with classes, functions, methods and module- or class-level variables, the ones named in two or more capitals as constants; a class or function nested in a class, function or method is named under what holds it. Imports, relative ones made absolute, with each name they bind and each mapped module they bring in. Bases, metaclasses, decorators, one written as an attribute of a variable, as `@bp.route`, at that attribute of the class the variable is assigned a call to, else unresolved under the variable's name, one written as an attribute of the module's own function, as `@group.command`, unresolved under the function's name, the exceptions a function raises or catches, builtin ones under `builtins`, and the classes its parameter and return annotations name, in a union, in a string, and inside `Optional[...]`, `Union[...]` and a return's subscript, written as a name or as a string. A name a package re-exports from its `__init__.py` is followed to where it is defined. A call site for each call, joined as `py_calls` or `py_instantiates` to a name the module defines or imports, to a class or function the caller or its enclosing function declares, to a function through an imported module, to `self.m()` and `cls.m()` on the method or class variable of the class or its nearest base that declares `m`, or of a builtin base as `builtins.dict.m`, to `self.C()` on a class its class declares, to `super().m()` on a base, to `cls()` in a class method, to `x.m()` on a parameter annotated with a class, on a module variable assigned `C()`, and on an instance attribute a method assigns `C()` or such a parameter, `x.m()` and `@x.m` on a module variable assigned a call to a class outside the map, as `router = APIRouter()`, at that class's `m`, and to `C.m()` on a class the module imports, reaches through an imported module or defines, on `m` of `C` or its nearest base that declares it, else on `m` of its one base outside the map, as `View.as_view`. `self.m()` where the class assigns `self.m` a name is marked as decided at run time. An attribute read, as `settings.debug`, on a module variable assigned `C()` of a mapped class, joined to the class variable of `C` or its nearest base that declares it. Every base of a module-level class. A module variable assigned `C()` gets a `py_instance_of` edge to `C` when `C` is mapped, and a bare call to a parameter is marked as decided at run time. The commands `console_scripts` in `setup.cfg` and `[project.scripts]` in `pyproject.toml` at the project root name, joined to the function each starts. Async functions, static methods, class methods and properties are marked. A method called on what a call gives, as `x.live().first()`, keeps a call site, `<module>:().first`, and one called on what a subscript gives, as `items[0].save()`, keeps `<module>:[].save`. A call to a Python builtin makes nothing, nor does a builtin decorator or annotation. The public names of the common standard-library modules, as `os.path.join` and `pathlib.Path`, and the methods of `os.environ` and `unittest.TestCase`, are the boundary. Reads a parse tree, and text for the imports. | none |

To map a Python project, run Periplus at the project's root. `periplus init` pins
`python_basic@0.1.2` when a package folder sits at the root or under `src`, or a Python file sits at
the root. A module is named by its path from the root, with a first `src` folder passed over:
`src/shop/cart.py` is `shop.cart`. The rutter reads every folder except virtual environments and
build output, and maps test files as supporting files. It reads `setup.cfg` and `pyproject.toml`
in the `python_packaging` folder, the project root unless set. To map only the package, set
`python_source` under `folders`:

```yaml
periplus_version: 0
packs:
  - python_basic@0.1.2
folders:
  python_source: ./src/**
```

## Django

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `django_basic@0.1.0` | starting point | URL patterns from `path()`, `re_path()` and the removed `url()`, named by module and route, with their names, joined to the view function or class (`as_view()`) they call, the URLconfs `include()` names, the template `template_name=` gives, and `handler404` and the other error handlers. Views, models, forms, model forms, admin classes, app configs, management command classes and middleware classes, typed by the Django class they descend from, through the first bare name and the first dotted name in the class statement's bases. Model fields, and the model each `ForeignKey`, `OneToOneField` and `ManyToManyField` points at, written as a class, `'self'`, `'Model'` or `'app.Model'`, the last also for an app nested in a package, and `settings.AUTH_USER_MODEL` as the model the settings name, else Django's `User`. A class's `Meta.model`. Each `Model.objects.<method>()` call on a class the module imports or defines, and `module.Model.objects.<method>()` through an imported module, as `django_queries` to that class, Django's or a library's too. Admin registrations by `@admin.register` and `admin.site.register`, joined to the model and the admin class. Templates below every `templates` folder with their `extends` and `include`, and the templates `render()`, `TemplateResponse()`, `render_to_string()`, `get_template()` and `template_name` name. The URL names `reverse()`, `reverse_lazy()`, `redirect()`, `resolve_url()` and `{% url %}` give, joined to the URL pattern of that `name=`, `'ns:name'` through its URLconf's `app_name`; a name no mapped pattern has is marked `no route`. Template tag libraries in every `templatetags` folder, the functions they register as tags and filters, the template an `inclusion_tag` renders, and each library `{% load %}` names. Signals a module declares, the receivers `@receiver` and `connect()` give them, and the sender `@receiver` names. Settings modules, a split one that star-imports another too, with their `INSTALLED_APPS`, `MIDDLEWARE` and `ROOT_URLCONF` entries, those added in an `if` block or by `.append()` and `.insert()`, the dotted paths `WSGI_APPLICATION`, `ASGI_APPLICATION`, `EMAIL_BACKEND`, each `BACKEND` of `TEMPLATES`, `CACHES` and `STORAGES` and each context processor name, and the settings module `DJANGO_SETTINGS_MODULE` names. A route to `router.urls`, and a view wrapped in a decorator, as `cache_page(60)(view)` or `login_required(view)`. Each management command by its file name. The public names of each of Django's own modules but `django.contrib.gis`, and its templates and tag libraries, are the boundary, with the methods of `django.test`'s test cases and the managers of the contrib models; another member reached through a Django class or object, as a view's `get_context_data`, stays unresolved. Reads a parse tree, and text for the URL patterns, settings, templates, `site.register()` and `connect()`. | `python_basic` |

To map a Django project, run Periplus at the folder that holds `manage.py`. `periplus init` pins
`django_basic@0.1.0` when `manage.py` names `DJANGO_SETTINGS_MODULE`, or a `settings.py` or a
module of a `settings` folder lists `INSTALLED_APPS`, and `python_basic` loads with it:

```yaml
periplus_version: 0
packs:
  - python_basic@0.1.2
  - django_basic@0.1.0
```

It needs no settings. It reads every folder `python_basic` reads, finds templates below any folder
named `templates`, named by their path below it as `blog/entry.html`, management commands in
any `management/commands` folder, tag libraries in any `templatetags` folder, and split settings
modules in any folder named `settings`. A URL pattern is named by its module and its route, a slash
before it, as `blog.urls:/<int:pk>/`; the prefix of the URLconf that includes it is not in the
name. The list of what it does not map yet opens its `pack.yaml`.

## Wagtail

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `wagtail_basic@0.1.0` | starting point | Page classes, those that descend from Wagtail's `Page`, `AbstractForm`, `AbstractEmailForm` or `RoutablePage`, as `wagtail.page`. The template each page renders: the one its `template` attribute names, else the one Wagtail derives, `<app_label>/<class_name>.html` with the class name in snake case, as `blog/blog_page.html` for `BlogPage`, when a templates folder holds it. A form page's landing template, `<template>_landing.html`, and the template a block's `Meta` names. Reads a parse tree, and text for the page classes. | `django_basic` |

To map a Wagtail site, run Periplus at the folder that holds `manage.py`. `periplus init` pins
`wagtail_basic@0.1.0` when `requirements.txt` or `pyproject.toml` names wagtail, or a `settings.py`
or a module of a `settings` folder installs it, and `django_basic` and `python_basic` load with it:

```yaml
periplus_version: 0
packs:
  - python_basic@0.1.2
  - django_basic@0.1.0
  - wagtail_basic@0.1.0
```

It needs no settings. It reads every folder `django_basic` reads. A derived template comes from a
class of an app's `models` module or `models` package, the app label being the package's last
segment. The list of what it does not map yet opens its `pack.yaml`.

## Flask

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `flask_basic@0.1.0` | starting point | Applications, `Flask(__name__)` in a module or a function, or a subclass of `Flask` an import binds, called in a function, and the `create_app()` or `make_app()` factory; such a subclass is an application class. Blueprints by name with their `url_prefix`, `subdomain`, `template_folder`, `static_folder`, `static_url_path` and `cli_group`, held in a module variable or in a function's own name, and each `register_blueprint()` with the prefix it gives, none when it computes one. Routes from `route()`, `get()`, `post()`, `put()`, `delete()`, `patch()` and `query()` decorators and from `add_url_rule()`, with their rule and methods, joined to the view function or `View` class and to the application or blueprint they sit on; an `add_url_rule()` whose rule is not a string is marked as decided at run time. Endpoints `url_for()` names in code and templates, as `'bp.view'`, `'view'` or `'.view'`, joined to their route; Flask's own `static` endpoints are marked as Flask's. Templates below every `templates` folder with their `extends`, `include`, `import` and `from`, and the templates `render_template()`, `stream_template()` and `get_template_attribute()` name. Request hooks, error handlers with the code they handle, context processors, template filters, tests and globals, by decorator and by call, and functions set as filters, tests and globals on `jinja_env`, directly or through a dict passed to `update()`; a hook written on a parameter annotated with an application class joins that class. Command-line commands and groups with their names, given or taken from the function, and groups built by `AppGroup()`. `init_app()` to the extension. `from_object()`, `from_pyfile()` and the other loaders, and each configuration key in capitals that code or a template reads or sets or a loaded class defines, Flask's own keys marked. Flask's signals and a module's own, with their receivers. Flask's own modules, classes, functions, proxies and signals are the boundary, with the methods of `Flask` and `Blueprint`, the common members of the proxies, as `request.args.get`, `g.pop` and `current_app.config.get`, and click's public names. Reads a parse tree, and text for blueprints, `add_url_rule()`, configuration keys, signals and templates. | `python_basic` |

To map a Flask application, run Periplus at the folder that holds its package or its module.
`periplus init` pins `flask_basic@0.1.0` when `requirements.txt` or `pyproject.toml` names Flask,
or a module at the root, a package's `__init__.py` or one under `src` imports flask, and
`python_basic` loads with it:

```yaml
periplus_version: 0
packs:
  - python_basic@0.1.2
  - flask_basic@0.1.0
```

It needs no settings. It reads every folder `python_basic` reads, and finds templates below any
folder named `templates`, named by their path below it as `auth/login.html`; to read templates
elsewhere, set `flask_templates` under `folders`. A route is named by its view and its rule, as
`shop.cart.show|/`, or, for an `add_url_rule()` call, by its module and its rule, as
`shop:/ping`; the blueprint's `url_prefix` is not in the name. An endpoint is named as `url_for()`
writes it, with the blueprint's name before the dot. A relative `url_for('.view')` is named by its
module, as `shop.cart:.view`, and is also joined to `cart.view` when the map holds it. Text templates, as an e-mail's `.txt`, are
read under the file type name `django_template`, and HTML ones under `wp_html`, the names
`django_basic` and `wordpress_basic` give those endings, so the three load together. The list of
what it does not map yet opens its `pack.yaml`.

## FastAPI

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `fastapi_basic@0.1.0` | starting point | Applications, `FastAPI()`, and routers, `APIRouter()` with their `prefix` and `tags`, in a module or a function, and a parameter annotated `FastAPI` or `APIRouter`, joined to the object a caller passes it, with the methods called on it. Path operations from `get()`, `post()`, `put()`, `delete()`, `patch()`, `options()`, `head()`, `trace()`, `api_route()`, `websocket()` and `websocket_route()` decorators and from `add_api_route()` and its kin, with their path and methods, the empty path and two stacked verbs too, joined to the endpoint function and to the application or router they sit on. Each `include_router()` with the prefix it gives, and the full path a client calls where every prefix on the way is a string, from an application outside test modules. Each `mount()` with its path, and a mount, `add_api_route()` or `include_router()` whose path or router is computed, marked as decided at run time. Security scheme variables. Dependencies from `Depends()` and `Security()` in parameters, in `Annotated[]`, in `dependencies=[...]`, as `Depends(factory(x))` and in module-level aliases, joined to the function, class or variable they name, through an alias too. `response_model=`, with a generic model's argument and the members of a union, a return annotation that names a model, and request bodies, a parameter whose default is `Depends()` or `Security()` left out. Models, settings classes, middleware classes and custom route classes, typed by the base they descend from. Exception handlers with what they handle, builtin exceptions under `builtins`, middleware functions, `lifespan=` and startup and shutdown handlers, by decorator, keyword and call. `add_middleware()` and `Middleware()` entries, `add_task()` background tasks, and templates below every `templates` folder, `.vue` and `.js` files too, with their `extends` and `include` and the templates `TemplateResponse()` names, on a name or on what a call gives. FastAPI's, Starlette's and Pydantic's own modules, classes and functions are the boundary, with the methods of `FastAPI`, `APIRouter` and `BaseModel`. Reads a parse tree, and text for applications, routers, aliases, keywords and templates. | `python_basic` |

To map a FastAPI application, run Periplus at the folder that holds its package or its module.
`periplus init` pins `fastapi_basic@0.1.0` when `requirements.txt` or `pyproject.toml` names
FastAPI, or a module at the root, or a `main.py` one or two folders down or under `src`, imports
fastapi, and `python_basic` loads with it:

```yaml
periplus_version: 0
packs:
  - python_basic@0.1.2
  - fastapi_basic@0.1.0
```

It needs no settings. It reads every folder `python_basic` reads, and finds templates below any
folder named `templates`; to read templates elsewhere, set `fastapi_templates` under `folders`. A
path operation is named by its endpoint and its path, as `shop.orders.read_order|/{order_id}`, or,
for an `add_api_route()` call, by its module and its path, as `shop.main:/legacy`. Applications
and routers share one name space, `fastapi.scaffold`, and are named by the module or function
that assigns them and the name, as `fastapi.scaffold::shop.orders.router`. `fastapi_path` is the
path as written; `fastapi_full_path` adds the prefixes, and a router included twice gets one value
for each inclusion, as does one endpoint given one path on two routers, which is one route node. A prefix written as a name, as `settings.API_V1_STR`, stays as written on the
`fastapi_includes` edge and gives no full path. A class that descends from Pydantic's `BaseModel`,
SQLModel's `SQLModel` or pydantic-settings' `BaseSettings` is a model; those bases are boundary
nodes. HTML templates are read under the file type name `wp_html`, and `.jinja`, `.jinja2` and
`.j2` ones under `flask_template`, the names `wordpress_basic`, `django_basic` and `flask_basic`
give those endings, so they load together. Pinned beside `flask_basic` or `django_basic`, their
template rules read the same templates, and Flask's route rules read FastAPI's `@app.get()`
decorators too. The list of what it does not map yet opens its `pack.yaml`.

## Go net/http

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `nethttp_basic@0.1.0` | starting point | Routes from `http.Handle()`, `http.HandleFunc()` and `Handle()` or `HandleFunc()` on a `ServeMux`, named by package and pattern, with the method, host and path of a Go 1.22 pattern such as `"GET /items/{id}"` as attributes. Each route joined to the handler that serves it: a function, a method value, a type from `&T{}`, `T{}` or `new(T)`, a conversion `T(f)`, a function literal, what a constructor or middleware call returns, a method of the type a constructor returns, the one mux a mounted constructor makes, a mux, or, for an `http.Handler` parameter or a local function variable, a `go.func_value`, an unknown boundary. Each `ServeMux` a local variable gets from `http.NewServeMux()`, and `http.DefaultServeMux`, with the routes registered on them. Servers from `http.ListenAndServe()`, `ListenAndServeTLS()`, `Serve()`, `ServeTLS()` and `http.Server{}` literals, with a literal address and the handler they serve, the default mux for a nil handler. Types with a `ServeHTTP` method and structs that embed `http.Handler`, marked as handlers, and middleware written as `func(http.Handler) http.Handler`, as a function or a method. HTML templates below every `templates` folder and their `{{define}}` names, the templates each includes with `{{template}}`, and the template `ExecuteTemplate()` renders. Outgoing `http.Get()`, `Head()`, `Post()`, `PostForm()`, `NewRequest()` and `NewRequestWithContext()` calls to the URL written as a text literal, else to a `nethttp.runtime_url`, an unknown boundary. net/http's own functions and types are the boundary. Reads a parse tree. | `go_basic` |

To map a Go module that serves HTTP with the standard library, run Periplus at the module's root.
`periplus init` pins `nethttp_basic@0.1.0` when a Go file in any folder `go_basic` reads, not a
`*_test.go` file, calls `http.HandleFunc()` or `http.Handle()` or makes a `ServeMux`, and
`go_basic` loads with it:

```yaml
periplus_version: 0
packs:
  - go_basic@0.1.1
  - nethttp_basic@0.1.0
values:
  go_module: example.com/shop
```

It needs no settings of its own beyond `go_basic`'s `values.go_module`, and reads every folder
`go_basic` reads. A route is named by its package and its pattern, as
`nethttp.route::example.com/shop/server|GET /items/{id}`, and a server and a mux by the file and
line that make them. A route joins its handler by `nethttp_routes_to`, the mux it sits on by
`nethttp_route_on`, and the function that registers it by `nethttp_registered_in`. A server joins
its handler by `nethttp_handler`, or `nethttp_serves_default_mux`. A `Handle()` or `HandleFunc()`
call on a value that is not an `http.ServeMux` is read as a route too, with the confidence
`inferred`. The list of what it does not map yet opens its `pack.yaml`.

## Gin

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `gin_basic@0.1.0` | starting point | Engines from `gin.New()` and `gin.Default()`, and groups from `Group()` with their prefix. Routes from `GET()`, `POST()`, `PUT()`, `PATCH()`, `DELETE()`, `OPTIONS()`, `HEAD()`, `QUERY()`, `Any()`, `Handle()` with a text or `http.Method` constant, `Match()`, the four `Static` forms, `NoRoute()` and `NoMethod()`, with their method and path. Each route, group and `Use()` call joined to the engine or group it is made on, through a local variable or a parameter typed `*gin.RouterGroup`, `*gin.Engine`, `gin.IRouter` or `gin.IRoutes`, and to the engines and groups handed to the function that registers it. A route or `Use()` chained on a `Group()` call joins that group, and a call on a router parameter that no mapped caller fills is marked `gin.runtime_router`, decided at run time, a node at the call's line that no edge joins to the route. Each route's full path and each group's full prefix, through up to three groups. Each route's handler, the last of its chain, and the middleware before it, and the middleware of each group and `Use()` call: a function of the package, `pkg.F` through the import `pkg` names, under an alias too, mapped or not, `gin.F`, a method value or a method call on a parameter or a local whose type `go_basic` finds, a call of one of these, or a function literal. HTML templates below every `templates` folder and their `{{define}}` names, the templates `c.HTML()` renders, and the patterns `LoadHTMLGlob()`, `LoadHTMLFiles()` and `LoadHTMLFS()` load. The `gin.Context` method each handler responds with, as `Context.JSON`, and the struct a bind call such as `c.ShouldBindJSON(&x)` binds into, a function literal that takes a `*gin.Context` counted as its own function, not as the one around it. Gin's own functions, types and the methods of `Context`, `Engine` and `RouterGroup` are the boundary, a method `Engine` gets from the `RouterGroup` it embeds named under `Engine`. Reads a parse tree. | `go_basic` |

To map a Go module that serves HTTP with Gin, run Periplus at the module's root. `periplus init`
pins `gin_basic@0.1.0` when `go.mod` requires `github.com/gin-gonic/gin`, and `go_basic` loads
with it:

```yaml
periplus_version: 0
packs:
  - go_basic@0.1.1
  - gin_basic@0.1.0
values:
  go_module: example.com/shop
```

It needs no settings of its own beyond `go_basic`'s `values.go_module`. It reads every folder
`go_basic` reads, and finds templates below any folder named `templates`; to read templates
elsewhere, set `gin_templates` under `folders`. A route is named by the file and line that
register it, its method and its path as written, as `gin.route::api/routes.go:12|GET /items/:id`.
Engines and groups share one name space, `gin.router`, and are named by file and line, a group
with its prefix, as `gin.router::main.go:20|/api`. `gin_method` and `gin_path` are the route's
method and path, the path empty for `""`, and `gin_full_path` adds the prefixes on the way to the engine, with one `/`
where a prefix that ends in `/` meets a part that starts with `/`, and a `/` before a path written
on the engine itself; a route that is
registered from two groups gets one value for each. A group's `gin_prefix` is the prefix as
written, and `gin_full_prefix` adds the prefixes above it. A route joins the engine or group it sits on by
`gin_route_on`, its handler by `gin_handled_by`, the middleware before it by `gin_middleware`, a
method among them by `gin_handled_by_method` and `gin_middleware_method`, and
the function that registers it by `gin_registered_in`. A group joins its parent by `gin_group_on`,
an engine or group joins the middleware `Use()` adds by `gin_uses`, or `gin_uses_method` for a
method, and the function it is handed
to by `gin_passed_to`. The edges to a function literal are the `_literal` kinds. HTML templates are read
under the file type name `wp_html`, the name `wordpress_basic`, `django_basic`, `flask_basic` and
`fastapi_basic` give `.html`, so they load together; `.tmpl`, `.tpl` and `.gohtml` files are
`gin_template`. Engines, groups, routes and templates are `declared`; the edges that join them,
read through variables, parameters and names, are `inferred`. A handler from a package that the
map does not hold, as `cors.New()`, ends at an unresolved function of that import path. The list
of what it does not map yet opens its `pack.yaml`.

## Echo

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `echo_basic@0.1.0` | starting point | Instances from `echo.New()`, `echo.NewWithConfig()` and `echo.NewVirtualHostHandler()`, groups from `Group()` with their prefix, and v4 `Host()` groups with their host. Routes from `GET()`, `POST()`, `PUT()`, `PATCH()`, `DELETE()`, `OPTIONS()`, `HEAD()`, `CONNECT()`, `TRACE()`, `QUERY()`, `Any()`, `RouteNotFound()`, `Add()` with a text, `http.Method` or deprecated `echo` method constant, `Match()`, `Static()`, `StaticFS()`, `File()` and `FileFS()`, with their method and path, and the folder or file a static or file route serves. Each route, group, `Use()` and `Pre()` call joined to the instance or group it is made on, through a local variable, a function that returns `*echo.Echo` or `*echo.Group`, or a parameter of one of those types, and to the instances and groups handed to the function that registers it. Each route's full path and each group's full prefix, through up to three groups. Each route's handler, the argument after its path, and the middleware after it, the middleware of each group, and the middleware of each `Use()` and `Pre()` call: a function of the package, `pkg.F` of any import, under an alias too, a call of one of these, a local that holds one, a method value, or a function literal. HTML templates below every `templates` folder, their `{{define}}` names and the templates each includes with `{{template}}`, `template.New()` names in a renderer, the templates `c.Render()` renders, the patterns `ParseGlob()`, `ParseFiles()` and `ParseFS()` load, and the type set as an instance's `Renderer`, a composite literal or what a function of the package returns. The function set as an instance's `HTTPErrorHandler` and the type set as its `Validator`. The `echo.Context` method each handler responds with, as `Context.JSON`, and the struct `c.Bind(&x)` or a v5 `echo.Bind*()` function binds into, a function literal that takes a Context counted as its own function. The keys `c.Set()` stores and `c.Get()` reads, which join a middleware to the handlers that read what it sets, and the path, query and form parameters `c.Param()`, `c.QueryParam()`, `c.FormValue()` and `c.FormFile()` read, each by a text literal. Echo's own functions, types and the methods of its exported types are the boundary, all of them for v4. Reads a parse tree. | `go_basic` |

To map a Go module that serves HTTP with Echo, v4 or v5, run Periplus at the module's root.
`periplus init` pins `echo_basic@0.1.0` when `go.mod` requires `github.com/labstack/echo`, and
`go_basic` loads with it:

```yaml
periplus_version: 0
packs:
  - go_basic@0.1.1
  - echo_basic@0.1.0
values:
  go_module: example.com/shop
```

It needs no settings of its own beyond `go_basic`'s `values.go_module`. It reads every folder
`go_basic` reads, and finds templates below any folder named `templates`; to read templates
elsewhere, set `echo_templates` under `folders`. A route is named by the file and line that
register it, its method and its path as written, as `echo.route::api/routes.go:12|GET /items/:id`;
`Any()` is `ANY`, `RouteNotFound()` is `NOTFOUND`, `Match()` is `MATCH`, the static forms are
`STATIC` and the file forms `FILE`. Instances and groups share one name space, `echo.router`, and
are named by file and line, a group with its prefix, as `echo.router::main.go:20|/api`.
`echo_method` and `echo_path` are the route's method and path, `echo_serves` a static or file
route's folder or file, and `echo_full_path` adds the prefixes on the way to the instance. A
group's `echo_prefix` is the prefix as written, `echo_host` a v4 host group's host, and
`echo_full_prefix` adds the prefixes above it. A route joins the instance or group it sits on by
`echo_route_on`, its handler by `echo_handled_by`, the middleware after it by `echo_middleware`,
and the function that registers it by `echo_registered_in`. A group joins its parent by
`echo_group_on`, an instance or group joins the middleware `Use()` adds by `echo_uses`, an
instance the middleware `Pre()` adds by `echo_pre_uses`, and the function it is handed to by
`echo_passed_to`. The edges to a method are the `_method` kinds, and to a function literal the
`_literal` kinds. HTML templates are read under the file type name `wp_html`, so they load with
the other rutters that read `.html`; `.tmpl`, `.tpl` and `.gohtml` files are not read, since
`gin_basic` gives those endings its own type. Instances, groups, routes and templates are
`declared`; the edges that join them, read through variables, parameters, imports and names, are
`inferred`. The list of what it does not map yet opens its `pack.yaml`.

## Bad code (opt-in)

These rutters mark deprecated code, bad practice and old code in a project's own code. Each
pattern is one node, named in plain words, and the code that uses it has a deprecated,
bad-practice or old-code edge to it and the mark `periplus find --mark` reads. In
`drupal_bad_code` the kinds are `uses_deprecated`, `uses_bad_practice` and `uses_old_pattern`;
each other row names its own.
They are opt-in: `periplus init` never pins one. Pin one by hand beside the rutter of its stack,
when you plan an upgrade or size old code, and remove the pin when the work is done:

```yaml
periplus_version: 0
packs:
  - drupal_basic@0.6.1
  - drupal_bad_code@0.1.0
```

Then `periplus find --mark deprecated`, `--mark 'bad practice'` and `--mark 'old code'` list the
marked code. A mark is a pointer to check, not a verdict. The periplus-modernize skill plans each fix from the
marks.

| Rutter | Depth | What it marks | Depends on |
|---|---|---|---|
| `drupal_bad_code@0.1.0` | add-on | Deprecated: a use of a deprecated core function, class, interface, trait, static method, method on a typed receiver, service or hook, read from the `@deprecated` docblocks and deprecation messages of Drupal core 10.6.x, 11.5.x and 12.0-dev, with the version that deprecated it, the version that removes it and what to use instead where core states them; a plugin annotation whose plugin type also takes an attribute; a function in a `.module`, `.profile` or `.theme` file. Bad practice: a `\Drupal::` call in a class that declares its own constructor, or a `create()` that takes the container, a `db_*()` call, the Twig `raw` filter, `t()` with a variable or joined text, and `$_GET`, `$_POST` or `$_REQUEST`. Old code: a procedural hook in an `.inc` or `.install` file that a `#[Hook]` method can implement. | `drupal_basic`, `twig_basic` |
| `php_bad_code@0.1.0` | add-on | Deprecated: a call to a deprecated PHP function, a read of a deprecated global or class constant, and a deprecated method called statically, on `$this` in a subclass, or on a parameter or property typed as its class, read from the `#[\Deprecated]` attributes of PHP 8.7.0-dev's extension stubs, with the version that deprecated it and what to use instead where the stub states them. Bad practice: `eval()`, `extract()`, the `@` operator, a `global` statement, `assert()` with a text argument, and `create_function()`, `each()`, `mysql_*()` and `ereg*()`, which no PHP 8.7.0-dev stub declares. Its edge kinds are `php_uses_deprecated` and `php_uses_bad_practice`, so it loads beside `drupal_bad_code`. Pin it beside `php_basic` or the framework rutter that depends on it, as `laravel_basic`, `symfony_basic`, `wordpress_basic` or `drupal_basic`. | `php_basic` |
| `python_bad_code@0.1.0` | add-on | Deprecated: an import of a deprecated or removed standard-library module, or of a module inside one, and a call, decorator, parameter type or return type that names a deprecated or removed standard-library function or class, read from CPython 3.16's documentation, its pending-removal pages and its release notes, with the version that deprecated it, the version that removes it and what to use instead where the source states them; the name is resolved through the module's imports. Old code: a call to a function CPython marks soft deprecated, as `re.match()` and `os.popen()`. Bad practice: `pickle.load()`, `pickle.loads()`, `marshal.load()`, `marshal.loads()` and `tempfile.mktemp()`, `eval()` and `exec()`, a bare `except:`, a mutable default value, `shell=True`, `assert` outside test code, and `yaml.load()` with no safe loader or `yaml.unsafe_load()`. Its edge kinds are `py_uses_deprecated`, `py_uses_bad_practice` and `py_uses_old_pattern`, so it loads beside the other bad-code rutters. Pin it beside `python_basic`, or the framework rutter that depends on it, as `django_basic`, `flask_basic` or `fastapi_basic`. | `python_basic` |
| `go_bad_code@0.1.0` | add-on | Deprecated: an import of `io/ioutil` or `crypto/dsa`, a call of a deprecated standard-library function or a conversion to a deprecated type, and a struct field or embedded field of a deprecated type, read from the `Deprecated:` paragraphs of the Go 1.27.5 standard library and resolved through the file's imports, with the Go version that deprecated it and what to use instead where the comment states them; Go states no removal version. Bad practice: an import of `crypto/md5`, `crypto/sha1`, `crypto/des` or `crypto/rc4`; `http.ListenAndServe()`, `ListenAndServeTLS()`, `Serve()` and `ServeTLS()`, which run a server with no timeouts, and `http.Get()`, `Head()`, `Post()` and `PostForm()`, which use a client with no timeout; a `math/rand` call in a function named for a token, key, secret or the like; the error of a standard-library call assigned to `_`; `panic()` in a package with no `func main`, outside `func init`; `InsecureSkipVerify: true` in a `tls.Config`. Old code: `sort.Slice()`, `sort.Ints()` and the other `sort` functions whose comment names a newer function of `slices`. Its edge kinds are `go_uses_deprecated`, `go_uses_bad_practice` and `go_uses_old_pattern`, so it loads beside the other bad-code rutters. Pin it beside `go_basic`, or the framework rutter that depends on it, as `nethttp_basic`, `gin_basic` or `echo_basic`, with `values.go_module` set as `go_basic` needs. | `go_basic` |

## Exact pins and latest

A pin such as `drupal_basic@0.6.1` names one version. After `periplus upgrade` installs a new
version, `periplus map` exits 5 until `periplus update` moves the pin. A pin such as
`drupal_basic@latest` follows each upgrade. It looks in the folders of the search path in this
order: the project's `.periplus/packs`, the user configuration folder, the bundled rutters, then
each `pack_paths` entry. In the first folder that holds a version of the rutter, it loads the
highest one. So a project's own copy of a rutter wins over a higher bundled version, as it does for
`periplus update`. Versions compare as numbers, so `0.10.0` is higher than `0.9.0`. Only a version
of three numbers counts: a folder such as `kit@1.0.0-rc1` or `kit@1.1` is never picked.

The map records the version that loaded, never the word `latest`. A map built from
`drupal_basic@latest` is the same map as one built from the exact pin of that version.
`periplus status` shows the pin and the version it loads:

```
Matched packs:
  kit@latest -> 0.10.0  project  /path/to/project/.periplus/packs/kit@0.10.0
```

`periplus update` leaves a `latest` pin as it is:

```
kept kit@latest: follows the latest installed, 0.10.0
```

Prefer exact pins when several people map one project. With `latest`, two teammates on different
Periplus versions load different rutter versions and build different maps. Run `periplus fresh` in
CI to catch it. It exits 34 and names each rutter whose version differs from the committed map:

```
periplus fresh
map: /path/to/project/.periplus/map.json
stale: files same; settings same; 1 rutter version changed; tool same
rutter versions changed:
  kit: 0.9.0 in the map, 0.10.0 now
run periplus map to rebuild
```

An exact pin that changed reads the same way, and also says `settings changed`, since the file changed. A rutter's own `depends` names no version: a
dependency that is also pinned loads at the version its pin resolves to.

## Which rutters load together

Every bundled rutter loads in one project with all the others. So `laravel_basic` and
`drupal_basic` load together, `drupal_next` joins a Next.js front end to a Drupal site in one
map, and a Go module maps beside PHP and TypeScript code. Before 0.13.0, `go_basic` did not load
beside `php_basic` or `typescript`. Its edge kind `calls`, folder `source` and value `module` are
now `go_calls`, `go_source` and `go_module`; a settings file or a rule that names the old ones
needs the new names.

Two rutters clash when they declare one edge kind with other ends, give one folder other values,
or when a settings value has the name a rutter reads from a file's path. The map stops at exit 19
and names both. To check two rutters before you pin them both, pin them in a small project and
run `periplus validate NAME`:

```
$ periplus validate mine
...
Problems:
  19  the edge kind calls is declared with different ends, groups, realizes, cause or description in mine/types/kinds.yaml, after php_basic/edges/edge_kinds.yaml
```

Since the bundled rutters load together, such a clash comes from a rutter of your own, in
`.periplus/packs`. `periplus validate NAME` shows it before `periplus map` does. `drupal_next` needs `typescript_alias_root` under `values`, the
folder the front end's `@/` import alias points at, from the project root, as `frontend/src`;
[Settings and exit codes](settings-and-exit-codes.md#the-settings-file) says how to spot a wrong
value. `periplus init` does not detect a front end in a subfolder, so pin `drupal_next` by hand.
Pin it alone: it loads `drupal_basic`, `php_basic`, `yaml_basic`, `twig_basic`, `typescript`,
`react` and `nextjs`. In the same way, `drupal_js_basic` alone loads `drupal_basic` and
`js_basic` with theirs, and `nextjs` alone loads `react` and `typescript`. [Joining two stacks](joining-two-stacks.md) shows how
`drupal_next` joins the two stacks, and how to write such a rutter for another pair.

`drupal_next` joins a call whose path is written in it: `drupal.fetch('/path')`,
`` fetch(`${base}/path`) `` with `base` assigned from `process.env.NEXT_PUBLIC_DRUPAL_BASE_URL` in
the same file, or that env var written in the template. A call inside an arrow with no name starts
at the function around it. A call inside a named inner function starts at that function, and the
outer one reaches it when it calls it or hands it over, as `onClick={load}` or `then(load)`.
`typescript` reads text, which gives no scope: a parameter or a non-function `const`, `let` or
`var` named `load` anywhere in the outer function stops the hand-over edge, even where `load`
means the inner function. A
plain `fetch('/api/...')` goes to the Next.js server: `nextjs` joins it to the route handler of
that path, which is `referenced` when no route file serves it, and nothing joins it to Drupal.
[Which call shapes `drupal_next` joins](joining-two-stacks.md#which-call-shapes-drupal_next-joins)
lists the forms that make no edge.

## Example rutters

These rutters are in `examples/second-stack/packs`, not in the package. To use one, copy its
folder into the project's `.periplus/packs`, or name the folder that holds it under `pack_paths`
in `.periplus/settings.yml`, then pin it. [Writing a rutter](rutter-author-guide.md) shows the
copy.

| Rutter | What it maps | Depends on |
|---|---|---|
| `python_text@0.1.0` | Python modules, top-level classes and functions, imports and calls. Reads text. | none |
| `typer_text@0.1.0` | Typer apps, commands and mounts. | `python_text` |
| `speckitty@0.1.0` | spec-kitty missions and their templates. | none |

## Write a new rutter

[Writing a rutter](rutter-author-guide.md) explains the files of a rutter and how to check one.
