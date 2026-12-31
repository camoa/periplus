# Import paths and call arguments

Read [Writing a rutter](rutter-author-guide.md) and [Tree
references](rutter-author-guide-references.md) first. This page covers the keys that bind a name
from a whole import path and resolve a dotted call only through a bound name, and the keys that
read a call's arguments.

Some languages write an import as a path with another separator than their names use, and call
through it with a dotted name.

An import's `bind.name` source `path` is the whole written path. `bind.normalize` runs its replace
and with steps, in order, on the bound name, whichever source gave it; the binding's target stays
the written path. So `name: [alias, path]` with `normalize: [{replace: '^.*/', with: ''}, {replace:
'_v\d+$', with: ''}]` binds `App/Util/Strings_v2` as `Strings`, where last_segment splits on the
grammar's separator only. A step may name a path value or a settings value as `{name}`, as a
rule's normalize step does. A name that is neither refuses each tree rule of the file type that may
resolve a name with `bound_first_segment`, among the grammar's steps or its edges' own, since that
step alone reads the imports. The refusal is exit 26 and names the imports file.

A grouped import binds each of its members joined to the group's written prefix when `bind`
holds `prefix_from_group: true`, and `group_ast` names the group's node. Under `php_basic`,
`use A\B\{C, D as E};` binds `C` to `A\B\C` and `E` to `A\B\D`. A member written `function f` or
`const X` sets the `use_kind` fact on its own clause, so `skip_when_field_set` binds nothing for
it, as for a whole `use function` or `use const`: the default table binds type names only.
`php_basic`'s second entry binds the function imports into the table `function`
([Named import tables](#named-import-tables)).
`drupal_basic`'s text rules read the same members as text, inside the span `use_group`
(`event/use_binding.yaml`).

A fact is read on the clause, and on the import's own node when the clause has no such field.
`bind.unbound_aliases` lists fact texts that bind no name, as `[_]`: a clause whose name comes from
a fact written so binds nothing, and the sources after it are not tried.

The resolve step `prefix_bare_with: namespace` holds only for a name without the separator, and
gives the namespace joined with it. After `bound_first_segment`, it gives `local()` the caller's
namespace. `Strings\up()` lands under the bound path only when the file binds `Strings`.

`prefix_with` holds for every name, so no step after it runs. Use it when every name belongs under
the namespace. Use `prefix_bare_with` when a dotted name must go on to a later step, or be skipped
when none holds.

Step order matters. With `bound_first_segment` first, a bare call of a local name equal to an
import's bound name resolves to the imported package: a parameter `fmt` called as `fmt()` lands on
the package fmt. Put `prefix_bare_with` first when a bare name can never be a package in that
language, as `go_basic` does for Go.

`match.whole_written: true` on a reference rule makes a name whose node holds a node of a type not
in `written_names`, at any depth, go under `skipped` as not a plain written name. So a chained call, as
`Strings::make()()`, makes nothing even when its node type is listed as a written name.

A reference that the steps resolve on no edge of the rule makes nothing, counts no fire and goes
under `skipped`: nothing here declares or imports the name in a way the rule reads. `Missing\thing()` with no import of
`Missing` is one, under the two steps above. In a rule with two edges, when the steps hold on one
edge and fail on the other, only the edge they hold on is made. The reference counts a fire, and no
row under `skipped` names the other edge.

## Named import tables

All imports entries bind into one table per namespace block, the default table. Some languages
keep separate tables for different kinds of imports. PHP keeps one for classes, one for functions
and one for constants, so `use Lib\Str\Foo;` and `use function Lib\Fn\Foo;` can both stand in one
file. In one table the last import of `Foo` wins, and `new Foo()` lands on the function.

`bind.table: <name>` puts an entry's bindings into a table of that name instead. The name is free.
A reference rule's to end with `imports_table: <name>` reads that table in place of the default:
in the grammar's identity resolve for the written name, and in the end's own `resolve` and
`fallback`. An end without `imports_table` reads the default table only, and so does every other
rule. A qualified argument, `{argument: N, qualified: true}`, resolves its scope through the
default table. An end that names a table no imports entry of its file type binds into is refused
at load with exit 26, as
`the rule calls_function cannot be executed: an end's imports_table nowhere names no table an
imports entry of the grammar for php binds into with bind.table`. A template end, as
`{template: '{n}', ...}`, or an end from a call's argument, has no written name for the identity
resolve, so its table reaches only its own `resolve` and `fallback`. Such an end with
`imports_table` and `resolve: [bound_first_segment, {prefix_with: namespace}]` maps through the
table; with neither step it is refused, exit 26, as `the rule calls_function cannot be executed:
an end's imports_table names the table resolve and fallback read, and a template or argument end
without them reads no table`.

Two entries for one declaration bind into two tables. Both belong in the rutter that owns the
imports for that node type: a later rutter's entries for the same `ast` that differ are a clash.
This standalone rutter, with the PHP grammar and `identity` of `php_basic`, keeps type names in
the default table and function imports in the table `function`:

```yaml
node_types:
- {name: fn_tables.function, id_namespace: fn_tables.function}
edge_kinds:
- {kind: calls, cause: from, from: fn_tables.function, to: fn_tables.function}
imports:
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {alias: alias, use_kind: type}
  bind:
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\"
    skip_when_field_set: use_kind
    from_first_clause: [use_kind]
- ast: namespace_use_declaration
  group_ast: namespace_use_group
  clause: namespace_use_clause
  facts: {alias: alias, use_kind: type}
  bind:
    table: function
    name: [alias, last_segment]
    prefix_from_group: true
    strip_prefix: "\\"
    keep_when_field_matches: {fact: use_kind, pattern: '(?i)function'}
    from_first_clause: [use_kind]
rules:
- rule: function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: fn_tables.function}}]
  confidence: declared
- rule: calls_function
  reads: file
  in: [source]
  match: {reference: function_call_expression, name_child: function, filetype: php}
  emits: [{edge: {kind: calls, from: enclosing_declaration,
    to: {types: [fn_tables.function], on_miss: unresolved, imports_table: function}}}]
  confidence: declared
```

With both imports above, `Foo()` lands on `Lib\Fn\Foo` and `new Foo()`, from a rule whose end names
no table, on `Lib\Str\Foo`.

`bind.keep_when_field_matches` is the mirror of `skip_when_field_set`. A clause binds only when the
field its `fact` names is set and the field's whole text fits its `pattern`; `'.+'` keeps any text.
The second entry above so binds `use function` alone: with only `use Lib\Str\Foo;` in the file,
`Foo()` is the namespace's own function, not `Lib\Str\Foo`.

Some grammars write a fact of the whole import once, on its first clause: in `use function A\b,
A\c;` only `A\b` holds the keyword. `bind.from_first_clause` lists such facts. For a later clause
of an import without a group, the two conditions above then read the first clause's field. A member
of a group states its own.

A wrong use refuses each tree rule that reads the imports, at load, with exit 26: a fact the entry
does not declare, as `the bind of the imports entry for namespace_use_declaration in
fn_tables/rules/calls.yaml names the fact kind under keep_when_field_matches, which its facts do
not declare`; a pattern that does not compile; and a fact under `from_first_clause` that `neither
skip_when_field_set nor keep_when_field_matches reads`.

## A call's argument and its name

`name_matches` in `where`, on a tree declaration or reference rule, passes over with no row or fire
a match whose first `name_child` field's whole text does not match. The mapping form names the
child it tests, by field or else by node type, so one rule can test two parts of a call:
`where: [{name_matches: {child: scope, pattern: Reg}}, {name_matches: {child: name, pattern: get}}]`
fires on `Reg::get()` alone. A match without that child fails the condition, with no row.

A reference end `from: {argument: 0}` takes the text literal of the call's first argument. The
grammar's steps do not run on it, and the end's own steps do. A variable, missing or empty argument
makes nothing and goes under `skipped`, on an end and on an id alike. With `qualified: true`
beside it, the end takes the class an argument such as `Name::class` names, resolved through the
imports ([A class a call's argument names](rutter-author-guide-abilities.md#a-class-a-calls-argument-names)).
`laravel_basic` reads a view name so, and a map rule then joins the argument to its view:

```yaml laravel_basic@0.1.2/rules/views.yaml
- rule: view_call
  reads: file
  in: [source]
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: '(?i)\\?view'}]
  emits:
  - edge:
      kind: laravel_view_call_names
      from: enclosing_declaration
      to: {from: {argument: 0}, types: [laravel.argument]}
  confidence: declared
```

Keys under `identity` say how the grammar writes a call's arguments. They are read apart from the
`attribute` block:

- `call_arguments` names the field that holds the arguments. It has no default: a rule that
  reads `{argument: N}` where no rutter of the file type declares it is not executed, as
  `the grammar for php declares no identity.call_arguments`. On a node without that field, the
  arguments are its first named child of that node type. In PHP, `new Filter('price')` holds them
  so, and `{argument: 0}` reads `price` from it.
- `call_argument` names the node type that wraps one argument, whose value is its last named child.
  Without it, each named child of the field is one argument by position, and a comment is none.
- `call_argument_name` names the field of a named argument's name. That argument is found by name.
- `call_literals` lists the node types of a text literal, and `call_literal_content` those of its
  text. Without them, no argument is a text literal.
- `call_literal_delimiters` lists the named children of a literal that are skipped.

`php_basic` wraps each argument and names it:

```yaml php_basic@0.5.2/pack.yaml
# A call's arguments: their field, one argument and the field of its name, and the text
# literals with the node of their text. view('a') holds 'a' at position 0.
call_arguments: arguments
call_argument: argument
call_argument_name: name
call_literals: [string, encapsed_string]
call_literal_content: [string_content]
```

`go_basic` has no wrapper, and two literals, each with its own node of text:

```yaml go_basic@0.1.2/pack.yaml
# A call's arguments are the named children of its arguments field, by position. Its text
# literals are an interpreted and a raw string, each with its own node of text.
call_arguments: arguments
call_literals: [interpreted_string_literal, raw_string_literal]
call_literal_content: [interpreted_string_literal_content, raw_string_literal_content]
```

On PHP, a named argument such as `show(x: 'c')` is not read at its position, and a declared
`escape_sequence` is skipped. A grammar whose string node holds named delimiter children, such as a start and an end quote,
declares them in `call_literal_delimiters`, as `django_basic`, `flask_basic` and `fastapi_basic`
declare Python's `string_start` and `string_end`.

A declaration rule's id may come from an argument too, with an optional `normalize` and no other
key. In the Periplus repository, [`tests/test_demo_laravel_sites.py`](../tests/test_demo_laravel_sites.py) plants this rule, which gives one node per
`Route::get` or `Route::post` call, named by its URI:

```
- rule: planted_route
  reads: file
  in: [planted_routes]
  match:
    declaration: scoped_call_expression
    name_child: name
    filetype: php
    where: [{name_matches: 'get|post'}]
  id: {from: {argument: 0}}
  emits: [{node: {type: planted.route}}]
  confidence: declared
```

Such a node is never a reference's from end. A rule with an id from an argument and a
`match.body_child` refuses the map with exit 26: its id cannot name the class an enclosing id needs.
