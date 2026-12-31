# A condition on a second child, an id that must fit a pattern, and a declared end

A tree rule can test the text of any child of its match, not only the name. A tree declaration
rule can also require that its id source fit a pattern, and start or end an edge at the node
another rule declares at the same match. No worked example below is Drupal. In the Periplus repository, [`tests/test_demo_b_tree_rules.py`](../tests/test_demo_b_tree_rules.py), [`tests/test_declared_end.py`](../tests/test_declared_end.py) and [`tests/test_property_type_sources.py`](../tests/test_property_type_sources.py) map planted rutters that use these abilities; an installed package holds no tests. An annotation rule can fire on every entry of a group nested in a docblock annotation, and a text rule or a docblock source on every item of a list written in one value. Two sections read a class constant as a call's argument: as the text it is declared with, and as the class it names. The last three name a record by its line, read what the code writes about a name at one place, and keep a copied value out of the map.

## A call tested on its class and its method

Laravel reads a setting through a facade, as `Config::get('app.name')`. A rule on the method alone
also takes `Cache::get(`; a rule on the class alone also takes `Config::set(`. This rutter depends
on `laravel_basic` and tests both:

<!-- example facade: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - laravel_basic@0.1.2
  - facades@0.0.1
```

<!-- example facade: .periplus/packs/facades@0.0.1/pack.yaml -->
```yaml
pack: facades
version: 0.0.1
depends: [laravel_basic]
```

<!-- example facade: .periplus/packs/facades@0.0.1/rules/config.yaml -->
```yaml
rules:
- rule: config_facade_get
  reads: file
  in: [source]
  match:
    reference: scoped_call_expression
    name_child: name
    filetype: php
    where:
    - {name_matches: {child: scope, pattern: '\\?(?:Illuminate\\Support\\Facades\\)?Config'}}
    - {name_matches: get}
  emits:
  - edge:
      kind: reads_config
      from: enclosing_declaration
      to: {from: {argument: 0}, types: [laravel.config_key], on_miss: unresolved}
  confidence: declared
```

<!-- example facade: config/app.php -->
```php
<?php

return [
    'name' => 'Shop',
];
```

<!-- example facade: app/Http/Controllers/HomeController.php -->
```php
<?php

namespace App\Http\Controllers;

use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Config;

class HomeController
{
    public function show()
    {
        $name = Config::get('app.name');
        Config::set('app.name', 'Store');
        return Cache::get('app.name');
    }
}
```

The mapping form of `name_matches` names its `child`: a field of the matched node, or else the node
type of its first child of that type. The string form tests the first `name_child`, as before. Each
pattern must match the child's whole text, whatever its node type. A match without that child fails
the condition. A child is one level down; a grandchild cannot be named. A match that fails any
condition makes nothing: no edge, no row under `skipped`, and no fire. The map's `reads_config`
edges and the rule's fires are exactly these:

<!-- example facade map -->
```text
edge php.method::App\Http\Controllers\HomeController::show reads_config laravel.config_key::app.name app/Http/Controllers/HomeController.php:12
fires config_facade_get 1
```

The `to` end takes the keys of any reference rule's end, `fallback` among them, as
[Tree references](rutter-author-guide-references.md) describes.

### The second child of one type

Some nodes hold two children of one type and no field. In PHP, the array entry
`'template' => 'emails.welcome'` is an `array_element_initializer` with two `string` children.
`nth: 2` tests the second one, counted from 1. This rule reads a view named under the key
`template` in any array:

<!-- example nth: .periplus/packs/mailer@0.0.1/rules/template.yaml -->
```yaml
rules:
- rule: renders_template_key
  reads: file
  in: [source]
  match:
    reference: array_element_initializer
    name_child: string
    filetype: php
    where:
    - {name_matches: {child: string, pattern: "'template'"}}
    - {name_matches: {child: string, nth: 2, pattern: "'(?<view>[\\w.]+)'"}}
  emits:
  - edge:
      kind: renders
      from: enclosing_declaration
      to: {template: '{view}', types: [laravel.view], on_miss: unresolved}
  confidence: inferred
```

The rutter `mailer@0.0.1` depends on `laravel_basic`, and the project pins both. In
`app/Mail/Welcome.php`, a method returns `['subject' => 'Welcome', 'template' => 'emails.welcome']`
over two lines, and `resources/views/emails/welcome.blade.php` exists:

```
$ periplus neighbors Welcome::content
periplus neighbors php.method::App\Mail\Welcome::content
sets off:     1 hop, 1 thing
how to read a row: B with KIND, indented under A, says A KIND B; :N is line N of the file of the row above
content  php.method  mapped  start  app/Mail/Welcome.php:7
  emails.welcome  laravel.view  mapped  renders  :11
```

The `subject` entry fails the first condition, so it makes nothing. Without `nth`, the mapping
form tests the first child of that type. A match with fewer children of that type fails the
condition.

### A name that is the matched node: name_child itself

Some grammars give a name a node type of its own, as Go's `type_identifier`, and put it under a
different parent in each place the code may write it: a parameter, a field, a composite literal, a
conversion. A rule per parent misses the parent nobody thought of. `name_child: itself` on a
reference rule reads the matched node as the name, so one rule reads every place. This rutter
extends `go_basic` and links each function to the types it writes:

<!-- example name-itself: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - go_basic@0.1.2
  - kit@0.0.1
values: {go_module: example.com/shop}
```

<!-- example name-itself: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: [go_basic]
```

<!-- example name-itself: .periplus/packs/kit@0.0.1/rules/types.yaml -->
```yaml
node_types:
- {name: kit.type_name, id_namespace: kit.type_name}
edge_kinds:
- {kind: writes_type, from: [go.function, go.package], to: kit.type_name, description: the function writes that type name}
rules:
- rule: writes_type
  reads: file
  in: [go_source]
  match:
    reference: type_identifier
    name_child: itself
    filetype: go
    where:
    - name_matches: '(?<type>\w+)'
    - not_within: [{type: type_spec, field: name, direct: true}]
  emits: [{edge: {kind: writes_type, from: enclosing_declaration, to: {template: '{type}', types: [kit.type_name]}}}]
  confidence: declared
```

<!-- example name-itself: shop/shop.go -->
```go
package shop

type Item struct{}

func Sell(in []Item) any {
	return map[string]*Item{}
}
```

`periplus validate kit` reports no problem. The map holds one `writes_type` edge from
`go.function::example.com/shop/shop.Sell` to `kit.type_name::Item`, at lines 5 and 6, and one each
to `any` and `string`. `within` and `not_within` still test the node's parents, so the declaration's
own name is left out.
`itself` stands alone; in a list the rule is refused with exit 26:

```text
kit/rules/types.yaml: the rule writes_type cannot be executed: name_child: itself is the whole matched node, so it stands alone
```

On a declaration rule `itself` is a field the grammar does not have, and the rule is refused so.

## An id that must start with a setting

WordPress asks a plugin to prefix its functions with its own name. In the plugin `acme`,
`acme_init` is the plugin's own; `acmeshop_init` and `format_price` are not. The plugin's name is a
settings value, and the id pattern names it in braces:

<!-- example prefix: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - php_basic@0.5.2
  - wp_prefix@0.0.1
values:
  plugin: acme
```

<!-- example prefix: .periplus/packs/wp_prefix@0.0.1/pack.yaml -->
```yaml
pack: wp_prefix
version: 0.0.1
depends: [php_basic]
```

<!-- example prefix: .periplus/packs/wp_prefix@0.0.1/rules/functions.yaml -->
```yaml
node_types:
- name: wp.plugin_function
  id_namespace: wp.plugin_function
rules:
- rule: plugin_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: declared_name, pattern: '^{plugin}_(?<task>\w+)$', template: '{plugin}:{task}'}
  emits: [{node: {type: wp.plugin_function}}]
  confidence: inferred
```

<!-- example prefix: wp-content/plugins/acme/acme.php -->
```php
<?php
/*
 * Plugin Name: Acme
 */

function acme_init() {
}

function acme_admin_menu() {
}

function acmeshop_init() {
}

function format_price($cents) {
    return number_format($cents / 100, 2);
}
```

The id steps run in order: `from`, `pattern`, `template`, `normalize`. `from` names one source. The
pattern is searched in its text, so `^` and `$` make it test the whole name. Its named captures join
the values the template may name. Without a template the id is the source text, and the pattern
only filters. `{plugin}` must be a path value or a settings value. The engine fills it with the
value as literal text before it compiles the pattern, so a dot in a value matches only a dot. A
source the pattern does not fit makes nothing: no node, no row under `skipped`, and no fire. The
map's `wp.plugin_function` nodes and the rule's fires are exactly these:

<!-- example prefix map -->
```text
node wp.plugin_function::acme:init mapped wp-content/plugins/acme/acme.php:6
node wp.plugin_function::acme:admin_menu mapped wp-content/plugins/acme/acme.php:9
fires plugin_function 2
```

A class rule with a pattern and a `body_child` is still the holder of its members. When the pattern
drops a class, its members get no enclosing type. A rule whose id names `enclosing_type` makes
nothing for them, and no edge reaches `enclosing_class`. No row under `skipped` reports either.

An id that `normalize` empties is still minted. The test for an empty id runs before `normalize`.
So `normalize: [{replace: '^tmp_.*', with: ''}]` turns `tmp_one` into an id with nothing after
the `::`, and the rule counts a fire.

Only a tree declaration rule takes `id.pattern`. The map refuses it with exit 26 on a text rule, an
attribute rule, a data rule, an id from a call's argument, or an id with a list of sources.

## An edge from a node another rule declares

A module names its scheduled tasks by prefix: `mymod_cron` runs the task `cron`. The rutter
`tagger` depends on `php_basic`, whose rule `find_function` declares each function as
`php.function`. Its rule `task` declares `tag.task` from the name. Its rule `runs` joins the two
with the end `{declared: <type>}`:

<!-- example declared: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - tagger@0.0.1
```

<!-- example declared: .periplus/packs/tagger@0.0.1/pack.yaml -->
```yaml
pack: tagger
version: 0.0.1
depends: [php_basic]
folders:
  code: ./**
files:
  extends: php_basic
  add_extensions: [module]
```

<!-- example declared: .periplus/packs/tagger@0.0.1/rules/tag.yaml -->
```yaml
node_types:
- name: tag.task
  id_namespace: tag.task
edge_kinds:
- kind: runs_task
  from: php.function
  to: tag.task
rules:
- rule: task
  reads: file
  in: [code]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: declared_name, pattern: '^mymod_(?<task>.+)$', template: '{task}'}
  emits: [{node: {type: tag.task}}]
  confidence: declared
- rule: runs
  reads: file
  in: [code]
  match: {declaration: function_definition, name_child: name, filetype: php}
  emits: [{edge: {kind: runs_task, from: {declared: php.function}, to: {declared: tag.task}}}]
  confidence: declared
```

The project holds one file, `mymod.module`:

<!-- example declared: mymod.module -->
```php
<?php

function mymod_cron()
{
}

function helper()
{
}
```

`{declared: <type>}` is the id of the node of that type that a rule of this rutter, or of one it
depends on, declares at the same match. It may stand at `from` or at `to` of an edge a tree
declaration rule emits. The id is the other rule's whole id, namespace and all. One rutter
declares each type, so the name picks that rutter's rules; when two of them declare the type at
one match, the first that fires there and mints an id gives it. The end does not test the other
rule's `in` folders or excludes. When that rule does not read the file, its node is referenced, of
the named type. The map's `runs_task` edges, the report's skipped rows and
the rules' fires are exactly these:

<!-- example declared map -->
```text
edge php.function::mymod_cron runs_task tag.task::cron mymod.module:3
skipped mymod.module:7 runs no runs_task edge: no rule makes a tag.task of the code there
fires task 1
fires runs 2
```

`helper` does not fit the pattern, so no rule declares a `tag.task` there. The edge is not made,
and the row names the end. The type must be one of the kind's types at that end, or a type below
one; any other refuses the map with exit 22, naming the rule and the type. A type that neither the
rutter nor one it depends on declares refuses the map with exit 23. Only a tree declaration rule
takes this end.

## A field resolved through the imports, and the method around a match

The first two blocks are not worked examples. In the Periplus repository,
[`tests/test_qualified_source.py`](../tests/test_qualified_source.py) and
[`tests/test_enclosing_method_end.py`](../tests/test_enclosing_method_end.py) run the same shapes. The example for a field of `within` is.

A tree declaration rule's id may list `{qualified: <field>}` among its sources. The engine reads
that field of the matched node and takes the first written name inside it: the field itself when
it is one, or, for a nullable type `?Foo`, the `Foo` within. It resolves that name through the
file's imports and namespace, by the rutter's `identity` and `imports` blocks, as it resolves a
written name at a reference rule's end. The template names the result by the field name. A name
that resolves to nothing is used as written. A field that holds no written name makes nothing. A
match without the field makes nothing, and the report lists it once per file under `skipped`:

```yaml
- rule: parameter
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id:
    from: [enclosing_type, declared_name, {qualified: type}]
    template: '{enclosing_type}::{declared_name}:{type}'
  emits: [{node: {type: probe.parameter}}]
  confidence: declared
```

With `use App\Service\Registration;` in `namespace App\Ctl;`, the parameter
`Registration $reg` of class `Thing` gets the id `App\Ctl\Thing::$reg:App\Service\Registration`.
`Helper $help`, not imported, gets `App\Ctl\Thing::$help:App\Ctl\Helper`. A nullable
`?Registration $maybe` gets `App\Ctl\Thing::$maybe:App\Service\Registration`, the name inside the
`?` resolved the same way. An untyped `$loose` gives the row `the id source type is absent`.

`enclosing_method` is the member of the enclosing type that holds the match, at which a rule of
the rutter or of one it depends on mints a node. As an id source it is that member's declared
name. As an edge end it is that node's id, at `from` or at `to`, with `this_node`,
`enclosing_class`, `enclosing_file` or `{declared: <type>}` at the other end:

```yaml
- rule: held_by
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php}
  id: {from: declared_name}
  emits: [{edge: {kind: probe_held_by, from: this_node, to: enclosing_method}}]
  confidence: declared
```

A match outside any type, or in no member a rule mints, has no enclosing method. An id that names
it makes nothing, and an edge that names it is not made. Outside any type no row under `skipped`
reports it, as for an id that names `enclosing_type` there, nor under a holder that gives its
full name, as a top-level function. Under a holder that hands on its own id, as a method made a
holder, an id that names it lists `the id source enclosing_method is absent: no member of <holder>
holds it`, once per file.
A match whose holder mints no id lists a row too, as
[Code nested in a method or in a nameless holder](#code-nested-in-a-method-or-in-a-nameless-holder)
shows.

The member sits in a body of the match's nearest holder, the nearest tree node a rule with a
`body_child` fires on. A function declared inside a method, which such a rule maps, is the nearest
holder of what it holds, so a match there has no enclosing method. As an edge end, the node is the
first that a rule mints at the member of a type the edge kind allows there, or a type below one;
as an id source, the name is the one the first rule minting a type not marked `internal` reads.
`enclosing_class` takes, among the holder rules that fire on the nearest holder, the first of a
type the edge kind allows.

Two `where` conditions of a tree declaration or reference rule read the tree nodes from the match's
parent up to its nearest holder, that holder included; the match's own type is not among them.
`within: [<node type>, ...]` passes a match only when one of those nodes has one of the types;
`not_within: [<node type>, ...]` passes it only when none has. Each type name is checked against
the grammar of the rule's file type when the rutter loads: a name the grammar does not define,
such as a misspelt one, refuses the rule with exit 26, and the message names the rule, the key and
the name.
`outside_body: [<node type>, ...]` beside `body_child` names the children of a holder that are
written where the holder stands: with `outside_body: [arguments]` on `anonymous_class`, a call in the
arguments of `new class($this->clock->now()) { ... }` belongs to the method around it, not to the
class. A type the grammar lacks, and the key without `body_child`, refuse the rule.
With no holder, the nodes run up to the file's root, or to a node that holds a body no rule fires
on. Nothing else stops them. An arrow function whose body is an expression holds no such body,
so in `x.z = () => a.b` the climb from `a.b` reaches the outer assignment through its right side;
a function whose block is a holder rule's body ends it there. A holder above the nearest one is
never read. Two rules then split one shape, a call in a method's own body and a call in a closure
inside it:

```yaml
match: {declaration: member_call_expression, name_child: object, filetype: php,
  where: [{not_within: [anonymous_function, arrow_function]}]}
```

The twin rule has `within: [anonymous_function, arrow_function]` and its own id. Each `within`
condition must hold. A function declared inside that closure is the nearest holder of its own
calls, so neither rule sees the closure above it.

An entry of either list may name a field too: `{type: <node type>, field: <field>}` is met only
when the climb reaches a node of that type from its child in that field. The match is that child,
or lies anywhere inside it. This is the general form. With `direct: true` the match must be that
child itself, so read the grammar's tree before you add it. A type alone and an entry with a field
mix in one list.

A write is the left side of an assignment, and everything else, the right side included, is a
read. This rutter extends `go_basic` and links each function to the fields of `conf` it reads:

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
write, so it makes nothing. With `direct: true`, it would fire too: Go's grammar puts an
`expression_list` in the `left` field, so the match is never the field's own child.

The type is checked as a node type and the field as a field that node type has in the grammar. A
misspelt field, or one the type does not have, refuses the rule with exit 26:

```text
kit/rules/settings.yaml: the rule reads_setting cannot be executed: not_within names the field body, which assignment_statement does not have in the go grammar
```

In JavaScript the left side holds the match itself, so `direct: true` tells a write of `conf.k`
from a read inside the left side:

```yaml
match: {reference: member_expression, name_child: object, filetype: javascript,
  where: [{name_matches: conf}, {not_within: [{type: assignment_expression, field: left, direct: true}]}]}
```

`conf.k = 1` is passed over; `x = conf.k`, a closure assigned on the right that reads `conf.k`,
`conf.k.j = 1` and `a[conf.k] = 1` each fire. In the last two, `conf.k` sits inside the left side
without being it, and the code reads it to find what to write. Without `direct`, those two are
passed over as well: use that form when anything written on the left counts, such as the names of
a destructuring pattern. A compound assignment such as `+=` is its own node type in most grammars;
list it as a second entry.

`direct` skips no node. In `(conf.k) = 1` the grammar puts a `parenthesized_expression` between
the match and the left side, so the rule above reads it as a read. To pass it over, add
`parenthesized_expression` as its own entry, which passes over every match in parentheses, or use
the form without `direct`.

An entry with a field may also test another child of the node it names:
`with: {field: <field>, kind: <node type>}`, `with: {field: <field>, text: <pattern>}`, or both
keys. The entry is then met only when that node has a child in the `with` field of that node
kind, named or anonymous such as an operator, whose whole text matches the pattern. Many grammars
give `delete x`, `typeof x` and `!x` one node type with the operand in one field; only the
operator child tells them apart. This rutter extends `js_basic` and keeps a delete of a key of
`conf` apart from its reads:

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

The `with` field is checked as a field the entry's type has, and the kind as a node type of the
grammar, as the entry's own type and field are. A misspelt kind refuses the rule with exit 26:

```text
kit/rules/settings.yaml: the rule reads_setting cannot be executed: not_within names delet, no node type of the javascript grammar
```

A kind the grammar never puts in that field refuses the rule the same way, since the entry could
never be met:

```text
kit/rules/settings.yaml: the rule reads_setting cannot be executed: not_within names the kind ++, which the field operator of unary_expression cannot hold in the javascript grammar
```

A `text` pattern that does not compile refuses the rule too. A `with` with neither `kind` nor
`text`, an empty `text`, or a `with` on an entry with no field, is a schema error.

A `text` may name a capture of the rule's own `name_matches` patterns as `{name}`. For each match,
the engine fills in the text that capture took, as literal text in one group: a `$` or a `.` in
it matches only itself, and `{callee}{2}` repeats the whole name. So the test can ask whether the
node holds the match's own name. A `{` followed by a name that starts with a letter, then `}`, is a
capture; `{2}` and `{1,3}` stay quantifiers, and `\{` stays a brace. This rutter extends `js_basic` and links each function to the parameters it calls:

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
`js.function::app/load.js:load` to `kit.callback::done` at line 3. `send` is not a parameter, so
its call makes none. A capture that took no text for a match, or took empty text, leaves the
entry unmet for that match, so an empty value never meets an entry by accident. A name no `name_matches` pattern of the
rule captures refuses the rule with exit 26, instead of being read as literal text:

```text
kit/rules/callbacks.yaml: the rule calls_callback cannot be executed: within names {calee} in a with text, which no name_matches pattern of the rule captures
```

The climb still stops at the nearest holder. A function declared inside a class or an object that
a holder rule maps does not see the parameters of a function outside that holder.

## Code nested in a method or in a nameless holder

A holder gives what it holds an `enclosing_type`. A holder whose id is its full name, as a named
class's `{from: qualified_name}`, gives that name. A holder whose rule has no full name, or names
`enclosing_type` in its id, gives its own id instead. A method with the id
`{enclosing_type}::{declared_name}` is such a holder, and so is an anonymous class with the id
`{enclosing_type}@{line}`. That holder reads its own `enclosing_type` from the holder around it.
So a function declared in a method, and the members of an anonymous class, map under the node
their holder's rule made, and `enclosing_class` and `enclosing_method` reach that node.

This rutter makes methods holders, with `body_child: body`, and maps a function declared in a
method and an anonymous class:

<!-- example holder: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs: [probe@0.0.1]
```

<!-- example holder: .periplus/packs/probe@0.0.1/pack.yaml -->
```yaml
pack: probe
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
folders:
  source: ./**
files:
  extensions: [php]
identity:
  qualified_name: {parts: [namespace, declared_name], separator: "\\"}
  namespace: {declaration: namespace_definition, name_child: name}
  written_names: [name, qualified_name, namespace_name]
```

<!-- example holder: .periplus/packs/probe@0.0.1/rules/holders.yaml -->
```yaml
node_types:
- {name: probe.class, id_namespace: probe.class}
- {name: probe.method, id_namespace: probe.method}
- {name: probe.function, id_namespace: probe.function}
edge_kinds:
- {kind: method_in, from: probe.method, to: probe.class}
- {kind: function_in, from: probe.function, to: probe.method}
rules:
- rule: class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: probe.class}}]
  confidence: declared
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
- rule: method_in_class
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{edge: {kind: method_in, from: this_node, to: enclosing_class}}]
  confidence: declared
- rule: nested_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php, where: [{within: [method_declaration]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.function}}]
  confidence: declared
- rule: function_in_method
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php, where: [{within: [method_declaration]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{edge: {kind: function_in, from: this_node, to: enclosing_class}}]
  confidence: declared
```

<!-- example holder: src/Box.php -->
```php
<?php

namespace App;

class Box
{
    public function run()
    {
        function helper()
        {
        }
        return new class {
            public function go()
            {
            }
        };
    }
}

$loose = new class {
    public function stray()
    {
    }
};
```

`periplus validate probe` reports no problem. The map holds these:

<!-- example holder map -->
```text
node probe.class::App\Box mapped src/Box.php:5
node probe.method::App\Box::run mapped src/Box.php:7
node probe.function::App\Box::run::helper mapped src/Box.php:9
node probe.class::App\Box::run@12 mapped src/Box.php:12
node probe.method::App\Box::run@12::go mapped src/Box.php:13
edge probe.method::App\Box::run method_in probe.class::App\Box src/Box.php:7
edge probe.function::App\Box::run::helper function_in probe.method::App\Box::run src/Box.php:9
edge probe.method::App\Box::run@12::go method_in probe.class::App\Box::run@12 src/Box.php:13
skipped src/Box.php:21 method it is written inside the code that starts at line 20, which has no name the map can use, so its enclosing type is not known and it is left out
skipped src/Box.php:21 method_in_class it is written inside the code that starts at line 20, which has no name the map can use, so its enclosing type is not known and it is left out
```

The anonymous class at line 20 has no holder, so it has no `enclosing_type` and mints no id.
That makes no row, since having no holder is not a gap. Its method `stray` has a holder that mints
no id, so each rule whose id names an enclosing value lists that row, once per file. A holder
that mints no id for another reason, such as an id pattern that does not fit, lists none.

A method that is a holder is also the nearest holder of its own parameters, since the walk does
not test which child of the holder a match sits in. A parameter rule then reads the method's id as
`enclosing_type` and has no `enclosing_method`. Use `{enclosing_type}::{declared_name}` and an
edge to `enclosing_class` for it. A rutter whose methods are not holders keeps
`{enclosing_type}::{enclosing_method}::{declared_name}`.

A holder may name `enclosing_method` in its id too. This rutter keeps methods out of the holders
and makes a function in a method one, its id under the class and the method:

```yaml
- rule: method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.method}}]
  confidence: declared
- rule: nested_function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php, where: [{within: [method_declaration]}]}
  id: {from: [enclosing_type, enclosing_method, declared_name], template: '{enclosing_type}::{enclosing_method}::{declared_name}'}
  emits: [{node: {type: probe.function}}]
  confidence: declared
- rule: parameter
  reads: file
  in: [source]
  match: {declaration: simple_parameter, name_child: name, filetype: php, where: [{within: [function_definition]}]}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: probe.parameter}}]
  confidence: declared
```

With `function helper($p)` in `App\Box::run()`, the map holds
`probe.function::App\Box::run::helper` and `probe.parameter::App\Box::run::helper::$p`: the
holder hands on the id it mints. Add `body_child: body` to `method` and `run` becomes the nearest
holder of `helper`, so no member of it holds `helper` and `nested_function` makes nothing. It lists
`the id source enclosing_method is absent: no member of App\Box::run holds it` at line 9, and
`parameter` lists the row of a holder that mints no id, at line 9.

## A name below the match, and a value from the docblock

The first three blocks are not worked examples. In the Periplus repository,
[`tests/test_property_type_sources.py`](../tests/test_property_type_sources.py) runs the same
shapes.

The examples from [Every match in the docblock](#every-match-in-the-docblock) to
[Every annotation of a docblock](#every-annotation-of-a-docblock-whatever-its-name) are one
project, `docblocks`. Its rutter `acme` extends `php_basic`, and adds a folder and a text file type
for the list example:

<!-- example docblocks: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - php_basic@0.5.2
  - acme@0.0.1
```

<!-- example docblocks: .periplus/packs/acme@0.0.1/pack.yaml -->
```yaml
pack: acme
version: 0.0.1
depends: [php_basic]
folders:
  src: ./src
files:
  types:
    lst: {endings: [lst], reader: text}
```

Each section adds one rule file and its source files. `periplus validate acme` reports no
problem, and `periplus map` lists under `skipped` only the two rows for `kit saw(...)` that
[Items that hold the separator](#items-that-hold-the-separator) describes.

A tree declaration rule's `name_child` may be a list, a path of one step or more walked from the
matched node. Each step is the child in that field, or else the first named child of that node
type. The declared name is the leaf's text, and the node sits at the leaf's line. In PHP a typed
property's type sits on the `property_declaration`, and its name two levels down:

```yaml
match: {declaration: property_declaration, name_child: [property_element, name], filetype: php}
```

A rule with this match fires once per statement, so `protected $a, $b;` names `$a` only. To read
every element, match the element and walk one step to its name. A string `name_child` names a
field, and a PHP constant's name has none, so the one-step list `[name]` reads it by its node type:

```yaml
match: {declaration: const_element, name_child: [name], filetype: php}
```

This rule fires once per constant, so `const A = 'a', B = 'b';` names `A` and `B`. An empty step,
as `[scope, ""]`, and an empty string `name_child: ""` are refused at load, by `periplus validate`
and `periplus map` alike.

The id may also list one docblock source, `{docblock: <pattern>}`. The engine searches for the
first match of the pattern in the comment that is the matched node's previous sibling, of the node type the grammar's
`identity.comment` names, or in an earlier comment with `match.docblock_across`
([A docblock further back](#a-docblock-further-back)). A rule with a docblock source is not executed
when the grammar of its file type names no comment type; a rutter that extends the one owning the
grammar may name it
([Adding grammar keys to a rutter you extend](rutter-author-guide.md#adding-grammar-keys-to-a-rutter-you-extend)).
The pattern holds exactly one named group, and the template names the
value by that group's name. Wrapped as `{qualified: {docblock: <pattern>}}`, the value resolves
through the file's imports and namespace, as `{qualified: <field>}` resolves a field:

```yaml
- rule: resolved
  reads: file
  in: [source]
  match: {declaration: property_declaration, name_child: [property_element, name], filetype: php}
  id:
    from: [declared_name, {qualified: {docblock: '@var\s+(?<type>[\w\\]+)'}}]
    template: '{declared_name}:{type}'
  emits: [{node: {type: probe.resolved}}]
  confidence: declared
```

With `use App\Service\Registration;` in `namespace App\Ctl;`, `/** @var Registration */` before
`protected $reg;` gives `$reg:App\Service\Registration`. Without `qualified` it gives
`$reg:Registration`. A match with no comment before it, or whose comment the pattern does not fit,
makes nothing, and no row under `skipped` reports it. The template may leave the value out; the
source is then only a condition, and an edge rule can use it to start at the property's own id. An
attribute template may name the value too
([An attribute on a declaration rule's node](rutter-author-guide-references.md#an-attribute-on-a-declaration-rules-node)).

### Every match in the docblock

A docblock often repeats one kind of line, one per parameter or per reference. Add `each: true` to
the source, as `{docblock: <pattern>, each: true}` or `{qualified: {docblock: <pattern>, each:
true}}`, and the rule fires once per match of the pattern, in order. Each fire takes its own
match's value, resolved on its own when the source is qualified, and sits at the line where its
match starts. `{index}` is the match's number from 1, and the id template and the attribute
templates may name it:

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/refs.yaml -->
```yaml
node_types:
- {name: acme.ref, id_namespace: acme.ref}
rules:
- rule: ref
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id:
    from: [declared_name, {docblock: '@ref\s+(?:(?<target>[a-z]\w*)|\d+)', each: true}]
    template: '{declared_name}:{index}:{target}'
  emits: [{node: {type: acme.ref}}]
  confidence: declared
```

<!-- example docblocks: src/Ledger.php -->
```php
<?php

/**
 * Totals.
 * @ref ledger
 * @ref 42
 * @ref journal
 */
function total() {}
```

Before `function total() {}`, a comment with `@ref ledger`, `@ref 42` and `@ref journal` on lines
5, 6 and 7 gives `acme.ref::total:1:ledger` at line 5 and `acme.ref::total:3:journal` at line 7.
`@ref 42` matches with the group out, so it makes nothing and still counts as match 2. Two rules
that read two facts of one line, each with a pattern that matches every such line, give the same
`index` to the facts of the same line. A comment with no match, or no comment, makes nothing, and
no row under `skipped` reports it. Without `each`, only the first match is read. A pattern that
can match the empty string, such as `(?:@ref\s+(?<target>\w+))?`, matches at every place in the
comment and counts each of them in `index`, so write one that cannot match nothing. An edge to a
written name, `to: {from: qualified_name}`, sits at that name's line, not at the match's; fires
that give the same edge give it once.

Each of these is refused before any file is read, by `periplus validate` and `periplus map` alike.
The schema refuses the first two shapes, and its errors name the source:

- `each` that is not `true` or `false`.
- `each` beside any other source, or beside `qualified` in place of inside it.
- A group of the pattern named as a path value or settings value of the rule's file type: "a group
  of the docblock source is named script, which a path value or settings value gives", with the
  name.
- A group of the pattern named `line`, `column` or `declared_name`, `namespace`,
  `qualified_name`, `enclosing_type` or `enclosing_method`, or another source named `line` or
  `column`: "a group of the docblock source or a source of the id is named line, which the engine
  gives", with the name.
- With `each`, a group of the pattern or another source named `index`: "with each, the docblock
  source gives index, so no other source of the id and no group of its pattern is named index".
- A template naming `{index}` with no source giving it: "a template naming index needs match.each,
  a docblock source with each: true, or a split".

### Every child of a matched node

In the Periplus repository, [`tests/test_tree_each.py`](../tests/test_tree_each.py) runs the same
shapes.

One tree node often holds a list of like children: the arguments of a call, the keys of a
destructuring pattern, the entries of an array. Do not write one rule per position whose pattern
skips the children before it. Add `match.each: {child: <field or path>, of: [<node types>],
pattern: <pattern>}` to a declaration or a reference rule. The rule matches its node as before, and
its `name_child` and `where` conditions read that node. Then it fires once per child of the node
`child` reaches, in order, whose type is in `of` and whose whole text the pattern fits. A string
`child` names a field; a list is a path, each step the field or else the first named child of that
node type, as a list `name_child` is. The pattern holds exactly one named group. Each fire sits at
its child's line, and binds the group and `{index}`, the child's number from 1.

The last step decides which nodes are the children. It reaches the members of that field, or the
first named child of that type. When a member is of an `of` type, every member is a child: a
field that repeats, such as the decorators of a JavaScript class, `@a @b(1) class C {}`, with
`child: decorator, of: [decorator]`, fires once per decorator, and a lone decorator is one child.
Otherwise the children are the named children of the first member, as the arguments inside a
call's `arguments` node:

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/slots.yaml -->
```yaml
node_types:
- {name: acme.slot, id_namespace: acme.slot}
rules:
- rule: slot
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: {child: function, pattern: stock}}]
    each: {child: arguments, of: [argument], pattern: '''(?<item>\w+)'''}
  id: {from: declared_name, template: '{declared_name}:{index}:{item}'}
  emits: [{node: {type: acme.slot}}]
  confidence: declared
```

<!-- example docblocks: src/Stock.php -->
```php
<?php

function fill()
{
    stock('ledger', $x, /* note */ 'journal');
}
```

`stock('ledger', $x, /* note */ 'journal');` gives `acme.slot::stock:1:ledger` and
`acme.slot::stock:3:journal`, each at its argument's line, here line 5. `$x` is an argument the pattern does
not fit: it makes nothing and still counts as 2. The pattern must fit the child's whole text, so
`'tail' . $z`, which it fits only in part, makes nothing too. So does a fit whose group is empty or
took no part; each still counts in `index`. A comment is no child and does not count. A child
of a type outside `of` makes nothing and still counts. A call with no argument, or a node with no
child there, makes nothing, and no row under `skipped` reports it.

A declaration rule's id and attribute templates may name the group and `index`. The group is not
listed in `from`, and `from` may then be one source beside a template. An id from a call's
argument reads the matched node's argument and takes no template, so beside `match.each` every
child would give the same id; it is refused at load as "an id from a call's argument cannot be
combined with match.each: the argument is the matched node's, so every child would give the same
id". A reference rule's template
ends and edge attributes may name them too, beside its `name_matches` groups. An edge end that
reads the written name still reads the matched node's `name_child`.

The children often come as several node types, so read the value from the child's whole text. In
JavaScript the keys of `const {a, b: x, c = 1} = settings;` are a
`shorthand_property_identifier_pattern`, a `pair_pattern` and an `object_assignment_pattern`, and
one pattern reads the key of all three:

```yaml
- rule: key_read
  reads: file
  in: [source]
  match:
    reference: variable_declarator
    name_child: value
    filetype: javascript
    where: [{name_matches: settings}]
    each:
      child: name
      of: [shorthand_property_identifier_pattern, pair_pattern, object_assignment_pattern]
      pattern: '(?s)(?<key>[A-Za-z_$][\w$]*)(?:\s*[:=].*)?'
  emits: [{edge: {kind: reads_key, from: enclosing_declaration, to: {template: '{key}', type: acme.key}}}]
  confidence: declared
```

`{a: {b}}` reads `a`, the key the pattern names, and not `b`. A rest element `...rest` is a
`rest_pattern`, outside `of`, and a computed key `[k]: v` does not fit the pattern; each makes
nothing.

### Every node under a child, at any depth: through

A list may hold lists, to any depth. `through: [<node types>]` in `match.each` names the types the
rule walks through on its way down from the nodes `child` reaches. It then fires on every node of an
`of` type found there, in document order, and `{index}` counts those nodes. A node of any other type
is not entered, the first one included, and a type in both lists fires and is entered. This rule, in
a rutter that depends on `python_basic`, gives each name an assignment binds:

```yaml loc@0.0.1/rules/loc.yaml
node_types:
- {name: loc.bound, id_namespace: loc.bound, description: a name an assignment binds}
rules:
- rule: bound
  reads: file
  in: [python_source]
  match:
    declaration: assignment
    name_child: left
    filetype: python
    each:
      child: left
      through: [pattern_list, tuple_pattern, list_pattern, list_splat_pattern]
      of: [identifier]
      pattern: '(?<name>\w+)'
  id: {from: namespace, template: '{namespace}|{line}|{index}|{name}'}
  emits: [{node: {type: loc.bound}}]
  confidence: declared
```

In a module `m`, `a, (b, [c, *d]), x[i], y.k = z` gives `m|1|1|a`, `m|1|2|b`, `m|1|3|c` and
`m|1|4|d`. `x[i]` is a `subscript` and `y.k` an `attribute`, which `through` does not list, so their
names make nothing. A type the grammar lacks is refused at load: "match.each.through names basket,
no node type of the php grammar".

`each` without `through` reads the children of one node. `child: itself` reads the children of the
matched node: the two branches of a ternary, or the bases of a class, where the rule matches the
list of bases so that its edges start at the class.

Each of these is refused before any file is read, by `periplus validate` and `periplus map` alike:

- On a declaration or reference rule, a `match.each` that is not a mapping of `child`, `of` and
  `pattern`, with or without `through`, or with an empty `child`, step, `of` or `through`:
  "match.each of a declaration or reference rule is {child: <field or path>, of: [<node types>],
  pattern: <pattern>}, and maybe through: [<node types>]". The schema
  refuses these shapes too, and a mapping on any other rule.
- A pattern with no named group or more than one: "the pattern of match.each has not exactly one
  named group".
- A group named `index` or `line`, a name the engine fills, a source of the id, a path value or
  settings value of the rule's file type, or a group of the rule's `name_matches` conditions: "the group of match.each's pattern is named index, which the
  engine or another source of the rule gives", with the name.
- `match.each` beside a docblock source with `each: true` or a `split`: "a rule takes at most one
  of match.each, a docblock source with each: true, and a split".
- An `of` type, a `through` type or a `child` the grammar does not define, or a `child` field the matched node type
  never has, as the other tree names are refused.

### Every item of a list in one value

Some values are a list written in one piece of text: `@tags a, b, c` in a comment, `names: x y z`,
a comma-separated attribute. A pattern cannot give one fire per item: a look-behind of varying
width does not compile, and a pattern that matches each item alone cannot tie it to its tag. Do not
write one rule per position. Capture the whole list, and add `split: {group: <name>, on: <pattern>}`:
the rule fires once per item of that group's value, cut at each place `on` is found, in order. The group's
name then holds the item, and `{index}` is the item's number from 1. Two places take it: a text
rule's `match`, and a docblock source, alone or wrapped in `qualified`.

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/lists.yaml -->
```yaml
node_types:
- {name: acme.name, id_namespace: acme.name}
- {name: acme.tag, id_namespace: acme.tag}
attributes:
- {name: position, on: [acme.name], description: "The item's number in its list, from 1."}
rules:
- rule: name
  reads: file
  in: [src]
  match:
    file: '*'
    filetype: lst
    text: '(?m)^set (?<owner>\w+):[ \t]*(?<names>[^\n]*(?:\n[ \t]+[^\n]*)*)'
    split: {group: names, on: '\s*,\s*'}
  id: {template: '{names}'}
  line: {capture: names}
  emits: [{node: {type: acme.name}}, {attribute: {name: position, template: '{index}'}}]
  confidence: declared
- rule: tag
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id:
    from:
    - declared_name
    - {docblock: '(?m)@tags[ \t]+(?<tag>[^\n]*?)[ \t]*$', split: {group: tag, on: '\s*,\s*'}}
    template: '{declared_name}:{tag}'
  emits: [{node: {type: acme.tag}}]
  confidence: declared
```

<!-- example docblocks: src/names.lst -->
```text
set totals: ledger, , journal ,cash,

set wide: alpha,
  beta
```

<!-- example docblocks: src/Paint.php -->
```php
<?php

/**
 * @tags red, blue
 */
function paint() {}
```

In the text file, `set totals: ledger, , journal ,cash,` on line 1 gives `acme.name::ledger`,
`acme.name::journal` and `acme.name::cash` at line 1, with positions 1, 3 and 4.
`set wide: alpha,` on line 3 with `  beta` on line 4 gives `alpha` at line 3 and `beta` at line 4.
`@tags red, blue` before `function paint()` gives `acme.tag::paint:red` and
`acme.tag::paint:blue`, both at line 6.
An empty item, between two separators or after the last one, makes nothing and still counts in
`index`. The separator takes the spaces around a comma; `normalize` on the id and the ends still
runs on each item. A text rule's item sits where it starts, as any capture does: at the node when
`line` names the split group, and at an edge end from that group. A docblock source's fire sits
where it does without `split`, at the line of the declared name, and with `qualified` each item
resolves on its own. A value with no items, as an empty list, makes nothing and no row under
`skipped`. Without `split`, the value is read whole. `on` is searched in the value, so it need not
fit the whole of anything. A match of `on` that takes no character, such as `\b` in `,|\b`, does
not cut the value there.

Each of these is refused before any file is read, by `periplus validate` and `periplus map` alike:

- A split that is not one mapping of `group`, `on` and an optional `item`, or a list of splits: "a
  split is one mapping {group: <name>, on: <pattern>} with an optional item: <pattern>; a rule
  splits one group". A rule splits one group, since two
  would fire once per pair of items.
- A `group` the pattern does not have: "the split names other, which is no named group of the
  pattern", with the name.
- An `on` that matches empty text, such as `\s*` or `,?`: "the on of a split matches empty text, so
  write one that takes at least one character".
- An `on` that never takes a character, such as `\b` or `(?=,)`: "the on of a split takes no
  character anywhere, so write one that takes at least one character".
- `split` beside `each` on one docblock source, or beside `match.each`: "a rule takes at most one
  of match.each, a docblock source with each: true, and a split".
- `split` beside any other source: "split belongs in a docblock source, as {docblock: <pattern>,
  split: {group, on}} or that wrapped in qualified".
- A capture, a value, a source or a group named `index`: "with split, the rule gives index, so no
  capture of match.text and no value is named index" on a text rule, and "with split, the docblock
  source gives index, so no other source of the id and no group of its pattern is named index" on a
  docblock source.

### Items that hold the separator

A separator cannot tell a comma between two items from a comma inside one, as in `'fast, slow'`
or `[a, b]`. On a text rule, add `item: <pattern>` to the split. The engine then reads the value
from its start: an item where `item` matches, then a match of `on` right after it, then the next
item. The reading stops where no item matches, or where `on` does not follow. A comma inside a
quoted or bracketed item is part of the item, so the items after it keep their numbers. `item`
may hold one named group. Each item then gives that group's value to the templates, the `line`
and the edge ends. An item whose group is empty or takes no part makes nothing and still counts
in `index`:

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/kits.yaml -->
```yaml
node_types:
- {name: acme.part, id_namespace: acme.part}
- {name: acme.tool, id_namespace: acme.tool}
edge_kinds:
- {kind: takes, cause: none, from: acme.part, to: acme.tool}
rules:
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
  line: {capture: tool}
  emits: [{edge: {kind: takes, from: this_node, to: {template: '{tool}', types: [acme.tool]}}}]
  confidence: declared
```

<!-- example docblocks: src/kits.lst -->
```text
kit drill('fast, slow', '@bit', 3, '@chuck')
kit saw(blade #x, '@guard')
```

`kit drill(...)` gives `acme.part::drill|1` to `acme.part::drill|4`, and `takes` edges from
`drill|2` to `acme.tool::bit` and from `drill|4` to `acme.tool::chuck`, at line 1. Without `item`,
`'fast` and `slow'` would be two items, and `'@bit'` item 3. In `kit saw(...)`, no separator
follows `blade`, so the reading stops: `acme.part::saw|1` only, and `'@guard'` is not read. A
lookahead in `item`, such as `(?=\s*,)`, sees the rest of the value, past the item.

A reading that stops where text other than spaces remains in the value is one row under
`skipped`, for each rule and list, at the line where it stopped: "the items before item 1 are
read; item 1 is not read, or is read only in part" for `kit saw(...)`, where `blade #x` is item 1
and only `blade` is read, and "no item of the list is read; it does not start with an item" when
the first item does not match. A trailing separator or
trailing spaces give no row. So capture the list to its end, and no further: text after the list
in the value gives a row for every list.

Each of these is refused before any file is read, by `periplus validate` and `periplus map` alike:

- An `item` with more than one named group: "the item of a split has more than one named group".
- An `item` that matches empty text, such as `''` or `\w*`: "the item of a split matches empty
  text, so write one that takes at least one character". One that never takes a character, such
  as `(?=a)`: "the item of a split takes no character anywhere, so write one that takes at least
  one character".
- A group of `item` named `index` or `file_stem`, or as a capture of `match.text` or a value: "the
  group of a split's item is named kit, which match.text, a value or the engine gives", with the
  name. A group named as a path value or settings value of the rule's file type is refused as a
  capture of that name is.
- `item` on a docblock source's split: "the item of a split belongs to a text rule; a docblock
  source's split cuts at on alone".

### A docblock further back

The docblock of a declaration is the comment right before it, or a run of comments with
`identity.comment_run`
([Annotations in another language](#annotations-and-doc-comments-in-another-language)). Some languages also take a
docblock that stands further back: past a line comment, or above a statement that opens the file's
namespace when the declaration has no docblock of its own. `match.docblock_across` lists what
may stand between, on an annotation rule and on a declaration rule whose id has a docblock source.
An entry is a tree node type, or `{type, pattern}`, a node type whose text must fit the pattern.
This rule file also declares `acme.entry`, which the two annotation sections below use too:

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/across.yaml -->
```yaml
node_types:
- {name: acme.entry, id_namespace: acme.entry}
rules:
- rule: across
  reads: file
  in: [source]
  match:
    annotation: Thing
    filetype: php
    where: [{applies_to: class_declaration}]
    docblock_across:
    - {type: comment, pattern: '^//'}
    - namespace_definition
    - namespace_use_declaration
  id: {from: {annotation_key: id}}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
```

<!-- example docblocks: src/Noted.php -->
```php
<?php

namespace Acme;

/** @Thing(id = "noted") */
// A note.
class Noted {}
```

<!-- example docblocks: src/Above.php -->
```php
<?php

/** @Thing(id = "above") */
namespace Acme;

use Acme\Other;

class Above {}
```

The two files give `acme.entry::noted` at line 5 and `acme.entry::above` at line 3.

The engine walks back from the declaration over its earlier siblings and passes each one an entry
names, when its text fits the entry's pattern if it has one. The docblock is the first sibling the
walk does not pass, when that is a comment; any other sibling means no docblock. With the list
above:

- `/** @Thing(id = "noted") */`, then `// A note.`, then the class: `noted` is read.
- `/** @Thing(id = "above") */` above `namespace Acme;` and `use Acme\Other;`, and a class with
  no docblock: `above` is read.
- A class with its own `/** @Thing(id = "own") */` and another above the namespace: only `own`.
- `/** @Thing(id = "far") */`, then `/** Words only. */`, then the class: nothing. The pattern
  does not pass the nearer comment, so it is the docblock, and it holds no annotation.
- A function between the docblock and the class: nothing.

The pattern is what tells a line comment from a docblock where the grammar gives both one node
type. It is searched in the sibling's text, not fitted to the whole of it, so anchor it: `//`
alone also passes a docblock that holds `http://`, where `^//` passes only a comment that starts
with `//`. `match.each`'s pattern, by contrast, must fit a child's whole text, and `split.on` is
searched in the value. An entry `comment` with no pattern passes every comment, so the walk never stops at one; with
`[namespace_definition]` alone, a line comment right before the class stands in the way.

Blank lines are no siblings and never stand in the way. An attribute written before a declaration
is part of the declaration in some grammars, as in PHP's, and stands in the way in none of them.
The walk reads the declaration's own earlier siblings only. A declaration wrapped in another node,
as an exported or decorated definition, has its comment beside the wrapper, out of the walk's reach.
A grammar that does not define a listed node type refuses the rule at load, as
`match.docblock_across names nothing_here, no node type of the php grammar`; an entry of a type
that a declaration rule of any loaded pack matches for the same file type, through
`match.declaration`, `applies_to` or `holder`, since the walk would pass that declaration and take
its docblock, as `match.docblock_across lists function_definition, a node type a declaration rule
of php files matches; the walk back would pass that declaration and read its docblock`; a value
that is not
such a list, as
`match.docblock_across is a list of tree node types, each alone or as {type, pattern}`; and a
declaration rule with no docblock source, as
`match.docblock_across needs a docblock source of the id`.

## Every entry of a group in a docblock annotation

An annotation rule reads the keys at the top level of the annotation's body. With `match.each`,
it fires once for each entry of a group nested in the body instead. The path is keys joined by
dots that end in a star, as a data rule's `each` does, so `parts.panel.*` is each entry of the
`panel` group inside `parts`. One more star may stand for any group's key: `parts.*.*` is each
entry of every group inside `parts`, and the templates name that group's key `group`. A path part
is any key the annotation may hold, quoted or bare, so `sub-parts.*` reads the quoted key
`"sub-parts"`; a key that itself holds a dot or a star cannot be named in a path. A path without
the last star, with a third star, with an empty part, or with a star inside a part, is refused at
load, and so is a template that names `group` when the path has no second star.

<!-- example docblocks: src/Invoice.php -->
```php
<?php

namespace Acme;

/**
 * @Thing(
 *   id = "invoice",
 *   parts = {
 *     "list" = "Acme\InvoiceList",
 *     "panel" = {
 *       "add" = "Acme\InvoiceAddPanel",
 *       "edit" = "Acme\InvoiceEditPanel",
 *     },
 *   },
 * )
 */
class Invoice {}
```

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/panels.yaml -->
```yaml
edge_kinds:
- {kind: entry_names_class, from: acme.entry, to: php.class_like, description: the entry names that class}
rules:
- rule: panel_entry
  reads: file
  in: [source]
  match: {annotation: Thing, each: parts.panel.*, filetype: php, where: [{applies_to: class_declaration}]}
  id: {template: '{enclosing_type}|panel|{key}'}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
- rule: panel_entry_class
  reads: file
  in: [source]
  match: {annotation: Thing, each: parts.panel.*, filetype: php, where: [{applies_to: class_declaration}]}
  id: {template: '{enclosing_type}|panel|{key}'}
  emits: [{edge: {kind: entry_names_class, from: this_node, to: {template: '{value}'}}}]
  confidence: declared
```

Two rules, because a rule that emits an edge emits no node. They make
`acme.entry::Acme\Invoice|panel|add` and `acme.entry::Acme\Invoice|panel|edit`, at lines 11 and
12, each the line of its own key, and an edge from each to the class its value names, as
`php.type::Acme\InvoiceAddPanel`. The rule's
templates name `key`, the entry's key without its quotes; `value`, the entry's value;
`enclosing_type`, the full name of the class the annotation sits on; and, with a second star,
`group`. A template that names anything else is refused at load, and so is an empty id template.
The id may also come from `annotation_key` as before, and attributes and edge attributes still read
the keys at the top level of the body. Only an edge's `to` end takes `{template: ...}`; the id of
its node is minted in the namespace of the kind's to types, unless the template starts with a
declared namespace.

Two refusals, each leaving the rule not executed with exit 26 when the map runs:

```
the rule panel_entry cannot be executed: match.each of an annotation rule is keys joined by dots that end in a star, as parts.inner.*, with at most one other star, which stands for any group's key
the rule panel_entry cannot be executed: a template or normalize step of an annotation rule with match.each names group, which is not key, value, enclosing_type, line, or group with a star before the last one
```

Use `match.each` where a group of an annotation holds one entry per thing. It replaces a rule per
known key, and a rule per position in the group, and reads entries no rule could list ahead.

An edge's `to` end may also be `{from: {annotation_key: <key>}}`, on any annotation rule: the id
the value of that key of the same annotation names, in the namespace of the kind's to types. With
`@Thing(id = "invoice", paths = {"main" = "/invoice/{id}", "make" = "/invoice"})`, a rule over
`paths.*` with id `{template: '{value}'}` and the edge
`{kind: path_of, from: this_node, to: {from: {annotation_key: id}}}` joins each path to
`acme.thing::invoice`:

```yaml
- rule: thing_path
  reads: file
  in: [source]
  match: {annotation: Thing, each: paths.*, filetype: php, where: [{applies_to: class_declaration}]}
  id: {template: '{value}'}
  emits: [{edge: {kind: path_of, from: this_node, to: {from: {annotation_key: id}}}}]
  confidence: declared
```

The key may hold dots to name an entry inside a group, as the paragraph after next says. A key
that is missing, or whose value is
not quoted text, makes no edge for that entry and lists `key id is missing` or
`key id is not quoted text` at the entry's line, also when a twin node rule fires there.

The id and the `to` end take `normalize`, the steps an id's `normalize` takes elsewhere, run in
order on the filled text. A step may name the same values the templates name, and no other.
`to: {template: '{value}', normalize: [{replace: '^\\', with: ''}]}` drops a leading backslash
from a class name, and an id
`{template: '{enclosing_type}|paths|{key}|{key}', normalize: [{replace: '-(?=[^|]*$)', with: _}]}`
turns `edit-page` into `edit_page` in the id's last part alone.

A rule over every group of `parts`, with `{group}`, reads like this:

```yaml
- rule: any_part_entry
  reads: file
  in: [source]
  match: {annotation: Thing, each: parts.*.*, filetype: php, where: [{applies_to: class_declaration}]}
  id: {template: '{enclosing_type}|{group}|{key}', normalize: [{replace: '-', with: _}]}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
```

With `"edit-page" = "Acme\InvoiceEditPanel"` in `panel`, it makes
`acme.entry::Acme\Invoice|panel|edit_page`.

Without `each`, an `annotation_key` with dots reads one entry inside a group, in the id, an
attribute or an edge attribute: `{annotation_key: api_paths.main}` is the `main` entry of the
`api_paths` group. It reads as a key at the top level does: a key the group does not hold is
missing, a value that is not quoted text is not quoted text, and when the key is written twice the
last one counts.

A value is quoted text without its quotes, or the text of a nested annotation that holds one quoted
text. An entry whose value is a group is not an entry of the path and makes nothing: `parts.*`
gives `list` and not `panel`, and `parts.panel.*` reaches inside `panel`. So the same key at two
depths, as `edit` in `parts` and in `parts.panel`, is an entry of each path once. An entry whose
value is anything else, such as a bare `10` or `TRUE`, makes nothing and is listed under `skipped`
as `entry low of group weights is not quoted text`. A key is quoted text or a bare word. A trailing
comma adds no entry. A key written twice in one group is an entry each time; when both give one id,
the node has both lines. A value that runs over two lines keeps the comment's margin between them,
as a key at the top level does.

The marks described above are those `php_basic` declares in its manifest's `identity.annotation`.
A pack for another language declares its own, as
[Annotations in another language](#annotations-and-doc-comments-in-another-language) shows. The
characters of an annotation's name besides word characters are those of
`identity.qualified_name.separator`. A rutter that extends
the pack owning the grammar may set `identity.comment`, `identity.comment_run` and
`identity.annotation` when that pack leaves them out, and may not change the values it sets.

A path the annotation does not hold makes nothing and lists nothing. An entry that is not
key = value is left out and listed under `skipped` at its line, as `group parts holds an entry that
is not key = value`; the other entries still map. A list group, as `names = {"id", "label"}`, holds
only such entries: a rule whose path reads it lists each item, and a rule whose path does not read
it lists nothing.

A group closed by the wrong mark, as `{` closed by `)`, stops the reading there. The entries a
comma ended before that mark stay; the entry the mark ends, and everything after it, is not read.
A rule lists the stop under `skipped`, as `group paths does not close` at the wrong mark's line,
when the reading stopped inside a group its path reads, inside a group below one, or inside a group
above one, or when no group its path names was read at all. A rule whose groups all closed before
the stop lists nothing.

## Every annotation of a docblock, whatever its name

An annotation rule names one annotation, as `annotation: Thing`. With `annotation: '*'` it fires
once for each annotation at the top level of the docblock, whatever its name, at the line of that
annotation's name, and its templates name that name as written `annotation`. An annotation at the
top level starts a line of the comment, after the manifest's line prefix, in PHP the comment's
leading star and spaces, and does not sit inside the body of another one, at any depth. An
annotation nested in another's body, as `@Label("x")` in `@Other(id = "a", label = @Label("x"))`,
is not one. A rule of one name reads the top level alone too; a nested annotation is read through
its parent's entries, as `parts.*` reads a group.

The id may wrap the value of one key in a template: `{from: {annotation_key: <key>}, template:
...}`, with an optional `normalize`. The template names that value `value`, the class or other
declaration the annotation sits on `enclosing_type`, and with `'*'` the annotation's name
`annotation`. A key may also be a position, a whole number in quotes, as `attribute_argument`
takes one: `'0'` is the first entry of the body when it is written without a key, as `"t1"` in
`@Tag("t1")`.

<!-- example docblocks: src/Crate.php -->
```php
<?php

namespace Acme;

/**
 * @Other(id = "a", label = @Label("x"))
 * @Box(
 *   inner = {
 * @Nested(id = "n")
 *   },
 *   id = "crate"
 * )
 * @Plain("bare", id = "keyed")
 * @Empty()
 * @Tag("t1")
 */
class Crate {}
```

<!-- example docblocks: .periplus/packs/acme@0.0.1/rules/any.yaml -->
```yaml
rules:
- rule: site
  reads: file
  in: [source]
  match: {annotation: '*', filetype: php, where: [{applies_to: class_declaration}]}
  id: {from: {annotation_key: id}, template: '{enclosing_type}|{annotation}|{value}'}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
- rule: first
  reads: file
  in: [source]
  match: {annotation: '*', filetype: php, where: [{applies_to: class_declaration}]}
  id: {from: {annotation_key: '0'}, template: '{enclosing_type}|{annotation}|{value}'}
  emits: [{node: {type: acme.entry}}]
  confidence: declared
```

`site` makes `acme.entry::Acme\Crate|Other|a`, `...|Box|crate` and `...|Plain|keyed`, and
`first` makes `...|Plain|bare` and `...|Tag|t1`, each at the line of its annotation's name.
Neither makes anything for `@Nested`, inside the body of `@Box`, nor for `@Empty()`. In the same
project, `site` also reads `@Thing` on `Invoice`, as `acme.entry::Acme\Invoice|Thing|invoice`. A name written in full, as
`@\Acme\Full(id = "full")`, is bound as written, `\Acme\Full`.

With `'*'`, an annotation the rule cannot read is not the rule's: one that lacks the key, or
whose value there is not quoted text, as `@todo(later)`, makes nothing and lists nothing, for the
id and for an edge's `to: {from: {annotation_key: ...}}` alike. A rule
of one name still lists it under `skipped`, as `key 1 is missing` or `key id is not quoted text`.
`'*'` also works with `match.each`, and the templates name `annotation` beside `key` and `value`.

Four refusals, each leaving the rule not executed with exit 26 when the map runs:

```
the rule fixed_name cannot be executed: a template or normalize step of an annotation rule names annotation, which is not value, enclosing_type, line, or annotation with annotation: '*'
the rule empty cannot be executed: the id template of an annotation rule is empty
the rule both cannot be executed: with match.each, the id of an annotation rule is from one annotation_key or a template, not both
the rule odd cannot be executed: annotation_key '00' is neither a key name nor a position written 0, 1, 2 and on
```

Use `'*'` where the rule must see every annotation of a docblock to pick one, as when a later map
rule joins an annotation's name to a type, and the name alone cannot say which is the right one.

## Annotations and doc comments in another language

The engine knows no comment or annotation syntax. Both are the rutter's data, in its manifest's
`identity` block, beside `comment`: the pack that owns the grammar, or a rutter that extends it,
declares them. `php_basic` declares the PHP docblock:

```yaml
annotation:
  line_prefix: '[ \t]*(?:/\*+|\*)?[ \t]*'
  sigil: '@'
  arguments: '()'
  groups: '{}'
  quote: '"'
  key_value: '='
  entry_separator: ','
  margin: " \t\r\n*"
```

An annotation is the `sigil`, its name and its body between the `arguments` marks, at the start of
a comment line after the `line_prefix` pattern. White space and the characters of `margin` may
stand between the name and the body: `@Route (` reads as `@Route(`. A group is a value between the
`groups` marks.
`quote`, `key_value` and `entry_separator` are one character each; `margin` holds the characters
stripped around a key or a value. A quoted text cannot hold its own quote mark: such a value is
not read. Every key is required.

Some languages write a doc comment as several line comments, each its own node. `comment_run` is
a pattern a comment's text must fit: the docblock is then the comment right before the declaration
and each earlier comment that fits it too, read as one text, each line at its own line. A comment
joins the run when it ends on the line before the next one starts, and no code ends on the line it
starts on. A blank line, a comment after code on its line, and a comment the pattern does not fit
each end the run. Without `comment_run`, the docblock is one comment. Every reader of a docblock
reads the run: annotation rules, `match.each`, and a docblock source with `each` or `split`.

Go's doc comments are `//` lines. `go_basic` declares `comment` and a `comment_run` of `'^//'`,
but no annotation syntax. This rutter extends `go_basic` and adds the `annotation` block to the
same grammar
([Adding grammar keys to a rutter you extend](rutter-author-guide.md#adding-grammar-keys-to-a-rutter-you-extend)):

<!-- example go-annotations: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - go_basic@0.1.2
  - routes@0.0.1
values:
  go_module: example.com/app
```

<!-- example go-annotations: .periplus/packs/routes@0.0.1/pack.yaml -->
```yaml
pack: routes
version: 0.0.1
depends: [go_basic]
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: go
  grammar_version: "0.25.0"
identity:
  annotation:
    line_prefix: '[ \t]*//[ \t]*'
    sigil: '@'
    arguments: '()'
    groups: '{}'
    quote: '"'
    key_value: '='
    entry_separator: ','
    margin: " \t\r\n/"
files:
  extends: go_basic
  types:
    go: {endings: [go], reader: tree}
```

<!-- example go-annotations: .periplus/packs/routes@0.0.1/rules/routes.yaml -->
```yaml
node_types:
- {name: routes.route, id_namespace: routes.route}
rules:
- rule: route
  reads: file
  in: [go_source]
  match: {annotation: Route, filetype: go, where: [{applies_to: function_declaration}]}
  id: {from: {annotation_key: name}}
  emits: [{node: {type: routes.route}}]
  confidence: declared
```

<!-- example go-annotations: shop/shop.go -->
```go
package shop

// List shows the orders.
// @Route("/orders", name = "orders")
func List() {}

// @Route(
//   "/orders/{id}",
//   name = "order"
// )
func Show() {}
```

`periplus validate routes` reports no problem. The rule makes `routes.route::orders` at line 4
and `routes.route::order` at line 7. Another
syntax is other marks: `/// [Route(Path: '/x'; Name: 'y')]` reads with `sigil: '['`,
`quote: "'"`, `key_value: ':'`, `entry_separator: ';'`, a `line_prefix` of `'[ \t]*///[ \t]*'`
and, in a rutter whose grammar sets no `comment_run`, a `comment_run` of `'^///'`.

Refusals at load, each leaving the rule not executed with exit 26 when the map runs:

```
the rule route cannot be executed: the grammar for go declares no identity.annotation block
the rule route cannot be executed: identity.annotation.line_prefix: the expression [ \t]*(// does not compile: missing ), unterminated subpattern at position 6
the rule route cannot be executed: match.annotation Ro-ute is neither '*' nor a name of word characters and those of the separator .
```

A `comment_run` that does not compile is refused the same way, as `identity.comment_run: ...`. A
missing key of the block is a schema error.

## A class constant as a call's argument

This section is not a worked example. Its block is copied from the Drupal pack's manifest, in
`src/periplus/packs`. In the Periplus repository,
[`tests/test_demo_c_drupal.py`](../tests/test_demo_c_drupal.py) maps a class constant argument.

`{argument: N}` reads a text literal. A Drupal module often names an entity type by a class
constant, `getStorage(MyType::ENTITY_TYPE)`, declared once as text. Two keys of the manifest's
`grammar` block let the argument read it:

```yaml drupal_basic@0.6.2/pack.yaml
# A call argument written MyType::ENTITY_TYPE, self::X or static::X stands for the text that
# constant is declared with, when a mapped file declares it as one text literal. A constant read
# as parent::X, of core, of contrib, or declared by an expression gives the row "argument N is a
# class constant whose class gives it no written text in the project". Name::class, read with
# {argument: N, qualified: true}, stands for the full name of Name, and self::class and
# static::class for the enclosing class.
constant_access:
  node: class_constant_access_expression
  scope: [name, qualified_name, relative_scope]
  name: [name]
  enclosing: [self, static]
  names_scope: [class]
constant_declaration:
  node: const_element
  name: [name]
  value: [string, encapsed_string]
```

`constant_access` names the tree node of a constant read. `scope` lists the node types its first
named child may have, and `name` those of its last, the constant's name. `constant_declaration`
names the node of one declaration in a class body. `name` lists the node types of its first named
child, and `value` those of its last. Each key needs the other: one alone refuses the map, naming
the key it lacks. Before any rule runs, the engine collects each declaration whose value is a text
literal, by its class's full name and the constant's name; of two with one key, the first read
stays. An argument written as a constant stands for that text when its scope is a written name that
the file's imports and namespace resolve to that class.

A scope that is not a written name, such as `self`, `static` or `parent`, stands for the enclosing
class only when `enclosing` lists its text. Drupal lists `self` and `static`. So `parent::X` gives
no edge and leaves the skipped row `argument N is a class constant whose class gives it
no written text in the project`, as does a constant that only a parent class declares, one of core or contrib, or one declared by an
expression. An id from a call's argument reads a constant the same way. A constant in an
attribute's value or at an attribute edge's end is read the same way.

## A class a call's argument names

A call often names a class by a constant whose value is the class's own name: `Name::class` in
PHP. `{argument: N}` reads such an argument as no text, so `qualified: true` beside it reads the
full name its scope resolves to, through the file's imports and namespace, as a written name at a
reference rule's end resolves. The grammar block says which constant names stand for their scope,
under `constant_access.names_scope`; the engine knows none. A rule that reads
`{argument: N, qualified: true}` while the grammar of its file type declares no `names_scope` is
not executed. The source is read at a reference rule's edge end and as a declaration rule's id.

This rutter declares the grammar keys for PHP itself, beside `php_basic`, and reads the class
`register()` takes second:

<!-- example class-name: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - php_basic@0.5.2
  - acme@0.0.1
```

<!-- example class-name: .periplus/packs/acme@0.0.1/pack.yaml -->
```yaml
pack: acme
version: 0.0.1
depends: [php_basic]
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
  constant_access:
    node: class_constant_access_expression
    scope: [name, qualified_name, relative_scope]
    name: [name]
    enclosing: [self]
    names_scope: [class]
  constant_declaration:
    node: const_element
    name: [name]
    value: [string, encapsed_string]
files:
  extends: php_basic
  types:
    php: {endings: [php], reader: tree}
```

<!-- example class-name: .periplus/packs/acme@0.0.1/rules/handlers.yaml -->
```yaml
edge_kinds:
- kind: registers_handler
  from: php.callable
  to: php.class_like
  description: "the function or method passes that class to register() as its second argument"
rules:
- rule: register_handler
  reads: file
  in: [source]
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: register}]
  emits:
  - edge:
      kind: registers_handler
      from: enclosing_declaration
      to: {from: {argument: 1, qualified: true}, types: [php.class_like], on_miss: unresolved}
  confidence: declared
```

<!-- example class-name: src/Shop/Boot.php -->
```php
<?php

namespace Shop;

use Shop\Mail\Sender;

class Boot
{
    public function run()
    {
        register('mail', Sender::class);
        register('self', self::class);
        register('name', $handler);
    }
}
```

<!-- example class-name: src/Shop/Mail/Sender.php -->
```php
<?php

namespace Shop\Mail;

class Sender
{
}
```

The map holds `registers_handler` from `php.method::Shop\Boot::run` to `php.type::Shop\Mail\Sender`
at line 11, through the import, and to `php.type::Shop\Boot` at line 12, since `enclosing` lists
`self`. The variable at line 13 makes nothing and lists `argument 1 is a variable_name, not a
constant naming its scope` under skipped. Any argument that is not a constant gives that row with
its own node type: text, a call, an array. A constant gives a row that names its cause: `argument 1
names the constant OTHER, which constant_access.names_scope does not list; names are compared
exactly` for `Name::OTHER`, and for `Name::CLASS` too, since names are compared exactly; `argument
1 is a constant whose scope is a variable_name, which constant_access.scope does not list` for a
scope of a type `scope` does not list; and `argument 1 is a constant whose scope parent is neither
a written name nor a text constant_access.enclosing lists` for `parent`.

## A record with no key of its own: the line in the id

Some files hold one record per line and no cell that tells two records apart, as a table where
two rows can repeat every cell. An id built from the cells merges such rows into one node. A
template may name `{line}`, the line the fire sits at, the same line the record's location shows.
So each row keeps its own node:

```yaml acme@0.0.1/rules/rows.yaml
node_types:
- {name: acme.row, id_namespace: acme.row}
- {name: acme.size, id_namespace: acme.size}
edge_kinds:
- {kind: sizes, cause: none, from: acme.size, to: acme.row}
rules:
- rule: row
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^(?<kit>\w+)\t(?<size>\w+)$'}
  id: {template: '{kit}:{line}'}
  emits: [{node: {type: acme.row}}]
  confidence: declared
- rule: size
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^(?<kit>\w+)\t(?<size>\w+)$'}
  id: {from: {capture: size}}
  emits: [{edge: {kind: sizes, from: this_node, to: {template: '{kit}:{line}'}}}]
  confidence: declared
```

A file `kits.tab` with the rows `drill small`, `saw large` and `drill small`, tab-separated, gives
three nodes, `acme.row::drill:1`, `acme.row::saw:2` and `acme.row::drill:3`. The edge rule names
the same template, so each of its edges ends on the row node of its own line.

What `{line}` holds, by rule kind:

- A text rule: the line the match starts on, or the line its `line` capture starts on. Under
  `split`, with `line` naming the split group, it is the item's own line.
- A data rule: the line of the entry's key under `match.each`, and line 1 for a whole file.
- A tree rule: the line of the declaration's name, of an annotation's name or entry, of a
  reference, or of a docblock or `match.each` match. A declaration rule may write one source with
  a template naming it and `{line}`, as `id: {from: declared_name, template:
  '{declared_name}:{line}'}`.

Every template those rules take may name it.

The cost: an id that holds a line changes whenever a line is added or removed above the record.
`periplus diff` then shows that node as removed and added, and the edges that end on it move with
it. Use `{line}` only for records with no stable key, one per line. Prefer a key from the
record's own text where one exists. The map stays deterministic: the same files give the same
ids.

### An id that keeps when the code moves: place_in_id

A closure has no name, so a rule tells two apart by their line and column. `place_in_id` on the
node type says which part of the id is that place, and what the map writes there:

```yaml acme@0.0.1/rules/closures.yaml
node_types:
- {name: acme.owner, id_namespace: acme.owner}
- name: acme.closure
  id_namespace: acme.closure
  place_in_id: {text: '^.*$', written: '{holder}|closure#{ordinal}', holder: [closure_in]}
edge_kinds:
- {kind: closure_in, cause: none, from: acme.closure, to: acme.owner}
rules:
- rule: owner
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^owner (?<owner>\w+)$'}
  id: {from: {capture: owner}}
  emits: [{node: {type: acme.owner}}]
  confidence: declared
- rule: closure
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^closure in (?<owner>\w+)$'}
  id: {template: '{owner}:{line}'}
  emits: [{node: {type: acme.closure}}]
  confidence: declared
- rule: closure_in
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^closure in (?<owner>\w+)$'}
  id: {template: '{owner}:{line}'}
  emits: [{edge: {kind: closure_in, from: this_node, to: {template: '{owner}', types: [acme.owner]}}}]
  confidence: declared
```

Two lines `closure in run` give `acme.closure::run|closure#1` and `acme.closure::run|closure#2`,
wherever they stand. `text` is a pattern for the part that states the place. In `written`,
`{holder}` is the name of the thing at the other end of an edge listed under `holder`, else the
file, and `{ordinal}` counts by file, line and column the ids that are otherwise the same. A
`written` without `{ordinal}` ends in `#2`, `#3` when it comes again.

The rules still join by the id with the place: the engine writes the new one after the last rule,
in every id that starts with it. A thing added before another of the same holder takes its number,
so the later ones move up by one. `periplus diff` then shows the later ones as changed, and says
that a number in a name counts from the top.

Each of these is refused at load, exit 19: a pattern that does not compile or that matches empty
text, a name in `written` the engine does not give, `{holder}` with no `holder` or `holder` with
no `{holder}`, and an edge kind no rutter declares.

Each of these is refused before any file is read:

- A map rule's template naming `line`: "a template names line, which a map rule does not give:
  its fire makes a record at each location of the node it matched, not at one line".
- A value named `line`: "the value line of a text rule has a name the engine gives", and on a
  data rule "the value line of a file rule has a name the engine gives".
- A path value named `line`: "the path value line of the file type tab is a name the engine or a
  rule already fills", with the file type's name.

A text rule's capture named `line` wins over the engine's, as a capture named `file_stem` does.

### Two nameless things on one line: the column in the id

Two nameless declarations on one line, as two arrow functions in one array, get the same
`{line}`, so an id from the holder and the line merges them into one node. A declaration rule's
id template may also name `{column}`, the 1-based column of the place `{line}` is read at: the
name child's start, a `match.each` child's start, or else the matched node's start. The column
counts bytes from the start of the line, as the parse tree gives it, so a tab is one column and a
non-ASCII character before it counts each of its bytes. The template may name `{column}` with or
without `{line}`, wherever it may name `{line}`:

```yaml acme@0.0.1/rules/closures.yaml
node_types:
- {name: acme.type, id_namespace: acme.type}
- {name: acme.closure, id_namespace: acme.closure}
rules:
- rule: class
  reads: file
  in: [source]
  match: {declaration: class_declaration, name_child: name, body_child: declaration_list,
    filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: acme.type}}]
  confidence: declared
- rule: method
  reads: file
  in: [source]
  match: {declaration: method_declaration, name_child: name, body_child: body, filetype: php}
  id: {from: [enclosing_type, declared_name], template: '{enclosing_type}::{declared_name}'}
  emits: [{node: {type: acme.type}}]
  confidence: declared
- rule: closure
  reads: file
  in: [source]
  match: {declaration: arrow_function, filetype: php}
  id: {from: enclosing_type, template: '{enclosing_type}::closure@{line}:{column}'}
  emits: [{node: {type: acme.closure}}]
  confidence: declared
```

In `Acme\Box::run()`, the line `        $a = [fn() => 1, fn() => 2];` at line 6 maps
`acme.closure::Acme\Box::run::closure@6:15` and `acme.closure::Acme\Box::run::closure@6:26`.
With `{line}` alone they would be one node, `acme.closure::Acme\Box::run::closure@6`.

An id holding a column changes when text before it on its line changes, as one holding a line
does when a line above it moves. Use it only where the line alone merges two things, and give the
type a [`place_in_id`](#an-id-that-keeps-when-the-code-moves-place_in_id), so the map holds
neither.

Each of these is refused before any file is read:

- A source of the id or a group of a docblock source named `column`: "a group of the docblock
  source or a source of the id is named column, which the engine gives".
- `{column}` with a docblock source's `each`, whose line is a line inside the comment: "with a
  docblock source's each, the line is the match's line in the comment, so the id template names
  no column".
- A map rule's template naming `column`: "a template names column, which a map rule does not
  give: only a declaration rule's id template names it".

Only a declaration rule's id template gives a column. A text rule's template, a reference rule's
end and a declaration rule's attribute naming `{column}` are refused at load, each with its own
message about the names it may use.

## What holds at a place: tested, bound_by and grammar.flow

A variable is not one thing through a method. A test, `if ($x instanceof B)`, says more of it in
one branch, and a second assignment gives it another value. A reference rule asks what the code
writes at the match with five conditions. Each names the child that holds the name:

- `tested: {child, as}` passes when the nearest condition around or before the match that tests the
  name says one thing of it. That is an `if` or a ternary around the match, a branch before it that
  leaves, the left side of an `and`, or an assert. `as` names a capture for what it says, as
  written. A binding of the name between the test and the match takes the test back.
- `not_tested: {child}` passes when no such condition tests the name.
- `bound_by: {child, types, as}` passes when every binding that may have given the name its value
  there is a tree node of one of the types. The only binding in the scope counts anywhere. Of
  several, the nearest one before the match in the same run of statements counts, or in a run
  around it, when no other may come between; else all of them. `as` names a capture for the bound
  value as written, and the condition then holds only where the bindings write one value.
- `maybe_bound_by: {child, types}` passes when one of those bindings is of the types.
- `ever_bound_by: {child, types}` passes when the scope holds such a binding at any place.

The engine knows no language. The manifest's `grammar.flow` says which tree nodes are scopes,
loops, branches that leave, bindings and tests, and the paths to the parts of each. A path is a
field or a node type, or a list of steps, where a number counts the named children from 1. A
binding with `around: true` counts in the node it stands in alone, before it too, as the name a
Python comprehension's `for` gives. An entry
with `with: {field, text}` is only a node whose child in that field has that whole text. A rule
with one of the conditions under a grammar with no `flow` block is refused, and so is a node type,
a field or a text the grammar cannot have.

<!-- example flow: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs: [probe@0.0.1]
```

<!-- example flow: .periplus/packs/probe@0.0.1/pack.yaml -->
```yaml
pack: probe
version: 0.0.1
depends: []
grammar:
  provider: tree-sitter
  provider_version: "0.26.0"
  language: php
  grammar_version: "0.24.1"
  flow:
    scopes: [function_definition]
    leaves: [return_statement]
    wraps: [parenthesized_expression]
    through: [formal_parameters]
    binds:
    - {type: assignment_expression, name: left, value: right}
    - {type: simple_parameter, name: name, value: type}
    tests:
    - {type: binary_expression, with: {field: operator, text: instanceof}, name: left, is: right}
    not: [{type: unary_op_expression, of: argument}]
    choices: [{type: if_statement, test: condition, then: body, else: alternative}]
folders:
  source: ./**
files:
  extensions: [php]
identity:
  qualified_name: {parts: [namespace, declared_name], separator: "\\"}
  namespace: {declaration: namespace_definition, name_child: name}
  written_names: [name, qualified_name, namespace_name]
```

<!-- example flow: .periplus/packs/probe@0.0.1/rules/calls.yaml -->
```yaml
node_types:
- {name: probe.function, id_namespace: probe.function}
- {name: probe.type, id_namespace: probe.type}
edge_kinds:
- {kind: calls_on, from: probe.function, to: probe.type}
- {kind: calls_on_given, from: probe.function, to: probe.type}
rules:
- rule: function
  reads: file
  in: [source]
  match: {declaration: function_definition, name_child: name, body_child: body, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: probe.function}}]
  confidence: declared
- rule: calls_on
  reads: file
  in: [source]
  match:
    reference: member_call_expression
    name_child: name
    filetype: php
    where: [{tested: {child: object, as: class}}]
  emits: [{edge: {kind: calls_on, from: enclosing_declaration, to: {template: '{class}', type: probe.type, on_miss: unresolved}}}]
  confidence: declared
- rule: calls_on_given
  reads: file
  in: [source]
  match:
    reference: member_call_expression
    name_child: name
    filetype: php
    where:
    - not_tested: {child: object}
    - bound_by: {child: object, types: [simple_parameter], as: class}
  emits: [{edge: {kind: calls_on_given, from: enclosing_declaration, to: {template: '{class}', type: probe.type, on_miss: unresolved}}}]
  confidence: declared
```

<!-- example flow: src/pay.php -->
```php
<?php
function pay(Order $order)
{
    $order->open();
    if (!$order instanceof PaidOrder) {
        return;
    }
    $order->close();
    $order = next_order();
    $order->open();
}
```

The map holds these:

<!-- example flow map -->
```text
node probe.function::pay mapped src/pay.php:2
node probe.type::Order unresolved
node probe.type::PaidOrder unresolved
edge probe.function::pay calls_on probe.type::PaidOrder src/pay.php:8
edge probe.function::pay calls_on_given probe.type::Order src/pay.php:4
```

The call on line 10 has neither edge: the assignment on line 9 takes the test back, and no
parameter gives `$order` its value there.

A reference edge may have a template at both ends, `from: {template: '{a}'}, to: {template: '{b}'}`.
It sits at the line where the last capture the `from` template names is written.

## A value the map must not hold: copies_value and withheld_words

A map is committed and shared, and a value in a configuration file or a call may be a password. An
attribute that copies a value, not a name, says so with `copies_value: true`, and the rutter lists
the words that mark a value as not for the map:

```yaml acme@0.0.1/rules/defaults.yaml
withheld_words: [key, password, secret, token]
node_types:
- {name: acme.option, id_namespace: acme.option}
attributes:
- {name: acme_default, on: [acme.option], copies_value: true, description: "the value the file writes"}
rules:
- rule: option
  reads: file
  in: [src]
  match: {file: '*', filetype: tab, text: '(?m)^set (?<option>\S+) (?<value>\S+)$'}
  id: {from: {capture: option}}
  emits:
  - node: {type: acme.option}
  - attribute: {name: acme_default, from: {capture: value}}
  confidence: declared
```

`set color red` gives `acme.option::color` the attribute `red`. `set api_key abc` gives
`acme.option::api_key` with its place and no attribute: a listed word stands in its name. Any case
counts, and a word inside a longer name does too.

While a loaded rutter lists the words, the engine also hides a quoted value written right after
such a name in any id and any text attribute: `setPassword('abc')` is `setPassword('…')`, and
`'api_key' => 'abc'` is `'api_key' => '…'`. Two ids that differ in the hidden value alone stay two,
the second with `#2`. A user and password in a web address become `…@`.

A `copies_value` attribute whose rutter, and those it depends on, list no words is refused at load:
"the attribute acme_default of acme copies a value, and neither acme nor a rutter it depends on
lists withheld_words". A word holds letters only, two or more.

It is a guard for names that say what they hold. A password under a name with no listed word is
not known as one, so do not copy the values of a file that holds a site's own settings at all.
