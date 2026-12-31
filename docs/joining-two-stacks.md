# Joining two stacks

Many projects hold two stacks that talk to each other: a front end and the back end it calls, a
job queue and its workers, a client and an API. Each stack has its own rutter, and each rutter
maps its own side. This page shows how a third rutter joins the two sides, so that one map
follows a request from one stack into the other.

The bundled `drupal_next` rutter joins a Next.js front end to a Drupal back end this way. The
example below joins two small made-up stacks with the same pattern, so you can copy it to any pair.

## The pattern

**One shared node in the middle.** The join rutter declares one node type that both sides name,
such as an endpoint: one path the back end serves. The back-end side makes the node and links it
to the code that serves it. The front-end side links each call to the node. Neither side needs to
know the other's files.

A direct edge from a front-end call to a back-end route would need one rule that reads both
stacks at once. The shared node lets each rule read only its own files. It also shows what a
direct edge cannot:

- A call that no back-end route serves still ends at a node, and that node stays `unresolved`.
- A route that no front-end code calls has a node with no incoming call.
- Many callers and many routes meet at one node, so a walk finds all of them.

**One id on both sides.** The two stacks write the same path in different ways. The front end
writes `/posts/:slug` or `` `/api/items/${id}` ``, and the back end writes `/posts/{slug}`. Each
side reshapes its own text to one form with `normalize`, so both make the same id. In the example,
every parameter becomes `{}`, so both sides give `/posts/{}`. Choose a form that loses nothing a
walk needs, and write it in the node type's `description`.

**`cause: from` on every joining kind.** Point each joining edge kind from the caller toward the
code that serves the call, and declare `cause: from`. Then `periplus path`, `affected`,
`neighbors` and `slice` walk across the join like any other link. A kind with no `cause` is walked
by its raw direction, and each walk says so:

```
undeclared kinds, walked by raw direction: endpoint_served_by
```

So the endpoint's edge runs from the endpoint to the route that serves it, not the other way.
`realizes` is optional, as [Writing a rutter](rutter-author-guide.md#adding-a-reference-type)
says. `drupal_next` declares only `cause`.

**A third rutter owns the join.** Put the shared type, the joining kinds and their rules in a
rutter that depends on both stacks' rutters. Each stack's rutter then stays usable alone, in a
project that has only that stack. A project pins the join rutter, and both stacks' rutters load
with it.

**File rules first, map rules when a side cannot make the id.** When each side writes the path
in its own file, a file rule on each side is enough, as in the example. When one side names the
target another way, such as a route name that the back end turns into a path, the front-end
rule ends at a node for that name. A [map rule](rutter-author-guide-map-rules.md) then joins
that node to the endpoint through the finished map.

## A worked example: a shop front end and a blog back end

The shop front end keeps pages in `.page` text files, and each `fetch` line calls the back end.
The blog back end keeps its routes and handlers in YAML. The project:

```
.periplus/settings.yml
.periplus/packs/shop@0.1.0/pack.yaml
.periplus/packs/shop@0.1.0/pages.yaml
.periplus/packs/blog@0.1.0/pack.yaml
.periplus/packs/blog@0.1.0/routes.yaml
.periplus/packs/shop_blog@0.1.0/pack.yaml
.periplus/packs/shop_blog@0.1.0/endpoint.yaml
shop/cart.page
blog/routes.yaml
blog/handlers.yaml
```

The code:

```text shop/cart.page
title Cart
fetch /posts/:slug
fetch /posts
fetch /coupons
```

```yaml blog/routes.yaml
routes:
  post_show:
    path: /posts/{slug}
    handler: show_post
  post_list:
    path: /posts
    handler: list_posts
```

```yaml blog/handlers.yaml
handlers:
  show_post: {file: posts.py}
  list_posts: {file: posts.py}
```

### The shop rutter

It maps each page, and knows nothing of the blog.

```yaml .periplus/packs/shop@0.1.0/pack.yaml
pack: shop
version: 0.1.0
depends: []
folders:
  pages: ./shop/**
files:
  types:
    page: {endings: [page], reader: text}
```

```yaml .periplus/packs/shop@0.1.0/pages.yaml
node_types:
- {name: shop.page, id_namespace: shop.page, description: "a page of the shop front end, one .page file"}
rules:
- rule: page
  reads: file
  in: [pages]
  match: {file: '**', filetype: page}
  id: {template: '{file_stem}'}
  emits: [{node: {type: shop.page}}]
  confidence: declared
```

### The blog rutter

It maps each route and the handler it runs, and knows nothing of the shop.

```yaml .periplus/packs/blog@0.1.0/pack.yaml
pack: blog
version: 0.1.0
depends: []
folders:
  blog: ./blog/**
files:
  types:
    blog_yaml: {endings: [yaml], reader: data, format: yaml}
```

```yaml .periplus/packs/blog@0.1.0/routes.yaml
node_types:
- {name: blog.route, id_namespace: blog.route, description: "a route of the blog back end, from routes.yaml"}
- {name: blog.handler, id_namespace: blog.handler, description: "a handler of the blog back end, from handlers.yaml"}
edge_kinds:
- {kind: route_runs, from: blog.route, to: blog.handler, cause: from, description: "the route runs that handler"}
rules:
- rule: route
  reads: file
  in: [blog]
  match: {file: routes, filetype: blog_yaml, each: 'routes.*'}
  id: {template: '{key}'}
  emits: [{node: {type: blog.route}}]
  confidence: declared
- rule: route_runs
  reads: file
  in: [blog]
  match: {file: routes, filetype: blog_yaml, each: 'routes.*'}
  id: {template: '{key}'}
  emits:
  - edge: {kind: route_runs, from: this_node, to: {from: [{key: handler}], template: '{handler}'}}
  confidence: declared
- rule: handler
  reads: file
  in: [blog]
  match: {file: handlers, filetype: blog_yaml, each: 'handlers.*'}
  id: {template: '{key}'}
  emits: [{node: {type: blog.handler}}]
  confidence: declared
```

### The join rutter

`shop_blog` depends on both. It declares the endpoint, the two joining kinds, and three rules.
It reads the blog's YAML as text too, through its own file type `blog_text`, so that a text rule
captures each route's path and reshapes it with `normalize`. `drupal_next` reads Drupal's routing
files as text the same way.

```yaml .periplus/packs/shop_blog@0.1.0/pack.yaml
pack: shop_blog
version: 0.1.0
depends: [shop, blog]
files:
  types:
    blog_text: {endings: [yaml], reader: text}
```

```yaml .periplus/packs/shop_blog@0.1.0/endpoint.yaml
node_types:
- {name: shop_blog.endpoint, id_namespace: shop_blog.endpoint, description: "one path the blog back end serves, each parameter written {}"}
edge_kinds:
- {kind: page_calls_endpoint, from: shop.page, to: shop_blog.endpoint, cause: from, description: "the shop page fetches that blog path"}
- {kind: endpoint_served_by, from: shop_blog.endpoint, to: blog.route, cause: from, description: "the blog path is served by that route"}
rules:
- rule: endpoint_from_route
  reads: file
  in: [blog]
  match: {file: routes, filetype: blog_text, text: '(?m)^  (?<route>\w+):\n    path: (?<path>/\S*)'}
  values:
    target: {template: '{path}', normalize: [{replace: '\{[^}]+\}', with: '{}'}]}
  id: {template: '{target}'}
  line: {capture: path}
  emits: [{node: {type: shop_blog.endpoint}}]
  confidence: declared
- rule: endpoint_served_by_route
  reads: file
  in: [blog]
  match: {file: routes, filetype: blog_text, text: '(?m)^  (?<route>\w+):\n    path: (?<path>/\S*)'}
  values:
    target: {template: '{path}', normalize: [{replace: '\{[^}]+\}', with: '{}'}]}
  id: {template: '{route}'}
  line: {capture: path}
  emits: [{edge: {kind: endpoint_served_by, from: {template: '{target}'}, to: this_node}}]
  confidence: declared
- rule: page_calls_endpoint
  reads: file
  in: [pages]
  match: {file: '**', filetype: page, text: '(?m)^fetch (?<path>/\S*)'}
  values:
    target: {template: '{path}', normalize: [{replace: ':\w+', with: '{}'}]}
  id: {template: '{file_stem}'}
  line: {capture: path}
  emits: [{edge: {kind: page_calls_endpoint, from: this_node, to: {template: '{target}', types: [shop_blog.endpoint], on_miss: unresolved}}}]
  confidence: inferred
```

- `endpoint_from_route` makes one endpoint per route path. The back end mints the node, because
  only the back end knows that the path is served.
- `endpoint_served_by_route` links the endpoint to its route. Its id is the route, so the edge
  starts at the template `{target}` and ends at `this_node`.
- `page_calls_endpoint` links each `fetch` line to the endpoint. `on_miss: unresolved` marks an
  endpoint that no route mints, so a call with no server shows. Without it, such a node stays
  `referenced`, as in `drupal_next`.
- Both sides use `line: {capture: path}`, so each edge cites the line that holds the path.

The settings pin only the join rutter:

```yaml .periplus/settings.yml
periplus_version: 0
packs:
  - shop_blog@0.1.0
```

### Run it

`periplus validate shop`, `periplus validate blog` and `periplus validate shop_blog` each report
`Problems: none`, and `periplus map` exits 0. Then ask the map how the cart page reaches the
`show_post` handler:

```
$ periplus path cart show_post
periplus path shop.page::cart blog.handler::show_post
1 shortest chain by which the first depends on the last: each thing calls, uses or reads the next, or (<--) is changed by it
  chain 1:
    shop.page::cart --page_calls_endpoint--> shop_blog.endpoint::/posts/{}  shop/cart.page:2
      | fetch /posts/:slug
    shop_blog.endpoint::/posts/{} --endpoint_served_by--> blog.route::post_show  blog/routes.yaml:3
      | path: /posts/{slug}
    blog.route::post_show --route_runs--> blog.handler::show_post  blog/routes.yaml:4
      | handler: show_post
```

The walk back from the handler finds every page that reaches it:

```
$ periplus affected show_post --depth all
periplus affected blog.handler::show_post
set off by:   3 hops, 3 things
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A; :N is line N of the file of the row above
show_post  blog.handler  mapped  start  blog/handlers.yaml:2
  post_show  blog.route  mapped  route_runs (rev)  blog/routes.yaml:4
    /posts/{}  shop_blog.endpoint  mapped  endpoint_served_by (rev)  :3
      cart  shop.page  mapped  page_calls_endpoint (rev)  shop/cart.page:2
```

## Check the join

- **The chain is whole.** `periplus path` from a front-end thing to the back-end code it should
  reach prints one chain through the endpoint. No chain means one side made another id: compare
  the two ids with `periplus find`.
- **Calls with no server.** `periplus find --type` on the endpoint type lists each endpoint. One
  that no route minted is listed under `not main`, as `unresolved`, or as `referenced` without
  `on_miss`:

  ```
  $ periplus find --type shop_blog.endpoint
  periplus find: 3 things (2 main, 1 not mapped or with no location), 0 matching edges
  main by type: shop_blog.endpoint 2
  not main by type: shop_blog.endpoint 1

  shop_blog.endpoint::/posts  shop_blog.endpoint  mapped  blog/routes.yaml:6
        | path: /posts
  shop_blog.endpoint::/posts/{}  shop_blog.endpoint  mapped  blog/routes.yaml:3
        | path: /posts/{slug}
  not main:
  shop_blog.endpoint::/coupons  shop_blog.endpoint  unresolved  no location
  ```

  `/coupons` is a call the blog does not serve: a call to another service, an old path, or a
  route the blog rutter does not map yet. The map's `counts.nodes_by_state` counts these nodes.
- **The words are clear.** `periplus legend` prints each joining kind with its `cause` and
  description, as a map user reads it.

## The bundled join: `drupal_next`

`drupal_next` follows the same pattern with the names below. It depends on `drupal_basic`,
`php_basic`, `typescript`, `react` and `nextjs`.

| In the example | In `drupal_next` |
|---|---|
| `shop_blog.endpoint`, id `/posts/{}` | `drupal_next.endpoint`, id `drupal/api/items/{}`: `drupal` and the path, each parameter `{}` |
| `endpoint_from_route` on `routes.yaml` | `endpoint_from_routing` on each `*.routing.yml`, read as text |
| `endpoint_served_by` to `blog.route` | `endpoint_served_by` to `drupal.route`, and `endpoint_served_by_rest_resource` to a REST resource plugin |
| `page_calls_endpoint` from a page | `calls_endpoint` from a `typescript.module`, and `function_calls_endpoint` from a `react.component` or `typescript.function` |
| `route_runs` to a handler | `drupal_basic`'s `handled_by`, from a route to its controller method |

Every kind on that chain is `cause: from`, so one walk runs from a React component to a Drupal
controller method. In a project with a route `/api/items/{item_id}`, a client
`const drupal = new NextDrupal(url)` from `next-drupal`, and a component that calls
`` drupal.fetch(`/api/items/${id}`) ``:

```
$ periplus path typescript.callable::front/app/cart/ItemCard:ItemCard ItemController::show
periplus path typescript.callable::front/app/cart/ItemCard:ItemCard php.method::Drupal\shopapi\Controller\ItemController::show
1 shortest chain by which the first depends on the last: each thing calls, uses or reads the next, or (<--) is changed by it
  chain 1:
    typescript.callable::front/app/cart/ItemCard:ItemCard --function_calls_endpoint--> drupal_next.endpoint::drupal/api/items/{}  front/app/cart/ItemCard.tsx:4
      | const item = drupal.fetch(`/api/items/${id}`);
    drupal_next.endpoint::drupal/api/items/{} --endpoint_served_by--> drupal.route::shopapi.item  web/modules/custom/shopapi/shopapi.routing.yml:2
      | path: '/api/items/{item_id}'
    drupal.route::shopapi.item --handled_by--> php.method::Drupal\shopapi\Controller\ItemController::show  web/modules/custom/shopapi/shopapi.routing.yml:4
      | _controller: '\Drupal\shopapi\Controller\ItemController::show'
```

The component's short name `ItemCard` also names its module, so the full id is given.
`drupal_next` needs `typescript_alias_root` under `values`, as
[Bundled rutters](rutters.md#which-rutters-load-together) says.

### Which call shapes `drupal_next` joins

A call joins when its path is written in the call, in one of these forms:

- `drupal.fetch('/path')`, where `drupal` is a next-drupal client: a `const` at the top of a module
  given `new NextDrupal(...)`, `NextDrupalPages`, `NextDrupalBase` or `DrupalClient`, in the same
  module or imported from it. Its name does not matter.
- `` fetch(`${base}/path`) ``, where the same file assigns `base` from
  `process.env.NEXT_PUBLIC_DRUPAL_BASE_URL`.
- `` fetch(`${process.env.NEXT_PUBLIC_DRUPAL_BASE_URL}/path`) ``.
- `translatePath` and `getResourceByPath` on such a client, and `enableDraftMode` imported from
  `next-drupal/draft`, to the paths the next-drupal library calls.

A `${id}` in the path is written `{}`, as Drupal writes `{id}`. `await` before the call changes
nothing. The module's `calls_endpoint` edge holds for a call anywhere in the file. For the first
three forms, the `function_calls_endpoint` edge starts at the function, component or hook around
the call:

- A call in the body, or in an arrow with no name inside it, as `useEffect(() => ...)`,
  `.then(() => ...)` or `onClick={() => ...}`, starts at that function.
- A call in a named function declared inside it, as `const load = async () => ...`, starts at
  `load`. `periplus path` still walks from the outer function when it calls `load()`, or hands it
  over as `onClick={load}`, `then(load)`, `useEffect(load)` or `emitter.on('x', load)`, through
  `function_calls_function`. A name after `if(` or `typeof(`, an argument of `console.log`, and
  `const cfg={load}` hand nothing over. The outer function does not reach `load` this way when it
  also names `load` as a parameter or as a `const`, `let` or `var` that is not a function, as
  `items.map((load) => ...)`: the text gives no scope, so the edge stops for the whole function.
  A hand-over as the third argument or later, or as the second after an argument that is not a
  string or a plain name, makes no edge.

For the first two forms, the module also gets a `calls_endpoint_method` edge to the method it
calls, `<endpoint>|<METHOD>`, read from `method:` in the options and GET when none is written. A
route that lists `methods:` makes one method node for each method it lists, so a call with a method
the route does not list stays `referenced`: the server refuses that call. A route with no
`methods:` line at its own indent, or with `methods: []`, accepts every method. A `methods:` key
nested deeper, as under `options:`, is not the route's. Each method a call uses then gets its node at the route's
`path:` line, served by the route, and the route's `endpoint_served_by` edge holds `methods: any`.

These make no edge to an endpoint: a base variable assigned in another file, a client that
arrives as a parameter, that a function returns or that a property holds, a path held in a variable, a path added with `+`, and a function that a hook only returns, as
`return { load }`.

A plain `fetch('/api/items')` goes to the Next.js server, not to Drupal, so `drupal_next` does not
join it to a Drupal route. `nextjs` joins it to the route handler of that path. When no route file
serves the path, the handler node is `referenced`: the map knows the call, not what serves it.
A `next.config` rewrite that sends the path on to Drupal is not read.
