# Declare node types, edge kinds and attributes

A rule may name only the node types, edge kinds and attributes that its rutter declares, or that a
rutter it depends on declares. Declare them in the rule file that uses them, under `node_types`,
`edge_kinds`, `attributes` and `edge_attributes`. The worked example under
[Why `cause` decides every walk](#why-cause-decides-every-walk) declares each key below.

## Node types

- `name` is the type. Prefix it with the stack, as `shop.`. Name a type of an add-on module for
  that module, as `shop_coupons.coupon`, so a later type of the main rutter cannot collide.
- `id_namespace` is the prefix of each node's id: `shop.order::1042`. An edge end that names one
  type mints its id in that type's namespace, not the kind's.
- `parent: <type>` puts the type below another. When two rules give one id two types, the type
  below wins, so a rule that types a class as a form refines the rule that found the class. Types
  on no one chain stop `periplus map` with exit 21.
- `internal: true` keeps the type's nodes out of the written map. Map rules still read them. Use
  it for a call site or a name hub that a map rule joins to the real target.
- `boundary: true` marks a type that stands for code outside the project, such as a framework's
  API. A rule writes `boundary: {into: {template, type}, kind}` on an edge end to reach it. A rule
  that emits such a node directly is refused.
- `own_name: {of: <type>, separator: <text>, type: <type>}`, on a type of outside names, keeps a
  missed name of the project's own apart from a library's: an end no rule finds takes the second
  type when its first part is the first part of a mapped node of the type `of`. `python_basic`
  uses it, so `shop.models.Cart.objects.filter` is `py.unread` and not `py.external`. Let each edge
  kind that allows the one type allow the other. The optional `along: [<edge kinds>]` lists the
  edges a thing takes over names along, as `inherits`: an end no rule finds moves to the node they
  lead to that holds the rest of its name, as `Child::m()` to `Base::m`. List them in the order the
  language looks.
- `place_in_id: {text: <pattern>, written: '{holder}|closure#{ordinal}', holder: [<edge kinds>]}`,
  on a type whose rules build the id from a line or a column, keeps the ids when code moves: the
  map writes the thing around it and a number in place of the part `text` matches. The rules join by
  the id with the place. Give it to every type with `{line}` or `{column}` in its id.
- An attribute that copies a value a file writes, not a name, takes `copies_value: true`, and the
  rutter lists `withheld_words: [key, password, secret, token]` at the top of a rules file. The
  engine then leaves the value out where the thing's name holds a word, and writes `…` for a quoted
  value right after such a name in any id. Never copy a value from a site's own settings.
- `description` is one line of at most 200 characters. `periplus legend` prints it.

## Edge kinds

- `kind` is one word with no dot, as `places`. One kind has one meaning in every rutter a project
  loads. Two rutters that give one kind different `from`, `to`, `cause`, `groups`, `realizes` or
  `description` stop the map with exit 19.
- `from` and `to` list the types each end may hold. An end of another type stops the map with
  exit 22. Give the types at one end one id namespace.
- `cause` says which end sets off the other. See the next section.
- `groups: true` says the `from` end belongs to the container at the `to` end, as a class belongs
  to its module. A printed `periplus slice` stops at the container, and `periplus members` lists
  what a container holds.
- `realizes: true` says the `from` end is a concrete form of the `to` end: a method that
  implements an interface method. `realizes: to` says the `to` end carries out the `from` end: a
  route's controller. A walk that reaches the declared end adds the concrete end at the same hop,
  and `periplus show` lists it under Realized by.
- `description` says what the edge means read from `from` to `to`, in one line.

## Why `cause` decides every walk

The walks `periplus neighbors`, `affected`, `depth`, `reach`, `slice`, `only` and `hubs` follow
edges by cause, not by the direction the edge is written in:

| `cause` | Meaning | Example |
|---|---|---|
| `from` | the `from` end sets off, uses or reads the `to` end | a function calls a function, or reads a setting |
| `to` | the `to` end sets off the `from` end, or takes what it holds from it | an entrance runs the handler listed for it |
| `both` | as `to`, and a change to the `to` end breaks the `from` end too | a method implements an interface method; a function writes a setting |
| `none` | neither sets off the other; the edge says what a thing is or where it belongs | a post belongs to a section |
| `touch` | the `from` end only points at the `to` end | a template links to a page |

Left out, `groups: true` means `none`, `realizes: true` means `both`, `realizes: to` means `from`, and
any other kind has no cause. A walk crosses a kind with no cause by the written direction, and
prints `undeclared kinds, walked by raw direction: <kind>`. That walk is wrong for every kind
whose `to` end is the one that acts. A walk never goes on through a `none` or a `touch` kind;
`--touch` shows the other end of a `touch` edge. So declare `cause` on every kind you add.

The example declares one kind of each sort:

<!-- example kinds: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - blog@0.1.0
```

<!-- example kinds: .periplus/packs/blog@0.1.0/pack.yaml -->
```yaml
pack: blog
version: 0.1.0
depends: []
folders:
  posts: ./posts
files:
  types:
    blog: {endings: [blog], reader: text}
```

<!-- example kinds: posts/site.blog -->
```text
section news
post launch in news
template card links launch
hook publish
handler notify on publish uses launch
layout base
view launch_view fills base
route /launch shows launch_view
```

<!-- example kinds: .periplus/packs/blog@0.1.0/rules/blog.yaml -->
```yaml
node_types:
- {name: blog.section, id_namespace: blog.section, description: a section that groups posts}
- {name: blog.post, id_namespace: blog.post, description: a post the site publishes}
- {name: blog.template, id_namespace: blog.template, description: a template that renders part of a page}
- {name: blog.hook, id_namespace: blog.hook, description: a named moment that runs its handlers}
- {name: blog.handler, id_namespace: blog.handler, description: a function a hook runs}
- {name: blog.layout, id_namespace: blog.layout, description: a page layout a view fills}
- {name: blog.view, id_namespace: blog.view, description: a view that renders a page}
- {name: blog.route, id_namespace: blog.route, description: a URL path the site answers}
edge_kinds:
- {kind: post_in_section, from: blog.post, to: blog.section, groups: true, description: the post belongs to that section}
- {kind: uses_post, from: blog.handler, to: blog.post, cause: from, description: the handler reads that post}
- {kind: implements_hook, from: blog.handler, to: blog.hook, cause: both, description: the hook runs the handler}
- {kind: links_to_post, from: blog.template, to: blog.post, cause: touch, description: the template links to that post}
- {kind: fills_layout, from: blog.view, to: blog.layout, realizes: true, description: the view is a concrete form of that layout}
- {kind: shown_by, from: blog.route, to: blog.view, realizes: to, description: the view answers the route}
rules:
- {rule: section, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^section (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.section}}], confidence: declared}
- {rule: post, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^post (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.post}}], confidence: declared}
- rule: post_in_section
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^post (?<name>\w+) in (?<section>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: post_in_section, from: this_node, to: {from: {capture: section}}}}]
  confidence: declared
- {rule: template, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^template (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.template}}], confidence: declared}
- rule: template_links
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^template (?<name>\w+) links (?<post>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: links_to_post, from: this_node, to: {from: {capture: post}}}}]
  confidence: declared
- {rule: hook, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^hook (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.hook}}], confidence: declared}
- {rule: handler, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^handler (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.handler}}], confidence: declared}
- rule: handler_on_hook
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^handler (?<name>\w+) on (?<hook>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: implements_hook, from: this_node, to: {from: {capture: hook}}}}]
  confidence: declared
- rule: handler_uses_post
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^handler (?<name>\w+) on \w+ uses (?<post>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: uses_post, from: this_node, to: {from: {capture: post}}}}]
  confidence: declared
- {rule: layout, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^layout (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.layout}}], confidence: declared}
- {rule: view, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^view (?<name>\w+)'}, id: {from: {capture: name}}, emits: [{node: {type: blog.view}}], confidence: declared}
- rule: view_fills
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^view (?<name>\w+) fills (?<layout>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: fills_layout, from: this_node, to: {from: {capture: layout}}}}]
  confidence: declared
- {rule: route, reads: file, in: [posts], match: {file: '*', filetype: blog, text: '(?m)^route (?<path>\S+)'}, id: {from: {capture: path}}, emits: [{node: {type: blog.route}}], confidence: declared}
- rule: route_shown_by
  reads: file
  in: [posts]
  match: {file: '*', filetype: blog, text: '(?m)^route (?<path>\S+) shows (?<view>\w+)'}
  id: {from: {capture: path}}
  emits: [{edge: {kind: shown_by, from: this_node, to: {from: {capture: view}}}}]
  confidence: declared
```

A rule emits nodes or edges, never both: `route` makes the node and `route_shown_by` the edge.

After `periplus map`, the walks read the causes:

- `periplus affected blog.post::launch` lists `notify`, which uses the post. It lists the template
  `card` only with `--touch`, and never the section, since `post_in_section` has cause `none`.
- `periplus neighbors blog.hook::publish` lists `notify`: the hook runs it, though the edge is
  written from the handler to the hook.
- `periplus path blog.route::/launch blog.layout::base` runs through the view, and
  `periplus show blog.layout::base` lists the view under Realized by.
- `periplus legend` ends each kind's line with `cause: <value>` and prints each description.

## Node attributes

A file rule may write an attribute no rutter declares. A map rule writes only a declared one.
This declaration is from the example in [Follow steps](map-rule-steps.md):

```yaml
attributes:
- {name: routed, on: [shop.function], description: No route names the function., mark: no route}
```

- `on` lists the types a rule may write it on. A type below one counts.
- `spreads: true` carries a container's value to its members through every `groups: true` kind.
  `spreads_along` adds other kinds, each with the end the value goes `to`.
- `mark` is a short text, 1 to 40 characters, that every navigation command prints in brackets
  beside such a node. `periplus find --mark <text>` lists those nodes.
- `type_conflict` and `resolution` are the engine's; a rutter cannot declare them.

## Edge attributes

An edge emit may carry `attributes`, as `attributes: {verb: {template: '{verb}'}}`. A map rule
writes only a declared one, under `edge_attributes`, whose `on` lists edge kinds:

```yaml
edge_attributes:
- {name: verb, on: [names_handler, handled_by], description: the HTTP verb the route answers}
```

The form of the value depends on the rule: `{template}` for text, map, declaration and reference
rules; `{from: {attribute_argument: <name>}}` for an attribute rule; `{from: {annotation_key:
<key>}}` for an annotation rule; `{from: {key: <key path>}}` for a data rule. A map rule reads a
value a file rule wrote with the `edge_attribute` step, as
[Follow steps](map-rule-steps.md#edge_attribute-and-place-edge) shows.

The check refuses, with exit 19, an attribute written where its declaration does not allow it,
and one name declared two ways.

## Units

A map with two or more units is written as a cover at `.periplus/map.json` and one sheet per unit
under `.periplus/map/`; with fewer, it is one file. `units`, a top-level key of any pack file,
lists the node types that mark where one part of the project ends:

```yaml
# drupal_basic module/module.yaml
units: [drupal.module]
```

- The folder of each location of each mapped node of a listed type, or of a type below it, is a
  unit folder. A file belongs to the nearest unit folder at or above it, so a submodule in its own
  folder is a unit of its own, with its own sheet. Files outside every unit are one sheet per
  folder, holding that folder's own files. There is no size limit. An edge lives in the sheet of
  the node it leaves.
- Units add no node or edge. The map's content is the same with or without them.
- A rutter may list a type it declares or one a rutter it depends on declares; a type listed twice
  counts once. Any other name stops `validate` and `map` with exit 19:
  `app/rules/units.yaml: units lists no.such, which neither app nor a rutter it depends on declares`.
- Bundled: `drupal.module`, `drupal.theme`, `wp.plugin`, `wp.theme`, `go.package`, `py.module`.

A project's own rutter that depends on `go_basic`, in a Go module that holds four packages:

```yaml
# .periplus/packs/app@0.0.1/pack.yaml
pack: app
version: 0.0.1
depends: [go_basic]
# .periplus/packs/app@0.0.1/rules/units.yaml
units: [go.package]
```

`periplus validate app` reports `Problems: none`. `periplus map` writes the cover and five sheets:
`map/@root.json` for the root package, `map/util.json`, `map/internal/deep.json`,
`map/api/v1.json`, and `map/@unlocated.json` for the nodes with no location. `go_basic@0.1.2`
lists `go.package` itself, so this rutter changes nothing there; it shows the form for a type a
dependency declares and does not list.
