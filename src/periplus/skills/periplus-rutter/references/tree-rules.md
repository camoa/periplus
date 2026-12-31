# Tree rules

A file type with `reader: tree` is read as a parse tree, by the grammar its rutter pins. Two rule
shapes read it:

- A **declaration rule**, `match: {declaration: <node type>, name_child: <field>, filetype: <type>}`,
  makes a node for each tree node of that type. Its id reads sources such as `declared_name`,
  `enclosing_type` or `{docblock: <pattern>}`.
- A **reference rule**, `match: {reference: <node type>, name_child: <field>, filetype: <type>}`,
  makes an edge for each use, such as a call. It has no `id`; its edge starts at
  `enclosing_declaration`, and its end resolves the written name through the file's imports.
  `name_child: itself` reads the matched node as the name, for a name the grammar gives a node type
  of its own, as Go's `type_identifier`: one rule then reads every place the code writes it.

Both take a `where` list of conditions. Before writing one, run `periplus spec <pack>` on a
bundled tree rutter, as `php_basic` or `go_basic`. It lists the rutter's file types, node types
and edge kinds, and prints the directory that holds its rules.

## Pin the grammar

A new tree rutter pins its grammar in full, so the engine guesses no name:

```yaml
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: tsx
  grammar_version: "0.23.2"
  distribution: tree-sitter-typescript
  module: tree_sitter_typescript
  function: language_tsx
```

Take each name from the grammar's own package, never from memory. `distribution` is its name on
PyPI. Pin it with `grammar_version`, run `periplus grammars install`, and read the folder
`periplus status` lists under Grammars, or the Python environment when it says `present in
environment`: `module` is the package in it, and `function` is one of
the `language_` functions that module defines. A wrong module or function is refused with exit 28,
`cannot be imported`, naming what is missing.

## Find the names of the grammar

No page lists a grammar's node types and fields. Print the tree of a small sample file with the
pinned grammar and read them off. Each parenthesis opens a node type; a word before a colon is a
field. With the Python package of the grammar installed, or its folder from `periplus status` on
`PYTHONPATH`:

```text
python3 -c "import sys, tree_sitter as ts, tree_sitter_go as g; print(ts.Parser(ts.Language(g.language())).parse(open(sys.argv[1], 'rb').read()).root_node)" sample.go
```

A node type or field the grammar does not define is refused with exit 26, and so is a supertype
where a node type is read. A field name is accepted in `body_child`, in `name_child` lists and in
`name_matches` without `nth`. A declaration rule's string `name_child`, and the `field` of a
`within` entry, take a field only. A field read on a known node type, as these two, an id source,
`identity.namespace.name_child`, `identity.attribute.arguments` and `argument_name`, is also
refused when the grammar rules that field out on that type.

## Pass a match only inside, or outside, some code

`within: [<node type>, ...]` passes a match only when one of the tree nodes from its parent up to
its nearest holder has one of the types. `not_within` passes it only when none has. Two rules then
split a call in a method's own body from one in a closure inside it, in place of a twin rule that
catches the other case. The climb reads one holder, so two `within` conditions that each name only
holder types, with none shared, as `[function_definition]` and `[class_definition]` in Python, are
refused at load with exit 26. For a function in a method, take the method from `enclosing_type`.

On a reference rule, five more conditions read what the code writes about a name at the match, as
the manifest's `grammar.flow` block says the language writes it:
`tested: {child: object, as: class}` (the test that holds there, as an `instanceof` around it),
`not_tested: {child}`, `bound_by: {child, types, as}` (every binding that may give the name its
value there), `maybe_bound_by: {child, types}` (one of them) and `ever_bound_by: {child, types}`
(one anywhere in the scope). Type a receiver with them, never with one node per variable: a
variable has two types in one method. `php_basic`'s `edges/receivers.yaml` is the worked example,
and the author guide's "What holds at a place" has a full rutter.

An entry may name a field: `{type: <node type>, field: <field>}` is met when the climb reaches a
node of that type from its child in that field. Use it to tell the left side of an assignment, a
write, from the right side, a read. `not_within: [<assignment type>]` alone would drop the reads
too. `direct: true` asks that the match be that child itself; read the grammar's tree first. Go's
`left` holds an `expression_list`, so with `direct` no write is passed over:

<!-- example within: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - go_basic@0.1.2
  - kit@0.0.1
values:
  go_module: example.com/app
```

<!-- example within: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: [go_basic]
```

<!-- example within: .periplus/packs/kit@0.0.1/rules/settings.yaml -->
```yaml
node_types:
- {name: kit.setting, id_namespace: kit.setting}
edge_kinds:
- {kind: reads_setting, from: go.function, to: kit.setting, description: the function reads that field of conf}
rules:
- rule: reads_setting
  reads: file
  in: [go_source]
  match:
    reference: selector_expression
    name_child: field
    filetype: go
    where:
    - name_matches: {child: operand, pattern: conf}
    - name_matches: {child: field, pattern: '(?<key>\w+)'}
    - not_within: [{type: assignment_statement, field: left}]
  emits: [{edge: {kind: reads_setting, from: enclosing_declaration, to: {template: '{key}', types: [kit.setting]}}}]
  confidence: declared
```

<!-- example within: shop/shop.go -->
```go
package shop

var conf struct{ Rate, Limit int }

func Set() {
	conf.Rate = 2
}

func Get() int {
	return conf.Limit
}
```

`periplus validate kit` reports no problem. The map holds one `reads_setting` edge, from
`go.function::example.com/app/shop.Get` to `kit.setting::Limit` at line 10. `conf.Rate = 2` is a
write, so it makes nothing.

### `with`: test another child of that node

One node type may hold several operators, as `delete conf.k`, `typeof conf.k` and `!conf.k`. An
entry with a field may add `with: {field: <field>, kind: <node type>}`, `with: {field, text:
<pattern>}`, or both. The entry is then met only when that node has a child in the `with` field of
that kind, whose whole text matches the pattern:

<!-- example within-with: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - js_basic@0.0.4
  - kit@0.0.1
```

<!-- example within-with: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: [js_basic]
```

<!-- example within-with: .periplus/packs/kit@0.0.1/rules/settings.yaml -->
```yaml
node_types:
- {name: kit.setting, id_namespace: kit.setting}
edge_kinds:
- {kind: reads_setting, from: js.function, to: kit.setting, description: the function reads that key of conf}
- {kind: removes_setting, from: js.function, to: kit.setting, description: the function deletes that key of conf}
rules:
- rule: reads_setting
  reads: file
  in: [js_source]
  match:
    reference: member_expression
    name_child: object
    filetype: javascript
    where:
    - &conf {name_matches: conf}
    - &key {name_matches: {child: property, pattern: '(?<key>\w+)'}}
    - not_within:
      - {type: unary_expression, field: argument, direct: true, with: {field: operator, kind: delete}}
  emits: [{edge: {kind: reads_setting, from: enclosing_declaration, to: {template: '{key}', types: [kit.setting]}}}]
  confidence: declared
- rule: removes_setting
  reads: file
  in: [js_source]
  match:
    reference: member_expression
    name_child: object
    filetype: javascript
    where:
    - *conf
    - *key
    - within:
      - {type: unary_expression, field: argument, direct: true, with: {field: operator, kind: delete}}
  emits: [{edge: {kind: removes_setting, from: enclosing_declaration, to: {template: '{key}', types: [kit.setting]}}}]
  confidence: declared
```

<!-- example within-with: app/conf.js -->
```js
function reset() {
  delete conf.rate;
}

function check() {
  return typeof conf.limit;
}
```

`periplus validate kit` reports no problem. The map holds a `removes_setting` edge from
`js.function::app/conf.js:reset` to `kit.setting::rate` at line 2, and a `reads_setting` edge from
`js.function::app/conf.js:check` to `kit.setting::limit` at line 6. Without `with`, the entry
would pass over the `typeof` read too.

### `{name}` in a `with` text

A `with` text may name a capture of the rule's own `name_matches` patterns as `{name}`. The engine
fills in, for each match, the text that capture took, escaped. So a test can ask whether the node
holds the match's own name, as "the function around this call takes the called name as a
parameter":

<!-- example within-with-capture: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - js_basic@0.0.4
  - kit@0.0.1
```

<!-- example within-with-capture: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: [js_basic]
```

<!-- example within-with-capture: .periplus/packs/kit@0.0.1/rules/callbacks.yaml -->
```yaml
node_types:
- {name: kit.callback, id_namespace: kit.callback}
edge_kinds:
- {kind: calls_callback, from: js.function, to: kit.callback, description: the function calls a function it takes as that parameter}
rules:
- rule: calls_callback
  reads: file
  in: [js_source]
  match:
    reference: call_expression
    name_child: function
    filetype: javascript
    where:
    - name_matches: '(?<callee>[A-Za-z_$][\w$]*)'
    - within:
      - {type: function_declaration, field: body, with: {field: parameters, text: '(?s).*(?<![\w$]){callee}(?![\w$]).*'}}
  emits: [{edge: {kind: calls_callback, from: enclosing_declaration, to: {template: '{callee}', types: [kit.callback]}}}]
  confidence: declared
```

<!-- example within-with-capture: app/load.js -->
```js
function load(url, done) {
  send(url);
  done();
}
```

`periplus validate kit` reports no problem. The map holds one `calls_callback` edge, from
`js.function::app/load.js:load` to `kit.callback::done` at line 3. `{2}` stays a quantifier. A
name no `name_matches` pattern captures is refused with exit 26.

## Name tests

- `name_matches: <pattern>` tests the name child. `name_matches: {child: <node type or field>,
  pattern: <pattern>}` tests another child; `nth: 2` reads the second child of that node type,
  counted from 1, when two children share a type and have no field.
- `in_table: <table>` and `not_in_table: <table>` pass a name that is, or is not, a key of a table
  in `pack.yaml`. `{table, capture: <name>}` tests a named capture instead. Two small rules then
  split one shape.
- `{table, fill: qualified_name}` on a reference rule tests the name resolved through the imports,
  so an aliased import still matches. `{table, fill: enclosing_type}` tests the enclosing type's
  full name, and with `pattern` and `capture` a capture of it.
- `skip_names: [<name>, ...]` skips names, checked before the test that the name is written, so a
  keyword such as `self` can be skipped. An item may be `{table: <name>}`, which skips the table's
  keys.

## Ends of a reference rule

An edge sits at the line that writes the name of its end: a chained call at the method's own line,
an argument at the argument's, a template end where the last capture it names is written. A text
rule's edge does the same, unless the rule names its `line`. `{line}` in a template stays the line
where the match starts.

- `fallback: [as_written]` tries the name as written when the first resolution finds nothing.
  Under `php_basic`, whose identity resolves `helper()` in namespace `App` to `App\helper`,
  `fallback: [as_written]` lands the call on `App\helper`, else on `helper`, and `on_miss` marks
  `App\helper` when neither is mapped. With `on_miss_name: fallback`, as `php_basic` writes it, the
  mark falls under `helper` instead, the likelier miss for a global function. A pack whose
  identity does not prefix the namespace writes `resolve: [prefix_with: namespace]` beside it.
- `types: [<A>, <B>]` tries each type in order. An end no rule finds is of none of them: it takes the
  nearest parent type they share that has an id namespace. Give the types a parent, or name the type
  with `on_miss_type: <type>`; types that share no parent are refused without it. Use the key beside
  a single `type` too, when a name the rule does not find may be something else: `type: go.function,
  on_miss_type: go.name`.
- `{argument: N}` reads a call's argument. It needs `identity.call_arguments` in the grammar's
  rutter, or the rule is not executed. `{argument: N, qualified: true}` reads a class name
  constant, as `Name::class`, as the full name of that class; the grammar lists such constants
  under `constant_access.names_scope`.
- `imports_table: <name>` reads the import table an imports entry fills with `bind.table:
  <name>`, in place of the default table, for the written name and the end's own steps. A
  language with separate tables per kind, as PHP's `use function`, gets a second imports entry for
  the same declaration with `table: function`, and the function-call end names it. Every end
  without the key reads the default table. A table no entry fills is refused, exit 26. On a
  template end, or an end from a call's argument, the key needs `resolve` or `fallback`, which
  alone read it; without them it is refused, exit 26. Both
  entries go in the rutter that owns the imports for that node type; the full example is in
  [Named import tables](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-imports.md#named-import-tables).
  The second entry and the end that reads it:

  ```yaml
  imports:
  - ast: namespace_use_declaration
    group_ast: namespace_use_group
    clause: namespace_use_clause
    facts: {alias: alias, use_kind: type}
    bind: {table: function, name: [alias, last_segment], prefix_from_group: true, strip_prefix: "\\",
      keep_when_field_matches: {fact: use_kind, pattern: '(?i)function'}, from_first_clause: [use_kind]}
  rules:
  - rule: calls_function
    reads: file
    in: [source]
    match: {reference: function_call_expression, name_child: function, filetype: php}
    emits: [{edge: {kind: calls, from: enclosing_declaration,
      to: {types: [fn_tables.function], on_miss: unresolved, imports_table: function}}}]
    confidence: declared
  ```

  With `use Lib\Str\Foo;` and `use function Lib\Fn\Foo;` in one file, `Foo()` lands on
  `Lib\Fn\Foo`, and `new Foo()`, from an end that names no table, on `Lib\Str\Foo`.
  `keep_when_field_matches` binds only a clause whose field is set to a fitting text;
  `skip_when_field_set` is its mirror. `from_first_clause` lists a fact an import without a group
  writes once for all its clauses, as `use function A\b, A\c;`.
- `match.encloses_for: [<pack>]` on a declaration rule makes its node the start of that pack's
  reference-rule edges written inside it, in place of copying those rules.

## Declaration rules

- A `name_child` list is a path of one step or more. Each step is a field, else the first named
  child of that node type, so `[name]` reaches a name with no field.
- An attribute `{name, template}` may name the id's sources, as the group of a
  `{docblock: <pattern>}` source, to store a short text, such as a summary line, cut at 300
  characters.
- `match.docblock_across` lets a docblock stand past a line comment or above the namespace
  statement: list the node types the walk back may pass, and a comment as `{type, pattern}`.
- One fire per item of a repeated child, docblock line or annotation entry is in
  [One fire per item](one-fire-per-item.md).
- An edge runs from `this_node`, `enclosing_class`, `enclosing_method`, `enclosing_file` or
  `{declared: <type>}` to one of them, or to `{from: qualified_name}`. A template end is refused
  with exit 26. For an end whose id joins two names, emit an internal node whose id holds both,
  then join it with a map rule, as the skill's Close a gap through an internal node says.

## Attribute and annotation rules

A PHP attribute rule reads `#[X(...)]`; an annotation rule reads a docblock's `@X(...)`:

```yaml
match: {attribute: 'Symfony\Component\Security\Http\Attribute\IsGranted', filetype: php, where: [{applies_to: method_declaration}]}
match: {annotation: Route, filetype: php, where: [{applies_to: class_declaration}]}
```

- An edge runs from `this_node`, `enclosing_class` or `enclosing_method` to one of them, or to the
  value an argument or key names: `{from: {attribute_argument: '0'}}` or
  `{from: {annotation_key: id}}`. An annotation rule's edge may also end at `{template: ...}`.
  Any other end is refused with exit 26.
- An attribute rule cannot end at one fixed node, such as a bad-code pattern. Write a reference
  rule on the tree node `attribute`, with `name_child: name` and
  `where: [{in_table: {table: <table>, fill: qualified_name}}]`, and a template end of the
  pattern's type. `laravel_basic`'s rules/attributes.yaml holds the shape.
- [Every entry of a group in a docblock annotation](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-abilities.md#every-entry-of-a-group-in-a-docblock-annotation)
  gives the annotation keys in full.

## Code nested in a method or a nameless class

A holder whose id is its full name gives what it holds that name as `enclosing_type`. A holder
whose rule has no full name, or names `enclosing_type` in its id, gives its own id. Such a holder
is a method made a holder with `body_child`, or an anonymous class. So a function in a method, or
a member of an anonymous class, maps under the node the holder's rule made:

```yaml
- rule: anonymous_class
  reads: file
  in: [source]
  match: {declaration: anonymous_class, name_child: body, body_child: declaration_list, filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}@{line}'}
  emits: [{node: {type: probe.class}}]
  confidence: declared
- rule: method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.method}}]
  confidence: declared
```

In `App\Box::run()`, `return new class { public function go() {} };` at line 12 maps
`probe.class::App\Box::run@12` and `probe.method::App\Box::run@12::go`. A function declared in
`run` maps under `App\Box::run`.

Two nameless things on one line, as two arrow functions in one array, share `{line}`. Add
`{column}` to the id, `'{enclosing_type}::closure@{line}:{column}'`, to give each its own node; see
[`{column}`](one-fire-per-item.md#column), and give the type a `place_in_id`
([node types](declare-types-and-kinds.md)), so the ids keep when the code moves.

A match whose holder mints no id, such as a member of an anonymous class at the top of a file,
lists `it is written inside the code that starts at line N, which has no name the map can use, so its
enclosing type is not known and it is left out`. A match with no
holder lists nothing. A method that is a holder is also the nearest holder of its parameters. A
parameter rule there reads the method's id as `enclosing_type` and has no `enclosing_method`; an
id naming it lists `the id source enclosing_method is absent: no member of <holder> holds it`.
Where methods are not holders, a holder in a method may name `enclosing_method`, as
`'{enclosing_type}::{enclosing_method}::{declared_name}'` on a nested function, and hands that id
to what it holds. The full example is in the author guide, at *Code nested in a method or in a nameless holder*.

## Grammar keys in a rutter you extend

A rule may need a grammar key the bundled rutter lacks, such as `identity.comment` for a docblock.
Do not fork the bundled rutter. In your rutter's `pack.yaml`, depend on it, pin the same `grammar`,
declare the file type with `files.extends: <bundled pack>`, and add the key. Keys and list entries
add to the bundled rutter's. A value it already sets cannot change; a key the engine reads with a
default counts as set to that default. A language that writes annotations with other marks, or a
doc comment as several line comments, declares `identity.annotation` and `identity.comment_run` the
same way. An `identity` block in a rutter that declares no file type read as a tree is refused.

## Keys the engine does not run

The schemas accept some keys the engine does not run, as a `resolution` block and
`excluded_tokens`. A rule that holds one is listed under `not_executed`; a manifest or pack file
that holds one outside a rule refuses the map. Do not write them.
The rutter author guide's tree references page lists them all.
