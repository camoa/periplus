# One fire per item

When a thing repeats inside one match, do not write one rule per position, each skipping the items
before it. Each ability below makes one rule fire once per item, with `{index}` the item's number
from 1. A rule takes at most one of them.

| The items are | Write |
|---|---|
| entries of a data key | `match.each: 'jobs.*'` on a data rule, as [Text, data and whole-file rules](text-and-data-rules.md#values-a-rule-computes) shows |
| a list written in one text value | `split: {group, on}` |
| list items that may hold the separator | `split: {group, on, item}` |
| like children of a tree node, as a call's arguments | `match.each: {child, of, pattern}` |
| one kind of line repeated in a docblock | `{docblock: <pattern>, each: true}` |
| entries of a group in a docblock annotation | `match.each: <group>.*` |
| records with no key of their own, one per line | `{line}` in the id |
| two nameless declarations on one line | `{column}` beside `{line}` in a declaration rule's id |

## The worked example

<!-- example lists: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - acme@0.1.0
```

<!-- example lists: .periplus/packs/acme@0.1.0/pack.yaml -->
```yaml
pack: acme
version: 0.1.0
depends: []
folders:
  src: ./src
files:
  types:
    lst: {endings: [lst], reader: text}
    tab: {endings: [tab], reader: text}
```

<!-- example lists: src/names.lst -->
```text
set totals: ledger, , journal ,cash,
kit drill('fast, slow', '@bit', 3, '@chuck')
```

The rows of `kits.tab` are separated by a tab:

<!-- example lists: src/kits.tab -->
```text
drill	small
saw	large
drill	small
```

<!-- example lists: .periplus/packs/acme@0.1.0/rules/lists.yaml -->
```yaml
node_types:
- {name: acme.name, id_namespace: acme.name}
- {name: acme.part, id_namespace: acme.part}
- {name: acme.tool, id_namespace: acme.tool}
- {name: acme.row, id_namespace: acme.row}
attributes:
- {name: position, on: [acme.name], description: "The item's number in its list, from 1."}
edge_kinds:
- {kind: takes, from: acme.part, to: acme.tool, cause: from}
rules:
- rule: name
  reads: file
  in: [src]
  match:
    file: '*'
    filetype: lst
    text: '(?m)^set (?<owner>\w+):[ \t]*(?<names>[^\n]*)'
    split: {group: names, on: '\s*,\s*'}
  id: {template: '{names}'}
  emits: [{node: {type: acme.name}}, {attribute: {name: position, template: '{index}'}}]
  confidence: declared
- rule: part
  reads: file
  in: [src]
  match:
    file: '*'
    filetype: lst
    text: '(?m)^kit (?<kit>\w+)\((?<parts>[^)\n]*)\)'
    split: {group: parts, on: '\s*,\s*', item: '''[^'']*''|\w+'}
  id: {template: '{kit}|{index}'}
  emits: [{node: {type: acme.part}}]
  confidence: declared
- rule: takes
  reads: file
  in: [src]
  match:
    file: '*'
    filetype: lst
    text: '(?m)^kit (?<kit>\w+)\((?<parts>[^)\n]*)\)'
    split: {group: parts, on: '\s*,\s*', item: '''@(?<tool>\w+)''|''[^'']*''|\w+'}
  id: {template: '{kit}|{index}'}
  emits: [{edge: {kind: takes, from: this_node, to: {template: '{tool}', types: [acme.tool]}}}]
  confidence: declared
- rule: row
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^(?<kit>\w+)\t(?<size>\w+)$'}
  id: {template: '{kit}:{line}'}
  emits: [{node: {type: acme.row}}]
  confidence: declared
```

`periplus validate acme` reports no problem. The map holds:

- `acme.name::ledger`, `journal` and `cash`, with positions 1, 3 and 4. The empty item counts in
  `{index}` and makes nothing.
- `acme.part::drill|1` to `drill|4`. With `item`, `'fast, slow'` is one item.
- `takes` edges from `drill|2` to `acme.tool::bit` and from `drill|4` to `acme.tool::chuck`. The
  `item` pattern's one named group, `tool`, is the value; items it does not reach make nothing.
- `acme.row::drill:1`, `saw:2` and `drill:3`: the two equal rows stay two nodes.

## `split`

Use it for a list written in one value, as `@tags a, b, c` or `names: x, y`.
`split: {group: <name>, on: <pattern>}` sits in a text rule's `match`, or in a docblock source, as
`{docblock: <pattern>, split: {group, on}}`. The rule fires once per item of that group's value,
cut at each match of `on`. The group then holds the item. An empty item makes nothing and still
counts. `on` must take at least one character. Capture the list to its end and no further.

## `item`

On a text rule, `item: <pattern>` reads the value from its start: an item, then `on` right after
it, then the next item. The reading stops where either does not match. A reading that stops
before the end of the value is a row under `skipped`, as `the items before item 1 are read; item
1 is not read, or is read only in part`. `item` may hold one named group, and may not be used in a
docblock source's split.

## `{line}`

`{line}` in a template is the line the fire sits at: the match's line on a text rule, the entry's
key on a data rule, the declared name on a tree rule. Use it only for records with no stable key.
Such an id changes when a line above it is added or removed, so `periplus diff` shows the node as
removed and added. A map rule cannot name `line`.

## `{column}`

`{column}` in a declaration rule's id template is the 1-based column of the place `{line}` is
read at: the name child, a `match.each` child, or else the matched node. It counts bytes from the
start of the line, so a tab is one column. Two arrow functions in one array then get one id each:

```yaml
- rule: closure
  reads: file
  in: [source]
  match: {declaration: arrow_function, filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}::closure@{line}:{column}'}
  emits: [{node: {type: acme.closure}}]
  confidence: declared
```

`        $a = [fn() => 1, fn() => 2];` at line 6 of `Acme\Box::run()` maps
`acme.closure::Acme\Box::run::closure@6:15` and `acme.closure::Acme\Box::run::closure@6:26`.
Use it only where the line alone merges two things, and give the type a `place_in_id`
([node types](declare-types-and-kinds.md)), so the ids keep when the code moves. No other template may name `column`, nor a declaration rule's id with a docblock
source's `each`, and no source of a declaration rule's id, nor a group of its docblock, may be
named `column`.

## Like children of a tree node

`match.each: {child: <field or path>, of: [<node types>], pattern: <one named group>}` on a
declaration or reference rule fires once per child of an `of` type that the pattern fits whole, at
the child's line, with the group and `{index}`, the child's number from 1 among all children. A
field that repeats, such as a class's decorators, gives one fire per member.

`through: [<node types>]` beside them reaches every `of` node at any depth, by way of nodes of the
listed types only, as the names of a nested destructuring target: `each: {child: left, through:
[pattern_list, tuple_pattern, list_pattern], of: [identifier], pattern: '(?<x>\w+)'}`. Use it in place
of a rule per depth or per position. List each type to enter, the first one included.

## Docblocks and annotations

- A docblock that repeats one kind of line, one per parameter or per reference: add `each: true`
  to the docblock source, `{docblock: <pattern>, each: true}`. The rule fires once per match, at
  the match's line. A match whose group takes no part still counts.
- An annotation that holds a group of entries: `match.each: <group>.*`, or `<group>.*.*` for every
  group, with `{key}`, `{value}`, `{group}` and `{enclosing_type}`. `normalize` runs on the id and
  the `to` end. A dotted `annotation_key` reads a nested key, and `to: {from: {annotation_key:
  <key>}}` names the id another key gives.
- Several annotations in one docblock, when a later rule picks one by name: `annotation: '*'`
  fires once per annotation at the top level, with its name as `{annotation}`. The id is
  `{from: {annotation_key: id}, template: '...{value}'}`; `annotation_key: '0'` reads the value
  written first without a key. A nested annotation is read through its parent's entries.

The tree-rule abilities these build on are in [Tree rules](tree-rules.md).
