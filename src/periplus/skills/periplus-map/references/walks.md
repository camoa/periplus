# Steer a walk

`neighbors` lists what a thing sets off, `affected` what sets it off, `reach` both, after a
`depth` line. They walk by cause: only kinds whose cause is `from` or `to`. `periplus legend`
prints each kind's cause. The replies below come from a small project with a Drupal back end and
a Next.js front end. Rows are cut only where a line says so.

## How far: `--depth`

When: you need more than the first hop. `neighbors` and `affected` walk 1 hop by default and
count the rest; `--depth all` walks to the end.

```
$ periplus neighbors OrderController::one --depth all --kind calls
periplus neighbors php.method::Drupal\shop\Controller\OrderController::one
sets off:     2 hops, 5 things
how to read a row: B with KIND, indented under A, says A KIND B; :N is line N of the file of the row above
one  php.method  mapped  start  web/modules/custom/shop/src/Controller/OrderController.php:19
  service  php.method  unresolved  calls  :21
  InvoiceMailer::send  php.method  mapped  calls  :21
    InvoiceMailer::format  php.method  mapped  calls  web/modules/custom/shop/src/Service/InvoiceMailer.php:8
  OrderRepository::load  php.method  mapped  calls  web/modules/custom/shop/src/Controller/OrderController.php:20
    OrderRepository::all  php.method  mapped  calls  web/modules/custom/shop/src/Service/OrderRepository.php:12
```

Without `--depth`, a reply that holds more hops starts with a line such as
`showing the 1 thing within 1 hop (--depth N goes further), of 4 within 3 hops` and the command
that shows all. A row hangs under the thing it was reached from: `calls` says that thing calls this
one, and `calls (rev)` says this one calls that thing. The line `how to read a row` repeats this.
`+2 more name a link shown above again` counts calls the map also holds as the code writes them;
they add no new target.

A reply of `0 things` says the map holds no link that way, and not that the code holds none. A
line `one may be missing` counts the places that write the thing's short name where no rule could
tell what it belongs to, as `page.get_tags` in a template, with the command that lists them: read
those before you say nothing uses it. It comes with a walk that reached things too. A line `not shown:` counts what the defaults left out, with the flag
that shows it: say so, or run it, before you call a list complete.

A line `the name appears in N files the map did not read:` names files, such as excluded tests, that
hold the thing's name. It is no link: open them before you say what a change breaks. A row that ends
`[its users reach the one above through it]` is the interface method, or the parent's method, the
thing implements: callers below it may run the thing through that type.

## Only some links: `--kind`

When: the question is about one kind of link, such as only calls, or only the route that
handles a method. Repeat `--kind` for several kinds. `neighbors`, `affected` and `slice` take it.
A kind whose cause is `none` or `touch`, such as `contains`, walks nothing:
`periplus show ID` lists those links, and `--raw` follows them from one id.

```
$ periplus affected OrderController::list --depth all --kind handled_by
periplus affected php.method::Drupal\shop\Controller\OrderController::list
set off by:   1 hop, 1 thing
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A
list  php.method  mapped  start  web/modules/custom/shop/src/Controller/OrderController.php:15
  shop.orders  drupal.route  mapped  handled_by (rev)  web/modules/custom/shop/shop.routing.yml:4
```

## What a thing only points at: `--touch`

When: you want the links no walk follows, such as a permission a route requires or a role a
check names. Their cause is `touch`. `--touch` adds them one hop out, marked `[touch]`. The walk
commands and `slice` take it.

```
$ periplus neighbors shop.orders --touch
showing the 1 thing within 1 hop (--depth N goes further), of 4 within 3 hops; all: periplus neighbors drupal.route::shop.orders --depth all --limit 0 --touch
periplus neighbors drupal.route::shop.orders
sets off:   1 thing within 1 hop; to the end 4 things within 3 hops
how to read a row: B with KIND, indented under A, says A KIND B; :N is line N of the file of the row above
shop.orders  drupal.route  mapped  start  web/modules/custom/shop/shop.routing.yml:1
  list  php.method  mapped  handled_by  :4
  view orders  drupal.permission  mapped  requires_permission  :7  [touch]
```

## One direction: `--direction`

When: you want only what a thing sets off (`off`) or only what sets it off (`by`). `reach`,
`slice` and `hubs` take it; `neighbors` is `off` and `affected` is `by`.

## Hubs: `--hub N` and `--through ID`

A thing with more than 40 links to follow is a hub: the walk lists it and stops there.
`--through ID` walks on from one hub; repeat it for several. `--hub 0` walks every hub. Use them
only when the hub belongs to the topic. find-a-feature.md beside this file shows `periplus hubs`.

## Full ids: `--full`

When: you will paste the rows into another tool, or two short names look alike. Every row then
prints the full id.

```
$ periplus neighbors OrderController::list --depth all --full
periplus neighbors php.method::Drupal\shop\Controller\OrderController::list
sets off:     2 hops, 3 things
how to read a row: B with KIND, indented under A, says A KIND B
php.method::Drupal\shop\Controller\OrderController::list  php.method  mapped  start  web/modules/custom/shop/src/Controller/OrderController.php:15
  php.method::Drupal\shop\Service\OrderRepository::all  php.method  mapped  calls  web/modules/custom/shop/src/Controller/OrderController.php:16
```

Rows cut. To pass ids to another periplus command, use `--ids` instead.

## Every edge by its direction: `--raw`

When: you want every link into or out of one thing, structure included, each with its source
line. It takes one id. On a map built before 0.9, which has no causes, the walks give this reply
by themselves. Usually `periplus show` is the better tool for one thing.

```
$ periplus affected OrderRepository::all --raw
periplus affected php.method::Drupal\shop\Service\OrderRepository::all
6 items
  1  php.method::Drupal\shop\Service\OrderRepository::load  php.method  mapped  via calls to php.method::Drupal\shop\Service\OrderRepository::all  web/modules/custom/shop/src/Service/OrderRepository.php:12
      | return $this->all()[$id] ?? NULL;
  1  php.type::Drupal\shop\Service\OrderRepository  php.class  mapped  via contains to php.method::Drupal\shop\Service\OrderRepository::all  web/modules/custom/shop/src/Service/OrderRepository.php:7
      | public function all() {
```

Rows cut. A row `in supporting code:` heads the tests that reach it.

## What only these ids set off: `periplus only`

When: you ask what would go unused if a thing were removed. It walks off from the ids and keeps
what nothing outside them also sets off. It is not a feature's set: a shared thing in the ids
brings in all it sets off.

```
$ periplus only OrderController::one
periplus only php.method::Drupal\shop\Controller\OrderController::one
sets off:     2 hops, 9 things
only through the starts: 6 of 9
:N is line N of the file of the row above
  invoice_mailer  drupal.service  mapped  hop 1  web/modules/custom/shop/shop.services.yml:4
  service  php.method  unresolved  hop 1  no location
  InvoiceMailer::send  php.method  mapped  hop 1  web/modules/custom/shop/src/Service/InvoiceMailer.php:7
  OrderRepository::load  php.method  mapped  hop 1  web/modules/custom/shop/src/Service/OrderRepository.php:11
  InvoiceMailer::format  php.method  mapped  hop 2  web/modules/custom/shop/src/Service/InvoiceMailer.php:11
  InvoiceMailer  php.class  mapped  hop 2  :5
```

`OrderRepository::all` is not listed: the other controller method calls it too. `reach` marks the
same things `[only]`.

## Across stacks: `path`, `affected`

An edge kind's cause lets a walk cross from one stack to another. Where a rutter joins two
stacks, as `drupal_next` joins a Next.js front end to Drupal, every kind on the chain has cause
`from`. So `path` runs from a front-end call to the back-end route and its controller:

```
$ periplus path typescript.callable::frontend/components/OrderList:OrderList OrderController::list
periplus path typescript.callable::frontend/components/OrderList:OrderList php.method::Drupal\shop\Controller\OrderController::list
1 shortest chain by which the first depends on the last: each thing calls, uses or reads the next, or (<--) is changed by it
  chain 1:
    typescript.callable::frontend/components/OrderList:OrderList --function_calls_endpoint--> drupal_next.endpoint::drupal/api/orders  frontend/components/OrderList.tsx:2
      | return drupal.fetch('/api/orders');
    drupal_next.endpoint::drupal/api/orders --endpoint_served_by [methods: any]--> drupal.route::shop.orders  web/modules/custom/shop/shop.routing.yml:2
      | path: '/api/orders'
    drupal.route::shop.orders --handled_by--> php.method::Drupal\shop\Controller\OrderController::list  web/modules/custom/shop/shop.routing.yml:4
      | _controller: '\Drupal\shop\Controller\OrderController::list'
```

The other way, `periplus affected OrderController::list --depth all` lists the front-end
component and module that call the endpoint. `periplus legend --kind function_calls_endpoint`
says what a joining kind means.

## When `path` says no path

`path` first looks for a chain by which the first thing depends on the last, then for one of any
links. A reply that says `not a chain of calls` found only the second: do not report it as one
thing calling another. With neither, the reply ends with a hint. An id that holds a
space or a shell character is quoted, so each command pastes into a shell as it is:

```
$ periplus path drupal.route::shop.items typescript.callable::frontend/src/components/ItemList:ItemList
periplus path drupal.route::shop.items typescript.callable::frontend/src/components/ItemList:ItemList
no path
hint: edges are followed only in their own direction; run periplus path typescript.callable::frontend/src/components/ItemList:ItemList drupal.route::shop.items for the reverse, and periplus show drupal.route::shop.items typescript.callable::frontend/src/components/ItemList:ItemList for every edge each end has
```

Work through it in this order:

1. Run the reverse the hint names. Here it finds the chain: the component calls the endpoint,
   and the endpoint is served by the route. The question was asked from the wrong end.
2. When the reverse finds nothing too, run the `show` the hint names. An end with no edge in the
   direction you walk is where the map stops.
3. Walk from the first end with `periplus neighbors ID --depth all`, and to the second with
   `periplus affected ID --depth all`. The last thing each walk reaches is where the chain breaks.
   `show` it, and open its file and line.
4. When the code there links on and the map does not, it is a map gap: say so, and the
   periplus-gaps skill records it. A call through an untyped property, as
   `$this->loader->loadAll()`, leaves a call site and no `calls` edge.
