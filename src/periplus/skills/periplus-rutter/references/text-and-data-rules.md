# Text, data and whole-file rules

A file rule (`reads: file`) names the folders it reads in `in`, and a `match`. Its file type, in
`pack.yaml`, says how the file is read: `reader: text`, `reader: data` (YAML or JSON) or
`reader: tree` (a parse tree, in [Tree rules](tree-rules.md)). A rule emits nodes or edges, never
both, plus attributes.

## The shapes

- **Whole file**: no `text` in `match`. One node per file, at line 1. The id comes from a path
  value, which `pack.yaml` computes from the file's path.
- **Text**: `match.text` is a regular expression. The rule fires once per match, at the match's
  line. The id is a template over captures, path values, settings values and `file_stem`.
- **Data**: a file type with `reader: data`. The rule reads keys: `{from: {key: <key path>}}` on an
  id or an end, and `match.each: 'jobs.*'` for one fire per entry, with the entry's key as `{key}`.
  An edge runs from `this_node` to a `{from: {key: ...}}` end; any other end is refused with exit
  26. To point at one fixed node, such as a pattern, read the key, filter it with `where`, and
  give the fixed `template`:

  ```yaml
  - edge: {kind: config_uses_pattern, from: this_node, to: {from: {key: 'security.firewalls.*.anonymous'},
      where: [{matches: 'true'}], template: 'anonymous firewall', type: shop.pattern}}
  ```
- **Binding**: emits only `binding`, the names a file's imports bind. It writes nothing to the
  map; text rules that resolve names read it.

`match.file` globs the file's stem, its name less the ending, with no folder part: write
`'fields-*'`, not `'fields-*.shop'` or `'conf/fields-*'`. A rule reads the files directly in each
folder `in` names; a folder value needs `/**` to reach the files below. A rule names one
`filetype`.

## A document that writes its own name

In a data rule, `id: {from: {key: a.b}}` names the node by the value at that key, whatever the file
is called. A `template` beside it names the text `{value}`; `normalize` runs last. A file with no
text there makes nothing and lists `no id: the value under a.b is empty or not text`.

<!-- example id-from-key: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - cook@0.1.0
```

<!-- example id-from-key: .periplus/packs/cook@0.1.0/pack.yaml -->
```yaml
pack: cook
version: 0.1.0
depends: [yaml_basic]
folders:
  recipes: ./recipes
```

<!-- example id-from-key: recipes/monday.yml -->
```yaml
label: Tomato soup
id: tomato_soup
needs: [stock]
```

<!-- example id-from-key: .periplus/packs/cook@0.1.0/rules/recipes.yaml -->
```yaml
node_types:
- {name: cook.recipe, id_namespace: cook.recipe}
edge_kinds:
- {kind: recipe_needs, cause: none, from: cook.recipe, to: cook.recipe}
rules:
- rule: recipe
  reads: file
  in: [recipes]
  match: {file: '*', filetype: yaml}
  id: {from: {key: id}}
  emits: [{node: {type: cook.recipe}}]
  confidence: declared
- rule: recipe_needs
  reads: file
  in: [recipes]
  match: {file: '*', filetype: yaml}
  id: {from: {key: id}}
  emits: [{edge: {kind: recipe_needs, from: this_node, to: {from: {key: needs}, each: true, type: cook.recipe}}}]
  confidence: declared
```

A text rule cannot read the key. Give it an internal node per file, named by a path value, and let
a map rule carry its edges to the node the key names.

## Values a rule computes

A file rule may hold `values`, each a template over path values, settings values, `file_stem`,
earlier values and, under `match.each`, `key`. Each may take `normalize` and `case`. Its id and its
edge ends may name them. Use a value in place of a new path value when an end needs a name the
rule computes, such as its owner.

In a data end's list form, an each part's key fills `key`. To name the fire's own key there, give
it a value, as `job: {template: '{key}'}`, and name `{job}`.

This data rule fires on each job and links it to each step the job lists:

<!-- example data-ends: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - inv@0.1.0
```

<!-- example data-ends: .periplus/packs/inv@0.1.0/pack.yaml -->
```yaml
pack: inv
version: 0.1.0
depends: []
folders:
  config: ./config
files:
  types:
    cfg: {endings: [cfg], reader: data, format: yaml}
```

<!-- example data-ends: config/orders.cfg -->
```yaml
jobs:
  nightly:
    steps: [load, send]
```

<!-- example data-ends: .periplus/packs/inv@0.1.0/rules/jobs.yaml -->
```yaml
node_types:
- {name: inv.job, id_namespace: inv.job}
- {name: inv.step, id_namespace: inv.step}
edge_kinds:
- {kind: job_runs, from: inv.job, to: inv.step, cause: from}
rules:
- rule: job_step
  reads: file
  in: [config]
  match: {file: '*', filetype: cfg, each: 'jobs.*'}
  values:
    job: {template: '{key}'}
  id: {template: '{file_stem}.{key}'}
  emits:
  - edge:
      kind: job_runs
      from: this_node
      to: {from: [{each: 'steps.*'}], template: '{file_stem}.{job}|{key}'}
  confidence: declared
```

`periplus validate inv` reports no problem. `inv.job::orders.nightly` gets two `job_runs` edges at
line 3, to `inv.step::orders.nightly|load` and `inv.step::orders.nightly|send`.

## Link a data value to a class

Use this when a data file names a class, as `class: \Acme\Widgets\Clock`. One rule makes a node
per entry; a second gives each node an edge to the class node. A data edge end takes the keys
`boundary`, `each`, `from`, `on_miss`, `pattern`, `template`, `type` and `where`. The class id
has no leading backslash, so the end's `pattern` and `template` drop it.

<!-- example data-class: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - php_basic@0.5.2
  - widgets@0.1.0
```

<!-- example data-class: .periplus/packs/widgets@0.1.0/pack.yaml -->
```yaml
pack: widgets
version: 0.1.0
depends: [php_basic, yaml_basic]
folders:
  widget_config: ./config
```

<!-- example data-class: config/widgets.yml -->
```yaml
widgets:
  clock:
    class: \Acme\Widgets\Clock
  weather:
    class: \Acme\Widgets\Weather
```

<!-- example data-class: src/Clock.php -->
```php
<?php

namespace Acme\Widgets;

class Clock {}
```

<!-- example data-class: .periplus/packs/widgets@0.1.0/rules/widgets.yaml -->
```yaml
node_types:
- {name: app.widget, id_namespace: app.widget}
edge_kinds:
- {kind: widget_class, from: app.widget, to: php.class, cause: from}
rules:
- rule: widget
  reads: file
  in: [widget_config]
  match: {file: widgets, filetype: yaml, each: 'widgets.*'}
  id: {template: '{key}'}
  emits: [{node: {type: app.widget}}]
  confidence: declared
- rule: widget_class
  reads: file
  in: [widget_config]
  match: {file: widgets, filetype: yaml, each: 'widgets.*'}
  id: {template: '{key}'}
  emits:
  - edge:
      kind: widget_class
      from: this_node
      to: {from: {key: class}, pattern: '^\\?(?<cls>.+)$', template: '{cls}', on_miss: unresolved}
  confidence: declared
```

`periplus validate widgets` reports no problem. After `periplus map`, `periplus show
app.widget::clock` lists the edge to the mapped class:

```
  widget_class:
    php.type::Acme\Widgets\Clock  php.class  mapped  config/widgets.yml:3  x1  declared  widgets:widget_class
      | class: \Acme\Widgets\Clock
```

No file holds `Weather`, so `app.widget::weather` reaches `php.type::Acme\Widgets\Weather` in
state `unresolved`. Without the `pattern` and `template`, both ends keep the backslash, and the
report's near-miss part names the mapped id the end missed:

```
Ids a mapped id matches without the marks at the ends of the name:
  widgets/widget_class: php.type::\Acme\Widgets\Clock is unresolved; the map holds php.type::Acme\Widgets\Clock
```

## Names the engine gives

Do not reuse a name the engine gives for a pattern group, an id source or a value: `index`, `line`,
`declared_name`, `namespace`, `qualified_name`, `enclosing_type`, `enclosing_method`, a path value
or a settings value. A value named `file_stem`, or `key` on a data rule, is refused too. The
message names the name, as `the group of match.each's pattern is named index, which the engine or
another source of the rule gives`. A text rule's capture named `line` or `file_stem` wins over the
engine's.

A data end that names a value, path value or settings value spelled like a key the end reads is
refused at validate.

## `normalize`

`normalize` is a list of `{replace: <pattern>, with: <text>}` steps, run in order, then `case`
(`lower` or `upper`). `with` is literal text plus `{name}` values. It never fills a group of the
`replace` pattern, so `$1`, `\1` or `\g<a>` there is refused with exit 26. To move a part, as
`ab-cd` to `cd.ab`, capture each part in the rule's pattern and write the template `'{b}.{a}'`.

A `replace` pattern may name a path value or settings value as `{name}`; the engine fills it in as
escaped literal text. `{2}` stays a quantifier.

## Skip some values of a data key

A data edge that must skip some values, such as a value with a comma, does not give its `pattern` a
catch-all branch that fills nothing: each such value lists a false skipped row. Put globs on the
value in the end's `where`, as `where: [{matches: '*+*'}, {not_matches: '*,*'}]`; a value they leave
out lists no row.

When a data rule's filters leave out every value in the whole project, the report lists it once
under Rules that fired and made nothing (`made_nothing`). Check the filter against the files. A
null value counts as a key left out and lists no row.

## Empty captures

An optional group that took no part fills a template as empty text when another capture the
template names took part. A template where no capture it names took part makes nothing and lists
no row.

An id capture that matched empty text, as an empty cell, makes no node and lists
`no id: capture key matched empty text` under `skipped`. Make the capture take at least one character, or
give the id another value. An edge end that lacks a value lists a row naming the kind and what it
lacks, as `no probe_second edge: the capture b matched empty text`, and the rule's other edges still emit.

## A project that is one unit at its root

When the project folder is itself one unit, such as one module, do not map from the parent
folder. Write `root_name: <settings value>` on the path value that reads the unit's name, and set
that value in the project's `.periplus/settings.yml`.

## Sections

`sections` on a text file type are spans a text rule does not read, such as strings and comments.
A match that starts inside one gives nothing, unless the rule lists it, as
`match: {reads_sections: [string]}`. Give every comment section `blank: true`: a rule that does not
list it reads spaces in its place, so a match that runs through a comment takes no word of it. A
section that holds code again, a template literal's `${...}`, takes
`code: {open: '(?<!\\)\$\{', balance: ['{', '}']}`: rules read those parts as code. A span the rule must read inside, with values from the
enclosing span, is a `spans` entry; the rutter author guide's text page covers both.

## Patterns

Patterns are Python's `re`. A look-ahead, a look-behind of fixed width and a back-reference are
accepted in `match.text`, a split's `on`, `name_matches`, `id_matches` and a normalize `replace`. A
look-behind of varying width is refused. To read a column by position, anchor it:
`'(?m)^[^,\n]*,(?<key>[^,\n]+)'` reads the second.

### Patterns that cannot run away

A pattern runs away when a repeat sits over parts that can take the same characters. On a line that
almost matches, the search then tries every split of it.

| Shape | Runs away on | Write instead |
|---|---|---|
| `(?:\w+\s?)+$` | a long word, then `!` | `\w+(?:\s\w+)*$` |
| `(?:a\|aa)*b` | a long run of `a` with no `b` | `a*b` |
| `(?:[^;]\|\{[^}]*\})*;` | many `{}` and no `;` | `(?:[^;{]\|\{[^}]*\})*;` |
| `(?:\d+)*x` | a long run of digits with no `x` | `\d*x` |

Three rules keep a pattern linear:

- Make the alternatives under a repeat start on different characters.
- Do not put a repeat directly over a group that ends in a repeat of the same characters.
- Where a part must never give characters back, use a possessive repeat, as `\w++` or `[^"]*+`,
  or an atomic group, `(?>...)`.

`periplus map` names on standard error a rule that spent more than 10 seconds on one file;
`--slow-after SECONDS` changes that limit. One match that runs past `pattern_time_limit` seconds of
processor time, 60 by default, stops the map with exit 36, and no map is written. The message names
the rule, the rutter, the file and the pattern key, as `match.text` or `split.on`. Rewrite that
pattern. The limit is set in `.periplus/settings.yml`, as `pattern_time_limit: 120`; `0` turns it
off.
