# The rutter folder and its manifest

A rutter is one folder named `<pack>@<version>`. It holds `pack.yaml`, the manifest, and rule
files: every other `.yaml` or `.yml` file in any subfolder, each with `node_types`, `edge_kinds`
and `rules`. A project keeps its own rutters in `.periplus/packs` and pins them in
`.periplus/settings.yml`. `periplus status` shows which rutters the project matched, and from
which folder; `periplus spec <pack>` prints each name a rule may use, with the rutter that
declares it.

Open `pack.yaml` with a comment that says what the rutter maps. In it, start a line `# Not mapped
yet:` or `# Missing results:` and list what no rule reads, up to an empty `#` line:
`periplus legend --missing` prints that part.

## Keys of `pack.yaml`

| Key | Holds |
|---|---|
| `pack`, `version` | the name and version, as in the folder name |
| `depends` | the rutters this one builds on, by name with no version, as `[yaml_basic]` |
| `folders` | named folders the rules read, as `pages: ./docs/**`; `/**` reaches the files below |
| `files.types` | each file type: `endings` or `names`, `reader` (`text`, `data` or `tree`), `format` for data, `path_values`, `sections`, `spans` |
| `files.exclude` | globs the rules never read |
| `files.supporting` | globs of supporting code, such as `['**/tests/**']`: mapped, and printed after the rest by the navigation commands |
| `files.extends` | the rutter whose file type this one adds grammar keys to |
| `values` | each settings value the rules name, with one sentence on what it holds |
| `tables` | name tables rules look names up in |
| `add_table_rows` | rows added to a table a rutter this one depends on owns |
| `boundary` | groups of names where the framework begins, each with a `type`, `ancestry` and `names`; `members` gives the types whose names stand inside a listed name, and `names_from` the node types whose found names are listed too |
| `detect` | the signals that make `periplus init` pin this rutter |
| `folder_candidates` | other places a project keeps a folder, for `init` |
| `optional_folders` | folders a project may lack |
| `grammar`, `identity` | for a tree file type: the pinned grammar and how its tree reads |

A path value computes a name from the file's path, as
`page: {pattern: '^(?<path>.+)\.rst$', template: '{path}'}`. Rules name it as `{page}`.

## Start a rutter that `init` finds

Start a rutter only for a stack no rutter covers. Give it a `detect` block, or `periplus init`
never pins it. A signal is a `path` to a file and an optional `contains`, a literal text the file
must hold. Write the narrowest evidence the stack leaves: a dependency it declares, or a file only
it has. A path may name a folder in braces, as `'{pages}/index.rst'`.

`folder_candidates` lists, for a folder, the other places a project keeps it. When the folder's own
value finds nothing, `init` writes the first candidate that exists under `folders` in the
settings.

<!-- example detect: .periplus/packs/rst_pages@0.1.0/pack.yaml -->
```yaml
pack: rst_pages
version: 0.1.0
depends: []
detect:
  any_of:
  - {path: conf.py, contains: sphinx}
  - {path: '{pages}/index.rst'}
folders:
  pages: ./docs/**
folder_candidates:
  pages: [source, manual]
files:
  types:
    rst:
      endings: [rst]
      reader: text
      path_values:
        page:
          pattern: '^(?<path>.+)\.rst$'
          template: '{path}'
```

<!-- example detect: .periplus/packs/rst_pages@0.1.0/rules/pages.yaml -->
```yaml
node_types:
- {name: rst.page, id_namespace: rst.page, description: a reStructuredText page}
rules:
- rule: page
  reads: file
  in: [pages]
  match: {file: '**', filetype: rst}
  id: {template: '{page}'}
  emits: [{node: {type: rst.page}}]
  confidence: declared
```

<!-- example detect: conf.py -->
```python
extensions = ["sphinx.ext.autodoc"]
```

<!-- example detect: source/index.rst -->
```rst
Welcome
=======
```

In a project with no settings, `periplus init` prints, among its lines:

```text
  detected  rst_pages@0.1.0 via conf.py
  folder    pages = source, written to the settings; the default ./docs/** does not exist
```

It pins `rst_pages@0.1.0`, beside `python_basic@0.1.3`, which `conf.py` also matches, and writes
`pages: source` under `folders`. Then `periplus validate
rst_pages` reports no problem, and `periplus map` writes the node `rst.page::source/index`. In a
project that already has settings, add the pin to `packs` by hand.

A folder that `init` finds nowhere is printed as `unplaced`, unless `optional_folders` lists it;
`periplus map` reads an optional folder that is not there as empty. A folder that a detector,
candidate or optional entry names, and no `folders` entry declares, is refused with exit 18.

## Make a custom rutter that extends a bundled one

A custom rutter is a project's own rutter, in its `.periplus/packs`. It ships with the project and
needs no change to Periplus.

1. Pick the bundled rutter to extend; `periplus spec <pack>` prints what it declares.
2. Write `pack.yaml` with `depends: [<bundled rutter>]`. The custom rutter may then use the bundled
   rutter's file types, folders and node types.
3. Write its rules in rule files.
4. Pin both rutters in `.periplus/settings.yml`.

The example extends `yaml_basic`, which claims the YAML file endings, to map a service file:

<!-- example custom-rutter: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - yaml_basic@0.1.0
  - app_config@0.1.0
```

<!-- example custom-rutter: config/services.yml -->
```yaml
name: billing
image: billing:1.4
stack: shop
```

<!-- example custom-rutter: .periplus/packs/app_config@0.1.0/pack.yaml -->
```yaml
pack: app_config
version: 0.1.0
depends: [yaml_basic]
folders:
  app_config: ./config
```

<!-- example custom-rutter: .periplus/packs/app_config@0.1.0/rules/services.yaml -->
```yaml
node_types:
- name: app.service
  id_namespace: app.service
edge_kinds:
- kind: part_of
  from: app.service
  to: app.service
  cause: none
rules:
- rule: service
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml}
  id: {from: file_stem}
  emits:
  - node: {type: app.service}
  - attribute: {name: image, from: {key: image}}
  confidence: declared
- rule: service_in_stack
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml}
  id: {from: file_stem}
  emits: [{edge: {kind: part_of, from: this_node, to: {from: {key: stack}}}}]
  confidence: declared
```

`periplus validate app_config` reports no problem, and the node's provenance names `app_config`.

### Reuse the dependency's file types and folders

Read this before a custom rutter's `pack.yaml` gets `files` or `folders`.

**File types.** For an ending a dependency already reads, declare no file type. Name the
dependency's type in `match.filetype`. The name differs per rutter.
`periplus spec <pack> --summary` lists each type the rutter and its dependencies declare, under
"Names a rule may use", with its endings, its reader and the rutter that declares it:

```
$ periplus spec drupal_basic --summary
...
Names a rule may use:
  ...
  file type   drupal_yml_text  yml  text  from drupal_basic
  ...
  file type   yml  yml  data  from drupal_basic
```

So a data rule over a module's YAML file names `filetype: yml`, and a text rule names
`filetype: drupal_yml_text`. `php_basic` reads `.php` as text in the type `php_text`.
`yaml_basic` lists `files.extensions: [yml, yaml]`; a rule names `filetype: yaml`. A second type
for a claimed ending is refused with exit 19, and the message ends with the name to use, as
[refusals](refusals.md) shows.

**Folders.** Reuse a dependency's folder when it holds the files. A folder reads only the files
directly in it; `/**` reaches the files below. `drupal_basic`'s `custom_module` is
`./web/modules/custom`, so a rule `in: [custom_module]` with `file: '*.badges'` fired 0 times on
`web/modules/custom/shop/shop.badges.yml`. Its `module_root`, `{custom_module}/**`, reaches every
module, and the same rule fired twice. Declare a folder of your own only when no dependency
folder holds the files, and build it on one, so it moves when the project's settings move it:

```yaml
folders:
  badge_files: "{custom_module}/**"
```

With `folders: {custom_module: mods}` in the settings, the rule reads `mods/shop/shop.badges.yml`.
A path written out, as `./web/modules/custom/shop`, does not move.

## When two rutters give one folder a value

A rutter that names a folder of a rutter it depends on replaces that value. Two rutters that each
give a folder a value, where neither depends on the other, add their values up when both depend on
a rutter that gives the folder a value. Over `base` with `source: ./**`, `shop` with
`source: ./shop/**` and `blog` with `source: ./blog/**` read both folders, and not the rest. A
rutter that depends on both replaces the sum, and a `folders` entry in the settings replaces every
rutter's. The map report lists each sum under `added_folders`, with each rutter's value and the
value used. With no rutter below both, `periplus map` stops with exit 18.

## Settings a rule reads

A rule may name a settings value as `{name}`. Declare it in the manifest's `values`, each with one
sentence, as `values: {module: The module path that go.mod names.}`. `periplus map` refuses, with
exit 26, a project whose settings do not give a declared value. A settings value that is not text,
as `8` or `true`, is refused with exit 4: write it in quotes.

## Tables

A table in `pack.yaml` maps names to names, as `tables: {sorts: {red: shop.paint}}`. Rules read it
with `in_table` in `where` or as a follow step. A rutter that depends on the owner adds rows with
`add_table_rows`, in place of copying the owner's rule; the owner's rules read them with no change.
`periplus validate` reports rows that two pinned rutters add in conflict.

## List what the framework defines

A rutter never reads the framework's files, or a third-party module's, when the map runs. What
the project's code uses of them, such as services, hooks and events, is written in the rutter.
Read it once from the framework's source. A `boundary` group lists each name, a table holds each
fact a join needs, and each edge to such a name carries `on_miss: unresolved`. A listed name is a
boundary node; any other name no file declares is unresolved, so a missing entry shows.

To list a library whole, list its name and give the group `members: [{type: <type>, separator:
<text>}]`: `lib:name` is then a boundary node wherever `lib` is listed. To list the libraries the
project's own dependency file names, read that file with a rule into an internal type and name the
type under `names_from`. A library that nothing names stays unresolved.

<!-- example framework-list: .periplus/packs/shopkit@0.1.0/pack.yaml -->
```yaml
pack: shopkit
version: 0.1.0
depends: [yaml_basic]
folders:
  app_config: ./config
tables:
  framework_service_class:
    mailer: Shop\Mail\Mailer
boundary:
  framework_services:
    type: shop.service
    ancestry: [uses_service]
    names:
      mailer: ~
```

<!-- example framework-list: .periplus/packs/shopkit@0.1.0/rules/services.yaml -->
```yaml
node_types:
- {name: shop.service, id_namespace: shop.service}
- {name: shop.class, id_namespace: shop.class}
edge_kinds:
- {kind: uses_service, from: shop.service, to: shop.service, cause: from}
- {kind: uses_class, from: shop.service, to: shop.class, cause: from}
rules:
- rule: service
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml, each: 'services.*'}
  id: {from: key}
  emits: [{node: {type: shop.service}}]
  confidence: declared
- rule: service_uses
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml, each: 'services.*'}
  id: {from: key}
  emits: [{edge: {kind: uses_service, from: this_node, to: {from: [{each: 'uses.*'}], template: '{key}', on_miss: unresolved}}}]
  confidence: declared
- rule: uses_framework_class
  reads: map
  match:
    node_type: shop.service
    follow:
    - {edge: uses_service}
    - {id_matches: '^shop\.service::(?<svc>.+)$'}
    - {in_table: {table: framework_service_class, capture: svc, value: cls}}
  emits: [{edge: {kind: uses_class, from: this_node, to: {template: '{cls}', types: [shop.class], on_miss: unresolved}}}]
  confidence: inferred
```

<!-- example framework-list: config/services.yml -->
```yaml
services:
  billing:
    uses: [mailer, cache.redis]
```

Pinned beside `yaml_basic@0.1.0`, `periplus validate shopkit` reports no problem. The map holds
`shop.service::mailer` in state `boundary` and `shop.service::cache.redis` unresolved, and
`billing` gets `uses_class` to `Shop\Mail\Mailer`, unresolved, since the class is outside the map.
A third-party module's names belong in that module's rutter, which adds rows to the framework
rutter's tables with `add_table_rows`, as `webform_basic` does for `drupal_basic`.
