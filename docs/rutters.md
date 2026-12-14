# Bundled rutters

A rutter is a folder of YAML files that tells Periplus how to find one stack's things in real files. To pin one, name it as `<name>@<version>` under `packs:` in `.periplus/settings.yml`; the README's [Pin a rutter](../README.md#2-pin-a-rutter) section shows how. To stop using one, delete its line. The list is yours to change, whatever `periplus init` wrote.

Each entry below gives the rutter, its version, what it maps and the rutters it depends on. A pinned rutter loads its dependencies too, so you pin only the one you want.

A rutter is one of three kinds:

- **Ships with the package.** It loads by its pin alone. These are the tables down to Laravel.
  Each language rutter's entry says whether it reads a parse tree or text.
- **An example in the repository.** It is not in the package. You copy it into a project, as
  [Example rutters](#example-rutters) says. Python is one of these.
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
| `php_basic@0.4.0` | deep | PHP classes, interfaces, traits, enums, functions and methods. Inheritance, interface use, trait use, containment, properties and parameters with their types, and call sites. Plain and static calls, calls on `self`, `static`, `parent` and `$this`, and method calls through a typed or assigned property. Method calls on a variable, in a method or a function, joined through a typed parameter, a local assigned `new Foo()` or `$this->m()`, or a property assigned `new Foo()`, and calls on what `$this->m()` returns. A trait's `$this->m()` joined in each class that uses it, and `overrides` from a method to the inherited one it replaces. The classes a `new` creates, as `instantiates`, and a `Foo::class` or `\A\B\Foo::class`, as `references_class`. A call on a method parameter that no code could type, in a class with no parent, interface or trait, keeps its call site marked `resolution: runtime`. A `class_alias('A', 'B')` call, as a `php.class_alias` node that inherits from `A`. A call to a PHP builtin makes nothing. Reads a parse tree. | none |
| `js_basic@0.0.3` | starting point | JavaScript scripts, and the functions that have a name of their own, each under its script's path. Functions assigned to a dotted name, `A.b.c = function () {}`, under the dotted name when `A` is a global object such as `window`, else under its script's path, and functions written in an object literal assigned to one, the same way. Calls written `f(x)`, and member calls such as `A.b.c()` to a mapped member function, from the function or the script that holds them, as `js_calls`, at the call's line for a call on a shared object. A member call on a shared object that is not a browser one, which no script assigns, ends at one unresolved member function. A call to a JavaScript or browser global, such as `parseInt` or `fetch`, makes nothing. It reads `.js` files only. Reads a parse tree. | none |
| `go_basic@0.0.4` | starting point | Go functions, methods, structs and interfaces, each under its package's import path. Calls written `f(x)` inside one package, and `pkg.F(x)` through an import, to another package of the module or to an unresolved function outside it, as `go_calls`. It skips test files and `vendor`, and needs the module path in the settings as `values.go_module`. Reads a parse tree. | none |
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
  - go_basic@0.0.4
values:
  go_module: example.com/app
```

## Drupal core

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `drupal_basic@0.6.0` | deep | Configuration, modules, themes, services, routes, permissions, libraries, templates, hooks, entity types, fields, displays, forms, roles, block placements, migrations, configuration schema and plugins of any type, such as blocks, actions, field widgets and formatters, queue workers and REST resources. The services and entity types that PHP code names in calls such as `\Drupal::service('x')`, `$container->get('x')`, `\Drupal::entityQuery('x')`, an entity type manager's `getStorage('x')` or a static `load()` on a module's own entity class, the routes and paths a method or function links to, the method a call on a service reaches, the service a call on an injected service reaches, as `calls_service`, the route each page display of a view serves, as `route_from_view`, and the views plugins a view uses. Plugin types with their plugins, managers, derivers and alter hooks, an entity type's handler classes, link templates and the routes built from them, a constraint's validator, and the service that answers a custom route requirement. Events with their subscribers and dispatchers, the Twig filters and functions a module's extension provides and the templates that call them, the field storages that code and templates name, and the block, theme hook or field a suggestion template's name points to. Hooks from `Hook` attributes, and from procedural functions named by their file's name, such as `mymod_cron` in `mymod.module`, with a function only named like a hook kept apart as `named_like_hook`. The code that invokes a hook, and the `*.api.php` function that documents it. The roles that code checks, changes or names as text, through `hasRole`, `addRole`, `removeRole` or `in_array` on `getRoles()`, with the role as text or a class constant, the configuration objects that `\Drupal::config('x')`, a config factory and a config form read or edit, the queue workers whose queues it gets, and the forms a `form_<id>_alter` hook alters. The factory that builds a service, its autowired arguments, decorators and container parameters, the services that core's and contributed modules' `*.services.yml` files declare, local tasks, local actions and contextual links with their routes and classes, entity and confirm forms as forms, and the macro files templates import. The variables a theme hook declares, also in a loop over a constant list of names, the templates that read them and the code that passes them, also through a method that takes the hook as a parameter, the variables an include hands a template with its hash, a template's `{% set %}` names, the names a template reads from one that includes it with no hash, and the theme template that overrides a module's template of the same name. Each PHP attribute with the class, method, function, property or parameter it sits on, each route a route subscriber alters by name, a subscriber that picks routes at run time as a route alter marked `resolution: runtime`, and the themes `core.extension` installs. The module or theme that holds each route, service, library, class and template, the form class a `getForm(X::class)` builds, and the route a template's path reaches by its shape. | `php_basic`, `yaml_basic`, `twig_basic` |
| `drupal_js_basic@0.3.0` | add-on | Drupal JavaScript behaviors, the behaviors they attach and the calls written in them, the `drupalSettings` keys that PHP attaches and behaviors read, the libraries that PHP, templates and components attach, the library scripts and stylesheets, and the paths that script strings, template literals and `Drupal.url()` write, with the route a template literal's path reaches by its shape. A request whose URL is built at run time is a node marked `resolution: runtime`. | `js_basic`, `drupal_basic` |
| `drupal_more@0.1.2` | add-on | Base fields an entity class defines and the entity type a reference field targets, the PHP class or trait that reads or writes a field by name, a `has_handler` edge from an entity class to each handler class of the `Drupal` namespace its annotation names, `Job::create('type')` calls, and `->hasPermission('literal')` checks. | `drupal_basic`, `advancedqueue_basic` |

## Drupal contributed modules

Pin one of these beside `drupal_basic` when the site uses the module.

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `ai_basic@0.0.1` | add-on | The AI module's agent plugins and function call plugins, declared by attribute, each joined to its class. | `drupal_basic`, `php_basic` |
| `advancedqueue_basic@0.0.2` | add-on | The Advanced Queue module's job type plugins, by attribute or annotation, each joined to its class. | `drupal_basic`, `php_basic` |
| `config_pages_basic@0.0.1` | add-on | Each Config Pages type, from its config file, as a bundle of the entity type `config_pages`. | `drupal_basic` |
| `crop_basic@0.0.1` | add-on | Each Crop API crop type, from its config file, as a bundle of the entity type `crop`. | `drupal_basic` |
| `ctools_basic@0.0.2` | add-on | The Chaos Tools wizard routes, `_wizard` and `_entity_wizard`, with their wizard classes, the tempstore id a route names, the form wizard classes and the step forms each one names. | `drupal_basic` |
| `drupal_next@0.1.2` | add-on | The next module's sites, per-bundle settings and four plugin kinds, the site's preview and revalidate handlers in the Next.js app, Drupal endpoints with their HTTP methods from routing files and REST resources, where a route with no `methods:` line, or with `methods: []`, serves each method a call uses, the TypeScript calls to an endpoint, JSON:API resources and OAuth scopes. | `drupal_basic`, `php_basic`, `typescript`, `react`, `nextjs` |
| `drush_basic@0.1.1` | add-on | Drush commands in the custom modules, from the `Command` attribute or the `@command` tag, each joined to its method, its class and the service that registers that class. Each command's aliases, options and arguments, from the attribute or the docblock, the hook methods that name it, and the services a command class takes through Drush's `AutowireTrait`. | `drupal_basic`, `php_basic` |
| `eca_basic@0.0.2` | add-on | Each ECA model, from its config file, with the event, condition and action plugins it names, a custom module's ECA event and condition plugins joined to their classes, the events its event plugins react to, its entries and their successors, and the field storages, roles, bundles and entity types its configuration names. | `drupal_basic`, `php_basic` |
| `eck_basic@0.0.1` | add-on | Each Entity Construction Kit entity type and each of its bundles, from their config files, and the entity type a static `EckEntityType::load()` names. | `drupal_basic` |
| `migrate_plus_basic@0.0.2` | add-on | Each Migrate Plus migration kept as configuration, with the same edges as a migration in a module's `migrations` folder, and each migration group with the migrations in it. | `drupal_basic` |
| `paragraphs_basic@0.0.1` | add-on | Each paragraph type, as a bundle of the entity type `paragraph`, the entity type a static `load()` on `Paragraph` or `ParagraphsType` names, and the paragraph field storage a template reads as `paragraph.field_x`, or as `content.field_x` in a `paragraph--` template. | `drupal_basic` |
| `profile_basic@0.0.1` | add-on | Each Profile type, as a bundle of the entity type `profile`, and the entity type a static `load()` on `Profile` or `ProfileType` names. | `drupal_basic` |
| `salesforce_basic@0.0.3` | add-on | Salesforce mapping field plugins, each mapping with its Salesforce object and the bundle, entity type and fields it maps, the field storages its tokens name and the webform elements its webform submission tokens and `WebformElements` rows name, the Salesforce events that subscribers name, and the entity type a static `load()` on `MappedObject` or `SalesforceMapping` names. | `drupal_basic`, `php_basic`, `webform_basic` |
| `salesforce_eca_basic@0.0.1` | add-on | The ECA event plugins of the Salesforce ECA module, added to `eca_basic`'s table of event plugins, so a model that reacts to one links to the Salesforce event a subscriber subscribes to. No rules of its own. | `eca_basic`, `salesforce_basic` |
| `twig_tweak_basic@0.0.1` | add-on | The block plugins, menus, entity types, entity forms and field storages that Twig Tweak functions such as `drupal_block('x')` name in templates. | `drupal_basic` |
| `webform_basic@0.0.2` | add-on | Webform handler plugins declared by annotation, each joined to its class, each webform, from its config file, as a bundle of `webform_submission` with the handlers it runs and its elements, and the entity type a static `load()` on `Webform` or `WebformSubmission` names. | `drupal_basic`, `php_basic` |

## Laravel

| Rutter | Depth | What it maps | Depends on |
|---|---|---|---|
| `laravel_basic@0.0.6` | starting point | Routes with the prefixes and names of `Route::prefix()->name()->group()` groups, each joined to its controller method, its resource controller or the view it renders. Controllers, models, migrations, Blade views with their includes, extends and component tags, and configuration files with the text keys of the array each returns. The views and configuration keys that PHP code names in `view()` and `config()` calls, and that views name in `config()`. It reads the standard Laravel folders. Reads text, and a parse tree for the calls. | `php_basic` |

To map a Laravel application, run Periplus at the application's root. `periplus init` pins
`laravel_basic@0.0.6` when `composer.json` requires `laravel/framework`, and `php_basic` loads
with it. The default Laravel folders need no settings. To move the templates,
set `views_root` under `folders`; a template is named by its path below `views_root`. To move the
migrations, set `migration_files` under `folders`. A route joins its controller method by the edge
kind `route_handled_by`. Before 0.13.0 the folder key was `migrations` and the kind was
`handled_by`; a settings file or a rule that names the old ones needs the new names.

`laravel_basic` reads PHP in every folder, as `php_basic` does. Beside `drupal_basic`, which reads
only the custom modules and themes, the two values add up to every folder, Drupal core and
contributed code included. A project that pins both sets `source` under `folders`, as
[Settings and exit codes](settings-and-exit-codes.md#the-settings-file) shows.

## Exact pins and latest

A pin such as `drupal_basic@0.6.0` names one version. After `periplus upgrade` installs a new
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
  19  the edge kind calls is declared with different ends, groups, realizes, cause or description in php_basic/edges/edge_kinds.yaml, after mine/types/kinds.yaml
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
