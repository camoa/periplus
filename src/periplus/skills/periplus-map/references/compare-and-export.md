# Compare two maps, and draw a map

The replies below come from a small project with a Drupal back end and a Next.js front end.

## What changed between two maps: `periplus diff OLD NEW`

When: the user asks what a change did to how things connect, between two commits, two branches
or two releases. Build the second map to another path with `periplus map --output FILE`, or save
the committed map of the other commit as one file: in a `git worktree` of that commit, run
`periplus single --out FILE`. Both maps must be of one map version.
`diff` compares things and edges by id, and lists each change.

```
$ periplus diff .periplus/map.json .periplus/after.json
periplus diff
old: .periplus/map.json (43 things, 66 edges)
new: .periplus/after.json (46 things, 71 edges)
header: same
things: 3 added, 0 removed, 3 changed
  added by type: php.call_site 1, php.method 1, php.parameter 1
  changed by type: php.call_site 1, php.method 1, php.parameter 1
edges: 5 added, 0 removed, 5 changed
  added by kind: call_site_in 1, calls 1, contains 1, has_call_site 1, has_parameter 1
  changed by kind: call_site_in 1, calls 1, contains 1, has_call_site 1, has_parameter 1
things added:
  php.call_site::Drupal\\shop\\Service\\InvoiceMailer::send::$this->log  php.call_site
  php.method::Drupal\\shop\\Service\\InvoiceMailer::log  php.method
  php.parameter::Drupal\\shop\\Service\\InvoiceMailer::log::$order  php.parameter
```

Rows cut. A change in brackets, such as `(locations)`, names the fields that changed: here code
moved down a few lines. `--limit N` sets the rows of each list; `--limit 0` shows all.

- `--ids` prints the ids of the things added, removed and changed, for another command.
  `--change added`, `removed` or `changed` keeps one kind of change; it needs `--ids`.
- `--by-rule` lists each change under the rule that made it, as `PACK/RULE`. Use it when the two
  maps differ in their rutters, not in the code: it shows what each rule added or lost.

```
$ periplus diff .periplus/map.json .periplus/after.json --ids --change added
php.call_site::Drupal\shop\Service\InvoiceMailer::send::$this->log
php.method::Drupal\shop\Service\InvoiceMailer::log
php.parameter::Drupal\shop\Service\InvoiceMailer::log::$order
3 ids
```

Pipe those ids into `periplus affected - --depth all` to see what the new code is reached from.

## Draw a map: `periplus export`

When: the user wants a picture or a file for another graph tool. Export a slice, not the whole
map: a drawing of hundreds of things cannot be read. `--format mermaid` prints a Mermaid
flowchart, `dot` a Graphviz graph, `graphml` a GraphML file. Warnings go to standard error.

```
$ periplus export --format mermaid --map .periplus/orders.map.json
flowchart LR
  n0["drupal.route::shop.orders (drupal.route)"]
  n1["drupal.service::shop.order_repository (drupal.service)"]
  n2["php.method::Drupal\shop\Controller\OrderController::list (php.method)"]
  n3["php.method::Drupal\shop\Service\OrderRepository::all (php.method)"]
  n4["php.type::Drupal\shop\Service\OrderRepository (php.class)"]
  n2 -- "calls" --> n3
  n2 -- "calls_service" --> n1
  n4 -- "contains" --> n3
  n0 -- "handled_by" --> n2
  n1 -- "service_class" --> n4
```

`export` takes no `--format json`; `--report json` prints its warnings as JSON.

## The map as one file: `periplus single`

When: a script, another tool or you read the whole map as one JSON file, or you save a copy of
it before a change. A map with two or more units is a cover at `.periplus/map.json` and files in
`.periplus/map/`, so never copy or read those files by hand. `periplus single` prints the map as
the one file `periplus map --output` writes; `--out FILE` writes it to FILE. A map in one file
prints as it is. An `--out` under `.periplus/map/` exits 27.

```
$ periplus single --out .periplus/whole.json
wrote /path/to/project/.periplus/whole.json
```
