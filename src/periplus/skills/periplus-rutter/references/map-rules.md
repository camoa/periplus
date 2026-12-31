# Map rules

A file rule (`reads: file`) reads one file and cannot see another file. A map rule
(`reads: map`) reads the map the file rules made, so it joins things found in different files. It
takes no `in`. Its walk is a list of follow steps, in [Follow steps](map-rule-steps.md).

## Passes

The engine runs the map rules in passes until a pass adds nothing. Each pass reads the map as it
stood when the pass began, so a rule that reads an edge another map rule made fires one pass later.
The map report's Map rule passes lists each pass and the rules that added something in it.

Then come two special passes:

- A withhold rule runs once, before pass 1. See [Withhold rules](#withhold-rules).
- A rule that emits only attributes, and a rule that marks a place decided at run time, run in
  one last pass, after a pass adds nothing. Their `unless` chains see every edge the passes made.

After the last pass, the engine runs every map rule once more over the finished map, changing
nothing. A fact a rule made that it would not make there is listed under `read_early`, with the
rule whose fact changed the answer. Make that fact with a file rule, emit only an attribute when
the rule only marks a place, or restate the rule so it does not test the absence of a fact a map
rule makes.

## What a map rule reads

- It starts only from nodes a file rule found. A node that is only referenced, an edge end no
  rule found, is never a start.
- A `node` step reaches a node a map rule made only when a file rule found the same id; else the
  report lists the rule under `skipped`.
- It reads the edges file rules made and the edges map rules made between found nodes. An end a
  map rule composed is never read, so the passes end.

## What a map rule emits

- Edges. One end is `this_node` or `matched_node`, and `matched_node` needs `match.follow`. The
  other is either of them, or one template end filled from the captures, with `type` or `types`
  and `on_miss` as on any end. A template end of one type mints its id in that type's namespace.
  Two template ends are refused with exit 26: end the walk with a `node` step on the node a
  template would name, and use `matched_node`.
- Attributes: `{attribute: {name, template, target}}`, with `target: this_node` (the default) or
  `matched_node`. A map rule writes only a declared attribute, as
  [Declare node types, edge kinds and attributes](declare-types-and-kinds.md#node-attributes)
  says. An edge emit may carry declared edge attributes.
- One node, with an `id` template, only beside the run-time mark below.
- `withhold: matched_node` or `withhold: this_node`, alone.

What a fire makes sits at each location of the node it matched. A node written at five lines has
five; when the walk took an edge from or to that node which is written at two of them, the fire
sits at those two. A `place: edge` step places it at
the edge that step walked.

When a walk reaches two nodes and each gives an attribute a value, do not pick one. The map stores
both under `differs`, each with its file and line, and the report lists the node under Attributes
that differ between files.

## Join an internal node to its real target

Most gaps close with two rules. A file rule writes an internal node (a type with
`internal: true`) where the code names a thing: a call site, a hub for a name, or a name guessed
from how it is written. A map rule joins that node to the real target, only when the map holds
it. A target the map lacks leaves a mark: an end with `on_miss: unresolved`, or a referenced node.
Never invent a target, and never drop the call. `ask_finds_method` in
[Follow steps](map-rule-steps.md#the-worked-example) is this pattern.

Bundled rule files to copy from: `role/role_call.yaml` of `drupal_basic`, a role-name hub joined to
the role's configuration; `member/member_call.yaml` of `js_basic`, a member call joined to the
member function its script declares; and `edges/var_type_as_written.yaml` of `php_basic`, a name
kept as written and as resolved, joined to whichever the map holds. Read them through
`periplus status`, which prints the pack folders.

## Say where an expected edge was not found

When every node of a type should have an edge, a reader must see where none was found. Write a map
rule that emits only a declared attribute with a `mark`, with `unless: [[{edge: <the kind>}]]` or
`unless: [[{incoming_edge: <the kind>}]]`. It runs in the last pass, so an edge any pass made keeps
the mark off. Emit the attribute alone: beside an edge, the rule runs in the passes and marks too
much. `function_not_routed` in [Follow steps](map-rule-steps.md#the-worked-example) is this rule;
`periplus find --mark 'no route'` lists the functions it marked.

## Mark a place decided at run time

When a join shows that the code itself names no target, a map rule emits one node with
`attribute: {name: resolution, template: runtime}` beside it. The node's state is
`unknown_boundary`. Such a rule runs in the last pass, and a mark is never taken back, so mark
only what no later join could resolve. For a target a rule could find but the map lacks, use an
end with `on_miss: unresolved` instead. `resolution` written on `this_node` or `matched_node`, with
no node of the rule's own, leaves the rule not executed.

## Withhold rules

A name convention can read a thing that other code shows is something else, and a file rule
cannot see that other code. A withhold rule takes such a node back. Its one emit is
`withhold: matched_node` or `withhold: this_node`. It runs once, before pass 1, over the map the
file rules made. At each location of the node it matched, it takes out every record of the named
node, and every file edge there with that node at an end. A record of the same node at another
location stays.

Here a function named `on_<hook>` implements that hook by convention, unless the file registers
it some other way:

<!-- example withhold: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - blog@0.1.0
```

<!-- example withhold: .periplus/packs/blog@0.1.0/pack.yaml -->
```yaml
pack: blog
version: 0.1.0
depends: []
folders:
  plugins: ./plugins
files:
  types:
    blog: {endings: [blog], reader: text}
```

<!-- example withhold: plugins/events.blog -->
```text
fn on_save
fn on_load
register on_load
```

<!-- example withhold: .periplus/packs/blog@0.1.0/rules/hooks.yaml -->
```yaml
node_types:
- {name: blog.fn, id_namespace: blog.fn}
- {name: blog.hook, id_namespace: blog.hook}
- {name: blog.registered, id_namespace: blog.registered, internal: true}
edge_kinds:
- {kind: implements, from: blog.fn, to: blog.hook, cause: to, description: 'the hook runs the function, found by its name'}
- {kind: runs, from: blog.hook, to: blog.fn, cause: from, description: the hook runs the function}
rules:
- {rule: fn, reads: file, in: [plugins], match: {file: '*', filetype: blog, text: '(?m)^fn (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.fn}}], confidence: declared}
- rule: fn_implements_by_name
  reads: file
  in: [plugins]
  match: {file: '*', filetype: blog, text: '(?m)^fn (?<name>on_(?<hook>\w+))'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: implements, from: this_node, to: {from: {capture: hook}}}}]
  confidence: inferred
- {rule: registered, reads: file, in: [plugins], match: {file: '*', filetype: blog, text: '(?m)^register (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.registered}}], confidence: declared}
- rule: registered_is_no_hook
  reads: map
  match:
    node_type: blog.fn
    where: [{id_matches: '^blog\.fn::(?<name>\w+)$'}]
    follow:
    - node: 'blog.registered::{name}'
    - node: 'blog.fn::{name}'
    - edge: implements
  emits: [{withhold: matched_node}]
  confidence: inferred
- rule: hook_runs_fn
  reads: map
  match:
    node_type: blog.fn
    where: [{id_matches: '^blog\.fn::on_(?<hook>\w+)$'}]
    follow: [{node: 'blog.hook::{hook}'}]
  emits: [{edge: {kind: runs, from: matched_node, to: this_node}}]
  confidence: inferred
  yields_to: [blog/registered_is_no_hook]
```

`periplus validate blog` reports no problem. The map holds `implements` and `runs` between
`blog.fn::on_save` and `blog.hook::save`. `on_load` keeps its node and loses its `implements` edge,
and `blog.hook::load` is gone, since no other record of it was left.

### `yields_to`

A map rule that fires zero times while a `node` or `prefixes` step named a node a withhold rule
took out is listed under `withheld_walks`: its author may not have expected the loss. When the
loss is meant, name the withhold rule in `yields_to: [<pack>/<rule>]`. With `fn on_save` removed
from the file above, `hook_runs_fn` fires zero times. Without its `yields_to`, the report reads:

```text
Rules that fired zero times and walked to nodes a withhold rule took out:
  blog hook_runs_fn: 1 walk named such a node, as blog.hook::load, which blog/registered_is_no_hook took out
```

With it, the section reads `none`. The map is the same both ways. A name in `yields_to` must be a
withhold rule of the rule's own pack or of one it depends on, or the rule is not executed.

### What a withhold rule cannot do

- Emit anything else, or use `matched_node` without `follow`.
- Hold a `place` step.
- Follow an `edge` or `incoming_edge` of a kind only map rules make: it runs before them, so the
  step never reaches an edge. `periplus validate` names such a rule and the map rules that make
  the kind. Follow an edge a file rule makes.
- See what another withhold rule took out. No pass reads what was taken out.

A file rule cannot withhold. An `unless` chain that names a node a withhold rule took out does not
hold, so the rule fires there as if the node were never found.
