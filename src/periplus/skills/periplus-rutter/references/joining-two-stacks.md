# Join two stacks through a shared node

Use this when a map holds two stacks that call each other, such as a front end and its back end,
a job queue and its workers, or a client and an API, and no walk crosses from one to the other.
[Joining two stacks](https://github.com/camoa/periplus/blob/v0.17.0/docs/joining-two-stacks.md)
holds the full worked example; the bundled `drupal_next` rutter is the real one.

## The pattern

1. **A third rutter owns the join.** It `depends` on both stacks' rutters. Neither stack's rutter
   names the other, so each stays usable alone. The project pins only the join rutter.
2. **One shared node type.** Declare it in the join rutter, as `shop_blog.endpoint`. Its id is
   the thing both sides write, reshaped to one form: a path with each parameter written `{}`.
   Say the form in the type's `description`.
3. **The serving side mints the node.** A rule on the back end's files emits the node, and a
   second rule emits `<endpoint> -> <back-end thing>`, such as the route.
4. **The calling side points at it.** A rule on the front end's files emits
   `<caller> -> <endpoint>`. Give the end `types: [<endpoint type>]` and `on_miss: unresolved`,
   so a call that no back-end rule minted shows as `unresolved`.
5. **Both sides normalize to one id.** Each side reshapes its own text with `values` and
   `normalize`: `:\w+` to `{}` on one side, `\{[^}]+\}` to `{}` on the other. For a value
   written inside a data file, the join rutter can read the file as text through a second file
   type on the same ending, such as `blog_text: {endings: [yaml], reader: text}`, and capture it.
   `drupal_next` reads routing files this way.
6. **Every joining kind runs from caller to server, with `cause: from`.** Then `path`,
   `affected`, `neighbors` and `slice` cross the join. A kind without `cause` is walked by raw
   direction, and each walk prints `undeclared kinds, walked by raw direction: <kind>`.
7. **Map rules only when a side cannot make the id from its own file**, such as a call by route
   name that the back end turns into a path. The file rule ends at a name node, and a map rule
   joins it to the endpoint.

## The joining rules

```yaml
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

The join rutter's `pack.yaml` holds `depends: [shop, blog]` and the file type
`blog_text: {endings: [yaml], reader: text}`. The folders `blog` and `pages` come from the two
stack rutters.

## Check the join

Run `periplus validate <join rutter>`, then `periplus map`, then:

- `periplus path <caller> <back-end code>` prints one chain through the endpoint. With the shop
  page `cart` that fetches `/posts/:slug`, and the blog route `post_show` at `/posts/{slug}` that
  runs `show_post`:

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

  No chain means the two sides made two ids. Compare them with `periplus find`.
- `periplus find --type <endpoint type>` lists every endpoint. An `unresolved` one under
  `not main` is a call no back-end rule serves. Read the call: a call outside the project, an old
  path, or a back-end form the serving rule misses.
- `periplus affected <back-end code> --depth all` lists every caller, across the join.

## In `drupal_next`

The shared type is `drupal_next.endpoint`, id `drupal<path>` with each parameter `{}`. Routing
files, read as text, mint it and give `endpoint_served_by` to `drupal.route`; REST resources give
`endpoint_served_by_rest_resource`. Front-end calls give `calls_endpoint` from a
`typescript.module` and `function_calls_endpoint` from a component, hook or function. All are
`cause: from`, and `drupal_basic`'s `handled_by` carries the walk from the route to the
controller method. Its calling ends set no `on_miss`, so a call with no route stays `referenced`.
