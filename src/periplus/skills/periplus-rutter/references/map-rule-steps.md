# Follow steps of a map rule

A map rule (`reads: map`) fires on each node of `match.node_type`, or of a type below it. Its
`where` may hold `id_matches` patterns on that node's id, and `in_table` or `not_in_table` tests.
Its `follow` is a list of steps that walk the map from that node. What the walk reaches is
`matched_node`; the node the rule fired on is `this_node`. When the walk reaches nothing, the rule
makes nothing for that node and leaves no mark. What a map rule is, and its passes, is in
[Map rules](map-rules.md).

| Step | Reach for it when |
|---|---|
| `edge: <kind>` | you move along an edge, from its `from` end to its `to` end |
| `incoming_edge: <kind>` | you move along an edge backward, to each node it runs from |
| `ancestors: [<kind>]` | a member may sit on the class or on its nearest ancestor |
| `first_ancestor: {kinds, order, until}` | several bases may declare the member and the language says which one wins |
| `node: <template>` | you know the id of the next node from the captures |
| `id_matches: <pattern>` | you keep a node whose id fits, and capture parts of it |
| `edge_attribute: <name>` | a file rule wrote a value on the edge you just walked |
| `place: edge` | the fact sits at the line of the edge you walked, not at the node |
| `in_table: {table, capture, value}` | one rule per row would differ only by a name or a type |
| `try: [<steps>]` | a lookup may fail, and the rule must still make a marked end |
| `not: [<steps>]` | some candidates must be passed over, and a climb goes on |
| `prefixes: {of, on, as, node}` | the nearest folder or longest dotted name, at any depth |

## The worked example

Classes inherit, a class declares methods, `stub` declares a method with no body, and `ask` asks
a class for a method. A route names its handler on a later line, with a verb:

<!-- example steps: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - shop@0.1.0
```

<!-- example steps: .periplus/packs/shop@0.1.0/pack.yaml -->
```yaml
pack: shop
version: 0.1.0
depends: []
folders:
  store: ./store
files:
  types:
    shop: {endings: [shop], reader: text}
```

<!-- example steps: store/main.shop -->
```text
class Cart
class Order extends Cart
class Gift extends Order
method Cart total
method Order total
stub Order total
ask Gift total
ask Gift ship
route /pay
route /help
function pay_now
function old_report
on /pay call pay_now via post
```

<!-- example steps: .periplus/packs/shop@0.1.0/rules/shop.yaml -->
```yaml
node_types:
- {name: shop.class, id_namespace: shop.class}
- {name: shop.method, id_namespace: shop.method}
- {name: shop.stub, id_namespace: shop.stub, internal: true}
- {name: shop.ask, id_namespace: shop.ask}
- {name: shop.route, id_namespace: shop.route}
- {name: shop.function, id_namespace: shop.function}
- {name: shop.handler_name, id_namespace: shop.handler_name, internal: true}
edge_kinds:
- {kind: inherits, from: shop.class, to: shop.class, cause: from}
- {kind: asks, from: shop.ask, to: shop.method, cause: from}
- {kind: names_handler, from: shop.route, to: shop.handler_name, cause: from}
- {kind: handled_by, from: shop.route, to: shop.function, cause: from, realizes: to}
edge_attributes:
- {name: verb, on: [names_handler, handled_by], description: the HTTP verb the route answers}
attributes:
- {name: routed, on: [shop.function], description: No route names the function., mark: no route}
rules:
- {rule: class, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^class (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: shop.class}}], confidence: declared}
- rule: class_extends
  reads: file
  in: [store]
  match: {file: '*', filetype: shop, text: '(?m)^class (?<name>\w+) extends (?<parent>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: inherits, from: this_node, to: {from: {capture: parent}}}}]
  confidence: declared
- {rule: method, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^method (?<owner>\w+) (?<name>\w+)'}, id: {template: '{owner}.{name}'}, emits: [{node: {type: shop.method}}], confidence: declared}
- {rule: stub, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^stub (?<owner>\w+) (?<name>\w+)'}, id: {template: '{owner}.{name}'}, emits: [{node: {type: shop.stub}}], confidence: declared}
- {rule: ask, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^ask (?<owner>\w+) (?<name>\w+)'}, id: {template: '{owner}.{name}'}, emits: [{node: {type: shop.ask}}], confidence: declared}
- {rule: route, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^route (?<path>\S+)$'}, id: {from: {capture: path}}, emits: [{node: {type: shop.route}}], confidence: declared}
- {rule: function, reads: file, in: [store], match: {file: '*', filetype: shop, text: '(?m)^function (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: shop.function}}], confidence: declared}
- rule: route_names_handler
  reads: file
  in: [store]
  match: {file: '*', filetype: shop, text: '(?m)^on (?<path>\S+) call (?<fn>\w+) via (?<verb>\w+)'}
  id: {from: {capture: path}}
  emits: [{edge: {kind: names_handler, from: this_node, to: {from: {capture: fn}}, attributes: {verb: {template: '{verb}'}}}}]
  confidence: declared
- rule: ask_finds_method
  reads: map
  match:
    node_type: shop.ask
    where: [{id_matches: '^shop\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    follow:
    - node: 'shop.class::{owner}'
    - id_matches: '^shop\.class::(?<declarer>\w+)$'
    - try:
      - ancestors: [inherits]
      - id_matches: '^shop\.class::(?<declarer>\w+)$'
      - not: [{node: 'shop.stub::{declarer}.{name}'}]
      - node: 'shop.method::{declarer}.{name}'
  emits: [{edge: {kind: asks, from: this_node, to: {template: '{declarer}.{name}', types: [shop.method], on_miss: unresolved}}}]
  confidence: inferred
- rule: route_handled_by
  reads: map
  match:
    node_type: shop.route
    follow:
    - edge: names_handler
    - edge_attribute: verb
    - place: edge
    - id_matches: '^shop\.handler_name::(?<fn>\w+)$'
    - node: 'shop.function::{fn}'
  emits: [{edge: {kind: handled_by, from: this_node, to: matched_node, attributes: {verb: {template: '{verb}'}}}}]
  confidence: inferred
- rule: function_not_routed
  reads: map
  match:
    node_type: shop.function
    unless: [[{incoming_edge: handled_by}]]
  emits: [{attribute: {name: routed, template: 'no'}}]
  confidence: inferred
```

`periplus validate shop` reports no problem. The map holds:

- `shop.ask::Gift.total` `asks` `shop.method::Cart.total`, at line 7. The climb passes over
  `Order.total`, which is a stub. Without the `not` step it ends at `shop.method::Order.total`.
- `shop.ask::Gift.ship` `asks` the unresolved `shop.method::Gift.ship`, at line 8. No class on the
  chain declares `ship`, so the `try` reaches nothing, `declarer` keeps `Gift`, and `on_miss` marks
  the end.
- `shop.route::/pay` `handled_by` `shop.function::pay_now`, at line 13, with `verb: post`. The
  route node sits at line 9, and `place: edge` moved the edge to the line that names the handler.
- `shop.function::old_report` with `routed: no`, printed as `[no route]`. `/help` names no handler,
  so it makes nothing.

## `edge` and `incoming_edge`

`edge: <kind>` moves to each node an edge of that kind runs to. `incoming_edge: <kind>` moves to
each node an edge of that kind runs from, in id order. `function_not_routed` uses it to ask
whether any route is handled by the function.

## `ancestors`

`ancestors: [<kind>, ...]` runs the steps after it from the current node, else from the nearest
node those kinds reach that gives a result. `ask_finds_method` climbs `inherits` until a class
declares the method.

## `first_ancestor`

`first_ancestor` walks the node and its ancestors in the order of the written bases, each base after
every class that inherits from it (Python's C3), and stops at the first where a chain of `until`
reaches something. The base edge must carry its number in the attribute `order` names, as
`attributes: {position: {template: '{index}'}}` of a `match.each` rule gives it. The walk ends
before a base whose place the numbers leave open, as two bases of one number. Add a chain that
stops at a base outside the project: that base may declare the member, so the rule must not pass it.

## `node` and `id_matches`

`node: <template>` moves to the node whose whole id the template gives from the captures, as
`'shop.class::{owner}'`. The node must be one a file rule found.

`id_matches: <pattern>` keeps a node whose whole id the pattern fits, and adds its named groups as
captures. A `{name}` in the pattern is first filled with that capture as literal text, so
`'^shop\.var::(?!{name}$)'` keeps a variable other than the one the rule came through. `\w{2}`
stays a quantifier. A name no step before it captures leaves the rule not executed.

## `edge_attribute` and `place: edge`

Both read the edge the step before them walked, so put them right after an `edge` or
`incoming_edge` step, in either order.

`edge_attribute: <name>` adds the value the edge holds for that edge attribute as the capture
`<name>`, one result per value. It reads only what file rules wrote. A value holds only at the
lines that write it: `place: edge` then gives those lines alone, and a second `edge_attribute` the
values written beside the first. For a value the edge may lack, write
`{try: [{edge_attribute: <name>}]}` right after the edge step: the walk goes on without the
capture where no value is written. Never write a default value in the file rule for that.

`place: edge` puts what the fire makes at each location of that edge, not at the matched node.
Use it when the fact sits on one line inside a large node, such as a route at line 1 of a routes
file. Do not add an internal node only to carry the line. A `place` step anywhere else, in an
`unless` chain, inside a `not`, or in a withhold rule leaves the rule not executed.

## `in_table`

When several rules are copies of one, and only a name or the type that name reaches differs, put
the rows in a table in `pack.yaml` and write one rule. A rule that differs in what it matches, in
its walk or in its edge stays its own rule.

`in_table: {table: <table>, capture: <name>}` goes on only when the capture is a key of the table.
With `value: <new name>`, the table's value joins the captures under the new name. An end may then
take its type from it, as `{template: '{name}', types: ['{new name}']}`. Every table value,
the rows other rutters add with `add_table_rows` included, must be a type the edge kind allows
there, or the map stops with exit 23 and names the row. The step that gives a type sits outside
any `try`, no later step may capture the same name, and such an end takes no `boundary`. A table
no rutter declares leaves the rule not executed.

## `try`

`try: [<steps>]` runs its steps from the current node. When they reach a node, the walk goes on
from there, and an `id_matches` inside rebinds the captures it names. When they reach nothing, the
steps after the `try` run with the captures from before it. So capture a default before the
`try`, and let the `try` replace it. In `ask_finds_method`, `declarer` is first the class asked;
the `try` replaces it with the class that declares the method. An end with `on_miss` then marks a
lookup that failed, in place of making nothing.

A `try` that holds only a `not` undoes it. Put the climb and the `not` in the same `try`.

## `not`

`not: [<steps>]` runs its steps as a side walk from the current node. When the side walk reaches a
node, the current node is refused: an `ancestors` step before it moves on to the next candidate.
Otherwise the steps after it run from the same node. Its captures stay inside it.

`not: [{not: [{id_matches: '^shop\.class::{owner}$'}]}, {node: ...}]` refuses only on a class the
walk climbed to, not on the class asked. A `not` may sit in `follow`, in an `unless` chain, inside a
`try` and inside another `not`. An empty list, a `place` step inside it, and a later step that
names a capture only the side walk makes leave the rule not executed.

## `prefixes`

Use it in place of one rule per depth, when a thing belongs to the nearest folder above it, or to
the longest dotted name that exists: `prefixes: {of: '{path}', on: '/', as: area, node:
'<type>::{area}'}`. It cuts the value of `of` at each `on`, tries the whole value, then each shorter prefix, and moves
to the first node the `node` template names that a file rule found. A nearer node blocks a
farther one, even when the steps after it reach nothing. `on` is literal text.

- `every: true` runs the steps after it from each prefix found, not only the nearest.
- `join: <text>` writes the prefix with another text than `on`, as a path cut at `\` and written
  with `/`.
- `rest: {as: <name>, each_part: <text>}` names the parts a prefix leaves off, each written as that
  text: cut at `.`, the prefix `a` of `a.b.c` gives `{stars}` as `*.*` with `each_part: '*'`.

`as` and the `rest` name must be new captures, and `node` must name `as`. When the nearest prefix
names a node a map rule made, the walk stops there and the report lists a skipped row.

## `unless` and `unless_matched`

These sit beside `follow`, not inside it.

`unless: [[<steps>], ...]` holds chains run from the matched node with the captures of `where`.
When any chain reaches a node, the rule makes nothing for that node. `function_not_routed` uses it.

`unless_matched: [[<steps>], ...]` holds chains run from each node `follow` reached, with the
captures `follow` made. A chain that reaches a node blocks only that result. A chain under
`unless` that names a capture of `follow` leaves the rule not executed, with a message that points
to `unless_matched`.

A chain, and the side walk of a `not`, reads the map as it stood when the pass began. A rule that
emits only attributes runs in one last pass, so its chains see every edge the passes made.

## When a step is refused

A shape the engine cannot run leaves the rule not executed, with exit 26. `periplus validate`
and the map report's `not_executed` name it. Three faults planted in the example above read:

```text
error 26: shop/rules/shop.yaml: the rule ask_finds_method cannot be executed: the follow step node shop.method::{decl}.{name} inside try names decl, which no id_matches captures before it
error 26: shop/rules/shop.yaml: the rule route_handled_by cannot be executed: the follow step node shop.handler_name::{fn} inside unless names fn, which no id_matches captures before it; a chain that names a capture of follow goes in unless_matched
error 26: shop/rules/shop.yaml: the rule route_handled_by cannot be executed: the follow step place comes right after an edge step
```

The first names a capture no step made. The second reads a capture of `follow` inside `unless`.
The third puts `place` after an `id_matches` step.
