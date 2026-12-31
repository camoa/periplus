# Settings and exit codes

This page lists every key of `.periplus/settings.yml`, with when to set it, and every exit code a
Periplus command can end with, with what to do. The commands that read the map have their own
detail in [Navigating the map](navigation.md#exit-codes).

## The settings file

`periplus init` writes `.periplus/settings.yml`. It holds every key, each commented out except
`periplus_version`, with a comment on each. Commit the file: the map is built from it. Paths are
relative to the folder that holds `.periplus/`. Patterns are globs: `*` stays inside one folder,
`**` crosses folders. A settings file in the user configuration folder, such as
`~/.config/periplus/settings.yml`, is read too; `periplus status` names both.

| Key | Set it when | Example |
|---|---|---|
| `periplus_version` | Always. `init` writes it. | `periplus_version: 0` |
| `packs` | Always: the rutters this project loads, each as `name@version`, or as `name@latest` to load the highest version in the first folder of the search path that holds the rutter. A rutter's dependencies load with it, so pin only the one you want. [Bundled rutters](rutters.md) lists them, and [Exact pins and latest](rutters.md#exact-pins-and-latest) says when to use each form. | `packs: [drupal_basic@0.6.2]` |
| `folders` | The code is not where a rutter's default says. `init` writes the folders it found elsewhere. | `folders: {config: config/default}` |
| `values` | A rutter needs a text value it cannot find, such as Go's `go_module` or `typescript_alias_root`. Without it, the map stops at exit 26 and names the value. | `values: {go_module: example.com/app}` |
| `exclude` | Files are not the project's code: generated output, vendored copies, build folders. It adds to what the rutters exclude. | `exclude: ['web/sites/*/files/**']` |
| `re_include` | An `exclude`, the settings' own or a rutter's, takes out a file that is the project's. This takes the file back. | `re_include: ['web/sites/default/files/custom/**']` |
| `first_party` | Only some folders are the project's own. `include` reads only the files that match. `exclude` never reads the files that match. | `first_party: {exclude: ['web/modules/custom/legacy/**']}` |
| `extensions` | The project keeps code in a file ending that no rutter claims. It names the file type that reads that ending; `php` is the PHP rutter's type. | `extensions: {.phtml: php}` |
| `supporting` | Tests or fixtures sit where no rutter expects them. They are mapped, marked `[supporting code]`, and folded in a printed slice. | `supporting: ['qa/**']` |
| `supporting_from_packs` | The rutters' own supporting patterns, such as `**/tests/**`, are wrong for this project. Set it to `false` to drop them. | `supporting_from_packs: false` |
| `pack_paths` | Rutters live in a folder other than `.periplus/packs`, such as a shared folder of the team's rutters or the repository's example rutters. | `pack_paths: [tools/rutters]` |
| `pattern_time_limit` | The map stopped at exit 36 on a slow pattern that you cannot rewrite now. It is the seconds of processor time one match may run on one file: 60 when not set, `0` for no limit, at most 86400. A value outside that, `.inf` included, is ignored and 60 applies. | `pattern_time_limit: 120` |
| `accepted_unknowns` | A place that the code decides at run time was read and accepted as a gap the map keeps. Each entry holds `id`, `rule`, `reason`, `accepted_by` and `accepted_on`. [Judging a map](mapping-quality.md) says how such a place is marked. | see below |

`php_basic` already excludes `vendor` and `node_modules`. A file ending that `drupal_basic`
reads, such as `.module`, `.inc` or `.theme`, needs no `extensions` entry.

A project that pins both `laravel_basic` and `drupal_basic` sets `source` under `folders`.
`drupal_basic` reads the custom modules and themes, `laravel_basic` reads every folder, and the
two values add up to every folder. Without the setting, `php_basic` also reads Drupal core and
contributed code. List both stacks' PHP:

```yaml
folders:
  source: [web/modules/custom/**, web/themes/custom/**, app/**, bootstrap/**, config/**, database/**, routes/**, packages/**]
```

A Laravel application in a subfolder, such as `api`, puts `api/**` in that list. It also sets
`routes: api/routes`, `views_root: api/resources/views`, `config_files: api/config`,
`migration_files: api/database/migrations`, `controllers: api/app/Http/Controllers/**` and
`models: api/app/Models/**`.

`typescript_alias_root` names the folder the `@/` import alias points at, as a path from the
project root. `typescript` reads every other alias from `tsconfig.json` itself. For `"@/*": ["./src/*"]` in `frontend/tsconfig.json`, it is `frontend/src`. A wrong
value still maps and exits 0, and each `@/` import ends at a `referenced` module whose id starts
with the wrong folder. List them after the map:

```
$ periplus find --type typescript.module --state referenced --no-edges
periplus find: 1 thing (1 not mapped or with no location), 0 matching edges
not main by type: typescript.module 1

typescript.module::frontend/components/ItemList  typescript.module  referenced  no location
```

That map was built with `frontend`; with `frontend/src` the command prints `no matches`.

An `accepted_unknowns` entry:

```yaml
accepted_unknowns:
  - id: dynamic-plugin-id
    rule: drupal.plugin_annotation
    reason: the plugin id is assembled from a config value at run time
    accepted_by: your.name
    accepted_on: 2026-01-01
```

### A map in sheets

A map with two or more units is written as a cover at `.periplus/map.json` and one sheet per unit
under `.periplus/map/`. The units are the parts the rutters list, such as Drupal modules and
themes, WordPress plugins and themes, Go packages and Python packages. Files outside every unit
are one sheet per folder, holding that folder's own files, and nodes with no location one more.
A unit inside another unit has its own sheet. An edge is stored in the sheet of its from-node.
There is no size limit and no setting: a map with fewer than two units is one file. Every command
reads a cover and its sheets as the one map they hold, and prints what it prints for the same map
in one file. Each map file holds one node or one edge per line, with no indentation, so a diff
shows one line per change. `map --output`, `slice --out`, `extract`, `join`, `common` and `minus`
always write one file.

Commit `.periplus/map/` with `.periplus/map.json`. The folder belongs to Periplus: `periplus map`
may overwrite any file in it and deletes each `.json` file in it the new map does not use, and `--output` or `--out` into it stops with exit 27. A changed or
missing sheet stops every command with exit 30 and `run periplus map`. After a write cut short or
a damaged `.periplus/map.json`, the next `periplus map` writes the map again.

To copy or compare a whole map, print it as one file with `periplus single`. Never copy
`.periplus/map.json` or the `.periplus/map/` folder by hand. For example, before a change run
`periplus single --out before.map.json`, map again, then run
`periplus diff before.map.json .periplus/map.json`.

Once a map is split, every reader needs Periplus 0.16.0 or later. Older versions refuse a split
map with exit 30.

### Check what is in force

`periplus status` prints Effective settings: each key, its value and the file it came from, or
`not declared`. Under Rutter roots it lists each folder that rutters
load from, `pack_paths` among them, and under Candidates every rutter on disk with the version to
pin.

### A second settings file

A project can hold two maps, such as one for a front end alone. Write a second settings file
beside the first. Name it with `--settings` and name the map it builds with `--output`:

```
periplus status --settings .periplus/front.settings.yml
periplus map --settings .periplus/front.settings.yml --output .periplus/front.map.json
periplus fresh --settings .periplus/front.settings.yml --map .periplus/front.map.json
```

The commands that read the map then take `--map .periplus/front.map.json`. A file named with
`--settings` that does not exist stops the command with exit 3:

```
$ periplus status --settings .periplus/front.settings.yml
...
Problems:
  error 3: the settings file named on the command line is not there: .periplus/front.settings.yml
       path: .periplus/front.settings.yml
```

## Grammars

A rutter that reads files as a tree pins a grammar, and Periplus installs a missing one from PyPI,
as [Writing a rutter](rutter-author-guide.md#how-a-grammar-is-installed) says. `periplus status`
lists each grammar the pinned rutters need under Grammars, with where it is or `missing`. Three
environment variables change the install:

| Variable | What it does |
|---|---|
| `PERIPLUS_GRAMMAR_DIR` | The folder Periplus installs grammars into and reads them from. Without it, `grammars` in the user cache folder. |
| `PERIPLUS_GRAMMAR_INDEX` | The index a grammar is installed from. Without it, `https://pypi.org/pypi`. The index must answer `<index>/<distribution>/<version>/json` as PyPI's JSON API does. |
| `PERIPLUS_NO_INSTALL` | Set to anything but `0`, `map`, `validate`, `init`, `update` and `upgrade` install no grammar. |

`--no-install` on `map`, `validate` and `update` does what `PERIPLUS_NO_INSTALL` does, for one
run. `periplus grammars install` always installs. A missing grammar then stops `map` and
`validate` with exit 28, and the message names `periplus grammars install`. An install that
fails ends `init`, `update` and `grammars install` with exit 28 too, after the pins are written.

`update` installs a grammar only when it moves a pin. It then loads each rutter in the project's
`.periplus/packs` as `validate` does and prints `checked <pin>: loads`, or each problem. A problem
there ends `update` with the lowest problem code, after the pins are written. A pinned rutter
folder there with no `pack.yaml` is exit 11.

On a machine with no access to PyPI, give it the grammars another way:

- Install each grammar at its pinned version into the Python environment Periplus runs in, as
  `pip install tree-sitter-php==0.24.1`. Under `uv tool`, run
  `uv tool install periplus-map --with tree-sitter-php==0.24.1`; each `--with` list replaces the
  last one, so name every grammar the projects need.
- Set `PERIPLUS_GRAMMAR_INDEX` to a mirror of PyPI the machine can reach.
- Copy the grammar folder from a machine of the same platform that has it, into
  `PERIPLUS_GRAMMAR_DIR`.

## Run Periplus without the command on the path

`python -m periplus` runs the same commands as `periplus`, with the Python that has Periplus
installed. Use it when the `periplus` command is not on the path, as in some CI jobs:

```
python -m periplus map
python -m periplus types
```

## Exit codes

A command that finishes exits 0. `init`, `status`, `spec`, `validate`, `update`, `map` and
`upgrade` end their report with a Problems section when they cannot finish. Every command prints
a problem as one line, `error CODE: message`, where CODE is a number of the table below. The
command exits with the lowest code among the rows, except `validate`, which exits
16 when any file breaks a schema. A `map` that stops writes no map and leaves an old one as it
was. Fix what the message names, then run the command again.

| Code | What happened | What to do |
|---|---|---|
| 0 | The command finished. An empty result is still 0. | Nothing. |
| 1 | Periplus failed inside, with a Python traceback. | Report it, with the traceback, as [Contributing](../CONTRIBUTING.md) says. |
| 2 | A bad option, or options that do not go together. | `periplus COMMAND --help` lists the options. [Navigating the map](navigation.md#exit-codes) lists the pairs the read commands refuse. |
| 3 | A settings file named with `--settings` is not there. | Fix the path. |
| 4 | The settings file cannot be read, such as a key written twice. | Open the file the message names; write each key once. |
| 5 | A pin names no rutter folder on the search path. This is the usual state after `periplus upgrade`: the pins still name the old versions. A misspelled pin does the same. A `name@latest` pin exits 5 when no version of that rutter is installed. | Run `periplus update`, which moves each pin to the installed version. For a misspelled pin, take the name and version from `periplus status`, under Candidates. For a `name@latest` pin, `update` does nothing: install the rutter, or fix the name. |
| 6 | A pinned rutter is found in two places, such as a copy of a bundled rutter in `.periplus/packs` with the same name and version. | Remove the copy, or give it another version and pin that. |
| 9 | A Python package that Periplus needs is not installed. | Install the package the message names. |
| 10 | `init` found a settings file, or a file where its folders belong. | Read the file and go on from it. `init` overwrites nothing. |
| 11 | A rutter's `pack.yaml` cannot be read, or a pinned rutter folder has none. | Fix or add the file the message names. |
| 12 | A rutter's `depends` names a rutter that is not on the search path. | Install or copy that rutter, or fix the name. |
| 13 | A rutter's `depends` names a rutter found in two folders, such as a copy of a bundled rutter in `.periplus/packs`. | Remove one of the two. |
| 14 | Rutters depend on each other in a circle. | Remove one `depends` entry. |
| 15 | `periplus spec NAME` or `validate NAME` names a rutter that is not on the search path. | Fix the name. The message lists the rutters there. |
| 16 | A rutter file breaks the schema. | `periplus validate NAME` names the file, the place and the key. |
| 17 | `periplus map`: no rutter is pinned, or the map built fails its own schema, which is a fault in Periplus. A set command: a map it reads fails the schema. Nothing is written. | Pin a rutter under `packs`. For a map that fails its schema, run `periplus check-map` and report it. |
| 18 | A folder value cannot be used: it is unknown, it leaves the project root, as `../elsewhere`, or two loaded rutters give one folder different values. A folder name under `folders` that no loaded rutter declares stops the map too. | Fix the value under `folders`. For an unknown name, pick one of the names the message lists. When two rutters disagree, the message names both. |
| 19 | A rutter's rule file cannot be read, or two loaded rutters disagree: one edge kind declared with other ends, or a rutter's text name that is also a settings value. | In a bundled pair, pin one of the two: [Which rutters load together](rutters.md#which-rutters-load-together). In your own rutter, fix the file the message names. |
| 20 | A source file or folder cannot be read: its permissions, bytes that are not UTF-8, or a data file that does not parse. | Fix the file, or exclude it. |
| 21 | Rules give one id two types that are not on one `parent` chain. | Fix the rutter, as [Writing a rutter](rutter-author-guide.md) says. |
| 22 | An edge's end has a type its kind does not allow there, or an end no rule found has an id whose namespace no type its edges claim there has. | Fix the rule or the kind's `from` and `to`. |
| 23 | A rule names a node type that its rutter and the rutters it depends on do not declare. | Declare the type, or add the rutter that declares it to `depends`. |
| 24 | A rule names an edge kind that its rutter and the rutters it depends on do not declare. | Declare the kind, or add the rutter that declares it to `depends`. |
| 25 | Two rules of one rutter have one name. | Rename one. |
| 26 | A rule cannot run. Most often a rutter needs a settings value the project does not give; the message names it. | Add that value under `values`. Otherwise fix the rule the message names. |
| 27 | The map or another file cannot be written to the path, or `--output` or `--out` names the map being read or a path under `.periplus/map/`. | Fix the folder's permissions, or give `--output` or `--out` another path. |
| 28 | A rutter pins a parser or grammar version other than the one installed, or one that is missing, or Periplus could not install the grammar: PyPI could not be read, it holds no wheel for this machine, or the wheel's SHA-256 is not the one it lists. The message names the rutter, the package and both versions, or why the install failed. | Run `periplus grammars install`. With no access to PyPI, see [Grammars](#grammars). |
| 29 | A read command found no map. | Run `periplus map`, or fix `--map`. |
| 30 | The file is not a map, the descriptions file is not valid, or a sheet of a map in sheets is missing, changed or not listed by its cover. | Run `periplus check-map`; build the map again. |
| 31 | An id names no node, or a short name fits more than one. | Use the full id from `periplus find`. |
| 32 | `slice --out` holds more things than `--limit` allows. | Narrow the slice, or raise `--limit`. |
| 33 | No pinned rutter found a file. The section Rutters that selected no file names each folder it looked in. | Set the right folders under `folders`. |
| 34 | `periplus fresh` found the map stale, or could not tell. | Run `periplus map`. |
| 35 | `periplus upgrade` failed: it cannot read PyPI, cannot tell how Periplus was installed, the upgrade did not change the version, or the new Periplus could not refresh the installed skills or install the project's grammars. | Read the message. `periplus upgrade --check` prints the installed version and the newest, and changes nothing. |
| 36 | One match of one rutter pattern ran past `pattern_time_limit` seconds of processor time on one file. The message names the rutter, the rule, the pattern and the file. | Rewrite the pattern, as [Text spans](rutter-author-guide-text.md#patterns-that-cannot-run-away) shows, or raise `pattern_time_limit`. |
| 141 | Standard output closed before the report was written, as when the output is piped into `head`. | Nothing. |

A pin of a version that is not installed ends `periplus map` with:

```
Problems:
  error 5: no rutter directory is named 'laravel_basic@0.0.5' on the rutter search path
```

A `name@latest` pin of a rutter that is not installed ends it with:

```
Problems:
  error 5: no version of 'nope' is installed on the rutter search path
```

A rule a rutter cannot run as written ends it with exit 26, and the message names the cause. A
template end that writes a whole id under a namespace the end does not allow:

```
Problems:
  error 26: chain/rules/chain.yaml: the rule tows_boat cannot be executed: the template at the to end of tows names the id namespace chain.crew, which no type the end allows has
```

Two `within` conditions that each name only types a holder rule fires on, with none in common:

```
Problems:
  error 26: own/rules/own.yaml: the rule inner_in_method cannot be executed: the within conditions name only holder types, function_definition and class_definition, with none in common, and the climb from a match stops at its nearest holder, so no match passes both
```

A `name_matches` pattern alone beside a `name_child` path:

```
Problems:
  error 26: own/rules/own.yaml: the rule returns cannot be executed: a name_matches condition written as a pattern alone tests a name_child of one field or node type, and this name_child is a path; write it as {child, pattern}
```

An end that lists types with no shared parent type and does not say what a name no rule finds is:

```
Problems:
  error 26: crates/rules/crates.yaml: the rule holds cannot be executed: the to end of holds lists crates.cup and crates.bag, which share no parent type with an id namespace, so an end no rule finds has no type: name it with on_miss_type
```

A data rule's edge that starts at a key of the document and not at the rule's own node:

```
Problems:
  error 26: cook/rules/recipes.yaml: the rule recipe_needs cannot be executed: an edge of a data rule joins this_node to one other end
```

A `match.each` that walks through a node type the grammar lacks:

```
Problems:
  error 26: probe/rules/probe.yaml: the rule names cannot be executed: match.each.through names basket, no node type of the php grammar
```

An imports entry whose bind tests a fact the entry does not declare:

```
Problems:
  error 26: the bind of the imports entry for namespace_use_declaration in probe/rules/probe.yaml names the fact kind under keep_when_field_matches, which its facts do not declare
```

A reference rule's template end that lacks a value lists a skipped row, not a problem: "this
code is in no type the map holds, so an edge has nothing to start at" when it names `enclosing_type` and the match has none, else "the
code does not say the var of `$x->m`, so the map has no edge", with the missing names and the text.

Two rutters that cannot load together end it. Here a rutter of the project's own, `mine`, declares
the edge kind `calls` that `php_basic` also declares, with other ends. Rows of exit 22 for each
`php_basic` rule that makes `calls` follow, and the map exits 19, the lowest:

```
Problems:
  error 19: the edge kind calls is declared with different ends, groups, realizes, cause or description in php_basic/edges/edge_kinds.yaml, after mine/types/kinds.yaml
  ...
```
