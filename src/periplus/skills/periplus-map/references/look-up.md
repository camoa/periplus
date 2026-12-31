# Learn the words, find and inspect one thing

The replies below come from a small project with a Drupal back end and a Next.js front end. Rows
are cut only where a line says so. A `warning: resolved ...` line on standard error says which id
a short name named.

## Learn the map's words first: `periplus legend`

When: before the first question on a map you do not know. It lists the edge kinds, most edges
first, each with its ends, its cause and what it means, then the node types. A kind it lists is a
fact the map holds; use its name with `--kind`.

```
$ periplus legend
periplus legend

Edge kinds, most edges first:
  contains  8  php.class -> php.method  cause: none
      the file, type, function or YAML entry holds that declaration or nested YAML entry directly inside it
  calls  7  php.method -> php.method  cause: from
      the function or method calls that function or method; a call on an object may be inferred from declared types
```

Rows cut. The text stops near 3 KB and ends with `27 left out, ...`; `--all` prints every kind and
type. `--kind K` or `--type T` prints one in full:

```
$ periplus legend --type drupal.module
periplus legend

Node types, most nodes first:
  drupal.module  1  parent: none
      A Drupal module, named by its info.yml file whose type is module
      out: none
      in: class_in_module 4, route_in_module 2, service_in_module 2, permission_in_module 1
```

`periplus types` gives the counts alone.

## Find options

`periplus find WORDS` counts the matches, then lists the main things, then the edges. A name of
several words is found in each spelling: `order_mailer`, `order-mailer` and `OrderMailer` find
the same things. A word is never matched by likeness, so try other words yourself.

- `--parts`: when the thing you want is a part, such as a parameter or a call site, or is in
  supporting code, or not mapped. The default list leaves those out and counts them in a
  `not main, not listed` line.
- `--no-source`: when your words are common in code, so edges match by their source line only.
  Edges then match by their kind's meaning or description alone. The source line still prints
  under each row.
- `--no-edges`: things only, no edges.
- `--kinds`: also match edges by the meaning of their kind when a thing already matches.
- `--mark TEXT`: keep the things that carry a mark, such as `[not installed]`.
- `--state S`: keep the things in a state; `periplus find --state referenced --state unresolved`
  lists every node the map could not describe or resolve.

```
$ periplus find order --no-source --limit 1
periplus find: 36 things (18 main, 13 parts, 3 in supporting code, 2 not mapped or with no location), 0 matching edges
what the counts say: main is a thing to read by itself; a part is a small thing inside another, as a parameter; not mapped is a name the code uses that no rule found declared here, or a place whose name is made at run time; supporting code is under the paths the rutters list as such, as tests
main by type: php.method 5, drupal.route 2, drupal_next.endpoint 2, drupal_next.endpoint_method 2, php.class 2, drupal.permission 1, drupal.service 1, php.property 1, and 2 more types
not main by type: php.call_site 5, php.parameter 5, drupal.url_path 2, php.class 1, php.member_assignment 1, php.member_assignment_value 1, php.method 1, php.parameter_type 1, and 1 more type
showing 1 of 36 things (1 of 18 main and none of the other 18); all: periplus find order --no-source --limit 0
```

Rows cut. The same words without `--no-source` match 48 edges, most by their source line.

## Every link of one thing: `periplus show`

When: you need every link in and out of one thing, the `touch` kinds too. `--limit N` caps
each list. A last section, Realized by, lists the things that stand for it in code: the
controller method of a route, the class of a service, a method that implements an interface
method. Read it when the question is "what code runs for this".

```
$ periplus show order_repository --limit 2
```

Its reply ends:

```
Realized by (1):
  php.type::Drupal\shop\Service\OrderRepository  php.class  by service_class
```

A PHP class, interface or trait has the id `php.type::NAME`, whatever its type column says. Copy
ids as printed; never build one from the type column. A framework node such as
`laravel.model::NAME` points by `implemented_by` to that class node, and the class node holds the
class's links, its table among them. Run `periplus show` on the `php.type::` id.

## What a container holds: `periplus members`

When: you want what a module, theme or other container holds. It follows the kinds a rutter
declares as grouping kinds. A class's methods are not members; use `periplus show` or
`periplus in` for those.

```
$ periplus members shop
periplus members
members of shop: 9 (php.class 4, drupal.route 2, drupal.service 2, drupal.permission 1)
  OrderController  php.class  mapped  web/modules/custom/shop/src/Controller/OrderController.php:7
  InvoiceMailer  php.class  mapped  web/modules/custom/shop/src/Service/InvoiceMailer.php:5
```

Rows cut. `--type T` keeps one type; a member in supporting code ends `[supporting code]`.

## What a file holds, and what holds a line: `in`, `at`

```
$ periplus in web/modules/custom/shop/src/Service/InvoiceMailer.php --type php.method
periplus in
web/modules/custom/shop/src/Service/InvoiceMailer.php: 2 things
  InvoiceMailer::send  php.method  mapped  :7
  InvoiceMailer::format  php.method  mapped  :11
$ periplus at web/modules/custom/shop/src/Service/InvoiceMailer.php:8
periplus at
web/modules/custom/shop/src/Service/InvoiceMailer.php:8
  this->format  php.call_site  mapped  :8
  in InvoiceMailer::send  php.method  mapped  :7
  in InvoiceMailer  php.class  mapped  :5
  in shop  drupal.module  mapped  web/modules/custom/shop/shop.info.yml:1
```
