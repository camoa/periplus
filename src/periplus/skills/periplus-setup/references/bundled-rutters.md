# Bundled rutters, and which load together

`periplus status` lists every rutter on disk under Candidates, with the version to pin. A pinned
rutter loads the rutters it depends on, so pin only the one you want. Depth: **deep** maps a
whole stack in detail, **start** maps the main things only, **add-on** is one module or one link
between stacks. [Bundled rutters](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutters.md)
says in full what each maps.

Each rutter's `pack.yaml` opens with a comment that says what it maps and what it does not map
yet. Read only that part, as `sed -n '1,/^pack:/p' PATH/pack.yaml`, never the whole file: some
run to thousands of lines of names. After the map, `periplus legend` says what each kind means.

## Languages and file types

| Rutter | Depth | Maps | Depends on |
|---|---|---|---|
| `php_basic` | deep | PHP classes, functions, methods, inheritance, properties, parameters and calls | none |
| `php_bad_code` | add-on | Opt-in marks on a PHP project's own code: deprecated PHP functions, constants and methods, and bad practice such as `eval()` and `@` | `php_basic` |
| `js_basic` | start | JavaScript scripts, named functions and their calls, in `.js` and `.mjs` files | none |
| `go_basic` | start | Go packages and imports, functions, methods, types, fields, embedding, method sets, constants, variables and calls; needs the value `go_module` | none |
| `go_bad_code` | add-on | Opt-in marks on a Go project's own code: deprecated standard-library packages, functions and types, the `sort` functions `slices` replaces, and bad practice such as `http.ListenAndServe()` with no timeouts, a discarded error and `panic()` in a library | `go_basic` |
| `python_basic` | start | Python modules, packages, classes, functions, methods, variables, imports, bases, decorators and calls | none |
| `python_bad_code` | add-on | Opt-in marks on a Python project's own code: deprecated and removed standard-library modules, functions and classes, soft-deprecated calls, and bad practice such as `eval()`, a bare `except:` and `pickle.loads()` | `python_basic` |
| `typescript` | start | TypeScript modules, imports and functions; needs the value `typescript_alias_root` | none |
| `js_typescript_basic` | add-on | Calls from a JavaScript script to a function of a TypeScript module it imports; `periplus init` never pins it | `js_basic`, `typescript` |
| `react` | start | React components and what renders them; a hook is a plain function | `typescript` |
| `nextjs` | start | Next.js App Router pages, layouts, route handlers, middleware, and the routes code fetches or links to | `react` |
| `yaml_basic`, `twig_basic` | – | Claim `.yml`, `.yaml` and `.twig` files for the rutters that depend on them | none |

## Drupal

| Rutter | Depth | Maps | Depends on |
|---|---|---|---|
| `drupal_basic` | deep | A Drupal site: configuration, modules, themes, services, routes, permission checks, hooks, plugins, templates, forms, entity types and more | `php_basic`, `yaml_basic`, `twig_basic` |
| `drupal_js_basic` | add-on | Drupal behaviors, `drupalSettings`, libraries and the paths scripts request | `js_basic`, `drupal_basic` |
| `drupal_more` | add-on | Base fields, reference targets, entity handlers and Advanced Queue jobs | `drupal_basic`, `advancedqueue_basic` |
| `drupal_bad_code` | add-on | Opt-in marks on the site's own code: deprecated core APIs, bad practice and old code | `drupal_basic`, `twig_basic` |
| `drupal_next` | add-on | A Next.js front end joined to Drupal: each front-end call to a Drupal endpoint, and the route that serves it | `drupal_basic`, `php_basic`, `typescript`, `react`, `nextjs` |

`drupal_bad_code` is opt-in: `periplus init` never pins it. Pin it beside `drupal_basic` only when
the user plans an upgrade or asks what is deprecated, bad practice or old code; it marks those
uses in the site's own code. The periplus-modernize skill plans the fixes.

`php_bad_code` is opt-in in the same way: pin it beside `php_basic`, or the framework rutter the
project uses, when the user plans a PHP upgrade or asks what is deprecated or bad practice. It
loads beside `drupal_bad_code`, so a Drupal site may pin both.

`python_bad_code` is opt-in in the same way: pin it beside `python_basic`, or the Django, Flask
or FastAPI rutter the project uses, when the user plans a Python upgrade or asks what is
deprecated, bad practice or old code.

`go_bad_code` is opt-in in the same way: pin it beside `go_basic`, or the net/http, Gin or Echo
rutter the project uses, when the user plans a Go upgrade or asks what is deprecated, bad practice
or old code.

Pin one of these beside `drupal_basic` when the site uses the contributed module or the tool:
`advancedqueue_basic`, `ai_basic`, `config_pages_basic`, `crop_basic`, `ctools_basic`,
`drush_basic`, `eca_basic`, `eck_basic`, `migrate_plus_basic`, `paragraphs_basic`,
`profile_basic`, `salesforce_basic`, `salesforce_eca_basic`, `twig_tweak_basic`,
`webform_basic`. Each lists the services, hooks and event names its module defines, so the
project's code reaches them as boundary nodes. A service, hook or event of a module that no
pinned rutter lists ends unresolved.

## Other frameworks

| Rutter | Depth | Maps | Depends on |
|---|---|---|---|
| `laravel_basic` | start | Laravel routes, controllers, models, middleware, migrations and tables, Blade views, configuration and translations | `php_basic` |
| `symfony_basic` | start | Symfony routes, controllers, services, event subscribers, console commands, Doctrine entities, permissions and Twig templates | `php_basic`, `yaml_basic`, `twig_basic` |
| `wordpress_basic` | start | A site's own plugins and themes: hooks and their callbacks, post types, taxonomies, shortcodes, REST routes and more; needs `wp_own_plugins` or `wp_own_themes` under `folders` | `php_basic` |
| `elementor_basic` | add-on | Elementor widgets, dynamic tags, controls, form actions and categories in a site's own plugins and themes, and the widgets saved templates use; pin beside `wordpress_basic` | `wordpress_basic`, `php_basic` |
| `django_basic` | start | Django URL patterns and their views, models and fields, admin, forms, signals, commands, settings and templates | `python_basic` |
| `wagtail_basic` | start | Wagtail page classes and the templates pages and blocks render | `django_basic` |
| `flask_basic` | start | Flask applications, blueprints, routes and their view functions, hooks, error handlers and templates | `python_basic` |
| `fastapi_basic` | start | FastAPI applications, routers, path operations, dependencies, models and templates | `python_basic` |
| `nethttp_basic` | start | Go `net/http` routes and their handlers, servers and middleware | `go_basic` |
| `gin_basic` | start | Gin engines, groups, routes and their handlers, and middleware | `go_basic` |
| `echo_basic` | start | Echo instances, groups, routes and their handlers, and middleware | `go_basic` |

## Which load together

For a common pair, pin one rutter. `periplus map` lists under Rutters every rutter that loaded:

| The project has | Pin | Rutters lists |
|---|---|---|
| a Drupal back end and a Next.js front end | `drupal_next` | `drupal_basic`, `drupal_next`, `nextjs`, `php_basic`, `react`, `twig_basic`, `typescript`, `yaml_basic` |
| a Drupal site with its own scripts | `drupal_js_basic` | `drupal_basic`, `drupal_js_basic`, `js_basic`, `php_basic`, `twig_basic`, `yaml_basic` |
| a Next.js app alone | `nextjs` | `nextjs`, `react`, `typescript` |

- Every bundled rutter loads in one project with all the others. So `laravel_basic` and
  `drupal_basic` load together, `drupal_next` joins a Next.js front end to a Drupal site in one
  map, and `go_basic` maps a Go module beside PHP or TypeScript code.
- A project that pins both `laravel_basic` and `drupal_basic` sets `source` under `folders`, or
  `php_basic` reads Drupal core and contributed code too: `laravel_basic` reads every folder,
  and the two values add up. List both stacks' PHP, as
  `source: [web/modules/custom/**, web/themes/custom/**, app/**, bootstrap/**, config/**, database/**, routes/**, packages/**]`.
  A Laravel application in a subfolder, such as `api`, lists `api/**` and moves `routes`,
  `views_root`, `config_files`, `migration_files`, `controllers` and `models` below `api`.
- `drupal_next` needs `typescript_alias_root` under `values`, the folder the front end's `@/`
  import alias points at, from the project root, as `frontend/src`; without it the map stops at
  exit 26. [settings](settings.md#typescript_alias_root) says how to spot a wrong value. Its front end is read where
  `typescript` and `nextjs` look; `periplus init` does not detect a front end in a subfolder,
  so pin `drupal_next` by hand.
- `drupal_next` joins a call whose Drupal path is written in it: `drupal.fetch('/path')` on a client the code makes with
  `new NextDrupal(...)`, whatever its name, or
  `fetch` of a template that starts with the Drupal base URL, from `process.env.NEXT_PUBLIC_DRUPAL_BASE_URL`
  or a variable the same file assigns from it. A call inside a named inner function is reached
  from the outer one when it calls it or hands it over, as `onClick={load}`. A plain
  `fetch('/api/...')` goes to the Next.js server, so it joins a Next.js route handler, never a
  Drupal route; the handler is `referenced` when no route file serves the path.

A rutter of the project's own, in `.periplus/packs`, can clash the same way. Run
`periplus validate NAME` on it, then `periplus map`.
