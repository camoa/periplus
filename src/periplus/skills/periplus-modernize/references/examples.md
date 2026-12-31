# Mark deprecated, bad and old code: three worked examples

Each example is a small project. Every file is below, and each output is the real output of the
command above it, run after `periplus validate` and `periplus map` reported no problem.

## Drupal: old code and deprecated, in a class and a module file

The project rutter `shop_old` depends on `drupal_basic`. One rule file per pattern, both on the one
pattern type `shop_old.pattern`, which `static_call.yaml` declares. The static `\Drupal::` call in
a class is old code: it works, and the class could inject the service. `user_roles()` is
deprecated: Drupal removes it in 11.0.0.

`php.method` and `php.function` both sit below `php.callable`. The edge kinds and the attributes
name `php.callable`, so one mark rule per mark covers a method and a `.module` function alike. A
mark rule on `php.method` alone leaves `shop_cron` with the edge and no mark. A map rule's
`node_type` takes one type, not a list: `["php.method", "php.function"] is not of type 'string'`.

<!-- example drupal-old: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - drupal_basic@latest
  - shop_old@0.0.1
```

<!-- example drupal-old: .periplus/packs/shop_old@0.0.1/pack.yaml -->
```yaml
pack: shop_old
version: 0.0.1
depends: [drupal_basic]
```

<!-- example drupal-old: .periplus/packs/shop_old@0.0.1/rules/static_call.yaml -->
```yaml
attributes:
- {name: old_code, on: [php.callable], description: The code uses a pattern marked for change., mark: old code}

node_types:
- {name: shop_old.pattern, id_namespace: shop_old.pattern, description: A way of writing code that is marked for change.}

edge_kinds:
- kind: uses_old_pattern
  cause: from
  description: the method or function is written with that pattern
  from: php.callable
  to: shop_old.pattern

rules:
- rule: static_drupal_call
  reads: file
  in: [source]
  match:
    reference: scoped_call_expression
    name_child: [scope, name]
    filetype: php
    where:
    - name_matches: {child: scope, pattern: '\\?Drupal'}
  emits:
  - edge:
      kind: uses_old_pattern
      from: enclosing_declaration
      to: {template: 'static Drupal call', type: shop_old.pattern}
  confidence: declared
- rule: mark_old_code
  reads: map
  match:
    node_type: php.callable
    follow: [{edge: uses_old_pattern}]
  emits: [{attribute: {name: old_code, template: 'yes'}}]
  confidence: declared
```

<!-- example drupal-old: .periplus/packs/shop_old@0.0.1/rules/user_roles.yaml -->
```yaml
attributes:
- {name: deprecated, on: [php.callable], description: The code uses a pattern its owner will remove., mark: deprecated}
- {name: instead, on: [shop_old.pattern], description: What to write in place of the pattern.}
- {name: removed_in, on: [shop_old.pattern], description: The version that removes the pattern.}

edge_kinds:
- kind: uses_deprecated
  cause: from
  description: the method or function uses a pattern its owner will remove
  from: php.callable
  to: shop_old.pattern

rules:
- rule: user_roles_call
  reads: file
  in: [source]
  match:
    reference: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: 'user_roles'}]
  emits:
  - edge:
      kind: uses_deprecated
      from: enclosing_declaration
      to: {template: 'user_roles call', type: shop_old.pattern}
  confidence: declared
- rule: mark_deprecated
  reads: map
  match:
    node_type: php.callable
    follow: [{edge: uses_deprecated}]
  emits: [{attribute: {name: deprecated, template: 'yes'}}]
  confidence: declared
- rule: user_roles_advice
  reads: file
  in: [source]
  match:
    declaration: function_call_expression
    name_child: function
    filetype: php
    where: [{name_matches: 'user_roles'}]
  id: {from: declared_name, normalize: [{replace: '$', with: ' call'}]}
  emits:
  - node: {type: shop_old.pattern}
  - attribute: {name: instead, template: 'Role::loadMultiple()'}
  - attribute: {name: removed_in, template: 'drupal:11.0.0'}
  confidence: declared
```

<!-- example drupal-old: web/modules/custom/shop/shop.info.yml -->
```yaml
name: Shop
type: module
core_version_requirement: ^10 || ^11
```

<!-- example drupal-old: web/modules/custom/shop/shop.routing.yml -->
```yaml
shop.items:
  path: '/shop/items'
  defaults:
    _controller: '\Drupal\shop\Controller\ItemController::list'
  requirements:
    _permission: 'access content'
shop.roles:
  path: '/shop/roles'
  defaults:
    _controller: '\Drupal\shop\Controller\ItemController::roles'
  requirements:
    _permission: 'administer users'
```

<!-- example drupal-old: web/modules/custom/shop/shop.module -->
```php
<?php

/**
 * Implements hook_cron().
 */
function shop_cron() {
  $roles = user_roles(TRUE);
  \Drupal::logger('shop')->notice(count($roles));
}
```

<!-- example drupal-old: web/modules/custom/shop/src/Controller/ItemController.php -->
```php
<?php

namespace Drupal\shop\Controller;

class ItemController {

  public function list() {
    return $this->load();
  }

  protected function load() {
    $storage = \Drupal::entityTypeManager()->getStorage('node');
    return $storage->loadMultiple();
  }

  public function roles() {
    return user_roles(TRUE);
  }

}
```

The advice rule `user_roles_advice` takes its id from the call's name. A constant id,
`id: {template: 'user_roles call'}`, is refused with exit 26: `the id block of a declaration rule
is not from one source, or from a list with a template naming each and maybe line and column, and
an optional normalize`. One source with a `normalize` step gives the same id as the edge's end.

`periplus find --mark deprecated --limit 0`:

```text
periplus find: 2 things (2 main), 0 matching edges
main by type: php.function 1, php.method 1

php.function::shop_cron  php.function  mapped  web/modules/custom/shop/shop.module:6  [deprecated]  [old code]
      | function shop_cron() {
php.method::Drupal\shop\Controller\ItemController::roles  php.method  mapped  web/modules/custom/shop/src/Controller/ItemController.php:16  [deprecated]
      | public function roles() {
```

`periplus find --mark 'old code' --limit 0`:

```text
periplus find: 2 things (2 main), 0 matching edges
main by type: php.function 1, php.method 1

php.function::shop_cron  php.function  mapped  web/modules/custom/shop/shop.module:6  [deprecated]  [old code]
      | function shop_cron() {
php.method::Drupal\shop\Controller\ItemController::load  php.method  mapped  web/modules/custom/shop/src/Controller/ItemController.php:11  [old code]
      | protected function load() {
```

`periplus affected 'shop_old.pattern::user_roles call' --depth all --limit 0`:

```text
periplus affected shop_old.pattern::user_roles call
set off by:   3 hops, 5 things
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A; :N is line N of the file of the row above
user_roles call  shop_old.pattern  mapped  start  web/modules/custom/shop/shop.module:7
  shop_cron  php.function  mapped  uses_deprecated (rev)  :7  [deprecated]  [old code]
    cron  drupal.hook  mapped  implements_hook  :6
  ItemController::roles  php.method  mapped  uses_deprecated (rev)  web/modules/custom/shop/src/Controller/ItemController.php:17  [deprecated]
    shop.roles  drupal.route  mapped  handled_by (rev)  web/modules/custom/shop/shop.routing.yml:10
      /shop/roles  drupal.url_path  referenced  route_serves_path  :8
```

`periplus show 'shop_old.pattern::user_roles call'`, first lines:

```text
periplus show shop_old.pattern::user_roles call
type: shop_old.pattern
state: mapped
attribute instead: "Role::loadMultiple()"
attribute removed_in: "drupal:11.0.0"
location: web/modules/custom/shop/shop.module:7
location: web/modules/custom/shop/src/Controller/ItemController.php:17
```

After line 12 of the controller changed to
`$storage = $this->entityTypeManager->getStorage('node');`, a new map and `periplus diff` of the
two maps list, among the rest:

```text
  removed by kind: call_site_in 1, calls 1, has_call_site 1, uses_old_pattern 1, uses_service 1
```

The method also lost its `uses_service` edge to `entity_type.manager`: this small class has no
constructor that sets the property. Read every edge the diff removes beside the mark. It is
either a link the fix broke, or one the map can no longer see.

## Go: a call into the deprecated `io/ioutil`

The project rutter `app_old` depends on `go_basic`. Go deprecated `io/ioutil` and gave no removal
date, so the pattern node carries no `removed_in`. `go.function` and `go.method` have no parent
type, so the edge kind starts at both, and the mark takes one map rule per type.

<!-- example go-old: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - go_basic@latest
  - app_old@0.0.1
values:
  go_module: example.com/app
```

<!-- example go-old: .periplus/packs/app_old@0.0.1/pack.yaml -->
```yaml
pack: app_old
version: 0.0.1
depends: [go_basic]
```

<!-- example go-old: .periplus/packs/app_old@0.0.1/rules/ioutil.yaml -->
```yaml
node_types:
- {name: app_old.pattern, id_namespace: app_old.pattern, description: A way of writing code marked for change.}
edge_kinds:
- kind: uses_deprecated
  cause: from
  description: the function or method uses a pattern its owner will remove
  from: [go.function, go.method]
  to: app_old.pattern
attributes:
- {name: deprecated, on: [go.function, go.method], description: The code uses a pattern its owner will remove., mark: deprecated}
rules:
- rule: ioutil_call
  reads: file
  in: [go_source]
  match:
    reference: call_expression
    name_child: function
    filetype: go
    where: [{name_matches: 'ioutil\.\w+'}]
  emits:
  - edge:
      kind: uses_deprecated
      from: enclosing_declaration
      to: {template: 'ioutil call', type: app_old.pattern}
  confidence: declared
- rule: mark_function_with_deprecated
  reads: map
  match:
    node_type: go.function
    follow: [{edge: uses_deprecated}]
  emits: [{attribute: {name: deprecated, template: 'yes'}}]
  confidence: declared
- rule: mark_method_with_deprecated
  reads: map
  match:
    node_type: go.method
    follow: [{edge: uses_deprecated}]
  emits: [{attribute: {name: deprecated, template: 'yes'}}]
  confidence: declared
```

<!-- example go-old: go.mod -->
```text
module example.com/app

go 1.22
```

<!-- example go-old: main.go -->
```go
package main

import (
	"fmt"
	"io/ioutil"
)

func readConfig() []byte {
	data, _ := ioutil.ReadFile("app.json")
	return data
}

func start() {
	fmt.Println(len(readConfig()))
}

func main() {
	start()
}
```

<!-- example go-old: store.go -->
```go
package main

import "io/ioutil"

type Store struct{}

func (s Store) Save(b []byte) {
	ioutil.WriteFile("out.json", b, 0o644)
}
```

`periplus find --mark deprecated --limit 0`:

```text
periplus find: 2 things (2 main), 0 matching edges
main by type: go.function 1, go.method 1

go.function::example.com/app.readConfig  go.function  mapped  main.go:8  [deprecated]
      | func readConfig() []byte {
go.method::example.com/app.Store.Save  go.method  mapped  store.go:7  [deprecated]
      | func (s Store) Save(b []byte) {
```

`periplus affected 'app_old.pattern::ioutil call' --depth all --limit 0`:

```text
periplus affected app_old.pattern::ioutil call
set off by:   3 hops, 4 things
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A; :N is line N of the file of the row above
ioutil call  app_old.pattern  referenced  start  no location
  readConfig  go.function  mapped  uses_deprecated (rev)  main.go:9  [deprecated]
    start  go.function  mapped  go_calls (rev)  :14
      main  go.function  mapped  go_calls (rev)  :18
  Save  go.method  mapped  uses_deprecated (rev)  store.go:8  [deprecated]
```

`periplus path go.function::example.com/app.main 'app_old.pattern::ioutil call'`:

```text
periplus path go.function::example.com/app.main app_old.pattern::ioutil call
1 shortest chain by which the first depends on the last: each thing calls, uses or reads the next, or (<--) is changed by it
  chain 1:
    go.function::example.com/app.main --go_calls--> go.function::example.com/app.start  main.go:18
      | start()
    go.function::example.com/app.start --go_calls--> go.function::example.com/app.readConfig  [deprecated]  main.go:14
      | fmt.Println(len(readConfig()))
    go.function::example.com/app.readConfig  [deprecated] --uses_deprecated--> app_old.pattern::ioutil call  main.go:9
      | data, _ := ioutil.ReadFile("app.json")
```

## TypeScript and React: the deprecated `ReactDOM.findDOMNode`

The bundled `typescript` rutter reads text, so the rule has no `enclosing_declaration`.
`periplus spec react --summary` lists the names to use, among them:

```
$ periplus spec react --summary
...
Names a rule may use:
  folder      typescript_source  ./**  from typescript
  ...
  path value  typescript  module  from typescript
  ...
  span        typescript  function_body  captures name  from typescript
  ...
  node type   react.component  parent typescript.function  from react
  ...
  node type   typescript.callable  from typescript
  node type   typescript.function  parent typescript.callable  from typescript
```

The bundled `react` rule `component_render.yaml` builds its id from the path value and the span
capture, `{module}:{fn}`. `react.component` and `typescript.function` both sit below
`typescript.callable`, so one mark rule covers a component and a plain function.

<!-- example ts-old: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - typescript@latest
  - react@latest
  - web_old@0.0.1
values:
  typescript_alias_root: src
```

<!-- example ts-old: .periplus/packs/web_old@0.0.1/pack.yaml -->
```yaml
pack: web_old
version: 0.0.1
depends: [typescript, react]
```

<!-- example ts-old: .periplus/packs/web_old@0.0.1/rules/find_dom_node.yaml -->
```yaml
node_types:
- {name: web_old.pattern, id_namespace: web_old.pattern, description: A way of writing code marked for change.}
edge_kinds:
- {kind: uses_deprecated, cause: from, from: typescript.callable, to: web_old.pattern, description: the code uses a pattern its owner will remove}
attributes:
- {name: deprecated, on: [typescript.callable], mark: deprecated, description: The code uses a pattern its owner will remove.}
rules:
- rule: find_dom_node
  reads: file
  in: [typescript_source]
  match: {file: '**', filetype: typescript, text: '\bReactDOM\.findDOMNode\('}
  values: {fn: {from: {enclosing: function_body, capture: name}, join: ':'}}
  id: {template: '{module}:{fn}'}
  emits: [{edge: {kind: uses_deprecated, from: this_node, to: {template: findDOMNode call, type: web_old.pattern}}}]
  confidence: declared
- rule: mark_deprecated
  reads: map
  match: {node_type: typescript.callable, follow: [{edge: uses_deprecated}]}
  emits: [{attribute: {name: deprecated, template: 'yes'}}]
  confidence: declared
```

<!-- example ts-old: tsconfig.json -->
```json
{"compilerOptions":{"jsx":"react-jsx","strict":true}}
```

<!-- example ts-old: package.json -->
```json
{"name":"app","dependencies":{"react":"18.2.0","react-dom":"18.2.0"}}
```

<!-- example ts-old: src/components/Panel.tsx -->
```tsx
import React from 'react';
import ReactDOM from 'react-dom';

export function Panel({ title }: { title: string }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const node = ReactDOM.findDOMNode(ref.current);
  return <div ref={ref}>{title}{String(node)}</div>;
}
```

<!-- example ts-old: src/components/Page.tsx -->
```tsx
import { Panel } from './Panel';

export function Page() {
  return <main><Panel title="Hello" /></main>;
}
```

<!-- example ts-old: src/main.tsx -->
```tsx
import ReactDOM from 'react-dom';
import { Page } from './components/Page';

export function start() {
  ReactDOM.render(<Page />, document.getElementById('root'));
}

export function measure(el: Element) {
  return ReactDOM.findDOMNode(el);
}
```

`periplus find --mark deprecated --limit 0`:

```text
periplus find: 2 things (2 main), 0 matching edges
main by type: react.component 1, typescript.function 1

typescript.callable::src/components/Panel:Panel  react.component  mapped  src/components/Panel.tsx:4  [deprecated]
      | export function Panel({ title }: { title: string }) {
typescript.callable::src/main:measure  typescript.function  mapped  src/main.tsx:8  [deprecated]
      | export function measure(el: Element) {
```

`periplus affected 'web_old.pattern::findDOMNode call' --depth all --limit 0`:

```text
periplus affected web_old.pattern::findDOMNode call
set off by:   3 hops, 4 things
how to read a row: B with KIND, indented under A, says A KIND B; KIND (rev) says B KIND A; :N is line N of the file of the row above
findDOMNode call  web_old.pattern  referenced  start  no location
  src/components/Panel:Panel  react.component  mapped  uses_deprecated (rev)  src/components/Panel.tsx:6  [deprecated]
    src/components/Page:Page  react.component  mapped  renders_component (rev)  src/components/Page.tsx:4
      start  typescript.function  mapped  renders_component (rev)  src/main.tsx:5
  measure  typescript.function  mapped  uses_deprecated (rev)  :9  [deprecated]
```
