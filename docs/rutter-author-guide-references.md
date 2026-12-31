# Tree references

Read [Writing a rutter](rutter-author-guide.md) and [Reading the Drupal
rutters](rutter-author-guide-drupal.md) first. A reference is a use of a thing in a body, as a call.
A tree rutter states one with a reference rule. `php_basic` has several for PHP calls, of a kind
with [php.function, php.method] at each end; each block below is from the file its fence names, in
src/periplus/packs.

```yaml php_basic@0.5.2/edges/find_structure.yaml
- rule: calls_function
  reads: file
  in: [source]
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: '[^\W\d]\w*'}}]
    skip_names: [isset, empty, unset, list, array, echo, print, exit, die, eval, include, require,
      include_once, require_once]
  emits: [{edge: {kind: calls, from: enclosing_declaration, to: {types: [php.function], fallback: [bound_first_segment, as_written], on_miss: unresolved, on_miss_name: fallback, imports_table: function}}}]
  confidence: declared

- rule: calls_static_method
  reads: file
  in: [source]
  match:
    reference: scoped_call_expression
    name_child: [scope, name]
    filetype: php
    skip_names: [self, static, parent, Self, Static, Parent, SELF, STATIC, PARENT]
    where: [{name_matches: {child: name, pattern: '[^\W\d]\w*'}}]
  emits: [{edge: {kind: calls, from: enclosing_declaration, to: {types: [php.method], separator: "::", on_miss: unresolved}}}]
  confidence: declared
```

`match.reference` names a tree node type. The rule fires once on each node of that type in each
file of its `filetype` under its `in` folders; `file` may narrow it by glob. A reference rule has
no `id`, and each of its emits is an edge whose `from` is `enclosing_declaration`. An edge rule may
emit several edges from one match, as `route_definition.yaml` does, so one match is one rule.

The from end is the nearest declaration around the call that a declaration rule maps. That rule must
belong to this pack or to a pack it depends on, read the same file type, select this file, and emit
a type the kind allows at its from end. A call inside a closure counts the function around the
closure. A call with no such declaration around it, as at the top of a file or in a folder only the
reference rule reads, makes nothing and goes under `skipped`: the code is
in no function, method or class the map holds.
Where such a match is not the rule's business, `where: [{within: [<node type>, ...]}]` or
`not_within`, as on a declaration rule
([The method around a match](rutter-author-guide-abilities.md#a-field-resolved-through-the-imports-and-the-method-around-a-match)),
passes it over with no row and no fire: `not_within: [attribute_list]` leaves out a `new` written
in a class's attribute, which no method holds. An entry `{type: assignment_expression, field: left,
direct: true}` leaves out only a match that is the left side of an assignment, a write, and keeps
the same expression on the right side.

The edge sits at the line that writes the name of its end, not where the call starts. In

```php
$this->query
    ->where('a')
    ->first();
```

the edge to `first` sits at the third line. An end from an argument sits at the argument's line, one
from `match.each` at the child's, and a template end where the last capture it names is written. A
template with no capture keeps the call's line, and `{line}` in a template is always the call's.

`name_child` names the field whose whole text is the written name, so a qualified name stays whole.
The grammar's `resolve` steps then run on it with the file's imports and namespace, as on names
after `extends`. `name_child` with two fields, `[scope, name]`, resolves the first and joins the
second by the end's `separator`. `Util::make()` after `use App\Lib\Util` gives `App\Lib\Util::make`,
find_method's id for that method. The end's own `resolve` steps then run on the result, joined by
its `separator`. So a step in both runs twice, and a `"::"` end needs none. A child that is not a
written name, as `self`, `static`, `parent` or a variable, makes nothing and goes under `skipped` as
not a plain written name, unless `skip_names` lists its text. A name the `resolve` steps hold for on no
edge makes nothing, counts no fire and goes under `skipped`: nothing here declares
or imports the name in a way the rule reads.

`skip_names` lists names that make nothing: no edge, no unresolved node, no row under `skipped`,
and no fire. It compares the text of the first `name_child` field exactly as written, case and
all, before any `resolve` step runs, so `isset(` is skipped in every namespace while `ISSET(` and
`\isset(` are not unless listed so. With `[scope, name]` it compares the scope's text. The
comparison comes before the check that the field is a written name, so `skip_names: [self,
static, parent]` passes over `self::m()`, though the grammar parses `self` as a keyword.
`php_basic` lists PHP's language constructs; the grammar parses only isset, empty, die and eval as
calls, and the rest are listed in case a release does too. A function the language itself gives,
such as `strlen`, is not skipped: a skipped call leaves no trace, so the pack lists those
functions in a boundary group and the call ends there.

An item of `skip_names` may name a table in place of a name. The rule then skips that table's
keys as well; the values are not read. The table follows the lookup step's rules: the rule's pack
or a pack it depends on declares it under `tables`, the nearer pack's winning, and a table none of
them declares refuses the rule. Rows another rutter adds under `add_table_rows` are skipped in a
run that loads that rutter. Skip only names that are no use at all: a function outside the map
keeps its mark, a language's own in a boundary group, a library's as `js_basic`'s `library_globals` table does through
`fallback` and `on_miss_name: fallback`.

```yaml
skip_names:
- import
- table: globals
```

`types` lists the to end's candidate types. The end lands on the first a rule maps under the
resolved name. If none does, `on_miss: unresolved` gives an unresolved node searched for under that
name: a call of a function `my_format()` that no file declares is an unresolved function `my_format`. An
unresolved node asserts none of the types: it takes the nearest parent type they share, or the
type `on_miss_type` names, and its `unresolved_detail` holds `types_tried`, every candidate
in the order tried. An end of one type may be written `type` in place of a one-item `types`. Either
way, its id is minted in that type's id namespace, not the kind's, so a type declared below the
kind's type with a namespace of its own gets ids under that namespace.
Confidence is `declared`: the call is written in the file. The grammar's imports resolve the name;
[Import paths](rutter-author-guide-imports.md) binds slashed paths; the next section lists gaps.

### A second name: fallback and on_miss_name

`fallback` lists resolve steps run on the name as written, after the first name is settled. The
first name is what the grammar's identity `resolve` and the end's own `resolve` make of the written
name; the fallback name is what the `fallback` steps make of the name as written, with neither of
those applied. The end lands on the first mapped id of the first name under each candidate type,
then of the fallback name under each. PHP falls back from a namespaced function to the global one:
under `php_basic`, whose identity already resolves `helper()` in namespace `App` to `App\helper`,
the end needs only `fallback: [as_written]` to land on `App\helper`, else on `helper`; a pack whose
identity does not prefix the namespace writes `resolve: [prefix_with: namespace]` beside it. When
neither is mapped, `on_miss` applies under the first name, `App\helper`. `php_basic` writes
`fallback: [bound_first_segment, as_written]`: an imported name has no global fallback in PHP, so
its fallback name is the imported one. A `fallback` that is not a list of resolve steps refuses the
rule.

`on_miss_name: fallback` puts that mark under the fallback name instead: with it, the same call
lands on `App\helper`, else on `helper`, and when neither is mapped it is an unresolved `helper`,
searched for as `helper`. Use it when the fallback name is the likelier one outside the map, as a
global function from a library is. The key needs `on_miss` and `fallback` in the same end; without
either, the rule is refused.

### The type of an end no rule finds: on_miss_type

An end may list several `types`, tried in order. When no rule maps the name under any of them, the
code has not said which type it is, so the engine never picks one of the list. The end takes the
nearest parent type the listed types share that has an id namespace, its own or an inherited one,
and its id is minted in that namespace. Declare the parent `abstract: true` when no rule makes a node
of it. In the rutter below, `crate a holds mug` ends at `crates.cup::mug`, since a rule found that
cup, and `crate b holds sack` ends at the unresolved `crates.thing::sack`:

```yaml crates@0.0.1/rules/crates.yaml
node_types:
- {name: crates.thing, id_namespace: crates.thing, abstract: true, description: a cup or a bag}
- {name: crates.cup, id_namespace: crates.cup, parent: crates.thing, description: a cup}
- {name: crates.bag, id_namespace: crates.bag, parent: crates.thing, description: a bag}
- {name: crates.crate, id_namespace: crates.crate, description: a crate}
edge_kinds:
- {kind: holds, from: crates.crate, to: crates.thing, cause: none, description: the crate holds that thing}
rules:
- rule: cup
  reads: file
  in: [yard]
  match: {file: '**', filetype: yard, text: 'cup (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: crates.cup}}]
  confidence: declared
- rule: crate
  reads: file
  in: [yard]
  match: {file: '**', filetype: yard, text: 'crate (?<crate>\w+)'}
  id: {from: {capture: crate}}
  emits: [{node: {type: crates.crate}}]
  confidence: declared
- rule: holds
  reads: file
  in: [yard]
  match: {file: '**', filetype: yard, text: 'crate (?<crate>\w+) holds (?<name>\w+)'}
  id: {from: {capture: crate}}
  emits: [{edge: {kind: holds, from: this_node, to: {from: {capture: name}, types: [crates.cup, crates.bag], on_miss: unresolved}}}]
  confidence: declared
```

`on_miss_type: <type>` in the end names the type in place of that parent, and also in place of the
one type of an end with `type`, as `{template: '{pkg}.{name}', type: go.function, on_miss: unresolved,
on_miss_type: go.name}`: the rule looks for a function, and a name it does not find may be a variable.
The same holds with no `on_miss`, for a referenced end. A name a
[boundary group](#where-the-framework-begins-boundary) lists under one of the listed types takes the
listed id, since the listing states the type.

Refused at load, exit 26, naming the rule:

- Types that share no such parent, with no `on_miss_type`: "the to end of holds lists crates.cup and
  crates.bag, which share no parent type with an id namespace, so an end no rule finds has no type:
  name it with on_miss_type".
- An `on_miss_type` the edge kind does not allow at that end, on no type chain with an allowed type:
  "the to end of holds names on_miss_type crates.crate, and the kind allows crates.thing there".
- An `on_miss_type` with no id namespace, or one in an end with neither `type` nor `types`, one whose
  template writes a whole id, or one whose type comes from a table.

### A missed name of the project's own: own_name

A rule that reads a dotted name cannot tell a library's name from one of the project's own that no
rule finds: `json.dumps` and `shop.models.Cart.objects.filter` both miss, and `on_miss_type` gives
both the type of an outside name. `own_name` on that node type tells them apart by what the map
holds:

```yaml python_basic@0.1.3/types/node_types.yaml
node_types:
- name: py.external
  parent: py.name
  id_namespace: py
  own_name: {of: py.module, separator: '.', type: py.unread}
- name: py.unread
  parent: py.name
  id_namespace: py
```

An end of the type `py.external` that no rule finds takes the type `py.unread` when its name, cut
at the first `separator`, starts as a mapped node of the type `of`, or of a type below it, does. In
a project with the module `shop.models`, `shop.models.Cart.objects.filter` is a `py.unread` and
`json.dumps` stays a `py.external`. The end keeps its id, its state, its edges and the rule that
named it. An end a boundary entry lists keeps the type of that entry.

A class takes over what its parent declares, so a missed `Child::many` may be a name of the project
after all. The optional `along` lists the edge kinds a thing takes over names along:

```yaml php_basic@0.5.2/types/node_types.yaml
node_types:
- name: php.method
  own_name: {of: php.class_like, separator: '::', type: php.undeclared_method, along: [mixes_in, inherits, implements]}
```

When `Child` declares no `many` and a node these edges lead to does, the end moves to that node:
code that writes `Child::many()` has its edge to `Base::many`. The kinds are tried in the order
listed, each holder's own line to its end before the next kind, so a trait's member comes before a
parent's here. When two holders one kind leads to both hold the name, the code does not say which,
and the end keeps its name and its first type. Edges of file rules move before the map rules run.
A kind no pack
declares is refused at load, exit 19: "the own_name of php.method in php_basic lists the edge kind
joins, which no rutter declares".

Each edge kind that allows the first type at an end must allow the second there too, by its name
or by a parent the two share: else the map is refused with exit 22. A `type` of another id
namespace is refused at load, exit 19: "the own_name of py.external in python_basic names the type
py.class, whose id namespace is py.class and not py, so an end could not keep its id".

For more than two names, as the caller's folder, then the project root, then a table, write one
map rule per name, each with an `unless` chain for every name before it. The third reads
`unless: [[{node: 'kit.file::{dir}/{name}'}], [{node: 'kit.file::{name}'}]]` and follows
`[{in_table: {table: aliases, capture: name, value: target}}, {node: 'kit.file::{target}'}]`
([Map rules](rutter-author-guide-map-rules.md#map-rules-a-chain-in-passes)).

## What a tree reference cannot say today

- A method call on an object, `$x->m()`, whose class is known only at run time. `$this->m()`, and
  a call on a variable whose class a parameter type, a `new` or a return type names, are joined in
  the map by map rules, so a call in a parent to a method a child overrides lands on the parent's
  method; an `overrides` edge joins the child's method to it.

- A call in a class constant or a property default, which no function or method holds: skipped.
- A call on a variable function or class, `$f()` or `$class::m()`. The name is not written.
- A variable or parameter called by name, Go's `fn()`. The value is decided at run time, so
  `go_basic` ends the call at a `go.func_value`, an unknown boundary, with `on_miss:
  unknown_boundary`; a map rule joins a local's call to the function literal it holds.

[Import paths and call arguments](rutter-author-guide-imports.md) covers `name_matches` and the keys
that read a call's argument.

## A name looked up in a table

A written name that no file declares, such as the method of a `\Drupal::` shortcut, can still name
its end through a table the rutter carries. `tables` is a top-level key of `pack.yaml`: a map from
a table's name to a map of written name to node name. The Drupal pack declares several; two of them:

```yaml drupal_basic@0.6.2/pack.yaml
# Name tables that call/call.yaml looks a written name up in.
tables:
  # Each static method of core's Drupal class, as of Drupal 11.4, that gets one fixed service from
  # the container, and that service. cache() names its service by its argument and is read by
  # drupal_cache_call and drupal_cache_bin_call.
  shortcut_services:
    accessManager: access_manager
    classResolver: class_resolver
    config: config.factory
```

The resolution step `lookup_last_segment_in: <table>` splits the name at the end's `separator` and
looks its last segment up in the table; with no separator, the whole name is the segment. When the
segment is a key, the step gives that key's value alone. When it is not, the next step runs, and
when none holds, the end goes under `skipped`: nothing here declares or imports the name. A rule
may name its own pack's tables and those of the packs it depends on. Of two tables with one name,
the nearer pack's wins whole, so a key that only the farther one holds is not found. A step naming
a table that none of them declares refuses the map with exit 26, naming the `tables` key.
`periplus validate` checks this too and gives the same message.

```yaml drupal_basic@0.6.2/call/call.yaml
# \Drupal::logger('my_module'), \Drupal::currentUser() and the other shortcuts, to the service the
# table shortcut_services gives for the method's name. Inferred: the table, not the file, names the
# service. The methods other rules read, and getContainer, are left to them; setContainer and
# unsetContainer set the container and name no service. A method the table does not list, such as
# \Drupal::root(), makes nothing and lists no row.
- rule: drupal_shortcut_call
  reads: file
  in: [source]
  match:
    reference: scoped_call_expression
    name_child: [scope, name]
    filetype: php
    ending: *php_endings
    where:
    - name_matches: {child: scope, pattern: '\\?Drupal'}
    - name_matches: {child: name, pattern: '(?!(?:service|getContainer|setContainer|unsetContainer|cache|entityQuery(?:Aggregate)?)$)(?<shortcut>\w+)'}
    - in_table: {table: shortcut_services, capture: shortcut}
  emits:
  - edge:
      kind: uses_service
      from: enclosing_declaration
      to: {resolve: [lookup_last_segment_in: shortcut_services], types: [drupal.service]}
  confidence: inferred
```

`\Drupal::logger('x')` ends at `drupal.service::logger.factory`. The end has no `on_miss`. Each
service the table names is one of core's, which the boundary group `core_services` lists, so the
end is a boundary node. The rule `entity_class_static_call` beside it
looks a class up in the table `entity_classes`, for `load` and `loadMultiple`, and
`entity_class_static_create` does the same for `create`. The table is keyed by the class's full
name, and the end's `separator` is a space, which no class name holds, so the whole name, resolved
through the file's use statements, is the segment looked up: a module's own `User` gives no edge
to core's `user`. A `load` or `create` call on a class the table does not hold makes nothing and
lists no row, and so does a `create` whose first argument is quoted text, a concatenation,
`$container` or `$this->container`, which no entity's `create` takes.

### Adding rows to a table another rutter owns

A table a rutter declares under `tables` stays its own: a dependent rutter that declares a table
of the same name hides it from its own rules and adds nothing to the owner's. To add rows the
owner's rules read, a rutter names the owner and the table under `add_table_rows`:

```yaml
pack: my_shortcuts
version: 0.0.1
depends: [drupal_basic]
add_table_rows:
  drupal_basic:
    shortcut_services:
      thing: my_module.thing
```

With `my_shortcuts` pinned, `drupal_shortcut_call` gives `\Drupal::thing()` the service
`my_module.thing`. A project that does not load `my_shortcuts` sees the table as `drupal_basic`
writes it. The owner must be a rutter this one depends on, directly or not, and it must declare
the table; a key the owner, or another loaded rutter, already gives a different value is refused.
Each of these stops `periplus map` with exit 19, naming the `pack.yaml` and the row, before any
source file is read. The same key with the same value is no problem. `periplus validate`
reports a conflict with another rutter only inside a project that pins both; elsewhere it cannot
know which rutters load together. The bundled rutters for
contributed modules, such as `profile_basic`, add their entity classes to `entity_classes` this
way, so `entity_class_static_call` reads `Profile::load(1)` only in a project that loads them.

Each fact lives in the rutter whose stack it belongs to. A language's own names, such as
JavaScript's globals, belong in the language rutter; what a framework adds, such as Drupal's
`Drupal` and `once`, belongs in the framework rutter. The framework rutter shares its part by
adding rows to the language rutter's table, as `drupal_js_basic` adds to `js_basic`'s
`shared_objects` and `library_globals`, and never by copying the language rutter's rule into its
own pack.

### A name tested against a table: in_table and not_in_table

A `where` condition `in_table: <table>` passes over a match whose name is not a key of the table,
with no row and no fire; `not_in_table: <table>` passes over one whose name is. The values are not
read. On a tree declaration or reference rule the name is the text of the first `name_child`
field, on a map rule the node's whole id, and on a file rule the entry's key or else the file's
stem. The mapping form `{table: <table>, capture: <name>}` tests a named capture instead: of a
`name_matches` pattern in the same `where` on a tree rule, of an `id_matches` pattern on a map or
file rule. A capture that took no text is a key of no table. The table is found as `skip_names`
finds one, with the rows loaded rutters add under `add_table_rows`.

Two small rules, one with each condition on the same table, split one shape. These two map a
function assigned to a dotted name, `A.b = function () {}`, by the first part of that name: a
name the table `shared` holds is one node for every file, any other is named in its file.

```yaml
- rule: member_shared
  reads: file
  in: [js_source]
  match:
    declaration: assignment_expression
    name_child: left
    filetype: javascript
    where:
    - {name_matches: '(?<root>\w+)(?:\.\w+)+'}
    - {in_table: {table: shared, capture: root}}
  id: {from: declared_name, pattern: '^(?<n>.+)$', template: '{n}'}
  emits: [{node: {type: my.member}}]
  confidence: declared
- rule: member_local
  reads: file
  in: [js_source]
  match:
    declaration: assignment_expression
    name_child: left
    filetype: javascript
    where:
    - {name_matches: '(?<root>\w+)(?:\.\w+)+'}
    - {not_in_table: {table: shared, capture: root}}
  id: {from: qualified_name}
  emits: [{node: {type: my.member}}]
  confidence: declared
```

On a tree declaration or reference rule, `{table: <table>, fill: enclosing_type}` tests the full
name of the type declaration that holds the match, the value an id template reads as
`{enclosing_type}`, in place of the rule's own name. Adding `pattern` and `capture` tests the
capture of that pattern searched in the name instead. A match outside any type, or a name the
pattern does not fit, is a key of no table. This rule maps a member of an object only when the
first part of the name it is assigned to is in `shared`; `js_basic` names that object
`<script path>:A.b`, so the pattern starts after the colon:

```yaml
- rule: object_member_shared
  reads: file
  in: [js_source]
  match:
    declaration: pair
    name_child: key
    filetype: javascript
    where:
    - in_table: {table: shared, fill: enclosing_type, pattern: ':(?<root>[\w$]+)', capture: root}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}.{declared_name}'}
  emits: [{node: {type: my.member}}]
  confidence: declared
```

On a reference rule, `{table: <table>, fill: qualified_name}` tests the first `name_child` resolved
through the file's imports and namespace, the full name its edge end reads before the end's own
`resolve` steps. So a table keyed by full names keeps `Crate::create()` after `use Lib\Box as
Crate` when `Lib\Box` is a key, and passes over any other class with no row and no fire. A name
that is not a written name, or that no resolution step holds for, is a key of no table.

This rule reads `create()` only on a class the table `boxes` lists by its full name, and not in a
class's attribute, which no method holds:

```yaml
# pack.yaml
tables:
  boxes: {'Lib\Box': box}
```

```yaml
- rule: box_made
  reads: file
  in: [source]
  match:
    reference: scoped_call_expression
    name_child: scope
    filetype: php
    where:
    - name_matches: {child: name, pattern: create}
    - in_table: {table: boxes, fill: qualified_name}
    - not_within: [attribute_list]
  emits:
  - edge:
      kind: makes_box
      from: enclosing_declaration
      to: {resolve: [lookup_last_segment_in: boxes], separator: ' ', types: [acme.box]}
  confidence: inferred
```

After `use Lib\Box as Crate;`, `Crate::create()` in a method gives `makes_box` to
`acme.box::box` at the call's line. `Other::create()` gives nothing and lists no row. So a rule
that is not the business of most classes stays silent on them, with no twin rule to catch the
rest. On a declaration rule the same fill is refused:

```
the rule box_made cannot be executed: in_table names the fill qualified_name, which this kind of rule does not give a table condition
```

A table none of the visible rutters declares refuses the rule, and so does a capture no pattern of
the same `where` defines, a fill other than `enclosing_type` or, on a reference rule,
`qualified_name`, or a fill on another kind of rule, or, on a
declaration rule whose `name_child` is a list, a condition with no capture and no fill.

## Where the framework begins: boundary

The project's classes extend and implement classes the map never reads, such as Drupal core's.
`boundary` is a top-level key of `pack.yaml`: a map from a group's name to its `type`, its
`ancestry` and its `names`. The Drupal pack declares two groups, `core_classes` and
`core_interfaces`:

```yaml drupal_basic@0.6.2/pack.yaml
# The core and Symfony classes and interfaces that the custom code builds on and the map never
# reads. Each one an inherits or implements edge reaches becomes a boundary node this pack draws,
# with no location. A custom class that descends from a name with a type takes that type: those
# roles have no attribute to read. A plugin base names no type, because its attribute or
# annotation already gives the plugin. Contributed modules' bases belong to their own rutters.
boundary:
  core_classes:
    type: php.class_like
    ancestry: [inherits, implements]
    names:
      Drupal\Component\Plugin\Attribute\Plugin: ~
      Drupal\Component\Plugin\Derivative\DeriverBase: ~
      Drupal\Core\Block\BlockBase: ~
      Drupal\Core\Config\Entity\ConfigEntityBase: ~
      Drupal\Core\Config\Entity\ConfigEntityListBuilder: ~
      Drupal\Core\Controller\ControllerBase: drupal.controller_class
```

A name lives in the id namespace of the group's `type`, so `ControllerBase` is the node
`php.type::Drupal\Core\Controller\ControllerBase`. When an edge ends on a listed name and no rule
found that node, the node has state `boundary`, the group's type, no location, and a provenance
row per listing group: the pack, rule `boundary.<group>`, confidence `declared`. Two packs may
list one name; the node keeps both rows. A name no edge reaches makes nothing. An end not listed
keeps the mark its edges give, or stays `referenced`.

A name's value is a node type, or `~` for none. A mapped class whose `ancestry` edges reach the
name, directly or through other mapped classes, is classified by that type. A class in between
that is not mapped stops the walk. A class whose type is an ancestor of the value takes
the value; one already of the value's type or below it keeps its type. Both gain a provenance row,
rule `boundary.<group>`, confidence `inferred`. Any other class keeps its type, and `skipped`
gets one row: `<id>: classification <value> from <boundary id> does not descend from <type>`.

`periplus map` refuses with exit 26 a group `type` or a names value that no pack visible to the
declaring pack declares, and an `ancestry` kind that no loaded pack declares. Each problem names
the shape to write. The
path-based keys of earlier releases, `applies_to_paths`, `emit_boundary_nodes` and
`type_hierarchy`, fail the manifest schema with exit 16.

### What a framework defines: list it, never read it

A rutter never reads the framework's files, or a third-party module's, when the map runs. A map
holds the project's own code. What the framework defines and the project uses, such as its
services, hooks and events, is written in the rutter itself. Read it once from the framework's
source. A `boundary` group lists each name. A table holds each fact a join needs, such as a
service's class, and a map rule reads it with `in_table`. Each edge to such a name carries
`on_miss: unresolved`. Boundary beats unresolved, so a listed name is a boundary node, and any
other name no file declares is unresolved: the gap shows in the map.

This rutter lists one service of its framework, `mailer`, with its class:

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
`shop.service::billing` mapped, `shop.service::mailer` in state `boundary`, and
`shop.service::cache.redis` unresolved. `billing` gets `uses_class` to `Shop\Mail\Mailer`,
unresolved, since the framework's class is outside the map. With `~` as each name's value, the
group classifies nothing. `drupal_basic` lists Drupal core's services, hooks and events this way
([Reading the Drupal rutters](rutter-author-guide-drupal.md#what-the-framework-defines-written-in-the-rutter)),
and a contributed module's rutter lists that module's, adding rows to `drupal_basic`'s tables with
`add_table_rows`.

### A name inside a listed name, and names the project's own files list

A framework's library has more names than a rutter can list. Two more keys of a group say what else
is outside, each from what is written:

- `members` lists types whose names stand inside a listed name: `{type: shop.tool, separator: ':'}`
  makes `shop.tool::kitlib:cut` a boundary node when `kitlib` is listed. The rutter lists the outer
  name, not each inner one.
- `names_from` lists node types. The name of each node of them that a rule found is listed too. A
  rule reads such nodes from a file in which the project itself names what it takes from outside, as
  a dependency file. The type is internal in most rutters.

<!-- example outside-parts: .periplus/packs/toolkit@0.1.0/pack.yaml -->
```yaml
pack: toolkit
version: 0.1.0
depends: [yaml_basic]
folders:
  app_config: ./config
boundary:
  required_kits:
    type: shop.kit
    ancestry: [uses_tool]
    members:
    - {type: shop.tool, separator: ':'}
    names:
      stdkit: ~
    names_from: [shop.required_kit]
```

<!-- example outside-parts: .periplus/packs/toolkit@0.1.0/rules/tools.yaml -->
```yaml
node_types:
- {name: shop.job, id_namespace: shop.job}
- {name: shop.kit, id_namespace: shop.kit}
- {name: shop.tool, id_namespace: shop.tool}
- {name: shop.required_kit, id_namespace: shop.required_kit, internal: true}
edge_kinds:
- {kind: uses_tool, from: shop.job, to: shop.tool, cause: from}
rules:
- rule: required_kit
  reads: file
  in: [app_config]
  match: {file: requires, filetype: yaml, each: 'kits.*'}
  id: {from: key}
  emits: [{node: {type: shop.required_kit}}]
  confidence: declared
- rule: job
  reads: file
  in: [app_config]
  match: {file: jobs, filetype: yaml, each: 'jobs.*'}
  id: {from: key}
  emits: [{node: {type: shop.job}}]
  confidence: declared
- rule: job_uses
  reads: file
  in: [app_config]
  match: {file: jobs, filetype: yaml, each: 'jobs.*'}
  id: {from: key}
  emits: [{edge: {kind: uses_tool, from: this_node, to: {from: [{each: 'tools.*'}], template: '{key}', on_miss: unresolved}}}]
  confidence: declared
```

<!-- example outside-parts: config/requires.yml -->
```yaml
kits:
  kitlib: '1.2'
```

<!-- example outside-parts: config/jobs.yml -->
```yaml
jobs:
  trim:
    tools: ['stdkit:saw', 'kitlib:cut', 'otherlib:bend']
```

`shop.tool::stdkit:saw` is a boundary node, since the rutter lists `stdkit`, and so is
`shop.tool::kitlib:cut`, since the project's `requires.yml` names `kitlib`. Nothing names
`otherlib`, so `shop.tool::otherlib:bend` is unresolved. `python_basic`, `go_basic` and `typescript`
read the project's dependency files this way. `periplus map` refuses with exit 26 a type in
`members` or `names_from` that no visible rutter declares with an `id_namespace`.

## Two declaration rules on one tree node

Two packs may each match one tree node with a declaration rule, as a Laravel rutter does beside
`php_basic`. Both rules state their own node: each mints its id in its own type's namespace, and
neither replaces the other. An edge end named enclosing_class, and the enclosing type a method id is
built from, takes its class from a declaration rule that has a `body_child`, emits a node, and
belongs to the rule's own pack or a pack it depends on. Packs load dependencies first, so the rule's
own pack wins, else the dependency loaded last; a pack it does not depend on, or an edge-only rule,
never names the class. An enclosing method takes its id from the first node rule on that type among
the rule's own pack and its dependencies, in load order. A reference rule's from end is the other
way round: it takes the first declaration rule in load order, a dependency's before the pack's own.

Two such rules in one pack on one tree node do not combine: the enclosing class comes from the
last, and the `in` folders and `file` glob of the rule that gives it are not consulted. A
dependent pack whose class rule reads only one folder still names its own class in any folder.

### A dependent's node as the start of another rutter's edges

A reference rule never starts at a node of a pack that depends on its own. A dependent declaration
rule may list the packs whose reference rules should, under `match.encloses_for`:

```yaml
# drupal_js_basic: a behavior is the start of js_basic's calls written inside it.
- rule: behavior_from_assignment
  match: {declaration: assignment_expression, name_child: left, body_child: object, filetype: javascript, where: [{has_child: object}, {name_matches: 'Drupal\.behaviors\.[A-Za-z_$][\w$]*'}], encloses_for: [js_basic]}
```

Those reference rules then take the rule's node as an enclosing declaration, as they take their own
pack's, nearest first; at one tree node it comes before their rules. Its id is the one its own pack
mints. Where it fires and mints no id, the walk passes that tree node and their rules there too, so
give it a `where` that holds only where its id does, as the name test above does. The edge kinds still decide: the node's type must be allowed at the from end of every edge
the reference rule emits, so the dependent usually declares its type below theirs with `parent`.
Map rules that match that type then match the dependent's node too. A named pack the rule's pack
does not depend on, or one with no reference rule that reads the same file type and could start
at the type, refuses the rule; so does the key on a rule that is not a tree declaration rule
emitting a node.

## Tree ids and has_child

A declaration rule's id may name, beside declared_name, namespace, qualified_name and
enclosing_type, a path value of its file type, a settings value, or a field of the matched node. A
template needs a `from` listing exactly the names it names, `line` and `column` aside
([the column in the id](rutter-author-guide-abilities.md#two-nameless-things-on-one-line-the-column-in-the-id)),
or the rule refuses the map with exit 26:
`id: {from: [dir, name, return_type], template: '{dir}.{name}:{return_type}'}`. The engine's
names, then path values and settings, shadow a field of the same name. A name that is none of these,
nor a grammar field, refuses the map with exit 19; a match lacking one makes nothing, and `skipped`
names it once per file. Under `identity`, `namespace: {path_value: pkg}` takes the file's namespace
from a path value. A field fills with the whole text of that child node: `{parameters}` gives `(int
$a, string $b)`. `normalize` on the id, as on a text rule's, cleans the finished id. It changes only
the rule's node and the ends built from it: an enclosing class or method, and a reference's from
end. A reference's to end, or a written-name end such as inherits, seeks the written name. So
normalizing a name another rule uses splits the node: the edge ends at a second node under the
uncleaned name, not at the rule's node. enclosing_type is the class's full name as written, not its
cleaned id, so a method id must repeat that normalize to match.

`where: [{has_child: struct_type}]` fires a declaration rule only on a node with a direct child of
that type, and an enclosing class comes from the rule that fires. Elsewhere it refuses the map with
exit 26, as a `where` other than `name_matches`, `within`, `not_within`, `in_table` or
`not_in_table` on a reference rule does. A declaration rule's `name_child` written as a string names a field. Its list form is a path
whose steps are each a field or else the first named child of that node type, so
`[package_identifier]` reaches Go's package name, which has no field. A reference rule's
`name_child`, one entry or two, reads each entry the same way. A path value added alone to
a parent's file type still needs the type declared again in full.

`id: {from: declared_name, pattern: '^{module}_(?<hook>\w+)$', template: '{hook}'}` gives a
declaration rule's id a pattern, searched in the text of its one source; anchor it with `^` and
`$`. Its named captures join the names the template may use. With no template the id is the
source text, and the pattern only filters. A match whose source the pattern does not fit makes no
node, no edge and no `skipped` row, and is no fire. A source that is absent is skipped as before.
`{module}` names a path value or a settings value whose name starts with a letter. It is filled
with that value as literal text, so `my.mod` matches only `my.mod`. A capture named like a name
the engine fills, a path value or a settings value refuses the map with exit 26. So does a pattern
with a list of sources, an id from a call's argument, or a pattern on a text or attribute rule.
A class whose name the pattern does not fit gives its members no enclosing type, and an enclosing
declaration it does not fit is passed for the next one out.

## An attribute on a declaration rule's node

An annotation or key-file rule reads an attribute with `{name, from}`, and a text rule fills one
with `{name, template}`. A declaration rule that emits a node may also carry attribute entries
`{name, template}`, the name a lowercase word. The template is constant text, kept as written, or
it names only sources the rule's id reads: `declared_name`, a field, or the group of the id's
docblock source. A filled value has each run of whitespace made one space and is cut at 300
characters; a value that comes out empty sets nothing. The node gets the value under that name,
and its provenance row lists the name in `sets`. A template that names anything else refuses the
map with exit 26: a declaration rule's attribute template names only the sources of its id and line.

The map schema declares one such mark, `resolution: runtime`: an unknown boundary, reason
run-time. A rule read this call site, but its target or argument is built at run time, and no rule
will draw the edge. The node's state is `unknown_boundary`. A map rule writes the same mark beside
the node it emits, as
[Mark a place decided at run time](rutter-author-guide-map-rules.md#mark-a-place-decided-at-run-time)
says.

```yaml
  emits:
  - node: {type: own.call_site}
  - attribute: {name: resolution, template: runtime}
```

A docblock source in the id is also a condition: a match with no docblock, or one the pattern does
not fit, makes nothing. A rule that repeats another rule's id and adds the docblock source so sets
an attribute only on the nodes whose comment fits. `php_basic`'s `types/summary.yaml` sets
`summary`, the first content line of the docblock, beside the node `find_method` makes:

```yaml
- rule: method_summary
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id:
    from: [enclosing_type, declared_name, {docblock: '\A/\*\*(?:[ \t]*\n[ \t]*\*)*[ \t]*(?<summary>[^@{\s*/][^\n]*?)[ \t]*(?:\*/)?[ \t]*(?:\n|\Z)'}]
    template: "{enclosing_type}::{declared_name}"
  emits:
  - node: {type: php.method}
  - attribute: {name: summary, template: "{summary}"}
  confidence: declared
```

The pattern's group is one line, so a summary that runs over two lines keeps its first. A comment
says what its author wrote, not what the code does; text a person or a model writes about the
code goes in the descriptions file, not in the map.

## Declared attributes

A pack file may declare node attributes under `attributes`, as it declares `edge_kinds`. A map
rule writes only a declared attribute. A file rule may still write an attribute no pack declares,
as `summary` above; a rule that writes a declared one is held to its declaration.

```yaml
attributes:
- name: switched
  on: [box.unit]
  description: The unit is switched off.
  spreads: true
  spreads_along:
  - {kind: has_knob, to: to}
  mark: switched off
```

- `on` lists the node types a rule may write the attribute on; a type below one counts. A rule
  that writes it on its own node is checked before any source file is read. A map rule that writes
  it on its `matched_node` is checked when it fires.
- `spreads: true` carries a container's value to its members through every grouping kind
  (`groups: true`), from the edge's to end to its from end, and on through their members. A node
  that holds a value of its own keeps it. Otherwise the nearest containers that hold one decide:
  one value when they agree, `differs` when they do not. The value is written into the map, with a
  provenance row whose rule is `spread.<name>`, whose pack is the declaring one, and whose
  confidence is the weakest of the row that set the value and the grouping edges on the way.
- `spreads_along` lists further edge kinds the value travels along, besides the grouping kinds.
  Each entry names a `kind` and the end the value goes `to`: `to` carries it from the edge's from
  end to its to end, `from` the other way. The walk takes these steps and grouping steps together,
  as one walk, with the same nearest-holder rule, row and confidence. Use it for a member that
  hangs from its container by an edge that does not group, such as a method from its class. It
  needs `spreads: true`.
- `mark` is a short text a reader shows beside a node that holds the attribute: one to 40
  characters, with no `[`, `]` or line break. The map's header `marks` names the mark of each
  declared attribute some node holds, so a reader needs no pack. Every navigation command prints
  it in brackets on each row that names such a node, whatever the value, and `periplus find
  --mark TEXT` lists those nodes. Write the attribute only on the things the mark is true of.

`drupal_basic` uses all three keys. `module/module_installed.yaml` declares `installed` on
`drupal.module` and `drupal.theme`, with `spreads: true` and `mark: not installed`. The two map
rules that find a module or theme `core.extension` does not list write `installed: no` beside
their `not_installed_by` edge. The value spreads to the module's functions, classes, routes and
templates, and with `spreads_along` over `php_basic`'s `contains`, `declares_property`,
`has_call_site`, `property_typed_as` and `has_parameter`, and `manager_call_in` toward its from
end, on to each class's methods, properties, call sites, property types and parameters, so each
of their rows prints `[not installed]`.

Any stack's rutter can declare its own. A Go rutter could declare `built` on a Go file, with
`spreads: true` and `mark: left out by build tag`, and write `built: no` on a file whose build tag
the project's build leaves out.

The check refuses, with exit 19, a rule that writes an attribute neither its rutter nor one it
depends on declares, when the rule is a map rule or another rutter declares the name; a rule that
writes a declared attribute on its own node of a type `on` does not reach; one name declared with
different `on`, `spreads`, `spreads_along`, `mark` or description in two places; a type in `on`
that neither the rutter nor one it depends on declares; a `spreads_along` without `spreads: true`;
a kind in `spreads_along` that neither the rutter nor one it depends on declares; and a declaration
of `type_conflict` or `resolution`, which the engine reserves. A mark that breaks its limits is a
schema error, exit 16.

## Attributes on edges

An edge emit of any rule may carry `attributes`, each a name and where its value comes from. The
rule kind decides the form, the same one its node attributes take:

| Rule | Form | Filled from |
|------|------|-------------|
| text, map | `{template: ...}` | captures, values, path and settings values |
| declaration | `{template: ...}` | the sources its id names; text alone is kept as written |
| reference | `{template: ...}` | `enclosing_type`, `enclosing_method`, `name_matches` groups |
| attribute | `{from: {attribute_argument: <name or position>}}` | that argument's text |
| annotation | `{from: {annotation_key: <key>}}` | that key's value |
| data | `{from: {key: <key path>}}` | the first value the path reaches |

```yaml
# text: {slot} is a capture of match.text
- {edge: {kind: attaches, from: this_node, to: {template: '{other}'}, attributes: {slot: {template: '{slot}'}}}}
# map: {slot} is a capture of where or follow
- {edge: {kind: hooks, from: matched_node, to: {template: '{other}', type: box.unit}, attributes: {slot: {template: '{slot}'}}}}
# declaration: the id reads [enclosing_type, declared_name]
- {edge: {kind: contains, from: enclosing_class, to: this_node, attributes: {called: {template: '{declared_name}'}}}}
# reference
- {edge: {kind: calls, from: enclosing_declaration, to: {types: [kit.function]}, attributes: {inside: {template: '{enclosing_method}'}}}}
# attribute: #[Mark('tick', weight: 'heavy')]
- {edge: {kind: marks, from: enclosing_method, to: {from: {attribute_argument: '0'}}, attributes: {weight: {from: {attribute_argument: weight}}}}}
# annotation: @Kit(id = "k1", role = "lead")
- {edge: {kind: kit_of, from: this_node, to: enclosing_class, attributes: {role: {from: {annotation_key: role}}}}}
# data: one edge per label, each with its own label's color, and the item's shelf
- {edge: {kind: labelled, from: this_node, to: {from: {key: labels.*.name}}, attributes: {color: {from: {key: labels.*.color}}, shelf: {from: {key: shelf}}}}}
```

An attribute whose template names an absent value, an argument or key the match does not give,
or whose key path reaches nothing, a mapping or a list, is not written; the edge is still made, and
no row is listed. A number, true or false is written as that value; an edge end reads it as text. A data rule pairs each value with
its own end: a key path with a star is read inside the list item the end comes from, so
`labels.*.color` gives each `labels.*.name` edge its own label's color, and a key path with no
star, as `shelf`, is read once for the fire. The item is the end's key path, or the `each` part of
the list form, cut after its last star; a key path with a star in another list, or on an end that
reads no list, refuses the rule with exit 26. `literal`, `pattern` and `normalize` are accepted and
not executed, on an edge as on a node. A map rule reads the value a file rule wrote on an edge it
walks with the `edge_attribute` follow step
([Map rules](rutter-author-guide-map-rules.md)).

The edge in the map holds `attributes` only when a rule wrote one, and the provenance row of each
rule that wrote one names it under `sets`. One edge is one kind, from and to, found at one place
or many. When every place that wrote a value gives the same one, the map holds that value. When
places, or two rules at one place, give different values, it holds
`{"differs": [{file, line, value}, ...]}` with each place's value, sorted, so a reader sees which
value belongs to which line. Every navigation command prints the attributes after the edge's
kind, as `hooks [slot: #open]`; a value that differs prints each value once,
`[slot: #open, #close]`. `periplus find` matches an edge by an attribute value.

A pack file may declare edge attributes under `edge_attributes`, as `attributes` declares node
ones; `on` lists edge kinds:

```yaml
edge_attributes:
- {name: slot, on: [hooks], description: the slot as written}
```

A map rule writes only a declared edge attribute. A file rule may write one no pack declares; a
rule that writes a declared one is held to it. The check refuses, with exit 19, a map rule that
writes an edge attribute neither its rutter nor one it depends on declares, and a file rule that
does so when another rutter declares the name; a declared one written on an edge of a kind `on`
does not list; one name declared with different `on` or description in two places; a kind in `on`
that neither the rutter nor one it depends on declares; and `type_conflict` or `resolution`,
declared or written on an edge, which the engine reserves. `drupal_basic` declares `key` on
`registers_form_handler` and `registers_element_callback`, the key the callable is registered
under; `entry` on the entity handler edges, a form operation or a route provider's name;
`applies_to` and `priority` on `tagged_as`, each read from its own tag, with `priority` also
on `subscribed_by`, a listener's priority carried from its subscription by an `edge_attribute`
step; `listens_to`, the event a core subscriber base keys to a method, held as data; and
`dispatcher`, on `subscribed_by` and `subscribed_by_function`, the dispatcher a listener tag or
attribute names.

## The grammar's node kinds

No page lists a grammar's node types and fields. Print the tree of a sample file with the
pinned grammar and read the names from it. Use the Python that Periplus runs in, which holds
`tree_sitter`. `periplus status` lists each pinned grammar under Grammars: `present in
environment`, or present in a folder Periplus installed it into. For a folder, start the command
with `PYTHONPATH=<folder>`:

```
$ python3 -c "import sys, tree_sitter as ts, tree_sitter_php as g; \
  print(ts.Parser(ts.Language(g.language_php())).parse(open(sys.argv[1], 'rb').read()).root_node)" a.php
```

Each parenthesis opens a node type, such as function_call_expression, and a word before a colon is a
field, such as function: the names `match.reference`, `match.declaration` and `name_child` take.
Another grammar's package may name its function language(), as tree_sitter_go does.

## Filtering the keys of a list-form edge end

When an edge end's `from` is a list holding an `each` part, `where` may hold `listed_at`,
`matches` and `not_matches`. `matches: 'js/*'` keeps only the keys of the `each` part that the glob
selects. `not_matches` drops the keys its glob selects and may repeat, one glob per condition. A
key that is dropped gives no edge and no node. `listed_at` and `matches` may each appear once.
Any other condition, a repeat of those two, a glob that is not a string, or a glob on a list with
no `each` part refuses the rule with exit 26.

An end that reads one key, `from: {key: ...}`, takes the same `matches` and `not_matches`, as
globs on each value it reads. `where: [{matches: '*+*'}, {not_matches: '*,*'}]` keeps a value
that holds a plus and no comma, so the `pattern` meets only values it can fill. A value they
leave out gives no edge and lists no skipped row. The globs test text: a value that is a
mapping or a list where text is read still lists its row, whatever the globs say. `matches` may
appear once; `listed_at`, any other condition or a glob that is not a string refuses the edge.

## An edge from the file: enclosing_file

A declaration rule's edge may start or end at the file that holds the match, `from: enclosing_file`,
beside `this_node` and `enclosing_class`. The end is the node that a declaration rule on the file's
root made for that file, in this pack or in a pack it depends on; `js_basic` makes a `js.file`
node from `program`. The rule
needs a twin node rule with the same match and id, since a rule makes a node or an edge. Keep the
twins in one file and share the match through a YAML anchor: `match: &m {...}`, then `match: *m`. When no
rule made a node for the file, the edge is skipped and `skipped` says
`the map holds no thing for the file`. This is `drupal_js_basic` linking a script to its behavior:

```yaml drupal_js_basic@0.3.1/behavior/behavior.yaml
- rule: behavior_from_assignment_in_file
  reads: file
  in: [js_source]
  match: {declaration: assignment_expression, name_child: left, body_child: object, filetype: javascript, where: [{has_child: object}, {name_matches: 'Drupal\.behaviors\.[A-Za-z_$][\w$]*'}]}
  id: {from: [namespace, declared_name], template: '{namespace}:{declared_name}', normalize: [{replace: ':Drupal\.behaviors\.', with: ':'}]}
  emits: [{edge: {kind: script_declares_behavior, from: enclosing_file, to: this_node}}]
  confidence: declared
```

A pack outside the bundle uses both this end and the key filter above with no engine change:
In the Periplus repository, [`tests/test_demo_d_library_files.py`](../tests/test_demo_d_library_files.py) maps a project-local pack that has them and gets the same nodes
and edges as the bundled rutters.

## An edge end from the file's path alone: from: []

A data rule's edge end may be `from: []` with a `template` and nothing else. The template is
filled once per fire from what the rule's id may name, the file's path values among them, at the
fire's line, and reads no key of the file. `drupal_basic` uses it for `config_owner_named`: each simple configuration file links to an
internal node named for the module or theme its name starts with. An end with `from: []` and no template refuses the rule with exit
26. This project-local pack links each configuration file to the module its file name starts
with:

```yaml .periplus/packs/owner@0.0.1/pack.yaml
pack: owner
version: 0.0.1
depends: []
folders:
  config: ./config
files:
  types:
    yml:
      endings: [yml]
      reader: data
      format: yaml
      path_values:
        owner:
          pattern: '^(?:.*/)?(?<owner>[^/.]+)\.[^/]+\.yml$'
          template: '{owner}'
```

```yaml .periplus/packs/owner@0.0.1/rules/config.yaml
node_types:
- name: app.config
  id_namespace: app.config
- name: app.module
  id_namespace: app.module
edge_kinds:
- kind: provided_by
  from: app.config
  to: app.module
rules:
- rule: config_file
  reads: file
  in: [config]
  match: {file: '*', filetype: yml}
  id: {template: '{file_stem}'}
  emits: [{node: {type: app.config}}]
  confidence: declared
- rule: config_provider
  reads: file
  in: [config]
  match: {file: '*', filetype: yml}
  id: {template: '{file_stem}'}
  emits:
  - edge:
      kind: provided_by
      from: this_node
      to: {from: [], template: '{owner}'}
  confidence: inferred
```

`config/mymod.settings.yml` gives the edge `app.config::mymod.settings` to `app.module::mymod`, a
referenced node, since no rule maps the module. A file whose name the pattern does not fit has no
`owner` value and gives no edge. In the Periplus repository, [`tests/test_demo_d_template_rules.py`](../tests/test_demo_d_template_rules.py) maps a rutter of this shape.

## A call on a property of the enclosing object

A call such as `$this->mailer->send()` names a property of the enclosing object. `php_basic` maps
it with rules alone, and the engine looks up no declared type. Three declaration rules each mint a
`php.property_type` node, `<class>::$<name>::<type>`, at the property: `find_property_type` for a
typed property, `find_promoted_property_type` for a promoted constructor parameter, and
`find_var_property_type` for a docblock such as `/** @var Mailer */`, whose at-var pattern the
rutter writes. The type resolves through the file's imports and namespace, as a written name does.
A `property_typed_as` edge runs from each property to its type node. The map rule
`calls_through_typed_property` reads each call site:

```yaml php_basic@0.5.2/edges/find_structure.yaml
- rule: calls_through_typed_property
  reads: map
  match:
    node_type: php.call_site
    where: [{id_matches: '^php\.call_site::(?<site>(?<class>[^:]+)::[^:]+::\$this->(?<member>\w+)->(?<method>\w+))$'}]
    follow:
    - node: 'php.type::{class}'
    - id_matches: '^(?<from_node>.+)$'
    - ancestors: [inherits]
    - ancestors: [mixes_in]
    - id_matches: '^php\.type::(?<owner>.+)$'
    - not: [{node: 'php.private_property::{owner}::${member}'}, {not: [{node: '{from_node}'}, {ancestors: [mixes_in]}, {id_matches: '^php\.type::{owner}$'}]}]
    - node: 'php.property::{owner}::${member}'
    - edge: property_typed_as
    - id_matches: '^php\.property_type::[^:]+::\$\w+::(?<type>(?<declarer>\\?[A-Za-z_][\w\\]*))$'
    - try: *method_on_type_or_ancestor
    - node: 'php.call_site::{site}'
    - edge: call_site_in
    unless_matched:
    - - &type_not_held {not: [{node: 'php.type::{type}'}]}
      - node: 'php.member_assignment::{owner}::$this->{member}'
      - edge: assigned_value
      - id_matches: '^php\.member_assignment_value::[^:]+::(?<setter>[^:]+)::\$this->\w+=\$(?<parameter>\w+)$'
      - node: 'php.parameter::{owner}::{setter}::${parameter}'
      - edge: parameter_typed_as
      - id_matches: '^php\.parameter_type::[^:]+::\$\w+::(?<held>\\?[A-Za-z_][\w\\]*)$'
      - node: 'php.type::{held}'
    - - *type_not_held
      - node: 'php.member_assignment::{class}::$this->{member}'
      - edge: assigned_value
      - id_matches: '^php\.member_assignment_value::[^:]+::(?<setter>[^:]+)::\$this->\w+=\$(?<parameter>\w+)$'
      - node: 'php.parameter::{class}::{setter}::${parameter}'
      - edge: parameter_typed_as
      - id_matches: '^php\.parameter_type::[^:]+::\$\w+::(?<held>\\?[A-Za-z_][\w\\]*)$'
      - node: 'php.type::{held}'
    - - *type_not_held
      - node: 'php.member_assignment::{owner}::$this->{member}'
      - edge: member_new_typed_as
      - id_matches: '^php\.member_new_type::[^:]+::\$this->\w+::(?<held>\\?[A-Za-z_][\w\\]*)$'
      - node: 'php.type::{held}'
  emits: [{edge: {kind: calls, from: matched_node, to: {template: '{declarer}::{method}', types: [php.method], on_miss: unresolved}}}]
  confidence: inferred
```

It goes up `inherits`, and `mixes_in` to the traits each class uses, from the call's class to the
class that declares the property, through `property_typed_as` to its type. A `not` step passes
over a private property that an ancestor declares, which the calling class cannot reach. The
`try` step, the YAML alias of the steps that `calls_through_assigned_property` below names
`method_on_type_or_ancestor`, climbs the same way from the type to the nearest class that declares
the method, passing over an abstract trait method and an ancestor's private method, and sets
`declarer` to it. A `try` step that finds nothing is skipped, so `declarer` stays the type. The
rule emits `calls` from the method around the call to `<declarer>::<method>`, at the call site's
line, inferred. A property with no declared type keeps its call site node and gets no `calls` edge
and no skipped row. The `unless_matched` chains drop the edge when the map does not hold the
declared type and the property is also assigned a class the map holds, from a typed parameter or
by a `new`: a stale `@var` beside a typed constructor gives no edge.

A nullable type, `?Mailer`, and a union of one class name with null, false or scalars, such as
`Mailer|null` or `string|Mailer`, also give the class. `find_nullable_property_type` and its
promoted twin gate on `has_child: optional_type`; `find_union_property_type` and
`find_union_promoted_property_type` gate on `has_child: union_type`. `{qualified: type}` on a union
takes its first class-like name and skips null, false and scalars, so `Mailer|Other` would join
`Mailer`. The union rules therefore add a guard, a `name_matches` on the `type` child that admits
one class-like name among `null`, `false`, `true`, `int`, `float`, `string`, `bool`, `array`,
`iterable`, `mixed` and `callable`, in any order. `union_property_typed_as` and
`union_promoted_property_typed_as` carry the same gate and guard to the property. A union of two or
more class names makes no node, no edge and no skipped row.

A property that a constructor assigns from a typed parameter has no declared type. `php_basic`
finds it the same way: small declaration rules state each part at its own line, and one
`reads: map` rule joins them. The
parts are a property, `{enclosing_type}::{declared_name}`, with a `declares_property` edge from
its class; a parameter of a method, `<class>::<method>::$<name>`, and for one typed by a class
name its twin, whose id ends in the type that `{qualified: type}` resolves through the file's
imports; an assignment `$this-><member> = ...`, one node for each class and member, with an
`assigned_value` edge to a twin holding the assigning method and the right-hand text; and a call
site `$this-><member>-><method>()`, with an edge to and from its enclosing method through
`enclosing_method`. A `{declared: <type>}` end reaches only a node whose id leaves out
`enclosing_method`: the type twin in the parameter pair, and in the assignment pair the assignment
node, not its twin. A function's parameter has no enclosing method;
`variable_calls_in_function.yaml` gives it the id `<function>::$<name>`. The map rule reads each call site. This is a shorter form of
the rule in the rutter, which also handles a property with a declared type and a tested call:

```yaml
- rule: calls_through_assigned_property
  reads: map
  match:
    node_type: php.call_site
    where: [{id_matches: '^php\.call_site::(?<site>(?<class>[^:]+)::[^:]+::\$this->(?<member>\w+)->(?<method>\w+))$'}]
    follow:
    - node: 'php.type::{class}'
    - id_matches: '^(?<from_node>.+)$'
    - ancestors: [inherits]
    - ancestors: [mixes_in]
    - id_matches: '^php\.type::(?<owner>.+)$'
    - not: [{node: 'php.private_property::{owner}::${member}'}, {not: [{node: '{from_node}'}, {ancestors: [mixes_in]}, {id_matches: '^php\.type::{owner}$'}]}]
    - node: 'php.property::{owner}::${member}'
    - node: 'php.member_assignment::{owner}::$this->{member}'
    - edge: assigned_value
    - id_matches: '^php\.member_assignment_value::[^:]+::(?<setter>[^:]+)::\$this->\w+=\$(?<parameter>\w+)$'
    - node: 'php.parameter::{owner}::{setter}::${parameter}'
    - edge: parameter_typed_as
    - id_matches: '^php\.parameter_type::[^:]+::\$\w+::(?<type>(?<declarer>\\?[A-Za-z_][\w\\]*))$'
    - try: &method_on_type_or_ancestor
      - node: 'php.type::{type}'
      - id_matches: '^(?<from_node>.+)$'
      - ancestors: [inherits]
      - ancestors: [mixes_in]
      - id_matches: '^php\.type::(?<declarer>.+)$'
      - not: [{node: 'php.trait_abstract_method::{declarer}::{method}'}]
      - not: [{node: 'php.private_method::{declarer}::{method}'}, {not: [{node: '{from_node}'}, {ancestors: [mixes_in]}, {id_matches: '^php\.type::{declarer}$'}]}]
      - node: 'php.method::{declarer}::{method}'
    - node: 'php.call_site::{site}'
    - edge: call_site_in
  emits: [{edge: {kind: calls, from: matched_node, to: {template: '{declarer}::{method}', types: [php.method], on_miss: unresolved}}}]
  confidence: inferred
```

It goes up `inherits` and `mixes_in` to the call's class or its nearest ancestor that declares the property, to
that class's assignment of it, to the assigned parameter of the assigning method, and to its type.
Every step names a whole id with `node:` or follows an edge. The `try` step then finds the class
that declares the method, as in the rule above. The `calls` edge runs from the method around the
call to `<declarer>::<method>`, at the call site's line, inferred.
`drupal_basic@0.6.2/service` holds the same walk for a property assigned `\Drupal::service('<id>')`, in single or double quotes: it follows
`service_class` from that service to its class. Its `service_chain_calls.yaml` and
`service_local_calls.yaml` take the same walk for a call on the service written in one expression
and on a method's local variable assigned the service.

`calls_through_property_assigned_here` is the same walk without the `php.type` node, the
`ancestors` step, the owner `id_matches` and the property node. It follows
`php.member_assignment::{class}::$this->{member}` in the calling class itself, so a child that
assigns a property its parent declares joins its own calls. A class that declares and assigns its
own property is matched by both map rules, and its edge carries two provenance rows. A call in a
parent class through a property only a child assigns gives no edge: no rule walks from the parent
to the child's assignment. A property typed by a union of two or more class names gives no edge
either, and neither does a property set in `create()` from `$container->get('<id>')`. Such a call keeps its
call site node, with no `calls` edge. In a Drupal class,
`drupal_basic@0.6.2/call/service_through_create.yaml` gives that call a `calls_service` edge to
the service `create()` names, at the call's line.

## Keys the schemas accept and the engine does not run

A rule holding one cannot be executed, and a manifest or pack file holding one outside a rule is
refused too. Either stops the map with exit 26, naming the key and the file. Each line is a holder and its keys; a
star is any key or item.

```text
file: embedded_regions excluded_tokens recommendations resolution
file.edge_kinds.*: confidence source
file.embedded_regions.*: close host_constructs_inside language line_offset open skip_when_empty
file.excluded_tokens.*: case_sensitive group positions tokens
file.imports.*: binds_through_alias
file.imports.*.facts: target_fqn
file.node_types.*: container synthetic
file.recommendations.*: text topic
file.resolution: detect_references_independently_of_imports match never_match_by
    on_multiple_definitions on_zero_definitions scope
file.rules.*.emits.*: role type
file.rules.*.emits.*.edge.attributes.*: literal normalize pattern
file.rules.*.emits.*.edge.attributes.*.from: argument argument_class argument_key array_key_class
    capture each each_key incoming_edges literal qualified value
file.rules.*.emits.*.edge.attributes.*.normalize.*: replace with
file.rules.*.emits.*.edge.from: normalize
file.rules.*.emits.*.edge.from.from: annotation_key argument argument_class argument_key
    array_key_class attribute_argument each each_key incoming_edges literal qualified value
file.rules.*.emits.*.edge.from.from.*: annotation_key argument argument_class argument_key
    array_key_class attribute_argument capture each_key incoming_edges literal qualified value
file.rules.*.emits.*.edge.from.normalize.*: replace with
file.rules.*.emits.*.edge.from.where.*: ancestor_reaches applies_to attribute_argument
    base_is_known_plugin contained_by_type has_argument has_child has_incoming_edge has_key
    has_promoted_constructor_parameter id_matches in_method_with_attribute in_table is_mapping
    key method_set_covers name name_matches not_in_table not_within on_service within
file.rules.*.emits.*.edge.from.where.*.in_table: capture fill pattern table
file.rules.*.emits.*.edge.from.where.*.name_matches: child nth pattern
file.rules.*.emits.*.edge.from.where.*.not_in_table: capture fill pattern table
file.rules.*.emits.*.edge.to.from: argument_class argument_key array_key_class each each_key
    incoming_edges literal value
file.rules.*.emits.*.edge.to.from.*: annotation_key argument argument_class argument_key
    array_key_class attribute_argument capture each_key incoming_edges literal qualified value
file.rules.*.emits.*.edge.to.where.*: ancestor_reaches applies_to attribute_argument
    base_is_known_plugin contained_by_type has_argument has_child has_incoming_edge has_key
    has_promoted_constructor_parameter id_matches in_method_with_attribute in_table is_mapping
    key method_set_covers name name_matches not_in_table not_within on_service within
file.rules.*.emits.*.edge.to.where.*.in_table: capture fill pattern table
file.rules.*.emits.*.edge.to.where.*.name_matches: child nth pattern
file.rules.*.emits.*.edge.to.where.*.not_in_table: capture fill pattern table
file.rules.*.emits.*.node: state
file.rules.*.id: on_miss
file.rules.*.id.from: argument_class argument_key array_key_class each each_key incoming_edges
    literal value
file.rules.*.id.from.*: annotation_key argument argument_class argument_key array_key_class
    attribute_argument capture each each_key incoming_edges key literal value
file.rules.*.match: argument array_entry grammar method_call static_call subscript_assignment
file.rules.*.match.where.*: ancestor_reaches attribute_argument base_is_known_plugin
    contained_by_type has_argument has_incoming_edge has_promoted_constructor_parameter
    in_method_with_attribute listed_at matches method_set_covers name not_matches on_service
file.rules.*.values.*.from: annotation_key argument argument_class argument_key array_key_class
    attribute_argument each each_key incoming_edges key literal qualified value
manifest.files: cache_key_includes
```
