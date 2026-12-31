# Map rules: a chain in passes

Read [Writing a rutter](rutter-author-guide.md) first.

A rule with `reads: file` reads one file and cannot see another rule. A rule with `reads: map`
runs after every file rule, over the map they made, and the engine runs the map rules in passes
until a pass adds nothing. Each pass reads the map as it stood when the pass began, so a map rule
that reads an edge another map rule made fires one pass later. A chain across files is small
rules, one hop each; no rule takes a weight or a number. A rule this page says is left not
executed is refused: the map stops with exit 26 and names the rule and the reason.

A map rule takes no `in`. Its `match` holds `node_type`, the type of the node it fires on (or a
type below it), an optional `where` of `id_matches` patterns searched in that node's whole id,
with `in_table` or `not_in_table` conditions on that id or on one of their captures
([tables](rutter-author-guide-references.md#a-name-tested-against-a-table-in_table-and-not_in_table)),
and an optional `follow`, a list of steps from that node:

- `edge: <kind>` moves to each node an edge of that kind runs to.
- `incoming_edge: <kind>` walks the other way: it moves to each node an edge of that kind runs
  from, in id order. From a class, `[{incoming_edge: assigned}]` reaches each variable
  assigned from it.
- `edge_attribute: <name>`, right after an `edge` or `incoming_edge` step or a step that reads the
  same edge, adds the value the edge just walked holds for that edge attribute as the capture
  `<name>`, one result for each value it holds; an edge without it gives nothing. It reads what
  file rules wrote, never what a map rule wrote. The value holds only at the lines that write it:
  a `place` step on the same edge then gives those lines, and a second `edge_attribute` the values
  written beside the first, never a value of another line. A value the edge may lack goes in a
  `try` right after the edge step, `[{edge: listens}, {try: [{edge_attribute: priority}]}]`: the
  walk goes on without the capture for the lines that write no value, and an attribute whose
  template names it is left out. So a file rule never writes a default in place of a value the
  code does not write.
  `[{edge: manages_plugin_type}, {edge_attribute: subdirectory}]` carries a plugin manager's
  discovery folder to the edge the rule makes.
- `place: edge`, right after an `edge` or `incoming_edge` step or an `edge_attribute` step on the
  same edge, and in `follow` only, places what the fire makes at each location of the edge just
  walked, not at the matched node. A route node sits at line 1 of a routes file, and a file rule
  made its `names_handler` edge at line 7, where the key names the handler;
  `[{edge: names_handler}, {place: edge}]` puts the new edge at line 7. An edge a map rule made
  sits where that rule placed it. A later `place` step replaces an earlier one, and one inside a
  `try` that reaches nothing places nothing, so the fire keeps the place it had. `edge_attribute`
  and `place` read one edge in either order. A `place` step that does not come right after an edge
  step or an `edge_attribute` step, one in an `unless` or `unless_matched` chain, and one in a
  rule that withholds leave the rule not executed
  ([A fire at the line of the edge it walked](#a-fire-at-the-line-of-the-edge-it-walked)).
- `ancestors: [<kind>]` runs the steps after it from the current node, else from the nearest
  node those kinds reach that gives a result: a member found on a class or its nearest ancestor.
- `first_ancestor: {kinds: [<kind>], order: <attribute>, until: [[<steps>], ...]}` walks a node and
  its ancestors in the one order a language gives them, and stops at the first where a chain of
  `until` reaches something; the steps after it run from that node alone. The order is Python's: a
  class, then its bases as written, each base after every class that inherits from it (C3).
  `order` names the edge attribute that holds a base's number among the written ones; an edge
  between two mapped nodes may be written by a map rule. When two bases share a number,
  the walk ends where one of them may come next; when one has no number, it ends at the class
  itself. Bases with no such order give nothing. A chain that also stops at a base
  the project does not hold keeps a rule from passing over it to a farther class:
  `until: [[{id_matches: '^my\.class::(?<c>.+)$'}, {node: 'my.fn::{c}.{m}'}], [{id_matches: '^my\.outside::'}]]`.
  A capture made inside `until` stays there. An undeclared kind or attribute leaves the rule not
  executed.
- `node: <template>` moves to the node whose whole id the template gives from the captures.
- `id_matches: <pattern>` keeps a node whose whole id the pattern fits, and adds its captures.
  Each `{name}` in it is first filled with that capture, as literal text, so
  `'^my_module\.var::(?!{name}$)'` keeps a variable other than the one the rule came through. A
  name starts with a letter, so a quantifier such as `\w{2}` stays one; a name no step before it
  captures leaves the rule not executed.
- `in_table: {table: <table>, capture: <name>}` stays on the current node when the text of that
  capture is a key of the table, and gives nothing when it is not. With `value: <new name>`, the
  table's value for that key joins the captures under the new name, for the steps after it and
  the rule's templates. One table then does the work of one rule per row: with the table `sorts`
  holding `red: Paint`, a use whose id captures `kind` as `red` and `name` as `apple` reaches
  `my.thing::Paint.apple` through
  `[{in_table: {table: sorts, capture: kind, value: sort}}, {node: 'my.thing::{sort}.{name}'}]`.
  The table is found as the `where` condition finds one, with
  the rows loaded rutters add under `add_table_rows`. A table no visible rutter declares, a capture
  no step before it makes, and a new name a step before it already captures leave the rule not
  executed. Inside a `try`, a key the table lacks lets the later steps run without the new name.
  A template end may take its type from such a value, `{template: '{name}', types: ['{sort}']}`,
  when the table's values are type names. Before any file is read, every value of the table, the
  rows other rutters add included, must be a type the rutter or one it depends on declares and
  one the edge kind allows at that end; a row that is not stops the map and names the row, and
  the rutter that added it. The step that gives the type sits outside any `try`, so the end
  always has a type when it is built, and no later step may capture the same name. Such an end
  takes no `boundary`. A `{name}` type in any other place is refused before any file is read: on
  a file rule, beside another type, as `type:`, from any other capture, from a step inside a
  `try`, or from a name a later step captures again
  ([A table in place of one rule per row](#a-table-in-place-of-one-rule-per-row)).
- `try: [<steps>]` holds steps of these kinds. The steps inside and after it run from the current
  node, and if they reach nothing the later steps run with the captures it had, so a lookup that
  may fail (a method on an ancestor the map does not hold) leaves the end to `on_miss`. When
  they reach a node, an `id_matches` inside rebinds the captures it names.
- `not: [<steps>]` holds steps of these kinds and runs them as a side walk from the current node.
  When the side walk reaches a node, the current node is refused: the walk gives nothing here,
  and an `ancestors` step before it moves on to the next candidate, as when any later step finds
  nothing. Otherwise the steps after it run from the same node. Its captures stay inside it
  ([Refuse a candidate and climb on](#refuse-a-candidate-and-climb-on)).
- `prefixes: {of: <template>, on: <separator>, as: <name>, node: <template>}` cuts the value `of`
  gives at each `on`, and tries its prefixes longest first: the whole value, then the value
  without its last part, down to its first part. It moves to the first node the `node` template
  names, with that prefix under the `as` name, that a rule found. That prefix only: a nearer node
  blocks a farther one even when the steps after it reach nothing. With `every: true` it runs
  the steps after it from each prefix a rule found. `join` writes the prefix with another text
  than `on`, and `rest: {as, each_part}` names the parts a prefix leaves off, each written as one
  text. One rule then finds the nearest folder above a file at any depth
  ([The nearest match at any depth](#the-nearest-match-at-any-depth)).

An optional `unless` holds one or more chains of the same steps, each run from the matched node
with the captures of `where`. When any chain reaches a node, the rule makes nothing for that node,
which counts as no fire and no skip. A join on a variable assigned twice is a guess, so this rule
stops when a second assignment node exists:

```yaml
match:
  node_type: my_module.use
  where: [{id_matches: '^my_module\.use::(?<name>\w+)$'}]
  follow: [{node: 'my_module.var::{name}'}, {edge: assigned}]
  unless:
  - [{node: 'my_module.again::{name}'}]
  - [{edge: guarded}]
```

An optional `unless_matched`, with `follow` only, holds chains of the same steps, each run from
the node `follow` reached with the captures `follow` made. When any chain reaches a node, the rule
makes nothing for that one result, and the other results of the same node still fire. The key
decides the scope: `unless` blocks the matched node and knows only the captures of `where`;
`unless_matched` blocks one result. A chain under `unless` that names a capture of `follow` leaves
the rule not executed, with a message that points to `unless_matched`. This rule skips each class
that a stop node names:

```yaml
match:
  node_type: my_module.use
  where: [{id_matches: '^my_module\.use::(?<name>\w+)$'}]
  follow: [{node: 'my_module.var::{name}'}, {edge: assigned}, {id_matches: '::(?<class>\w+)$'}]
  unless_matched: [[{node: 'my_module.stop::{class}'}]]
```

An `unless` or `unless_matched` chain, and the side walk of a `not` step, reads the map as it
stood when the pass began, so an edge a later pass makes does not take back what the rule already
made. An edge to an end no file rule found or named, as an `on_miss` mark, is the one exception:
the engine takes it back when the finished map refuses it. A rule that emits only attributes
runs in one last pass, so its chains see every edge the passes made
([Say where an expected edge was not found](#say-where-an-expected-edge-was-not-found)).
After the last pass, the engine runs every map rule once more over the finished map, changing
nothing. A fact a rule made that it would not make there, such as an `unless` that read the map
before another rule made the edge it refuses on, or a `try` that took its fallback too early, is
listed in the map report with the rule that made the difference
([`read_early`](map-report-guide.md#read_early)).

It emits edges whose ends are `this_node`, the node it matched, `matched_node`, the node its
`follow` reached, or one template end filled from the captures, with `type` or `types` and
`on_miss` as on any end, and attributes, as [An attribute from a map rule](#an-attribute-from-a-map-rule)
says; or one node, whose `id` is a template. A template end of one type mints
its id in that type's id namespace, and in the kind's only when it names no type. What a fire makes sits at each
location of the node it matched, whatever its ends name, so a rule that matches a call-site node
places its edge at the call; a `place: edge` step places it at the edge that step walked. Every kind and type it names is
declared by its rutter or one it depends on. A `follow` that reaches no node makes no edge to
`matched_node` and leaves no mark, as for a call whose method no class on the chain declares; to
show the miss on the node, add a rule that emits only an attribute, with `unless` on the edge
([Say where an expected edge was not found](#say-where-an-expected-edge-was-not-found)). A map rule reads only the nodes the rules found and
the edges the file rules made, and edges map rules made between those; an end a map rule composed
is never read, so the passes end. A node a map rule makes is read only when a file rule found the
same id; when a later map rule would start from it or reach it by a `node` step, the map report
lists that rule under Matches skipped. A node that is only referenced, an edge end no rule found,
is never a start for `node_type`. Two steps, in a file type `fleet`:

<!-- map-example: .periplus/packs/fleet@0.0.1/pack.yaml -->
```yaml
pack: fleet
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    fleet:
      endings: [fleet]
      reader: text
```

<!-- map-example: .periplus/packs/fleet@0.0.1/rules/fleet.yaml -->
```yaml
node_types:
- name: fleet.class
  id_namespace: fleet.class
- name: fleet.method
  id_namespace: fleet.method
- name: fleet.ask
  id_namespace: fleet.ask
edge_kinds:
- kind: inherits
  from: fleet.class
  to: fleet.class
- kind: holds
  from: fleet.class
  to: fleet.class
- kind: calls
  from: fleet.ask
  to: fleet.method
rules:
- rule: class
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^class (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: fleet.class}}]
  confidence: declared
- rule: class_extends
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^class (?<name>\w+) extends (?<parent>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: inherits, from: this_node, to: {from: {capture: parent}}}}]
  confidence: declared
- rule: class_holds
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^class (?<name>\w+) holds (?<part>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: holds, from: this_node, to: {from: {capture: part}}}}]
  confidence: declared
- rule: method
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^method (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: fleet.method}}]
  confidence: declared
- rule: ask
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^ask (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: fleet.ask}}]
  confidence: declared
- rule: inherited_holds
  reads: map
  match:
    node_type: fleet.class
    follow:
    - edge: inherits
    - ancestors: [inherits]
    - edge: holds
  emits: [{edge: {kind: holds, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: ask_through_part
  reads: map
  match:
    node_type: fleet.ask
    where:
    - id_matches: '^fleet\.ask::(?<owner>\w+)\.(?<name>\w+)$'
    follow:
    - node: 'fleet.class::{owner}'
    - edge: holds
    - id_matches: '^fleet\.class::(?<part>\w+)$'
  emits: [{edge: {kind: calls, from: this_node, to: {template: '{part}.{name}', on_miss: unresolved}}}]
  confidence: inferred
```

<!-- map-example: yard/cars.fleet -->
```text
class Engine
method Engine start
class Base holds Engine
class Car extends Base
ask Car start
```

`inherited_holds` gives `Car` what its nearest ancestor holds: `holds` from `fleet.class::Car`
to `fleet.class::Engine`, in pass 1. `ask_through_part` reads that edge in pass 2 and composes
the end `fleet.method::Engine.start` from the part's id and the captured method name. The map
report's `map_passes` lists each pass with the rules that added something in it, the last pass
adding nothing:

```text
Map rule passes:
  pass 1: fleet inherited_holds fired 1
  pass 2: fleet ask_through_part fired 1
  pass 3: none
```

## A fire at the line of the edge it walked

A map rule's fire sits at the lines of the node it matched. That is the wrong line when the node
is large, such as a route at line 1 of a routes file, and the fact is written on one line inside
it. A `place: edge` step, right after the step that walked an edge, puts the fire at that edge's
lines instead. No internal node is needed only to carry a line. In a file type `desk`:

```text
route /send calls send_it
route /drop calls drop_it
function send_it
```

```yaml
- rule: route_handled_by
  reads: map
  match:
    node_type: desk.function
    where: [{id_matches: '^desk\.function::(?<fn>\w+)$'}]
    follow:
    - node: 'desk.handler_name::{fn}'
    - incoming_edge: names_handler
    - place: edge
  emits: [{edge: {kind: handled_by, from: matched_node, to: this_node}}]
  confidence: inferred
```

A file rule made the `names_handler` edge from `desk.route::/send` at line 1. The `handled_by`
edge sits at line 1 too, the line that names the handler, and not at line 3, where the function
is. `/drop` names no function, so the walk reaches nothing and nothing is made.

`place` takes only the value `edge`. A `place` step that does not follow an edge step or an
`edge_attribute` step, one in an `unless` or `unless_matched` chain, and one in a rule that
withholds leave the rule not executed, as in:

```
the rule route_handled_by cannot be executed: the follow step place comes right after an edge step
```

## Refuse a candidate and climb on

An `ancestors` step tries the current node, then its nearest ancestors, and stops at the first
that gives a result. Some candidates must not count: a member declared without a body, whose
code lives further up, or a member a subclass may not reach. A `not` step refuses such a
candidate, and the climb goes on as if the member were not there. In a file type `kit`, file
rules make a `kit.part` for each line that declares a part, an internal `kit.blank` for each
`blank part` line and an internal `kit.sealed` for each `sealed part` line:

<!-- example not: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - kit@0.0.1
```

<!-- example not: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    kit: {endings: [kit], reader: text}
```

<!-- example not: yard/shop.kit -->
```text
class Base
part Base go
sealed part Base keep
class Mid extends Base
blank part Mid go
class Leaf extends Mid
ask Leaf go
ask Leaf keep
ask Base keep
```

<!-- example not: .periplus/packs/kit@0.0.1/rules/kit.yaml -->
```yaml
node_types:
- {name: kit.class, id_namespace: kit.class}
- {name: kit.part, id_namespace: kit.part}
- {name: kit.blank, id_namespace: kit.blank, internal: true}
- {name: kit.sealed, id_namespace: kit.sealed, internal: true}
- {name: kit.ask, id_namespace: kit.ask}
edge_kinds:
- {kind: inherits, from: kit.class, to: kit.class}
- {kind: finds, from: kit.ask, to: kit.part}
rules:
- rule: class
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^class (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: kit.class}}]
  confidence: declared
- rule: class_extends
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^class (?<name>\w+) extends (?<parent>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: inherits, from: this_node, to: {from: {capture: parent}}}}]
  confidence: declared
- rule: part
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^(?:blank |sealed )?part (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: kit.part}}]
  confidence: declared
- rule: blank
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^blank part (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: kit.blank}}]
  confidence: declared
- rule: sealed
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^sealed part (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: kit.sealed}}]
  confidence: declared
- rule: ask
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^ask (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: kit.ask}}]
  confidence: declared
- rule: ask_finds_part
  reads: map
  match:
    node_type: kit.ask
    where: [{id_matches: '^kit\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    follow:
    - node: 'kit.class::{owner}'
    - ancestors: [inherits]
    - id_matches: '^kit\.class::(?<declarer>\w+)$'
    - not: [{node: 'kit.blank::{declarer}.{name}'}]
    - not: [{not: [{id_matches: '^kit\.class::{owner}$'}]}, {node: 'kit.sealed::{declarer}.{name}'}]
    - node: 'kit.part::{declarer}.{name}'
  emits: [{edge: {kind: finds, from: this_node, to: matched_node}}]
  confidence: inferred
```

`ask Leaf go` climbs to `Mid`, whose `go` is blank, so the first `not` refuses `Mid`, and the
`finds` edge ends at `kit.part::Base.go`. The second `not` refuses a sealed part only on a class
the walk climbed to: its inner `not` succeeds on any class but the one asked. So `ask Base keep`
ends at `kit.part::Base.keep`, and `ask Leaf keep` makes nothing. `periplus validate kit` reports
no problem, and the map holds those two `finds` edges, at lines 7 and 9. When every candidate is
refused, the walk reaches nothing, and an end with `on_miss` gets its mark as for any lookup that
fails.

A `not` sits anywhere a step sits: in `follow`, in an `unless` or `unless_matched` chain, inside
a `try` and inside another `not`. A `try` that holds only a `not` undoes it, since a `try` that
reaches nothing lets the later steps run; put the climb and the `not` in the same `try`. The side
walk runs with the captures before it, and what it captures stays inside it. These leave the
rule not executed: a value that is not a list of steps, or an empty one, a `place` step inside
it, and a later step that names a capture only the side walk makes:

```
the rule ask_finds_part cannot be executed: not is not a list of follow steps
the rule ask_finds_part cannot be executed: the follow step place sits outside not
the rule ask_finds_part cannot be executed: the follow step node kit.part::{inner} names inner, which no id_matches captures before it
```

The side walk reads the map as it stood when the pass began, as an `unless` chain does. Test a
node a file rule made, such as an internal marker; a side walk on an edge another map rule makes
can refuse too late, after an earlier pass has made the record.

## The nearest match at any depth

A thing often belongs to the nearest folder above it that holds some marker, or to the longest
dotted name that is declared. A `node` step names one depth, so one rule per depth would stop at
the deepest one written. A `prefixes` step tries every depth, nearest first. In a file type `kit`,
an `area <path>` line declares an area and an `item <path> <name>` line puts an item at a path. A
`pattern` line declares a dotted pattern with `*` parts, a `name` line a dotted name, and a
`class` line a class named by its path written with backslashes:

<!-- example prefixes: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - kit@0.0.1
```

<!-- example prefixes: .periplus/packs/kit@0.0.1/pack.yaml -->
```yaml
pack: kit
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    kit: {endings: [kit], reader: text}
```

<!-- example prefixes: yard/shop.kit -->
```text
area shop
area shop/back
item shop/back/shelf/top bolt
item shop/front nail
item shop/back/a/b/c/d/e/f/g/h/i/j bin
item yard/gate latch
pattern shop.*
pattern shop.back.*
pattern shop.*.*
name shop.back.top
class shop\back\Bolt
```

<!-- example prefixes: .periplus/packs/kit@0.0.1/rules/kit.yaml -->
```yaml
node_types:
- {name: kit.area, id_namespace: kit.area}
- {name: kit.item, id_namespace: kit.item}
- {name: kit.pattern, id_namespace: kit.pattern}
- {name: kit.name, id_namespace: kit.name}
- {name: kit.class, id_namespace: kit.class}
edge_kinds:
- {kind: in_area, from: kit.item, to: kit.area}
- {kind: under_area, from: kit.item, to: kit.area}
- {kind: fits, from: kit.name, to: kit.pattern}
- {kind: class_in_area, from: kit.class, to: kit.area}
rules:
- rule: area
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^area (?<path>\S+)$'}
  id: {from: {capture: path}}
  emits: [{node: {type: kit.area}}]
  confidence: declared
- rule: item
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^item (?<path>\S+) (?<name>\w+)$'}
  id: {template: '{path}|{name}'}
  emits: [{node: {type: kit.item}}]
  confidence: declared
- rule: item_in_area
  reads: map
  match:
    node_type: kit.item
    where: [{id_matches: '^kit\.item::(?<path>[^|]+)\|'}]
    follow: [{prefixes: {of: '{path}', on: '/', as: area, node: 'kit.area::{area}'}}]
  emits: [{edge: {kind: in_area, from: this_node, to: matched_node}}]
  confidence: declared
- rule: item_under_area
  reads: map
  match:
    node_type: kit.item
    where: [{id_matches: '^kit\.item::(?<path>[^|]+)\|'}]
    follow: [{prefixes: {of: '{path}', on: '/', as: area, every: true, node: 'kit.area::{area}'}}]
  emits: [{edge: {kind: under_area, from: this_node, to: matched_node}}]
  confidence: declared
- rule: pattern
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^pattern (?<text>\S+)$'}
  id: {from: {capture: text}}
  emits: [{node: {type: kit.pattern}}]
  confidence: declared
- rule: name
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^name (?<text>\S+)$'}
  id: {from: {capture: text}}
  emits: [{node: {type: kit.name}}]
  confidence: declared
- rule: name_fits_pattern
  reads: map
  match:
    node_type: kit.name
    where: [{id_matches: '^kit\.name::(?<text>.+)$'}]
    follow:
    - prefixes:
        of: '{text}'
        on: .
        as: kept
        every: true
        rest: {as: stars, each_part: '*'}
        node: 'kit.pattern::{kept}.{stars}'
  emits: [{edge: {kind: fits, from: this_node, to: matched_node}}]
  confidence: declared
- rule: class
  reads: file
  in: [yard]
  match: {file: '*', filetype: kit, text: '(?m)^class (?<path>\S+)$'}
  id: {from: {capture: path}}
  emits: [{node: {type: kit.class}}]
  confidence: declared
- rule: class_in_area
  reads: map
  match:
    node_type: kit.class
    where: [{id_matches: '^kit\.class::(?<space>.+)\\\w+$'}]
    follow: [{prefixes: {of: '{space}', on: '\', join: /, as: area, node: 'kit.area::{area}'}}]
  emits: [{edge: {kind: class_in_area, from: this_node, to: matched_node}}]
  confidence: declared
```

`bolt` and `bin` end in `kit.area::shop/back`, the nearest area above them, however deep they
sit, and `nail` in `kit.area::shop`. `latch` has no area above it, so the rule makes nothing for
it. `periplus validate kit` reports no problem, and the map holds those three `in_area` edges, at
lines 3, 4 and 5.

With `every: true` the steps after it run from the node of each prefix a rule found, not only
the nearest: `item_under_area` gives `bolt` and `bin` an `under_area` edge to
both `shop/back` and `shop`, and `nail` one to `shop`. A farther prefix still counts when the
steps after a nearer one reach nothing. In an `unless` chain or a `not`, `every` asks whether any
prefix passes the steps after it; without it, only the nearest prefix is asked.

`rest: {as: <name>, each_part: <text>}` puts the parts a prefix leaves off under a new name, each
written as that text. `name_fits_pattern` cuts `shop.back.top` at `.`: the prefix `shop.back`
leaves one part, so `{stars}` is `*` and the node is `kit.pattern::shop.back.*`; the prefix `shop`
leaves two, so it is `kit.pattern::shop.*.*`. The whole value leaves none, so `{stars}` is empty.
The name fits those two patterns, and not `shop.*`, which matches a name of two parts.

`join: <text>` writes the prefix with another text than the one it is cut at. `class_in_area`
cuts the class's path `shop\back` at the backslash and writes `shop/back`, so the class ends in
`kit.area::shop/back`. Without `join`, the prefix keeps the `on` text, and `rest` joins its parts
with the same text as the prefix.

The map holds the `in_area` edges at lines 3, 4 and 5, the `under_area` edges at the same lines,
the two `fits` edges at line 10 and the `class_in_area` edge at line 11.

`on` is literal text, not a pattern, and may be longer than one character: `on: '.'` tries the
dotted names `a.b.c`, `a.b` and `a`. An empty value has no prefix, and an empty prefix is never
tried: `/shop/back` cut at `/` tries `/shop/back` and `/shop`, not the empty text before the first
`/`. The prefix stays a capture for the steps after the step, so `{node: 'kit.owner::{area}'}`
after it reads the same prefix. Without `every`, a step after it that reaches nothing makes the
walk give nothing: the step does not go on to a farther prefix.

A map rule reads only nodes whose ids the file rules found. When the nearest prefix names a node
that a map rule made, the walk stops there as a `node` step does: no edge, a skipped row that names
the rule that made the node, and no farther prefix. With `every`, only that prefix gives nothing.
When a map rule makes that node only from this rule's own edge, the rule gives nothing there, and
the report shows a skipped row: `its nearest match <id> is a node a map rule makes only when this
rule's own edge exists, so the rule gives nothing here`.

`as` and the `rest` name are new names: one a step before it already captures leaves the rule not
executed, as does a `node` template that does not name `as`, or a name in `of` or `node` that
nothing captures before it. Any step inside `try` or `not` of another shape than the schema gives
a step in `follow` is refused as well, with the schema's reason:

```
the rule item_in_area cannot be executed: the node template of the follow step prefixes does not name {area}
the rule item_in_area cannot be executed: the follow step prefixes {path} gives the capture path, which a step before it already captures
the rule item_in_area cannot be executed: a step inside try is not a follow step the rutter schema allows: prefixes: 'on' is a required property
```

## A table in place of one rule per row

When the same join differs only by a name, such as which type a kind of use reaches, write one
rule and a table, not one rule per row. This is for copies of one rule: the same match, the same
walk and the same edge. Rules that differ in what they match, in the walk, in the edge they make
or in what it means stay separate small rules, each with its own name in the map report. The `in_table` follow step looks a capture up in a table.
With `value`, the table's value for that key becomes a new capture. A template end may take its
type from that capture with `types: ['{name}']`:

```yaml
# pack.yaml
tables:
  sorts: {red: desk.paint, blue: desk.ink}
```

```yaml
- rule: use_of_sort
  reads: map
  match:
    node_type: desk.use
    where: [{id_matches: '^desk\.use::(?<kind>\w+)\.(?<name>\w+)$'}]
    follow:
    - in_table: {table: sorts, capture: kind, value: sort}
  emits: [{edge: {kind: uses, from: this_node, to: {template: '{name}', types: ['{sort}']}}}]
  confidence: inferred
```

The kind `uses` allows `desk.paint` and `desk.ink` at its `to` end. `use red apple` gives an edge
to `desk.paint::apple`, and `use blue sky` one to `desk.ink::sky`. `use green leaf` names a key
the table lacks, so the rule makes nothing for it and lists no row. Another rutter adds a row with
`add_table_rows`, and the rule reads it with no change.

The engine checks the table before any file is read. Each value must be a type the rutter or one
it depends on declares, and one the edge kind allows at that end. A row that is not stops the map
with exit 23 and names the row and the rutter that added it:

```
the rule use_of_sort takes the type of its to end from the table sorts, whose row green: desk.leaf names a type neither desk nor a rutter it depends on declares
```

A table no visible rutter declares leaves the rule not executed:

```
the rule use_of_sort cannot be executed: the follow step in_table names the table colours, which no tables key of the rutter or a rutter it depends on declares
```

The step that gives a type sits outside any `try`, because a `try` can leave the capture unset:

```
the rule use_of_sort cannot be executed: the to end's type {sort} comes from an in_table step inside a try, which can leave it unset; an end takes a type only from an in_table step outside any try
```

No later step may capture the same name again, and an end typed this way takes no `boundary`.

## An attribute from a map rule

A map rule may emit attributes beside its edges. Beside a node it emits only the run-time mark,
as [Mark a place decided at run time](#mark-a-place-decided-at-run-time) says. Each is
`{name, template}`, the template filled from the captures, with an optional `target`:
`this_node`, the default, writes on the node the rule matched, and `matched_node` on the node its
`follow` reached. A template that
names an absent capture writes nothing. A template that names `{line}`, or a name the rule does
not capture, is refused at load with exit 26, since a map rule has no one line. The attribute must be declared by the rule's rutter or one
it depends on, as [Declared attributes](rutter-author-guide-references.md#declared-attributes)
says. This rule writes `switched: 'off'` on each unit no list names:

```yaml
- rule: unit_off
  reads: map
  match:
    node_type: box.unit
    follow: [{node: 'box.list::on'}]
    unless: [[{incoming_edge: lists}]]
  emits:
  - attribute: {name: switched, template: 'off'}
  confidence: inferred
```

A write changes no type, id or location. The node keeps what the other rules found, and gains the
value and one provenance row whose `sets` names only the attribute. A write on a node no rule
found, or on a node whose type is not at or below a type the declaration's `on` lists, writes
nothing; the map report lists it under Matches skipped, so a referenced end never turns into a
mapped node. Two rules that give one value write it once, each with its row; two that give
different values write `differs`, even at the same place, as does one rule that gives two values
at one place, and the report lists the node under
Attributes that differ between files. No `follow` step reads a node attribute, and
`edge_attribute` reads only the values file rules wrote, so the passes still end. Because nothing
waits on an attribute, a rule that emits only attributes runs in one last pass, after a pass of
the other map rules adds nothing, beside the rules that mark a place decided at run time. A rule
that emits attributes beside its edges runs in the passes, as its edges may feed another rule.

One rule gives two values at one place when its walk reaches two nodes. Here a unit painted
twice has two colors, both found at the unit's line:

<!-- example differs: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - box@0.0.1
```

<!-- example differs: .periplus/packs/box@0.0.1/pack.yaml -->
```yaml
pack: box
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    box: {endings: [box], reader: text}
```

<!-- example differs: .periplus/packs/box@0.0.1/rules/box.yaml -->
```yaml
node_types:
- {name: box.unit, id_namespace: box.unit}
- {name: box.color, id_namespace: box.color}
edge_kinds:
- {kind: painted, from: box.unit, to: box.color}
attributes:
- {name: color, on: [box.unit], description: The color the unit is painted.}
rules:
- rule: unit
  reads: file
  in: [yard]
  match: {file: '*', filetype: box, text: '(?m)^unit (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: box.unit}}]
  confidence: declared
- rule: color
  reads: file
  in: [yard]
  match: {file: '*', filetype: box, text: '(?m)^color (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: box.color}}]
  confidence: declared
- rule: painted
  reads: file
  in: [yard]
  match: {file: '*', filetype: box, text: '(?m)^paint (?<unit>\w+) (?<color>\w+)'}
  id: {from: {capture: unit}}
  emits: [{edge: {kind: painted, from: this_node, to: {from: {capture: color}}}}]
  confidence: declared
- rule: unit_color
  reads: map
  match:
    node_type: box.unit
    follow: [{edge: painted}, {id_matches: '^box\.color::(?<color>\w+)$'}]
  emits: [{attribute: {name: color, template: '{color}'}}]
  confidence: inferred
```

<!-- example differs: yard/units.box -->
```text
unit crate
unit drum
color red
color blue
paint crate red
paint drum red
paint drum blue
```

`periplus validate box` reports no problem. `box.unit::crate` gets `color: red`. `box.unit::drum`
gets both values, each with the place that gave it:

```json
"color": {"differs": [{"file": "yard/units.box", "line": 2, "value": "blue"}, {"file": "yard/units.box", "line": 2, "value": "red"}]}
```

The map report lists `box.unit::drum color` under Attributes that differ between files. The
rule does not pick one value: a reader sees both and the place of each.

An edge a map rule emits may carry its own `attributes`, filled from the same captures; a map rule
writes only a declared one, as
[Attributes on edges](rutter-author-guide-references.md#attributes-on-edges) says.

## Mark a place decided at run time

A join can show that the code names no target: an ask goes through a part, and the class holds
no part a rule could name. A map rule then marks the place as a file rule does. It emits one node
with an id from one template and, beside it, `resolution: runtime`:

```yaml
node_types:
- name: fleet.call
  id_namespace: fleet.call
rules:
- rule: ask_no_part
  reads: map
  match:
    node_type: fleet.ask
    where: [{id_matches: '^fleet\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    unless: [[{node: 'fleet.class::{owner}'}, {edge: holds}]]
  id: {template: '{owner}.{name}'}
  emits:
  - node: {type: fleet.call}
  - attribute: {name: resolution, template: runtime}
  confidence: inferred
```

The node sits where any fire of a map rule sits: at each location of the node the rule matched,
or of the edge a `place: edge` step walked. When the walk took an edge from or to the matched node
and that edge is written at some of the node's locations, the fire sits at those alone. Add the lines `ask Bike start` and `class Bike` to
the fleet file above. `Bike` holds no part, so the map holds `fleet.call::Bike.start` at the
ask's line, and the report lists the rule in its own last pass:

```text
Map rule passes:
  pass 1: fleet inherited_holds fired 1
  pass 2: fleet ask_through_part fired 1
  pass 3: none
  pass 4: fleet ask_no_part fired 1
```

The node's state is `unknown_boundary`, its `resolution` is `runtime`, and its
provenance row lists `resolution` in `sets`, as the [run-time
mark](rutter-author-guide-references.md#an-attribute-on-a-declaration-rules-node) of a file rule is
stored. `periplus find`, `periplus show` and the map report's unknown boundaries treat the two
alike. The mark needs no declaration.

A rule that writes `resolution` runs in one last pass, after a pass of the other map rules adds
nothing, and reads the map as it stood then. A mark is never taken back, so it must not mark a
place that a later pass would join. The map report lists that pass after the pass that added
nothing. A rule that finds the same node later, or draws an edge from it to a real target, adds
its records; the mark stays, as a file rule's does.

Beside its node a map rule writes no other attribute, and `resolution` takes only `runtime`. A map
rule that writes `resolution` with no node of its own, on `this_node` or `matched_node`, is not
executed. The message reads:

```
the rule ask_no_part cannot be executed: a map rule writes the attribute resolution only beside the node it emits
```

Use the mark where a join shows that the code itself names no target. Do not use it for a
target that a rule could find but the map lacks: that is an end with `on_miss: unresolved`.

## Say where an expected edge was not found

Some edges every node of a type should have: each widget has a kind. Where the join found none, a
reader of `periplus show` sees nothing, and nothing tells "not found" from "not looked for". A map
rule that emits only an attribute, with an `unless` chain on the expected edge, writes the miss
on the node:

<!-- example expected-edge: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - inv@0.0.1
```

<!-- example expected-edge: .periplus/packs/inv@0.0.1/pack.yaml -->
```yaml
pack: inv
version: 0.0.1
depends: []
folders:
  stock: ./stock
files:
  types:
    inv: {endings: [inv], reader: text}
```

<!-- example expected-edge: stock/parts.inv -->
```text
kind gear
widget cog.gear
widget nut.bolt
```

<!-- example expected-edge: .periplus/packs/inv@0.0.1/rules/widgets.yaml -->
```yaml
node_types:
- {name: inv.widget, id_namespace: inv.widget}
- {name: inv.kind, id_namespace: inv.kind}
edge_kinds:
- {kind: widget_of_kind, from: inv.widget, to: inv.kind}
attributes:
- name: kind_lookup
  on: [inv.widget]
  description: No kind was found for the widget.
  mark: kind not found
rules:
- rule: widget
  reads: file
  in: [stock]
  match: {file: '*', filetype: inv, text: '(?m)^widget (?<name>\w+\.\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: inv.widget}}]
  confidence: declared
- rule: kind
  reads: file
  in: [stock]
  match: {file: '*', filetype: inv, text: '(?m)^kind (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: inv.kind}}]
  confidence: declared
- rule: widget_of_kind
  reads: map
  match:
    node_type: inv.widget
    where: [{id_matches: '^inv\.widget::\w+\.(?<kind>\w+)$'}]
    follow: [{node: 'inv.kind::{kind}'}]
  emits: [{edge: {kind: widget_of_kind, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: kind_missing
  reads: map
  match:
    node_type: inv.widget
    unless: [[{edge: widget_of_kind}]]
  emits: [{attribute: {name: kind_lookup, template: not found}}]
  confidence: inferred
```

`kind_missing` needs no key of its own. A rule that emits only attributes runs in one last pass,
after a pass of the other map rules adds nothing, and its `unless` chain reads the map as it stood
then. A `widget_of_kind` edge made in any pass, by `widget_of_kind` or by another rule that joins
through an alias, keeps the mark off the widget. A widget that no rule joined to a kind gets
`kind_lookup: not found`, every row that names it prints `[kind not found]`, and
`periplus find --mark 'kind not found'` lists every such widget. The map report lists
`kind_missing` in its own last pass, after the pass that added nothing. The same holds for
`unless_matched` with `target: matched_node`.

`periplus validate inv` reports no problem. `cog.gear` is joined to `inv.kind::gear`, and
`nut.bolt` names no kind the file declares. `periplus find --mark 'kind not found'` lists one
widget:

```text
inv.widget::nut.bolt  inv.widget  mapped  stock/parts.inv:3  [kind not found]
```

The map report shows the last pass:

```text
Map rule passes:
  pass 1: inv widget_of_kind fired 1
  pass 2: none
  pass 3: inv kind_missing fired 1
```

Emit the attribute alone. A rule that writes it beside an edge runs in the passes, so its chain
reads only what earlier passes made and can mark a widget a later pass joins. A rule in the last
pass does not see a node that a run-time mark makes in that same pass. The attribute is declared
as any map rule's is, with a `mark` a reader sees.

## Withhold what a file rule found

A name convention can read a thing that other code shows is something else, and a file rule
cannot see that other code. A map rule whose one emit is `withhold: matched_node` or
`withhold: this_node` takes such a node back. It runs once, before pass 1, over the map the file
rules made, and matches, follows and blocks as any map rule does. At each location of the node it
matched, it takes out every record of the named node, and every file edge there with that node at
an end. A record of the same node at another location stays, so the node stays in the map while
one is left. No pass reads what was taken out, and no withholding rule sees what another took out.
The report counts each rule's fires under `executed`. This rule takes out, at each registered
function's place, the hook its name gave it:

```yaml
- rule: hidden
  reads: map
  match:
    node_type: own.fn
    where: [{id_matches: '^own\.fn::(?<name>\w+)$'}]
    follow:
    - node: 'own.reg::{name}'
    - node: 'own.fn::{name}'
    - edge: implements
  emits: [{withhold: matched_node}]
  confidence: inferred
```

A rule that withholds emits nothing else, and `matched_node` needs `follow`; either refusal leaves
the rule not executed. A withhold beside an edge breaks the pack schema instead, exit 16. A file
rule cannot withhold. Because it runs before every other map rule,
an `edge` or `incoming_edge` step over a kind that only map rules make never reaches an edge;
`periplus validate` names such a rule and the map rules that make the kind.

A map rule that fires zero times while its walks reach nodes a withhold rule took out is listed
in the report under `withheld_walks`. When the rule is meant to lose those nodes, name the
withhold rule in its `yields_to`, as `<pack>/<rule>`, so the report lists it only for nodes
another withhold rule took out. The map does not change. A name may be a rule of the rule's own
pack or of a rutter it depends on. Here `hook_of_name` expects `registered_hook` to take out the
hooks of registered functions:

```yaml
- rule: hook_of_name
  reads: map
  match:
    node_type: kit.fn
    where: [{id_matches: '^kit\.fn::(?<name>\w+)$'}]
    follow: [{node: 'kit.hook::on_{name}'}]
  emits: [{edge: {kind: seen, from: this_node, to: matched_node}}]
  confidence: inferred
  yields_to: [kit/registered_hook]
```

A name that is no rule of those packs, or a rule that withholds nothing, leaves the rule not
executed:

```text
kit/rules/kit.yaml: the rule hook_of_name cannot be executed: yields_to names kit/hook, which is no rule of kit or of a rutter it depends on
kit/rules/kit.yaml: the rule hook_of_name cannot be executed: yields_to names kit/fn, which is no withhold rule the engine runs
```

## Internal node types

A node type marked `internal: true` serves the map rules and stays out of the written map. File
rules emit its nodes and map rules read them like any others, so a map rule can join through a
call site and emit the edge the call site stands for. When the map is written, each node of an
internal type, or of a type below one, is left out, with every edge that has an end on it. A node
a rule found of another type stays, even when every edge it had is gone. An end no rule found is in
the map only because an edge names it, so it goes with its last edge. When the map leaves anything
out, the Map section of the report prints `internal: <n> nodes and <m> edges left out`; the JSON
report's `internal` holds both counts on every run.

## Join an internal node to its real target

Many shapes take two rules. A file rule writes an internal node where the code names a thing: a
call site, a hub for a name, or a name guessed from how it is written. A map rule joins that node
to the real target, and only when the map holds the target. A target the map lacks leaves a mark:
an end with `on_miss: unresolved`, or a referenced node. The map never gets an invented target,
and the call is never dropped in silence. The internal type keeps the file rule's node out of the
written map.

Three bundled rule files show the pattern: `role/role_call.yaml` of `drupal_basic`, a role-name
hub joined to the role's configuration; `member/member_call.yaml` of `js_basic`, a member call
joined to the member function its script declares; and `edges/var_type_as_written.yaml` of
`php_basic`, a name kept as written and as resolved, joined to whichever the map holds.

## Give a fire to the scope around its declaration

A file rule's `enclosing_declaration` is the nearest declaration around the match. Sometimes the
code that runs the match is one level further out. A decorator's call, as `@router.get("/x")`,
runs where the definition is written, not inside the function it decorates. Two steps give the
call to that scope. A file rule emits a step edge from the declaration to the call site, with
`cause: none`. A map rule walks from each scope to the declarations it holds, then along the step
edge, and emits the real edge from the scope, at the step edge's place.

`python_basic` does this in `uses/calls.yaml`. The step kind runs from the definition to the call
site:

```yaml python_basic@0.1.3/types/edge_kinds.yaml
- kind: py_decorator_holds_call
  cause: none
  description: "a decorator of the class, function or method holds that call site; the module, class or function around the definition makes the call, by py_makes_call"
  from: [py.class, py.function, py.method]
  to: py.call_site
```

The file rule reads only calls in a decorator; its twin with `not_within: [decorator]` keeps the
plain calls. Two map rules then move the step to the scope. `decorator_call_by_module` starts at
the module and walks to each definition defined in it that no class or function contains.
`decorator_call_by_holder` starts at a class or function and walks to each definition it contains:

```yaml python_basic@0.1.3/uses/calls.yaml
- rule: call_in_decorator
  reads: file
  in: [python_source]
  match:
    reference: call
    name_child: function
    whole_written: true
    filetype: python
    where: [{name_matches: {child: function, pattern: '(?s)(?!super\(\)\.)(?!.*[)\]](?:\s*\.\s*[A-Za-z_]\w*)+$).*'}}, {within: [decorator]}]
  emits: [{edge: {kind: py_decorator_holds_call, from: enclosing_declaration, to: {types: [py.call_site], resolve: [prefix_with: namespace], separator: ':'}}}]
  confidence: declared
- rule: decorator_call_by_module
  reads: map
  match:
    node_type: py.module
    follow:
    - {incoming_edge: py_defined_in}
    - {not: [{incoming_edge: py_contains}]}
    - {edge: py_decorator_holds_call}
    - {place: edge}
  emits: [{edge: {kind: py_makes_call, from: this_node, to: matched_node}}]
  confidence: declared
- rule: decorator_call_by_holder
  reads: map
  match:
    node_type: py.name
    follow:
    - {edge: py_contains}
    - {edge: py_decorator_holds_call}
    - {place: edge}
  emits: [{edge: {kind: py_makes_call, from: this_node, to: matched_node}}]
  confidence: declared
```

`{place: edge}` puts the new edge at the decorator's line, not at the scope's. The call site is a
node a file rule found, so the joins that follow `py_makes_call` in a later pass read it. An
internal step node with a template end in its place would not work: an end a map rule composed is
never read. `periplus validate python_basic` reports no problem. On a module with
`@router.get("/x")` above a function, the map holds `py_makes_call` from the module to the call
site, at the decorator's line, and the step edge from the function.
