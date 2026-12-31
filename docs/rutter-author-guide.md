# Writing a rutter

A rutter is a pack of data that tells Periplus how to find one stack's things in real files. The
engine decides what must be done: which files are read, how a match becomes a node, and when an
edge end is unresolved. The rutter decides how: which folders, which file types, which patterns
and which names. Knowledge of a stack belongs in rutters, never in the engine. When rules cannot
express a pattern, the engine gains a general ability that every rutter can use.

[Bundled rutters](rutters.md) lists the rutters that ship with Periplus.

The three rutters in `examples/second-stack/packs` are the worked example. `python_text` maps
Python modules, top-level classes and functions, and imports. `typer_text` depends on it and maps
Typer apps, commands and mounts. `speckitty` maps spec-kitty's missions and their templates.
The PHP and Drupal rutters read a parse tree; [Reading the Drupal rutters](rutter-author-guide-drupal.md)
walks through them. [Text spans](rutter-author-guide-text.md) covers nested regions of a text file.
[Second children and id patterns](rutter-author-guide-abilities.md) tests a call's class and its
method in one rule, and keeps an id only when its source fits a pattern. [Map rules](rutter-author-guide-map-rules.md) chain files.
[Tree references](rutter-author-guide-references.md) covers calls read from a parse tree, tables,
`add_table_rows`, `in_table` and `encloses_for`. [Joining two stacks](joining-two-stacks.md)
joins a front end to its back end, or any two stacks, through one node both sides name.

Before you write a workaround, check whether one of these abilities states the shape:

- A fact written on one line inside a large node: a `place: edge` step puts the fire at the line
  of the edge it walked, with no internal node to carry the line
  ([Map rules](rutter-author-guide-map-rules.md#a-fire-at-the-line-of-the-edge-it-walked)).
- A missed name under one of the project's own modules, typed as an outside name: `own_name` on the
  outside type gives such an end a type of its own
  ([A missed name of the project's own](rutter-author-guide-references.md#a-missed-name-of-the-projects-own-own_name)).
- One join that differs only by a name or a type: an `in_table` follow step with `value`, and an
  end typed `types: ['{name}']`, in place of one rule per row
  ([Map rules](rutter-author-guide-map-rules.md#a-table-in-place-of-one-rule-per-row)).
- A climb that must pass over some candidates, such as a member declared without a body: a
  `not: [<steps>]` follow step refuses the candidate, and `ancestors` moves on
  ([Refuse a candidate and climb on](rutter-author-guide-map-rules.md#refuse-a-candidate-and-climb-on)).
- The nearest folder, or longest dotted name, at any depth: a `prefixes` follow step tries each
  prefix of a value, nearest first, or every one with `every: true`, in place of one rule per
  depth
  ([The nearest match at any depth](rutter-author-guide-map-rules.md#the-nearest-match-at-any-depth)).
- A join that shows the code names no target: a map rule emits a node with
  `resolution: runtime`, in one last pass
  ([Map rules](rutter-author-guide-map-rules.md#mark-a-place-decided-at-run-time)).
- Every node of a type should have an edge, and a reader should see where none was found: a map
  rule that emits only a declared attribute with a `mark`, with an `unless` chain on that edge; it
  runs in one last pass
  ([Map rules](rutter-author-guide-map-rules.md#say-where-an-expected-edge-was-not-found)).
- A docblock that repeats one kind of line, one per parameter or per reference:
  `{docblock: <pattern>, each: true}`, one fire per match with `{index}`
  ([Every match in the docblock](rutter-author-guide-abilities.md#every-match-in-the-docblock)).
- A group of entries in a docblock annotation: `match.each` with one or two stars, in place of a
  rule per key or per position
  ([Every entry of a group](rutter-author-guide-abilities.md#every-entry-of-a-group-in-a-docblock-annotation)).
- Several like children of one tree node, such as a call's arguments or the keys of a
  destructuring pattern: `match.each: {child, of, pattern}` on a declaration or reference rule,
  one fire per child with `{index}`, in place of a rule per position
  ([Every child of a matched node](rutter-author-guide-abilities.md#every-child-of-a-matched-node)).
- The same under nested lists, to any depth, such as every name a nested destructuring target
  binds: `through: [<node types>]` in that `match.each`, in place of a rule per depth
  ([Every node under a child](rutter-author-guide-abilities.md#every-node-under-a-child-at-any-depth-through)).
- A list written in one value, as `@tags a, b, c` or `names: x, y`: `split: {group, on}` on a text
  rule's match or a docblock source, one fire per item with `{index}`, in place of a rule per
  position
  ([Every item of a list in one value](rutter-author-guide-abilities.md#every-item-of-a-list-in-one-value)).
- A list whose items may hold the separator, as `['a, b', '@x']`: `item: <pattern>` in a text
  rule's split reads item, separator, item from the start, and its one named group picks the value
  ([Items that hold the separator](rutter-author-guide-abilities.md#items-that-hold-the-separator)).
- Records with no key of their own, one per line, as table rows that can repeat every cell:
  `{line}` in the id, the line the fire sits at; the id then changes when a line above it moves
  ([The line in the id](rutter-author-guide-abilities.md#a-record-with-no-key-of-its-own-the-line-in-the-id)).
- A thing with no name, told apart by its place, whose id must not change when code moves:
  `place_in_id` on the node type, so the map writes the holder and a number in place of the line
  ([place_in_id](rutter-author-guide-abilities.md#an-id-that-keeps-when-the-code-moves-place_in_id)).
- An attribute that copies a value a file writes: `copies_value: true` and a list
  `withheld_words`, so a password never reaches the map
  ([copies_value](rutter-author-guide-abilities.md#a-value-the-map-must-not-hold-copies_value-and-withheld_words)).
- Two nameless declarations on one line, as two closures in one array: `{column}` beside
  `{line}` in a declaration rule's id, the 1-based byte column of the same place
  ([The column in the id](rutter-author-guide-abilities.md#two-nameless-things-on-one-line-the-column-in-the-id)).
- Several annotations of one docblock, when a later rule must pick one by its name:
  `annotation: '*'`, once per annotation at the top level, with the name as `{annotation}`; the id
  wraps one key's value, or the value written first without a key, `annotation_key: '0'`
  ([Every annotation of a docblock](rutter-author-guide-abilities.md#every-annotation-of-a-docblock-whatever-its-name)).
- A docblock that stands past a line comment or above the namespace statement:
  `match.docblock_across` with the node types that may stand between
  ([A docblock further back](rutter-author-guide-abilities.md#a-docblock-further-back)).
- Annotations in a language whose comments differ, or a doc comment written as several line
  comments: `identity.annotation` and `identity.comment_run` in the manifest
  ([Annotations in another language](rutter-author-guide-abilities.md#annotations-and-doc-comments-in-another-language)).
- Code nested in a method, or in a class with no name, mapped under the node its holder made:
  a holder rule whose id names `enclosing_type` hands that id on
  ([Code nested in a method or in a nameless holder](rutter-author-guide-abilities.md#code-nested-in-a-method-or-in-a-nameless-holder)).
- A name the grammar gives a node type of its own, as Go's `type_identifier`, wherever the code
  writes it: `name_child: itself` on a reference rule, in place of a rule per parent
  ([A name that is the matched node](rutter-author-guide-abilities.md#a-name-that-is-the-matched-node-name_child-itself)).
- Two imports of one short name in separate tables, as PHP's `use function`: `bind.table` on an
  imports entry, `keep_when_field_matches` to bind only that kind of import, and `imports_table` on
  the end that reads it
  ([Named import tables](rutter-author-guide-imports.md#named-import-tables)).
- A match that is not the rule's business, such as a call in a closure or in an attribute:
  `within` or `not_within`, on a declaration or a reference rule; an entry
  `{type, field}` tells the left side of an assignment from the right. `direct: true` asks that
  the match be the field's own child, so check the grammar's tree first. `with: {field, kind,
  text}` on the entry tests another child of that node, so `delete x` and `typeof x` differ
  ([The method around a match](rutter-author-guide-abilities.md#a-field-resolved-through-the-imports-and-the-method-around-a-match)).
- A call that names a class by a constant, as `Name::class`: `{argument: N, qualified: true}`,
  with the constant's names under the grammar's `constant_access.names_scope`
  ([A class a call's argument names](rutter-author-guide-abilities.md#a-class-a-calls-argument-names)).
- A data edge end that needs a name the rule computes, such as its owner: name the rule's
  `values`, `file_stem` or `key` in the end's template
  ([One rule of each shape](#one-rule-of-each-shape)).
- A class tested by its full name after the imports: `fill: qualified_name` on a reference rule's
  `in_table` or `not_in_table`
  ([Tree references](rutter-author-guide-references.md#a-name-tested-against-a-table-in_table-and-not_in_table)).
- A project folder that is itself one unit, such as one module: `root_name` on a path value
  ([A project that is one unit at its root](rutter-author-guide-text.md#a-project-that-is-one-unit-at-its-root)).
- A data rule whose filter leaves out every value: the map report lists it under Rules that fired
  and made nothing ([Two skipped rows](rutter-author-guide-text.md#two-skipped-rows)).
- A grammar whose package, module or function is not named `tree-sitter-<language>`,
  `tree_sitter_<language>` or `language_<language>`: `distribution`, `module` and `function` in
  the `grammar` block ([Pinning a grammar](#pinning-a-grammar)).

## The files of a rutter, and how a project loads one

A rutter is one folder named `<pack>@<version>`. It holds:

- `pack.yaml`, the manifest: the pack's name, version and dependencies, as `depends: [python_text]`
  with no version, its named folders, and its file types: endings, reader, path values, sections.
- pack files, each other `.yaml` or `.yml` file in any subfolder: node types, edge kinds, rules.

A rutter may name only the types it declares, or the types of a pack it depends on. A project
reads rutters from its own `.periplus/packs` folder and names them in `.periplus/settings.yml`. The
project folder is the import root. In the settings, `pack_paths` adds rutter folders, relative to
the project folder, and `re_include` takes back by glob what a rutter's `files.exclude` leaves out.
A rutter names its stack's supporting code, such as tests, in `files.supporting`, as globs written
as `files.exclude` is, as `supporting: ['**/tests/**']`. Those files are mapped; the map lists the
patterns under `supporting_paths`, and the navigation commands print such nodes after the rest,
or fold them into a count. The settings add patterns with `supporting`, and
`supporting_from_packs: false` drops every rutter's.
`values` names strings, as `values: {module: example.com/app}`, that any template may name, a
path value's too. A settings file whose `values` holds a name or a value that is not text, such
as `8` or `true`, is refused with exit 4, and no value of that file is used; write it in quotes,
as `version: '8'`. The message names the file and the fix:
`the value unit_name under values is not text, so no value of this file is used; write a number, true or false in quotes, as unit_name: '8'`. A setting that a path value, a capture or the engine also gives, and a path value
template naming what neither its pattern nor a setting gives, refuse the map with exit 19.
A rutter whose rules name a setting declares it in the manifest's `values`, each name with one
sentence on what it holds, as `values: {module: The module path that go.mod names.}`.
`periplus map` refuses, with exit 26, a project whose settings do not give a value a loaded rutter
declares, but for a value a path value's `root_name` names and no `{name}` in a rutter file reads
([A project that is one unit at its root](rutter-author-guide-text.md#a-project-that-is-one-unit-at-its-root)).
`periplus validate` refuses it too when the project pins the rutter, or a rutter that
depends on it, and otherwise does not ask for one.
`validate` accepts a value a rule names only when the settings give it, the user settings in
`<config dir>/settings.yml` among them, or when the rule's rutter, or a rutter it depends on,
declares it.
Run these in the project folder, with `REPO` naming the repository:

```
$ mkdir -p .periplus/packs
$ cp -r "$REPO"/examples/second-stack/packs/. .periplus/packs/
$ cp "$REPO"/examples/second-stack/settings.yml .periplus/settings.yml
```

## Pinning a grammar

A rutter that reads a file as a tree pins its grammar in the manifest's `grammar` block: the
parser runtime and its version, `provider` and `provider_version`, and the grammar's `language`
and `grammar_version`. Three more keys name the grammar in full. Each is optional:

| Key | What it names | Without it |
|---|---|---|
| `distribution` | the package on PyPI whose version is `grammar_version` | `tree-sitter-<language>` |
| `module` | the Python module imported for the grammar | `tree_sitter_<language>` |
| `function` | the function of that module that gives the language | `language_<language>`, or `language` when the module has no such function |

A grammar whose names follow the defaults, such as `tree-sitter-go`, needs only `language`. One
that does not must name them. `tree-sitter-typescript` holds two grammars, `language_typescript`
and `language_tsx`. This rutter reads `.tsx` files with the second:

<!-- example tsx-grammar: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - tsx_components@0.0.1
```

<!-- example tsx-grammar: .periplus/packs/tsx_components@0.0.1/pack.yaml -->
```yaml
pack: tsx_components
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: tsx
  grammar_version: "0.23.2"
  distribution: tree-sitter-typescript
  module: tree_sitter_typescript
  function: language_tsx
folders:
  tsx_source: ./**
files:
  exclude: ['**/node_modules/**']
  types:
    tsx:
      endings: [tsx]
      reader: tree
      path_values:
        component_file:
          pattern: '^(?<file>.+)$'
          template: '{file}'
identity:
  qualified_name:
    parts: [namespace, declared_name]
    separator: ":"
  namespace:
    path_value: component_file
  written_names: [identifier]
  comment: comment
```

<!-- example tsx-grammar: .periplus/packs/tsx_components@0.0.1/rules/components.yaml -->
```yaml
node_types:
- {name: tsx.function, id_namespace: tsx.function}
rules:
- rule: function_declaration
  reads: file
  in: [tsx_source]
  match: {declaration: function_declaration, name_child: name, filetype: tsx}
  id: {from: qualified_name}
  emits: [{node: {type: tsx.function}}]
  confidence: declared
```

Take the three names from the grammar's own package, not from memory: its name on PyPI, the
module it installs, and the `language_` functions that module defines. Pin `distribution` and
`grammar_version` first and run `periplus grammars install`; `periplus status` then lists the
grammar's folder under Grammars, and the module is the package in it. The names are part of the
pin, so a rutter that extends another and pins the same grammar gives the same names, each
compared with its default applied.

### How a grammar is installed

Periplus looks for the pinned grammar in the Python environment it runs in, then in a folder of
its own: `<distribution>-<version>` under `grammars` in the user cache folder, or under
`PERIPLUS_GRAMMAR_DIR` when that is set. A grammar installed with `pip` at the pinned version is
used first. Two projects that pin two versions of one grammar each get their own.

`periplus map` and `periplus validate` install a missing grammar before they read a file, and
print one line for each. So do `periplus init`, `periplus update` when it moves a pin, and `periplus upgrade` run in a project. `periplus grammars install` installs every grammar the
project's pinned rutters need, and says so when all are present. Each install takes the wheel
PyPI holds for this machine at the pinned version, and checks it against the SHA-256 PyPI lists.
The bundled rutters get their grammars the same way.

`--no-install` on `map`, `validate` and `update`, or `PERIPLUS_NO_INSTALL=1`, turns the install
off. A missing grammar then stops `map` and `validate` with exit 28. Run without the tsx grammar,
`periplus validate tsx_components` prints:

```
Problems:
  error 28: tsx_components/pack.yaml pins tree-sitter-typescript 0.23.2, and the version found is none; run periplus grammars install
      distribution: tree-sitter-typescript
      found: none
      pack: tsx_components
      pinned: 0.23.2
```

[Settings and exit codes](settings-and-exit-codes.md#grammars) lists the variables, and how to
install grammars on a machine with no access to PyPI.

## Adding grammar keys to a rutter you extend

A rutter that reads a file as a tree pins a grammar in its manifest's `grammar` block, and says
in its `identity` block how the language's tree reads: the comment's node type, the node types of
a written name, the call keys. Every loaded rutter that declares the file type and pins a grammar
gives keys to one grammar for that file type. The keys combine in load order, dependencies first,
so the pin order in the settings does not change them:

- A key the other rutters leave out is taken.
- A list, such as `written_names` or `call_literals`, gains the entries it lacks: the first
  rutter's entries first, then each later rutter's new ones.
- A key set twice to one value is that value.
- A key set to two values, such as two `comment` types, refuses the map and `periplus validate`,
  naming both manifests, the key and both values. `qualified_name.parts` counts as one value,
  since its order makes the full name. So does the namespace: `namespace.path_value` and
  `namespace.declaration` with `name_child` are two forms of it, and a rutter that gives the other
  form is refused, naming both forms. A key the engine reads with a default when the first
  rutter leaves it out counts as set to that default: `call_argument`, `call_argument_name`,
  `attribute.argument` and `attribute.argument_name` to none, and `resolve` to `as_written`.
- The `imports` entries of the rutters' files add up by the statement each reads, its `ast`: a
  rutter may add entries for a statement no earlier rutter reads. Entries for a statement another
  rutter already reads must be the same, or the map is refused, naming both files and both
  entries.

So a rutter adds to the grammar of a rutter it extends, and it cannot change a value that rutter
sets: the other rutter's rules read the grammar too. The rule holds for two rutters that do not
depend on each other as well.

The bundled `go_basic` does not read a parenthesised type as a written name. This rutter depends on
`go_basic`, declares the file type with `files.extends`, pins the same grammar, and adds that node
type to the written names. It also sets `comment: comment`, the value `go_basic` sets, which is
accepted:

<!-- example extend-grammar: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - go_basic@0.1.2
  - gox@0.0.1
values:
  go_module: example.com/app
```

<!-- example extend-grammar: .periplus/packs/gox@0.0.1/pack.yaml -->
```yaml
pack: gox
version: 0.0.1
depends: [go_basic]
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: go
  grammar_version: "0.25.0"
identity:
  comment: comment
  written_names: [parenthesized_type]
files:
  extends: go_basic
  types:
    go: {endings: [go], reader: tree}
```

<!-- example extend-grammar: .periplus/packs/gox@0.0.1/rules/gox.yaml -->
```yaml
node_types:
- {name: gox.ref, id_namespace: gox.ref}
edge_kinds:
- {kind: embeds, from: go.struct, to: go.struct, description: the struct embeds that struct}
rules:
- rule: ref
  reads: file
  in: [go_source]
  match: {declaration: function_declaration, name_child: name, filetype: go}
  id:
    from: [declared_name, {docblock: '@ref\s+(?<target>\w+)', each: true}]
    template: '{declared_name}:{index}:{target}'
  emits: [{node: {type: gox.ref}}]
  confidence: declared
- rule: embeds
  reads: file
  in: [go_source]
  match: {reference: field_declaration, name_child: type, filetype: go, whole_written: true}
  emits: [{edge: {kind: embeds, from: enclosing_declaration, to: {types: [go.struct]}}}]
  confidence: declared
```

<!-- example extend-grammar: shop/shop.go -->
```go
package shop

type Base struct{}

type Leaf struct {
	Base
}

/* @ref ledger
   @ref journal */
func Total() {}
```

`periplus validate gox` reports no problem, and the map holds `gox.ref::Total:1:ledger` and
`gox.ref::Total:2:journal`, and an `embeds` edge from `go.struct::example.com/app/shop.Leaf` to
`go.struct::example.com/app/shop.Base`. One grammar serves every rule of the file type, so the
rules of `go_basic` read the combined `written_names` too: a list entry a rutter adds widens what
every rule on that file type resolves.

A rule that reads a docblock needs a comment type. Where no rutter of the file type declares one,
the rule is refused with exit 26. Given the rule `ref`, and with no `comment` line, the
`tsx_components` rutter above prints:

```text
tsx_components/rules/components.yaml: the rule ref cannot be executed: the grammar for tsx declares no identity.comment; a rutter that depends on a rutter that declares the grammar may declare it in its own identity block
```

The same holds for an annotation rule, and for any docblock source, with `each`, `split` or
`match.docblock_across`. A line `call_arguments: argument_list` in the manifest of `gox` changes a
value `go_basic` sets, and is refused:

```text
gox/pack.yaml: identity.call_arguments is argument_list, and go_basic/pack.yaml, which also declares the grammar for go, sets it to arguments; a rutter may add a grammar key or a list entry to the rutters it shares a file type with, not change a value one of them sets
```

A rutter that writes an `identity` block, a `grammar` key past the pin, or `imports` entries, and
pins no grammar or declares no file type read as a tree, is refused: no grammar would read those
keys. The message names the key and what is missing, as
`gox/pack.yaml: the key identity is accepted and not executed: gox declares no file type read as a tree, so no file type's grammar reads its keys; declare the file type, as files.types with reader: tree`.
Each key a rutter
gives is checked against the grammar it pins, in messages that name its own manifest; a field it
names is checked on the node type the combined grammar names, whichever rutter names it.

## How `init` pins a rutter and places its folders

`periplus init` pins each rutter on the search path whose `detect` block matches the project. The
block lists signals under `any_of`, tried in order. A signal is a `path` to a file, and an
optional `contains`, a literal text the file must hold. Write the narrowest evidence the stack
leaves: a dependency it declares, or a file only it has. A rutter with no `detect` block is never
pinned by `init`. The pins are written with each rutter after the detected rutters it depends on.

A signal path may name a folder in braces and end in a file-name pattern, as
`{module_root}/*.js`. The part before the last `/` is read as a folder value, and the last part
matches file names with `*`. The folder resolves where `init` places it, from this rutter's
folders and those of the rutters it depends on. The evidence printed is the first file that
matches.

`folder_candidates` lists, for a folder, the other places a project keeps it, in order:

```yaml
folder_candidates:
  config: [config/default]
  custom_module: [docroot/modules/custom, modules/custom]
```

When a folder's own value finds no folder in the project, `init` writes the first candidate that
exists under `folders` in the settings, and prints what it chose. A folder whose default and
candidates all miss is printed as `unplaced`. A candidate outside the project is never chosen.
Only `init` reads this key; `periplus map` reads the settings it wrote.

`optional_folders` lists folders a project may lack, such as one no rule reads and a settings file
may still name: `optional_folders: [contrib_module, contrib_theme, core]` in `drupal_basic`. `init`
places only the folders `folder_candidates` names, so it does not place these three. An optional
folder that `init` places and finds nowhere is printed as `optional`, with no advice to declare it. `periplus map`
reads it as empty and leaves it out of a rutter's row under Rutters that selected no file; a rutter
whose rules reach only absent optional folders gets no row.

`periplus validate` refuses, with exit 18, a folder that a `folder_candidates` key, a candidate,
an `optional_folders` item or a detector path names, in braces or as the key, that neither the
rutter nor a rutter it depends on declares under `folders`.

## When two rutters give one folder a value

A rutter that names a folder of a rutter it depends on replaces that rutter's value. Two rutters
that give one folder different values, where neither depends on the other, add their values up
when both depend on a rutter that gives the folder a value. The folder then stands for every item
of both, sorted, each once. Here `base` reads `source`, and `shop` and `blog` each narrow it:

```yaml
# base@0.1.0/pack.yaml
pack: base
version: 0.1.0
depends: []
folders:
  source: ./**
# shop@0.1.0/pack.yaml
pack: shop
version: 0.1.0
depends: [base]
folders:
  source: ./shop/**
# blog@0.1.0/pack.yaml
pack: blog
version: 0.1.0
depends: [base]
folders:
  source: ./blog/**
```

A project that pins `shop` and `blog` reads `source` as `./blog/**` and `./shop/**`, and not the
rest of the project. A rutter that depends on both replaces the sum with its own value, and a
`folders` entry in the settings replaces every rutter's. The map report names each folder added up
this way under `added_folders`, with each rutter's value and the value used, since the rules of
`base` then read both. Two rutters with no such rutter below both, which may mean different things
by one name, still stop `periplus map` with exit 18: `folder source has different values in the
loaded packs: ...`.

## Units: how the map is split

A map with two or more units is written as a cover at `.periplus/map.json` and one sheet per unit
under `.periplus/map/` ([A map in sheets](settings-and-exit-codes.md#a-map-in-sheets)); with fewer,
it is one file. A rutter says where one part of the project ends with `units`, a top-level key of
any pack file that lists node types:

```yaml
# drupal_basic module/module.yaml
units: [drupal.module]
```

The folder of each location of each mapped node of a listed type, or of a type below it, is a
unit folder. A file belongs to the nearest unit folder at or above it, so a submodule or a test
module in its own folder is a unit of its own, with its own sheet. Files outside every unit are
one sheet per folder, holding that folder's own files. There is no size limit. Units add no node
or edge, so the map's content is the same with or without them.

The bundled rutters list `drupal.module` and `drupal.theme` (`drupal_basic`), `wp.plugin` and
`wp.theme` (`wordpress_basic`), `go.package` (`go_basic`) and `py.module` (`python_basic`).

A rutter may list a type it declares or one a rutter it depends on declares, so a project's own
rutter or a third party's lists units exactly as a bundled one does. The project below is a
small Go module: packages at the root, `util`, `internal/deep` and `api/v1`. Its own
rutter depends on `go_basic` and names that rutter's `go.package`. `go_basic@0.1.2` already lists
`go.package`, and a type listed twice counts once, so this rutter changes nothing here; it shows
the form a rutter uses for a type its dependency declares and does not list.

```yaml
# .periplus/packs/app@0.0.1/pack.yaml
pack: app
version: 0.0.1
depends: [go_basic]
# .periplus/packs/app@0.0.1/rules/units.yaml
units: [go.package]
# .periplus/settings.yml
periplus_version: 0
packs:
  - go_basic@0.1.2
  - app@0.0.1
values:
  go_module: example.com/app
```

`periplus validate app` reports `Problems: none`. `periplus map` maps 35 nodes and 45 edges. The
map holds four packages, so it is written as a cover and five sheets:

```
.periplus/map/@root.json          the root package, 14 nodes, 40 edges
.periplus/map/@unlocated.json     nodes with no location, 14 nodes
.periplus/map/api/v1.json         package api/v1, 2 nodes, 1 edge
.periplus/map/internal/deep.json  package internal/deep, 2 nodes, 1 edge
.periplus/map/util.json           package util, 3 nodes, 3 edges
```

`periplus map --output one.json` writes the same map as one file.

An edge lives in the sheet of the node it leaves: `main` calls `util.Help`, and that edge is in
`@root.json`. `periplus check-map` prints `... matches the map schema`. A name that neither the
rutter nor a rutter it depends on declares stops `validate` and `map` with exit 19:

```
app/rules/units.yaml: units lists no.such, which neither app nor a rutter it depends on declares
```

## One rule of each shape

A whole-file rule makes one node per file, at line 1. The id comes from a path value, which the
manifest computes from the file's path. The pattern is searched, its captures fill the template,
and then each normalize step and the case reshape the result:

```yaml python_text@0.1.0/pack.yaml
module:
  pattern: '^(?<path>.+)\.py$'
  template: '{path}'
  normalize:
  - {replace: '/__init__$', with: ''}
  - {replace: '/', with: '.'}
```

```yaml python_text@0.1.0/rules/python.yaml
- rule: module
  reads: file
  in: [python]
  match: {file: '**', filetype: python}
  id: {template: '{module}'}
  emits: [{node: {type: python.module}}]
  confidence: declared
```

A document that writes its own name takes its id from that key, not from its file's name. In a data
rule, `id: {from: {key: a.b}}` reads the value at that key path, in the entry `match.each` fires on
or in the whole file. A `template` beside it names the text `{value}`, among the names below, as
`'{area}/{value}'`; `normalize` runs last. A file with no such key, or with a list, a mapping or an
empty text there, makes nothing and lists `no id: the value under a.b is empty or not text`. A path with a star, a
template that does not name `{value}`, and a key source on a rule that is no data rule are refused
at load:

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

`recipes/monday.yml` is `cook.recipe::tomato_soup`, and a recipe that needs `tomato_soup` meets it.
A text rule cannot read the key: give it an internal node per file, by a path value, and let a map
rule carry its edges to the node the key names, as `migration/migration.yaml` of `drupal_basic`
does.

A whole-file rule may hold `values`, each a template over path values, settings values,
`file_stem`, the values before it and, under `match.each`, `key`, with `normalize` and `case` as
values have elsewhere. Its id and its edge ends may name them, and `file_stem` and `key` too; in
an end's list form, an each part's key fills `key` in place of the fire's; to name the fire's key
there too, give it a value, as `entry: {template: '{key}'}`, and name `{entry}`. An end may also
name its pattern's captures and the last segment of a key it reads; any other name is refused at
load, as it is in the id:

```yaml
  values:
    module: {template: '{app}/{area}/{file_stem}', normalize: [{replace: '/', with: '.'}], case: upper}
  id: {template: '{module}'}
```

With the settings value `app: shop` and a path value `area` of `lib`, `src/lib/one.sx` gets the
id `SHOP.LIB.ONE`. A value from a capture or an enclosing span is refused, since the rule has
neither. A value named `file_stem` or `key` is refused, since the engine gives those names. A
value, a path value or a settings value named as a capture of an end or the last segment of a key
it reads is refused too, since the end would fill that name from the file and the id from the
value. A name with no value for a file, as a path value whose pattern does not match, makes
nothing there: the id makes no node and lists no row, and so does a `from: []` end, while a key or
list end lists the row `the value under KEY is empty or not text`.

This rule fires on each job of a configuration file and links it to each step the job lists. The
end names the rule's value `job`, which holds the fire's key, `file_stem`, and the each part's key:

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
- {kind: job_runs, from: inv.job, to: inv.step}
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

`periplus validate inv` reports no problem. `config/orders.cfg` gives `inv.job::orders.nightly`
two `job_runs` edges at line 3, to `inv.step::orders.nightly|load` and
`inv.step::orders.nightly|send`.

`match.file` globs the file's stem, its name less its type's ending: `file: mission` reads
`mission.yaml`. A rule reads the files directly in each folder `in` names; a folder value needs
`/**` to reach those below. A text rule fires once per match of `match.text`, a regular
expression, on a file type read as text. The engine runs Python's `re`, so a look-ahead such as
`(?!tmp_)`, a look-behind of fixed width and a back-reference `\1` are accepted in `match.text`, a
split's `on`, `name_matches`, `id_matches` and a normalize `replace`; a look-behind of varying width
is refused. To read a column by position, anchor it: `'(?m)^[^,\n]*,(?<key>[^,\n]+)'` reads the
second. A rule names one `filetype`, so a stack that holds one thing in files of
several types writes one rule per type.
Two endings that share sections and spans can be one file type listing both endings, as
`code: {endings: [inc, theme], reader: text}`; then one rule reads both. `match.ending: theme`
keeps one of them, and a path value such as `ext: {pattern: '\.(?<ext>\w+)$', template: '{ext}'}`
tells them apart in an id.
One rule reads one way: to read a tree type's files as text too, declare a
second type on that ending under `files.types`, as `php_basic` declares
`php_text: {endings: [php], reader: text}`; each rule takes its own type's path values and
sections, and two types read alike are refused, so a rutter beside `php_basic` declares `php_text`
again to add its path values and sections. A text
rule's node sits at the match's line, its id a template over captures, path values and
`file_stem`, which a value's template may name too; a value named `file_stem` is refused:

```yaml python_text@0.1.0/rules/python.yaml
- rule: class
  reads: file
  in: [python]
  match: {file: '**', filetype: python, text: '(?m)^class[ \t]+(?<name>\w+)'}
  id: {template: '{module}.{name}'}
  emits: [{node: {type: python.class}}]
  confidence: declared
```

A capture of an optional group that took no part in the match fills a template as empty text,
when another capture the template names took part: in an id, a value, an attribute, a binding or
an edge end. Only a capture counts. A value, a path value or a settings value the template names
does not, so `{v}{sub}`, with the value `v` set and `sub` untaken, makes nothing. With `text: 'create\("(?<pkg>\w+)(?:\.(?<sub>\w+))?"\)'` and
`to: {template: 'x:{pkg}{sub}'}`, one rule ends `create("alpha")` at `x:alpha` and
`create("alpha.beta")` at `x:alphabeta`. A template where no capture it names took part makes
nothing and leaves no skipped row, as an end that names the capture directly does: `x:{sub}`, or
`{module}.{sub}` with a path value, on `create("alpha")`. A capture that took part and matched
empty text still makes nothing in an id, attribute or edge template. An edge end whose template
makes nothing lists a skipped row only when every name it lacks has a value, an empty one. When
one of them has no value, as an untaken capture or a value nothing gave, the end lists no row. So
`{a}{sub}`, with `a` taken and empty and `sub` untaken, lists none.

A tree reference rule's template end fills the groups of its `name_matches` patterns the same way.
With `pattern: '\$this->(?<member>\w+)|\$(?<var>\w+)'` on the call's object, one rule with
`to: {template: '{enclosing_type}::{member}{var}::{method}'}` ends `$this->mailer->send()` at
`...Page::mailer::send` and `$other->send()` at `...Page::other::send`. A template where no group it
names took part makes nothing, and lists the skipped row "the code does not say the var of
`$this->mailer`, so the map has no edge".

Values reshape a capture before an id or an attribute uses it. In Typer, a command with no
written name takes its function's name, lowercased, with dashes for underscores:

```yaml typer_text@0.1.0/rules/commands.yaml
values:
  command:
    from: {capture: fn}
    normalize:
    - {replace: '^.*\.', with: ''}
    - {replace: '_', with: '-'}
    case: lower
```

A `replace` pattern may name a path value or a settings value as `{name}`. The engine fills in the
value as literal text, escaped, so a dot in the value matches only a dot. With the settings value
`app_prefix: shop`, `{replace: '^{app_prefix}\.', with: ''}` turns `shop.cart.Basket` into
`cart.Basket`. The `with` text may name one too, filled in as written: `with: '{app_prefix}-'`
gives `shop-`. Everything else in `with` is literal text, a lone `$` and a backslash included, so
`with: '\{app_prefix}'` gives `\{app_prefix}` and fills nothing in. `with` never fills a group of
the `replace` pattern, so a reference in it to a group that pattern has, as `$1`, `${a}`, `\1`,
`\g<a>` or `$0`, is refused when the pack loads. Text that names no group of the pattern stays
literal, as `$5.00`, `$$1`, or `${app_prefix}` with the value filled in. To write a literal `$1`
beside a pattern that has a group 1, make that group non-capturing, `(?:...)`. To move a part,
capture it in the rule's pattern and write it as `{name}` in the template, or split the step: `{replace: '(?:^|(?<=/))\./', with: ''}` drops each `./`, where
`'(^|/)\./'` with `'$1'` is refused.
There is no way to write the text `{app_prefix}` in `with` while `app_prefix` is a value. A path value's own normalize may name settings values only. A name that is neither
is refused when the pack loads: exit 26 for a rule, exit 19 for a path value. A quantifier such as
`{2}` stays a quantifier. A brace after an odd number of backslashes stays literal, so
`'^\{node}/'` matches the text `{node}/` of a route placeholder.

A quantifier after `{p}` binds to the value's last character only, so `^{p}+` repeats that one
character; write `(?:{p})+` to repeat the value. A value of digits written inside braces, as
`x{{n}}`, becomes a quantifier.

A step naming a value a file lacks, in its pattern or its `with` text, does not run on that
file. Neither does a step whose pattern does not compile once filled in, as `[{p}]` with an empty
value; that one lists a skipped row, at line 1, for each rule and file the rule fires on. An
import's step lists one only for a rule that reads the imports. An id pattern is checked the same
way: the pack loads whatever the value, and where the filled pattern does not compile the rule
makes no node and lists a skipped row at its first match in the file.

A binding rule names what a file's imports bind. It emits only bindings, has no id, writes nothing
to the map, and serves no tree rule. Its values pick the bound name and target from one capture:

```yaml python_text@0.1.0/rules/python.yaml
values:
  bound: {from: {capture: spec}, normalize: [{replace: '^\w+[ \t]+as[ \t]+', with: ''}]}
  orig: {from: {capture: spec}, normalize: [{replace: '[ \t]+as[ \t]+\w+$', with: ''}]}
emits: [{binding: {name: '{bound}', target: '{source}.{orig}'}}]
```

An end or an id with `resolve` runs its steps in order on the written name; the first that holds
gives it. `bound_first_segment` holds when the file binds the first segment; `prefix_with: module`
always holds. An edge end with `on_miss: unresolved` that no rule maps becomes an unresolved node,
which records the rule and the name searched for. Without `on_miss`, the end is a referenced node:

```yaml typer_text@0.1.0/rules/apps.yaml
emits:
- edge:
    kind: mounted_under
    from: this_node
    to: {from: {capture: parent}, resolve: [bound_first_segment, {prefix_with: module}], separator: '.', on_miss: unresolved}
```

An end whose thing the code does not name takes `on_miss: unknown_boundary` instead, as a method of
a value whose type the code does not write. A rule that knows what it reaches writes
`boundary: {into: {template: <name>, type: <type>}, kind: <edge kind>}` on the end. The end then
reads `boundary` and gets an edge of that kind to the into node. The into type is declared
`boundary: true`: a node of it, or of a type below it, reads `boundary` whenever an edge reaches it,
and a rule that emits one as a node is refused. A mapped end gets no mark and no into edge.

A general rutter marks, and a specific rutter that depends on it identifies. Both rules emit the
same edge, so the map keeps one end node and one edge, with both rules in the provenance. The
general rutter names nothing of the specific one:

```yaml
# general@0.0.1, map rule: a call to a function no file declares
to: {template: 'gen.function::{callee}', on_miss: unknown_boundary}
# specific@0.0.1, which depends on general: the call to config enters its API
node_types: [{name: spec.api, id_namespace: spec.api, boundary: true}]
edge_kinds: [{kind: enters, from: gen.function, to: spec.api}]
to: {template: 'gen.function::config', boundary: {into: {template: config, type: spec.api}, kind: enters}}
```

`periplus affected spec.api::config --depth 2` then lists the config end and each function that
calls it.
When rules mark one end differently, mapped beats boundary, boundary beats unresolved, unresolved
beats unknown boundary, and any mark beats referenced, whatever the rule and file order.

Two rules may give one id two types. A type declared below the other with `parent` wins, so a rule
that types a class as a form refines what the class rule found. Types on different branches of one
ancestor, such as two kinds of form, give the node the nearest type they share. Its
`type_conflict` attribute names each candidate as `<type> by <pack>/<rule>`. An edge only a
candidate type could carry is not written, and the map report's Type conflicts section lists the
node and counts those edges. A boundary classification that reaches such a node changes no type,
and adds its type to the list as `<type> by <pack>/boundary.<group>`. Only the engine writes
`type_conflict`: a rule that names it refuses the map with exit 19. Types that share no ancestor
are two things under one id, and refuse the map with exit 21. The message names the id, the
types, and each rule that found it, with its file and line. Here the rule `item` reads
`item bolt` and the rule `part` reads `part bolt`, and both types mint ids in `inv.item`:

```text
error 21: inv.item::bolt was found as inv.item, inv.part, which do not lie on one type chain; made by inv/item at notes/stock.note:1, inv/part at notes/stock.note:2; two things share one id: either a rule's id reaches too wide, or the types need one parent
```

Narrow one rule's id, or declare one type below the other with `parent`. An edge whose end a rule
found as a type its kind does not allow there refuses the map with exit 22. The message names
the edge, the type the kind allows, the type found, and each rule that made the edge, with its
file and line:

```text
error 22: the edge kept_with from inv.item::bolt to inv.item::shelf needs inv.item::shelf to be one of inv.item, and it is inv.bin; made by inv/kept_with at notes/stock.note:1; the types the kind kept_with declares in inv at its to end do not allow inv.bin: either the rule reaches too wide, or the kind is declared too narrow
```

Narrow the rule, or add the type to the kind's `from` or `to`.

Sections are spans of a file type's text that a text rule does not read. A match that starts
inside one gives nothing, unless the rule lists its name, as `match: {reads_sections: [string]}`. Python's sections are its strings and its comments, the first being:

```yaml python_text@0.1.0/pack.yaml
sections:
- name: long_string
  open: '(?<mark>"""|'''''')'
  close: '{mark}'
```

A match that starts outside a comment may run through one, so give each comment section
`blank: true`: [Comments](rutter-author-guide-text.md#comments).

Confidence is declared per rule. It takes one of three values, strongest first:

- `declared`: the file states the thing. A `use Acme\Widget;` line declares the import.
- `inferred`: a convention or a resolved reference gives it. A class named `WidgetTest` is a test by
  naming convention.
- `mentioned`: the link rests only on a name written as text. A string `'widget.settings'` that
  equals a known id, a route name compared in a condition, a selector such as `'.widget-form'` in
  a script, or `widget` inside the name `widget_form_alter`.

When rules at different confidences draw the same node or edge, the map keeps one provenance row
per rule, so a `declared` row is never replaced by a `mentioned` one.

### The type of an end no rule found

An end no rule found takes the type its id names: a type its edges claim whose id namespace is the
one the id begins with. Name the type in one of two ways. Give a bare template its `type`, or
write the whole id, its namespace first. Both work on a kind whose types at that end have several
namespaces:

<!-- example typed-ends: .periplus/packs/chain@0.0.1/rules/chain.yaml -->
```yaml
node_types:
- {name: chain.ship, id_namespace: chain.ship}
- {name: chain.anchor, id_namespace: chain.anchor}
- {name: chain.boat, id_namespace: chain.boat}
edge_kinds:
- {kind: tows, from: chain.ship, to: [chain.anchor, chain.boat]}
rules:
- rule: ship
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ship (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: chain.ship}}]
  confidence: declared
- rule: tows_boat
  reads: map
  match:
    node_type: chain.ship
    where: [{id_matches: '^chain\.ship::(?<name>\w+)$'}]
  emits: [{edge: {kind: tows, from: this_node, to: {template: 'B{name}', type: chain.boat, on_miss: unresolved}}}]
  confidence: declared
- rule: tows_boat_whole
  reads: map
  match:
    node_type: chain.ship
    where: [{id_matches: '^chain\.ship::(?<name>\w+)$'}]
  emits: [{edge: {kind: tows, from: this_node, to: {template: 'chain.boat::C{name}', on_miss: unresolved}}}]
  confidence: declared
```

`periplus validate chain` reports no problem. `ship Alpha` in a `.fleet` file gives two unresolved
nodes, `chain.boat::BAlpha` and `chain.boat::CAlpha`, each of type `chain.boat`. A whole id under
a namespace the end does not allow, as `chain.ship::C{name}` here, is refused at load with exit 26:
"the template at the to end of tows names the id namespace chain.ship, which no type the end
allows has".

An end that names no type, on a kind whose types at that end include two that share the end's id
namespace and lie on no one type chain, is refused at load with exit 26. Here `chain.anchor` and
`chain.boat` both mint ids in `chain.boat`, so `{template: 'chain.boat::B{name}'}` would give
whichever sorts first: "the template at the to end of tows names the id namespace chain.boat,
which chain.anchor and chain.boat share and which lie on no one type chain: name the end's type
with type or types". An end that names its type takes that type alone. A declaration rule's
`{from: qualified_name}` end and an annotation rule's `{template: ...}` end take `type` too, as
`{from: qualified_name, type: php.interface}`.
The first takes `on_miss: unresolved` as well, for a name no rule declares.

## A rule never guesses

A rule states only what the project's code writes, or what a rutter lists: a table, a boundary
list, a hook or event name list, or a framework's placeholder pattern. A rule guesses when it
makes a node, or picks a target, a type or an owner, from a naming pattern, a position or a
likeness, with nothing written and nothing listed that says so. A guess hides the gap it covers.

A name the code writes that no rule lists stays in the map as it is: unresolved at the name
written, or an unknown boundary when a variable holds it. Such a find is the signal that a rutter
or a list entry is missing, and the next rule closes it.

Not guesses: a function `mymod_form_alter` matched to the hook `form_alter` a rutter lists; a
service id written as text; a class named in a `use` statement; a convention the framework applies
itself, whose target the rutter lists or the code writes.

<!-- example never-guess: .periplus/packs/chores@0.0.1/rules/steps.yaml -->
```yaml
node_types:
- {name: chores.step, id_namespace: chores.step}
- {name: chores.task, id_namespace: chores.task, boundary: true}
edge_kinds:
- {kind: runs_task, from: chores.step, to: chores.task}
rules:
- rule: step
  reads: file
  in: [jobs]
  match: {file: '*', filetype: chore, text: '(?m)^step (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: chores.step}}]
  confidence: declared
# Right: the step's first part is a task only when the table lists it.
- rule: step_runs_listed_task
  reads: map
  match:
    node_type: chores.step
    where:
    - {id_matches: '^chores\.step::(?<task>[a-z]+)_\w+$'}
    - {in_table: {table: tasks, capture: task}}
  emits: [{edge: {kind: runs_task, from: this_node, to: {template: '{task}', type: chores.task}}}]
  confidence: inferred
```

The pack lists `tables: {tasks: {build: build, deploy: deploy}}`. `step build_site` and
`step clean_cache` in a `.chore` file give the two steps and one edge, to the boundary node
`chores.task::build`. The wrong shape drops the `in_table` condition. It gives a second edge to
`chores.task::clean`, a task nothing lists or writes, built from the start of a step's name.

### A call counts when the code types its object

`$x->send('shipped')` says nothing of what `$x` is. The method's name and the variable's name are
not proof. The proof is written near by: a declared parameter or property type, a `use` import, a
listed base class, the value a variable is assigned. Read the call and the proof apart, and join
them in the map:

1. A file rule keeps each call as an internal node named by its method and its object.
2. A second file rule gives that node an edge to the text it names, at the call's line. Its end is
   internal too, so a call nobody proves leaves nothing in the map.
3. A map rule walks from the object to its written type, looks the type up in a table, and only
   then makes the edge.

<!-- example typed-receiver: .periplus/packs/shop@0.0.1/rules/mail.yaml -->
```yaml
node_types:
- {name: shop.send_call, id_namespace: shop.send_call, internal: true}
- {name: shop.template_name, id_namespace: shop.template_name, internal: true}
- {name: shop.template, id_namespace: shop.template}
edge_kinds:
- {kind: names_template, cause: none, from: shop.send_call, to: shop.template_name}
- {kind: sends_template, from: php.method, to: shop.template}
rules:
# Every send('x') call on a variable, with the object it runs on. Not a finding yet.
- rule: send_call
  reads: file
  in: [source]
  match:
    declaration: member_call_expression
    name_child: object
    filetype: php
    where:
    - name_matches: {child: object, pattern: '\$\w+'}
    - name_matches: {child: name, pattern: 'send'}
  id:
    from: [enclosing_type, enclosing_method, declared_name]
    template: '{enclosing_type}::{enclosing_method}::{declared_name}'
  emits: [{node: {type: shop.send_call}}]
  confidence: declared
- rule: send_call_names
  reads: file
  in: [source]
  match:
    reference: member_call_expression
    name_child: name
    filetype: php
    where:
    - name_matches: 'send'
    - name_matches: {child: object, pattern: '(?<object>\$\w+)'}
  emits: [{edge: {kind: names_template, from: {template: '{enclosing_type}::{enclosing_method}::{object}'}, to: {from: {argument: 0}, types: [shop.template_name]}}}]
  confidence: declared
# The code types the parameter, and the table lists the type: now it is a finding.
- rule: sends_template
  reads: map
  match:
    node_type: shop.send_call
    where: [{id_matches: '^shop\.send_call::(?<class>[^:]+)::(?<method>[^:]+)::(?<object>\$\w+)$'}]
    follow:
    - node: 'php.parameter::{class}::{method}::{object}'
    - edge: parameter_typed_as
    - id_matches: '^php\.parameter_type::[^:]+::\$\w+::(?<type>.+)$'
    - in_table: {table: mailers, capture: type}
    - node: 'shop.send_call::{class}::{method}::{object}'
    - edge: names_template
    - place: edge
    - id_matches: '^shop\.template_name::(?<template>.+)$'
    - node: 'php.method::{class}::{method}'
    unless: [[{node: 'php.local_variable::{class}::{method}::{object}'}]]
  emits: [{edge: {kind: sends_template, from: matched_node, to: {template: '{template}', types: [shop.template]}}}]
  confidence: declared
```

<!-- example typed-receiver: src/Order.php -->
```php
<?php

namespace Shop;

use Acme\Mailer;

class Order {

  public function ship(Mailer $courier, $mailer) {
    $courier->send('shipped');
    $mailer->send('lost');
  }

}
```

The pack depends on `php_basic` and lists `tables: {mailers: {Acme\Mailer: mailer}}`. The map
holds one `sends_template` edge, from `Shop\Order::ship` to `shop.template::shipped`, at line 10.
`$mailer->send('lost')` gives none, though the variable is named for a mailer: its type is not
written. `php_basic` keeps its call site, so the call is not lost. The `unless` leaves out a
parameter the method assigns again, since the written type no longer says what it holds.

To drop a node a file rule made, unless the map proves it, give the map rule the proof under
`unless` and emit `withhold: this_node`. Such a rule runs before every other map rule and reads
only what file rules made. It withholds nodes, not edges.

## How to check a rutter

```
$ periplus validate python_text
$ periplus validate typer_text
$ periplus validate speckitty
$ periplus status
$ periplus map --output map.json --format json >report.json
```

`validate` checks each file of a rutter against the two schemas, then runs the checks
`periplus map` runs before it reads a source file. Inside a project it uses the project's
settings values and folders. When the project pins the rutter, or a rutter that depends on it,
and every pinned rutter's dependencies resolve, it runs them on every pinned rutter, as `map`
does; otherwise on the rutter and the rutters it depends on. A pinned rutter finds its
dependencies by the project's pins, as in `map`. Each problem `map` finds in the pinned
rutters' dependencies is reported once, as `map` refuses the project for it: a dependency not on
the rutter search path, a name two directories carry, a manifest that cannot be read, or a
dependency cycle. A rutter whose own dependencies are not all found gets no rule checks. A
rutter with a schema error is refused for it before its rules are checked, by `map` as by `validate`, so fix the schema errors
first and run `validate` again; the problems of the other rutters are still reported, and the
exit status is not 0. Each key that names a tree node type or a field, in a rule file or in
`pack.yaml`, is checked against the grammar that reads it: a name the grammar does not define,
such as a misspelt one, is refused with exit 26, and the message names the rule or the file, the
key, the name and the grammar. A key read as a field, such as a declaration rule's `name_child`
written as a string, refuses a name that is no field. A key that reads a child by field, else by
node type, such as a `name_child` list, refuses a name that is neither. A supertype, such as
`expression` in some grammars, is the type of no node, so a key that compares a node's type
refuses it. `body_child` names the node type of the holder's body. A field name is accepted
there too, and it makes a holder whose body ends no walk to an enclosing holder; some bundled
rules use that. A schema error prints a value that is not text as JSON, as you write it in YAML,
such as `null` or `[{"group": "names"}]`. Two branches of the schema that find one fault at one
place give one error. With `--format json`, each schema error holds `file`, `pointer`,
`keyword`, `message`, `context` and `hint`. The `hint` is empty except for a fault in the
`boundary` block, where it gives the shape to write, as
`write boundary: {<group>: {type: <node type>, ancestry: [<edge kind>], names: {<name>: <node type or ~>}}}`;
`status` shows which rutters the
project matched, and from where; `periplus spec <pack>` prints the schemas, what the rutter's
manifest declares and inherits, and each name a rule may use: folders, file types, path values,
spans with their captures, values, tables, node types, edge kinds and attributes with their
marks, each with the rutter that declares it. In the map report, `not_executed` stays empty, since a rule the
engine cannot run stops the map with exit 26; `problems` lists what the run could not do, `unlisted` the folders it could not list: each
should be empty. `unread` lists the files in the rules' folders that no rule read. No rule reads a
file under `.periplus` or under a `.git` folder, so none is listed. A
rule holding a key the schemas accept and the engine does not run stops the map with exit 26,
which names the rule and the reason;
[Tree references](rutter-author-guide-references.md) lists the keys. An unresolved end is a node in
state `unresolved`, counted in `counts.nodes_by_state`.

### Measure what a new rule added

Keep a copy of the map from before the rule with `periplus single`, map again, and compare the
two by rule. `single` writes any map, one file or split, as one file. `diff --by-rule` lists each change under the rule that made it, so a rule that added too much, or
nothing, shows at once:

```
$ periplus single --out before.map.json
$ periplus map
$ periplus diff before.map.json .periplus/map.json --by-rule
periplus diff
old: before.map.json (4 things, 2 edges)
new: .periplus/map.json (4 things, 3 edges)
header: cause_from_kinds, legend
things: 0 added, 0 removed, 0 changed, 0 moved
edges: 1 added, 0 removed, 0 changed, 0 moved
  added by kind: renders 1
by rule: 1 rule
mailer/renders_template_key: things 0 added, 0 removed, 0 changed, 0 reassigned, 0 moved; edges 1 added, 0 removed, 0 changed, 0 reassigned, 0 moved
  edges added:
    renders  php.method::App\Mail\Welcome::content -> laravel.view::emails.welcome
```

The rule is the one in [The second child of one type](rutter-author-guide-abilities.md#the-second-child-of-one-type).
`--limit 0` lists every row. [Navigating the map](navigation.md#diff) gives the other options.

## Adding a reference type

A reference is a use of a thing, such as a call. `python_text` states calls with one edge kind and
one rule; a tree rutter, with a [reference rule](rutter-author-guide-references.md). A kind name
takes no dot, so the kind is `calls`, not `python.calls`. Its end lists the types a call can reach:

```yaml python_text@0.1.0/rules/python.yaml
- kind: calls
  from: python.module
  to: [python.function, python.class, python.module]
```

The rule fires once per `name(` or `a.b(` outside a string or a comment, which the sections give.
Its id is the module, so each call is an edge from the module:

```yaml python_text@0.1.0/rules/python.yaml
- rule: call
  reads: file
  in: [python]
  match:
    file: '**'
    filetype: python
    text: '\.[ \t]*\w+(?:\.\w+)*\(|\b(?<callee>\w+(?:\.\w+)*)\('
  id: {template: '{module}'}
  emits:
  - edge:
      kind: calls
      from: this_node
      to: {from: {capture: callee}, types: [python.function, python.class, python.module], resolve: [bound_first_segment], separator: '.', on_miss: unresolved}
  confidence: inferred
```

The end resolves through the file's bindings only. A name whose first segment no import binds
resolves to nothing, and an end that resolves to nothing makes no edge. So a builtin such as
`print(`, a local or a parameter whose name no import binds, a method on an object such as
`self.save(`, a function of the same module, a `def` or `class` header, and a keyword against its
parenthesis, such as `if(`, `return(`, `raise(` or `import(`, give nothing. The first branch
consumes any name after a dot, as in `f().name(`, `x .name(` or a `.name(` that starts a line, and
captures nothing. An end whose capture is empty makes nothing. Patterns are Python `re`, so a
lookbehind of fixed width, such as `(?<!\.)`, is another way to pass over a name after a dot.

`types` lists the candidate types in order. The end lands on the first that a rule maps under the
resolved name; when none does, it is an unresolved node of the nearest parent the listed types
share, here `python.name`, searched for under that name: the call does not say whether the name is a
function or a class, so the node does not either. Types that share no parent need `on_miss_type`
([The type of an end no rule finds](rutter-author-guide-references.md#the-type-of-an-end-no-rule-finds-on_miss_type)). After `from shop.cli import Config`, `Config()` lands on the class. After `import json`,
`json.loads(` is unresolved: a library outside the project. A call on an imported Typer app,
`@app.command()` after `from .cli import app`, is a calls edge to the unresolved
`<package>.cli.app.command` name beside the command's `registered_on` edge.

An edge kind is one name in every rutter a project loads. Two rutters giving one kind different ends
or a different `groups`, `realizes` or `cause` refuse the map with exit 19, naming the kind and both files: `python_text` and `php_basic` each
declare `calls` and `contains`, so one project cannot load both. Give the types at each end of a
kind one id namespace, or a rule building that end from the kind's types is not executed. An end
filled only by whole ids, such as `{declared: <type>}`, may list types of different id namespaces.

An edge kind may set `groups: true` when its edge says the `from` end belongs to the container at
its `to` end, as a class belongs to its module, not that one uses or reaches the other:

```yaml
- kind: class_in_module
  from: php.class_like
  to: drupal.module
  groups: true
```

The map then lists the kind under `grouping_kinds`. A printed `periplus slice` stops at the
container: it shows the container once per start and does not walk on to its other members, and a
slice that starts at a container lists its members by type. Leave `groups` out, or set it `false`,
for a kind that relates two things as peers or as user and used. Two rutters that declare one kind
must agree on `groups` as on its ends. `periplus validate` refuses a value other than `true` or
`false`.

Give each node type and edge kind a `description`: one line of at most 200 characters, in the
words a developer would use. For a kind, say what the edge means read from its `from` end to its
`to` end; for a type, say what the node is:

```yaml
node_types:
  - name: drupal.service
    description: "a service declared in a module's services.yml"
edge_kinds:
  - kind: service_class
    from: drupal.service
    to: php.class_like
    description: "the service is built from that class"
```

Read the rules that emit the kind before you write its text, and say what they find, which may
be narrower or wider than the name. Say so in a few words when a rule finds the link by a naming
convention or by a name written in a string. The map carries the descriptions of the types and
kinds it holds under `legend`, and `periplus legend` and a printed `periplus slice` print them, so
an agent reading the map knows what a link means without opening the rutter. `periplus validate`
refuses a longer text or one with a line break. Two rutters that declare one kind with different
descriptions refuse the map with exit 19, as different ends do; a declaration without one agrees
with one that has it, and the map keeps that text.

An edge kind may set `realizes: true` when its `from` end is a concrete form of its `to` end: a
method that implements an interface method, a method that overrides another, a class that
implements an interface.

```yaml
- kind: implements_method
  from: php.method
  to: php.method
  realizes: true
```

When the `to` end is the code that carries out the `from` end, as a route's controller method or
a service's class, set `realizes: to`:

```yaml
- kind: handled_by
  from: drupal.route
  to: php.method
  realizes: to
```

The map lists the kind under `realizing_kinds`, or under `realizing_to_kinds` for `realizes: to`.
A walk in `slice`, or in `neighbors` and `affected` with `--raw`, that reaches the declared end
adds the concrete ends at the same hop, so the code behind a declaration costs no extra hop. The
walk by cause follows the realizing kind itself, so the concrete end is one hop further. `show`
lists them under `Realized by`. Leave it unset on a kind where one declared end gathers many concrete ends that are
peers more than forms, such as a parent class and its children.
Two rutters that declare one kind must agree on `realizes`. `periplus validate` refuses, with exit
16, a value other than `true`, `false` or `to`.

An edge kind may set `cause` to say which end sets off the other. Set `cause: from` when the
`from` end sets off or uses the `to` end, so the link runs forward, as a function calls another:

```yaml
- kind: calls
  from: php.function
  to: php.function
  cause: from
```

Set `cause: to` when the `to` end sets off the `from` end, so the link runs backward, as a hook
runs the function that implements it:

```yaml
- kind: implements_hook
  from: php.function
  to: app.hook
  cause: to
```

Set it too when the `from` end writes, changes or removes what the `to` end holds, as a function
writes a setting, unless a change to the `to` end breaks the `from` end too.

Set `cause: both` for that case. It is `to`, and a change to the `to` end reaches the `from` end
as well: an interface method and the methods that implement it, or a setting and the function that
writes it. `periplus neighbors` treats it as `to`. `periplus affected` follows it both ways:

- from an interface method, to the methods that implement it and to their callers;
- from one implementation, to the interface method and its callers, never to another
  implementation.

Ask which end a change passes from. `periplus affected` lists the reader of a setting for the
setting, and the setting, then its readers, for the function that writes it. A setting renamed
breaks the function that writes it too. So `reads_setting` is `cause: from` and `writes_setting`
is `cause: both`:

```yaml
- kind: writes_setting
  from: app.function
  to: app.setting
  cause: both
```

Set `cause: none` when neither end sets off the other and the edge says what a thing is or where
it belongs, as a field belongs to its storage:

```yaml
- kind: field_of
  from: app.field
  to: app.storage
  cause: none
```

Set `cause: touch` when the `from` end only points at the `to` end without running it, as a
template links to a page:

```yaml
- kind: links_to_page
  from: app.template
  to: app.page
  cause: touch
```

Left out, `groups: true` means `none`, `realizes: true` means `both`, `realizes: to` means `from`,
and any other kind is undeclared; nothing implies `touch`. The map lists each kind it holds under
`cause_from_kinds`, `cause_to_kinds`, `cause_none_kinds` or `cause_touch_kinds`, and one of cause
`both` under `cause_to_kinds` and `cause_both_kinds`; an undeclared kind is in none of them, and `periplus legend` ends a declared kind's line with `cause: <value>`.
`periplus validate` refuses, with exit 19, a grouping kind that declares a cause other than
`none`, and, with exit 16, any value other than `from`, `to`, `both`, `none` or `touch`. Two rutters that declare
one kind must agree on `cause`.

## Mark old code

A rule can mark code written in a way the project wants to change. The map then shows what holds
that code, what uses it, and which entrances reach it, so a fix is planned by its reach, not line
by line. This adds the reach to what a linter or an upgrade tool finds; it replaces neither.
Periplus ships opt-in bad-code rutters for some stacks, listed in
[Bundled rutters](rutters.md#bad-code-opt-in); for any other pattern, whoever knows the stack writes
the rules in the project's own rutter.

Three marks are the standard set, so skills and people share the words:

| Mark | Means | Edge kind | Attribute |
|---|---|---|---|
| `deprecated` | its owner will remove it or marks it deprecated; a removal version, where one exists, sets the priority | `uses_deprecated` | `deprecated` |
| `bad practice` | it was never right, such as a query joined from strings; the risk sets the priority | `uses_bad_practice` | `bad_practice` |
| `old code` | it was fine when written, and a better way exists now; fixing it is a choice | `uses_old_pattern` | `old_code` |

Sort a pattern in this order. Its owner announced removal or deprecation, with or without a date:
`deprecated`; if it is also a risk, add a `uses_bad_practice` edge to the same pattern node. It was
never right: `bad practice`. Otherwise: `old code`. A team may sort a style rule, such as a static
service call, another way; record the choice in a comment above the rule. A team may also add
its own mark the same way.

Each pattern is one `<pack>.pattern` node, named in plain words. Each edge kind has `cause: from`
and runs from the code that uses the pattern (a tree rule's `enclosing_declaration`) to the
pattern node. A map rule writes the attribute, with its `mark`, on each node with that edge. Write
one mark rule per node type the edge can start at, or one on a parent type, as `php.callable`,
when the edge kind and the attribute name that parent. A second file rule with the same match
emits the pattern node with `instead` and `removed_in`; a map rule cannot, as an edge only names
that node. On a tree reader that rule is a declaration match on the same node, its id from one
source, as `{from: declared_name, normalize: [{replace: '$', with: ' call'}]}`. A mark is a
pointer, not a verdict: a rule sees a shape, not the intent.

In this made-up language a task runs other tasks. The runner removes `shell_old` in 3.0, and it
hands its text to a shell, a risk. A joined query was never right. A fixed `wait` has a better way.

<!-- example old-code: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs: [job@0.0.1]
```

<!-- example old-code: .periplus/packs/job@0.0.1/pack.yaml -->
```yaml
pack: job
version: 0.0.1
depends: []
folders: {jobs: ./jobs}
files: {types: {job: {endings: [job], reader: text,
  spans: [{name: task, open: '(?m)^task (?<name>\w+)(?=\s*\{)', balance: ['{', '}']}]}}}
```

<!-- example old-code: .periplus/packs/job@0.0.1/rules/tasks.yaml -->
```yaml
node_types:
- {name: job.task, id_namespace: job.task}
edge_kinds:
- {kind: runs, cause: from, from: job.task, to: job.task, description: the task runs the other task}
rules:
- {rule: task, reads: file, in: [jobs], confidence: declared,
   match: {file: '*', filetype: job, text: '(?m)^task (?<name>\w+)'},
   id: {from: {capture: name}}, emits: [{node: {type: job.task}}]}
- {rule: runs, reads: file, in: [jobs], confidence: declared,
   match: {file: '*', filetype: job, text: '\brun (?<callee>\w+)'},
   values: {task: {from: {enclosing: task, capture: name}}}, id: {template: '{task}'},
   emits: [{edge: {kind: runs, from: this_node, to: {from: {capture: callee}}}}]}
```

<!-- example old-code: .periplus/packs/job@0.0.1/rules/marks.yaml -->
```yaml
node_types:
- {name: job.pattern, id_namespace: job.pattern, description: A way of writing code marked for change.}
edge_kinds:
- {kind: uses_deprecated, cause: from, from: job.task, to: job.pattern, description: the task uses a pattern its owner will remove}
- {kind: uses_bad_practice, cause: from, from: job.task, to: job.pattern, description: the task uses a pattern that was never right}
- {kind: uses_old_pattern, cause: from, from: job.task, to: job.pattern, description: the task uses a pattern that has a better way}
attributes:
- {name: deprecated, on: [job.task], mark: deprecated, description: The task uses a pattern its owner will remove.}
- {name: bad_practice, on: [job.task], mark: bad practice, description: The task uses a pattern that was never right.}
- {name: old_code, on: [job.task], mark: old code, description: The task uses a pattern that has a better way.}
- {name: instead, on: [job.pattern], description: What to write in place of the pattern.}
- {name: removed_in, on: [job.pattern], description: The version that removes the pattern.}
rules:
- {rule: shell_old, reads: file, in: [jobs], confidence: declared,
   match: &shell_old {file: '*', filetype: job, text: '\bshell_old\b'},
   values: &task {task: {from: {enclosing: task, capture: name}}}, id: {template: '{task}'},
   emits: [{edge: {kind: uses_deprecated, from: this_node, to: {template: shell_old, type: job.pattern}}}]}
- {rule: shell_old_risk, reads: file, in: [jobs], confidence: declared, match: *shell_old, values: *task,
   id: {template: '{task}'},
   emits: [{edge: {kind: uses_bad_practice, from: this_node, to: {template: shell_old, type: job.pattern}}}]}
- {rule: shell_old_advice, reads: file, in: [jobs], confidence: declared, match: *shell_old,
   id: {template: shell_old}, emits: [{node: {type: job.pattern}},
     {attribute: {name: instead, template: run with a list of arguments}}, {attribute: {name: removed_in, template: '3.0'}}]}
- {rule: joined_query, reads: file, in: [jobs], confidence: declared,
   match: {file: '*', filetype: job, text: '\bquery "[^"]*" \+'}, values: *task, id: {template: '{task}'},
   emits: [{edge: {kind: uses_bad_practice, from: this_node, to: {template: joined query, type: job.pattern}}}]}
- {rule: fixed_wait, reads: file, in: [jobs], confidence: declared,
   match: {file: '*', filetype: job, text: '\bwait \d'}, values: *task, id: {template: '{task}'},
   emits: [{edge: {kind: uses_old_pattern, from: this_node, to: {template: fixed wait, type: job.pattern}}}]}
- {rule: mark_deprecated, reads: map, confidence: declared,
   match: {node_type: job.task, follow: [{edge: uses_deprecated}]}, emits: [{attribute: {name: deprecated, template: 'yes'}}]}
- {rule: mark_bad_practice, reads: map, confidence: declared,
   match: {node_type: job.task, follow: [{edge: uses_bad_practice}]}, emits: [{attribute: {name: bad_practice, template: 'yes'}}]}
- {rule: mark_old_code, reads: map, confidence: declared,
   match: {node_type: job.task, follow: [{edge: uses_old_pattern}]}, emits: [{attribute: {name: old_code, template: 'yes'}}]}
```

<!-- example old-code: jobs/report.job -->
```text
task nightly { run send_report }
task send_report { run fetch_rows; shell_old "mail " + to }
task fetch_rows { wait 5; query "select * from rows where day=" + day }
```

`periplus validate job` reports no problem. After `periplus map`, the mark lists both tasks,
`send_report` with its two marks, and `affected` shows what reaches the old shell call:

```text
$ periplus find --mark 'bad practice'
periplus find: 2 things (2 main), 0 matching edges
main by type: job.task 2

job.task::fetch_rows  job.task  mapped  jobs/report.job:3  [bad practice]  [old code]
      | task fetch_rows { wait 5; query "select * from rows where day=" + day }
job.task::send_report  job.task  mapped  jobs/report.job:2  [bad practice]  [deprecated]
      | task send_report { run fetch_rows; shell_old "mail " + to }
$ periplus affected job.pattern::shell_old --depth all
periplus affected job.pattern::shell_old
set off by:   2 hops, 2 things
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A; :N is line N of the file of the row above
shell_old  job.pattern  mapped  start  jobs/report.job:2
  send_report  job.task  mapped  uses_bad_practice (rev)  :2  [bad practice]  [deprecated]
    nightly  job.task  mapped  runs (rev)  :1
```

`periplus show job.pattern::shell_old` prints `attribute removed_in: "3.0"`. After a fix,
`periplus diff` of the old and new maps lists the edges to the pattern as removed. A pattern no
rule names is not marked, so no mark is no proof that the code is clean.

## What the format cannot say today

- Python's scopes, in bindings. A binding holds for the whole file and the later one wins, so a
  name imported twice with a use between, a name rebound after its use, and a function-local
  import unlike the module's binding of that name all take the file's last binding. A name that
  shadows an import is not seen, so a parameter, an assignment, a for target, a with or except
  name, or a comprehension variable gives a false edge: after `from os import path`,
  `for path in paths: path.exists()` gives one to os.path.exists. An import of three dots or more
  binds nothing. An aliased `Typer` is missed, and any `x.Typer(` makes an app, whatever module
  `x` is. Python reads scopes, so Python and the rutter differ on a name a `def` rebinds, an
  import inside an `except` handler, and two calls on one line whose names end in the same segment.
- One registration per id. Two that build one id give one node or edge with two locations, and an
  attribute whose values differ holds both. In spec-kitty, `cli/commands/__init__.py` registers
  `next` twice and mounts `doctor` twice, and `mission_type.py` registers `list` on two functions.
- A form the patterns do not read gives nothing: a keyword value with nested braces or brackets,
  a call nested two deep, or a quote escaped in a text literal; a mount whose first argument is a
  call, `add_typer(typer.Typer(), ...)`; an import continued with `\` or followed by `;`, losing
  the names after it; more than three names in an import list, because `python_text` keeps one
  rule per position where `match.split` would cut the list into items; a call with a space before its
  parenthesis, `helper (x)`, or in an f-string, `f"{helper(x)}"`, which the string section hides.
- A command decorator the patterns miss: more than two decorators before its `def`, a blank line or
  comment between them, one continued with `\`, or an apostrophe in a comment in its arguments.
- A method, a nested function or a base class. A text rule sees text, not scopes, so every call
  is from the module, and a method call on an object gives nothing.
- In these text rutters, stacked decorators take one rule per depth and an import list one rule
  per position. Neither is a limit of the format: `match.split` cuts a list into items
  ([Every item of a list in one value](rutter-author-guide-abilities.md#every-item-of-a-list-in-one-value)),
  and a tree rule's `match.each` fires once per member of a repeating field, such as a class's
  decorators.
- An edge from a text rule whose two ends are both templates. One end must be `this_node`, which
  takes no `on_miss`, so a mount is stated by two rules, one for each end.
- An edge from a whole-file rule on a text file. A template's edge is a text rule on `\A`.
  A word such as `\bexport\b` in its place fires the edge once per word.
