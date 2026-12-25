# Slice options and set commands

A slice is a map file. `periplus slice --out FILE` writes one; `extract`, `join`, `common` and
`minus` write one too. Every command reads one with `--map FILE`. find-a-feature.md beside this
file says how to plan a slice. The replies below come from a small project with a Drupal back end
and a Next.js front end.

## Where a slice starts

- **Words**: `periplus slice invoice` searches the words as `find` does, at most 12 starts.
- **Ids**: `--from ID ...` starts from those ids alone and searches no words; `-` reads them from
  standard input.
- **A folder**: `--path PREFIX` without words starts from every thing whose first file starts
  with PREFIX. With words, it keeps only the starts in that folder. Use it when a feature is a
  folder.
- **One type**: `--type T` keeps the starts of type T. With a container start, such as a module,
  it keeps the members of that type.

```
$ periplus slice shop --type drupal.route --depth 0 --ids
drupal.module::shop
drupal.route::shop.orders
drupal.route::shop.order
3 ids
```

`--depth 0` keeps the starts and their members. Then walk from them:
`periplus slice shop --type drupal.route --direction off --depth all --out .periplus/routes.map.json`.

## How far it walks

`--direction off|by|both` (default both), `--depth N` (default 2), `--kind K`, `--touch`,
`--hub N` and `--through ID` work as in walks.md beside this file.

## Tests and other supporting code: `--support`

A rutter or the settings name supporting code, such as `**/tests/**`. A printed slice folds it
into one line per piece:

```
+1 in supporting code (**/tests/**): show with --support, or with the in-full commands at the end
```

When: the user asks which tests touch a feature, or a start sits in a test. `--support` prints
those things and lets a start come from them. A file written with `--out` holds what the walk
reached in supporting code either way; `--support` adds starts from it too. `periplus files`
on the slice's ids shows how much there is.

## Combine slices

- `periplus join A B --out C`: every thing in any of the maps. Use it to build one set from
  partial slices.
- `periplus common A B --out C`: what every map holds. Use it for what two features share.
- `periplus minus A B --out C`: what A holds and no other map does. Use it to take out a rim or
  another feature.
- `periplus extract - --out C`: the things the ids name, and the edges among them.

Without `--out`, the set commands count the result; `--ids` lists its ids.

```
$ periplus common .periplus/routes.map.json .periplus/orders.map.json
periplus common
inputs: .periplus/orders.map.json (5 things, 5 edges), .periplus/routes.map.json (14 things, 24 edges)
result: 5 things, 5 edges
by type: php.method 2, drupal.route 1, drupal.service 1, php.class 1
by state: mapped 5
edges by kind: calls 1, calls_service 1, contains 1, handled_by 1, service_class 1
```

Each set command takes two maps or more, of one map version. Never give `--out` the path of a
map it reads.

## Where to save a map file

Save every map file under `.periplus/`, beside `map.json`. `periplus fresh` reads no file there.
Never save one in `.periplus/map/`: that folder belongs to Periplus, and an `--out` there exits 27.
A map file saved elsewhere in the project counts as a file added when a rule's file pattern
matches it, as in this project, whose TypeScript rutter reads `*.json`:

```
$ periplus slice ItemsController --out items.map.json
$ periplus fresh
periplus fresh
map: /path/to/project/.periplus/map.json
stale: 1 file added; settings same; rutters same; tool same
files added:
  items.map.json
run periplus map to rebuild
```

It exits 34. Written as `--out .periplus/items.map.json`, the same slice leaves `fresh` at exit 0.
