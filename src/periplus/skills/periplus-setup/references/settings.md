# Every key of `.periplus/settings.yml`

`periplus init` writes the file with every key, each commented out but `periplus_version`, and a
comment on each. Paths are relative to the folder that holds `.periplus/`. Patterns are globs:
`*` stays inside one folder, `**` crosses folders. A settings file in the user configuration
folder, such as `~/.config/periplus/settings.yml`, is read too; `periplus status` names both.

## The keys

| Key | Set it when | Example |
|---|---|---|
| `periplus_version` | Always; `init` writes it. | `periplus_version: 0` |
| `packs` | Always: the rutters this project loads, each as `name@version`, or as `name@latest` to load the highest version in the first folder of the search path that holds the rutter: the project's `.periplus/packs`, then the user configuration folder, then the bundled rutters, then `pack_paths`. Prefer exact pins when several people map the project, since `latest` loads what each person has installed; `periplus fresh` names a rutter whose version differs from the map. A rutter's dependencies load with it, so pin only the one you want. | `packs: [drupal_next@0.1.4]` |
| `folders` | The code is not where a rutter's default says. `init` writes the folders it found elsewhere. | `folders: {custom_module: modules/custom}` |
| `values` | A rutter needs text it cannot find, such as Go's `go_module` or `typescript_alias_root`. The map stops at exit 26 and names the value. | `values: {typescript_alias_root: frontend/src}` |
| `exclude` | Files are not the project's code: generated output, vendored copies, build folders. | `exclude: ['web/sites/*/files/**']` |
| `re_include` | An `exclude`, the settings' or a rutter's, takes out a file that is the project's. It takes the file back. | `re_include: ['web/sites/default/files/custom/**']` |
| `first_party` | Only some folders are the project's own. `include` reads only files that match; `exclude` never reads files that match. | `first_party: {exclude: ['web/modules/custom/legacy/**']}` |
| `extensions` | The project keeps code in a file ending no rutter claims. It names the file type that reads that ending; `php` is the PHP rutter's type. | `extensions: {.phtml: php}` |
| `supporting` | Code such as tests or fixtures sits where no rutter expects it. It is mapped, marked `[supporting code]`, and folded in printed slices. | `supporting: ['qa/**']` |
| `supporting_from_packs` | Set it to `false` when the rutters' own supporting patterns, such as `**/tests/**`, are wrong for this project. | `supporting_from_packs: false` |
| `pack_paths` | Rutters live in a folder other than `.periplus/packs`, such as a shared folder of the team's rutters. | `pack_paths: [tools/rutters]` |
| `pattern_time_limit` | The map stopped at exit 36 on a slow pattern you cannot rewrite now. Seconds of processor time for one match, 60 when not set, `0` for no limit, at most 86400; a value outside that, `.inf` included, is ignored. | `pattern_time_limit: 120` |
| `accepted_unknowns` | A place decided at run time was read and accepted. The periplus-gaps skill says how to write an entry. | see the periplus-gaps skill |

`exclude` adds to what the rutters exclude: `php_basic` already leaves out `vendor` and
`node_modules`. A file ending that `drupal_basic` reads, such as `.module`, `.inc` or `.theme`,
needs no `extensions` entry.

## `typescript_alias_root`

It names the folder the `@/` alias points at, as a path from the project root. Read the
`paths` entry of the front end's `tsconfig.json` and join it to that file's folder. For
`"@/*": ["./src/*"]` in `frontend/tsconfig.json`, write:

```yaml
values:
  typescript_alias_root: frontend/src
```

When no `tsconfig.json` declares `@/`, no import uses the value. Set it to the folder that holds
the TypeScript source, the `rootDir` of the tsconfig when it names one, and tell the user the
value is a placeholder.

A wrong value still maps and exits 0. Each `@/` import then ends at a module that no file holds.
After the map, list them:

```
$ periplus find --type typescript.module --state referenced --no-edges
periplus find: 1 thing (1 not mapped or with no location), 0 matching edges
not main by type: typescript.module 1

typescript.module::frontend/components/ItemList  typescript.module  referenced  no location
```

Here the value was `frontend`, and the import `@/components/ItemList` became
`frontend/components/ItemList`. When the ids start with a folder that does not hold the code, fix
the value and map again. With `frontend/src` the same command prints `0 things`. An import of a
file outside the mapped folders shows here too; its id names a real path.

## Check what is in force

`periplus status` prints Effective settings: each key, its value and the file it came from, or
`not declared`. Under Rutter roots it lists each folder rutters load from, `pack_paths` among
them.

```
$ periplus status
```

prints, among other parts:

```
Effective settings:
  periplus_version       0  [project /path/to/project/.periplus/settings.yml]
  packs                  drupal_next@0.1.4  [project /path/to/project/.periplus/settings.yml]
  pack_paths             not declared
  folders                none declared
  extensions             none declared
  first_party            not declared
  exclude                .git/**  [project /path/to/project/.periplus/settings.yml]
  re_include             not declared
  supporting             not declared
  supporting_from_packs  not declared
  pattern_time_limit     not declared
  values                 typescript_alias_root = frontend/src  [project /path/to/project/.periplus/settings.yml]
  accepted_unknowns      not declared
```

## A second settings file

A project can hold two maps, such as one for a front end alone. Write a second settings file
beside the first, and name it with `--settings` and the map with `--output`:

```
periplus status --settings .periplus/front.settings.yml
periplus map --settings .periplus/front.settings.yml --output .periplus/front.map.json
periplus fresh --settings .periplus/front.settings.yml --map .periplus/front.map.json
```

The map commands read that map with `--map .periplus/front.map.json`. A settings file named with
`--settings` that does not exist stops the command with exit 3.
