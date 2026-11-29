# Writing a rutter

A rutter is a pack of data that tells Periplus how to find one stack's things in real files. The
engine decides what must be done: which files are read, how a match becomes a node, and when an
edge end is unresolved. The rutter decides how: which folders, which file types, which patterns
and which names. Knowledge of a stack belongs in rutters, never in the engine. When rules cannot
express a pattern, the engine gains a general ability that every rutter can use.

[Bundled rutters](rutters.md) lists the rutters that ship with Periplus.

The three rutters in `examples/second-stack/packs` are the worked example. `python_text` maps
Python modules, top-level classes and functions, and imports. `typer_text` depends on it and maps
Typer apps, commands and mounts. `speckitty` maps spec-kitty's missions and their templates.
The PHP and Drupal rutters read a parse tree; [Reading the Drupal rutters](rutter-author-guide-drupal.md)
walks through them. [Text spans](rutter-author-guide-text.md) covers nested regions of a text file.
[Second children and id patterns](rutter-author-guide-abilities.md) tests a call's class and its
method in one rule, and keeps an id only when its source fits a pattern. [Map rules](rutter-author-guide-map-rules.md) chain files.
[Tree references](rutter-author-guide-references.md) covers calls read from a parse tree, tables,
`add_table_rows`, `in_table` and `encloses_for`.

Before you write a workaround, check whether one of these abilities states the shape:

- A fact written on one line inside a large node: a `place: edge` step puts the fire at the line
  of the edge it walked, with no internal node to carry the line
  ([Map rules](rutter-author-guide-map-rules.md#a-fire-at-the-line-of-the-edge-it-walked)).
- One join that differs only by a name or a type: an `in_table` follow step with `value`, and an
  end typed `types: ['{name}']`, in place of one rule per row
  ([Map rules](rutter-author-guide-map-rules.md#a-table-in-place-of-one-rule-per-row)).
- A join that shows the code names no target: a map rule emits a node with
  `resolution: runtime`, in one last pass
  ([Map rules](rutter-author-guide-map-rules.md#mark-a-place-decided-at-run-time)).
- A group of entries in a docblock annotation: `match.each` with one or two stars, in place of a
  rule per key or per position
  ([Every entry of a group](rutter-author-guide-abilities.md#every-entry-of-a-group-in-a-docblock-annotation)).
- A match that is not the rule's business, such as a call in a closure or in an attribute:
  `within` or `not_within`, on a declaration or a reference rule
  ([The method around a match](rutter-author-guide-abilities.md#a-field-resolved-through-the-imports-and-the-method-around-a-match)).
- A class tested by its full name after the imports: `fill: qualified_name` on a reference rule's
  `in_table` or `not_in_table`
  ([Tree references](rutter-author-guide-references.md#a-name-tested-against-a-table-in_table-and-not_in_table)).
- A project folder that is itself one unit, such as one module: `root_name` on a path value
  ([A project that is one unit at its root](rutter-author-guide-text.md#a-project-that-is-one-unit-at-its-root)).
- A data rule whose filter leaves out every value: the map report lists it under Rules that fired
  and made nothing ([Two skipped rows](rutter-author-guide-text.md#two-skipped-rows)).

## The files of a rutter, and how a project loads one

A rutter is one folder named `<pack>@<version>`. It holds:

- `pack.yaml`, the manifest: the pack's name, version and dependencies, as `depends: [python_text]`
  with no version, its named folders, and its file types: endings, reader, path values, sections.
- pack files, each other `.yaml` or `.yml` file in any subfolder: node types, edge kinds, rules.

A rutter may name only the types it declares, or the types of a pack it depends on. A project
reads rutters from its own `.periplus/packs` folder and names them in `.periplus/settings.yml`. The
project folder is the import root. In the settings, `pack_paths` adds rutter folders, relative to
the project folder, and `re_include` takes back by glob what a rutter's `files.exclude` leaves out.
A rutter names its stack's supporting code, such as tests, in `files.supporting`, as globs written
as `files.exclude` is, as `supporting: ['**/tests/**']`. Those files are mapped; the map lists the
patterns under `supporting_paths`, and the navigation commands print such nodes after the rest,
or fold them into a count. The settings add patterns with `supporting`, and
`supporting_from_packs: false` drops every rutter's.
`values` names strings, as `values: {module: example.com/app}`, that any template may name, a
path value's too. A settings file whose `values` holds a name or a value that is not text, such
as `8` or `true`, is refused with exit 4, and no value of that file is used; write it in quotes,
as `version: '8'`. The message names the file and the fix:
`the value unit_name under values is not text, so no value of this file is used; write a number, true or false in quotes, as unit_name: '8'`. A setting that a path value, a capture or the engine also gives, and a path value
template naming what neither its pattern nor a setting gives, refuse the map with exit 19.
A rutter whose rules name a setting declares it in the manifest's `values`, each name with one
sentence on what it holds, as `values: {module: The module path that go.mod names.}`.
`periplus map` refuses, with exit 26, a project whose settings do not give a value a loaded rutter
declares, but for a value a path value's `root_name` names and no `{name}` in a rutter file reads
([A project that is one unit at its root](rutter-author-guide-text.md#a-project-that-is-one-unit-at-its-root)).
`periplus validate` refuses it too when the project pins the rutter, or a rutter that
depends on it, and otherwise does not ask for one.
`validate` accepts a value a rule names only when the settings give it, the user settings in
`<config dir>/settings.yml` among them, or when the rule's rutter, or a rutter it depends on,
declares it.
Run these in the project folder, with `REPO` naming the repository:

```
$ mkdir -p .periplus/packs
$ cp -r "$REPO"/examples/second-stack/packs/. .periplus/packs/
$ cp "$REPO"/examples/second-stack/settings.yml .periplus/settings.yml
```

## How `init` pins a rutter and places its folders

`periplus init` pins each rutter on the search path whose `detect` block matches the project. The
block lists signals under `any_of`, tried in order. A signal is a `path` to a file, and an
optional `contains`, a literal text the file must hold. Write the narrowest evidence the stack
leaves: a dependency it declares, or a file only it has. A rutter with no `detect` block is never
pinned by `init`. The pins are written with each rutter after the detected rutters it depends on.

A signal path may name a folder in braces and end in a file-name pattern, as
`{module_root}/*.js`. The part before the last `/` is read as a folder value, and the last part
matches file names with `*`. The folder resolves where `init` places it, from this rutter's
folders and those of the rutters it depends on. The evidence printed is the first file that
matches.

`folder_candidates` lists, for a folder, the other places a project keeps it, in order:

```yaml
folder_candidates:
  config: [config/default]
  custom_module: [docroot/modules/custom, modules/custom]
```

When a folder's own value finds no folder in the project, `init` writes the first candidate that
exists under `folders` in the settings, and prints what it chose. A folder whose default and
candidates all miss is printed as `unplaced`. A candidate outside the project is never chosen.
Only `init` reads this key; `periplus map` reads the settings it wrote.

`optional_folders` lists folders a project may lack, such as one holding outside code read for
names only: `optional_folders: [contrib_module, contrib_theme]` in `drupal_basic`. Such a folder
that `init` finds nowhere is printed as `optional`, with no advice to declare it. `periplus map`
reads it as empty and leaves it out of a rutter's row under Packs that selected no file; a rutter
whose rules reach only absent optional folders gets no row.

`periplus validate` refuses, with exit 18, a folder that a `folder_candidates` key, a candidate,
an `optional_folders` item or a detector path names, in braces or as the key, that neither the
rutter nor a rutter it depends on declares under `folders`.

## One rule of each shape

A whole-file rule makes one node per file, at line 1. The id comes from a path value, which the
manifest computes from the file's path. The pattern is searched, its captures fill the template,
and then each normalize step and the case reshape the result:

```yaml python_text@0.1.0/pack.yaml
module:
  pattern: '^(?<path>.+)\.py$'
  template: '{path}'
  normalize:
  - {replace: '/__init__$', with: ''}
  - {replace: '/', with: '.'}
```

```yaml python_text@0.1.0/rules/python.yaml
- rule: module
  reads: file
  in: [python]
  match: {file: '**', filetype: python}
  id: {template: '{module}'}
  emits: [{node: {type: python.module}}]
  confidence: declared
```

A whole-file rule may hold `values`, each a template over path values, settings values,
`file_stem`, the values before it and, under `match.each`, `key`, with `normalize` and `case` as
values have elsewhere. Its id may name them:

```yaml
  values:
    module: {template: '{app}/{area}/{file_stem}', normalize: [{replace: '/', with: '.'}], case: upper}
  id: {template: '{module}'}
```

With the settings value `app: shop` and a path value `area` of `lib`, `src/lib/one.sx` gets the
id `SHOP.LIB.ONE`. A value from a capture or an enclosing span is refused, since the rule has
neither. A value named `file_stem` or `key` is refused, since the engine gives those names.

`match.file` globs the file's stem, its name less its type's ending: `file: mission` reads
`mission.yaml`. A rule reads the files directly in each folder `in` names; a folder value needs
`/**` to reach those below. A text rule fires once per match of `match.text`, an RE2 pattern, on a
file type read as text. A rule names one `filetype`, so a stack that holds one thing in files of
several types writes one rule per type.
Two endings that share sections and spans can be one file type listing both endings, as
`code: {endings: [inc, theme], reader: text}`; then one rule reads both. `match.ending: theme`
keeps one of them, and a path value such as `ext: {pattern: '\.(?<ext>\w+)$', template: '{ext}'}`
tells them apart in an id.
One rule reads one way: to read a tree type's files as text too, declare a
second type on that ending under `files.types`, as `php_notes: {endings: [php], reader: text}`; each
rule takes its own type's path values and sections, and two types read alike are refused. A text
rule's node sits at the match's line, its id a template over captures, path values and
`file_stem`, which a value's template may name too; a value named `file_stem` is refused:

```yaml python_text@0.1.0/rules/python.yaml
- rule: class
  reads: file
  in: [python]
  match: {file: '**', filetype: python, text: '(?m)^class[ \t]+(?<name>\w+)'}
  id: {template: '{module}.{name}'}
  emits: [{node: {type: python.class}}]
  confidence: declared
```

A capture of an optional group that took no part in the match fills a template as empty text,
when another capture the template names took part: in an id, a value, an attribute, a binding or
an edge end. Only a capture counts. A value, a path value or a settings value the template names
does not, so `{v}{sub}`, with the value `v` set and `sub` untaken, makes nothing. With `text: 'create\("(?<pkg>\w+)(?:\.(?<sub>\w+))?"\)'` and
`to: {template: 'x:{pkg}{sub}'}`, one rule ends `create("alpha")` at `x:alpha` and
`create("alpha.beta")` at `x:alphabeta`. A template where no capture it names took part makes
nothing and leaves no skipped row, as an end that names the capture directly does: `x:{sub}`, or
`{module}.{sub}` with a path value, on `create("alpha")`. A capture that took part and matched
empty text still makes nothing in an id, attribute or edge template. An edge end whose template
makes nothing lists a skipped row only when every name it lacks has a value, an empty one. When
one of them has no value, as an untaken capture or a value nothing gave, the end lists no row. So
`{a}{sub}`, with `a` taken and empty and `sub` untaken, lists none.

Values reshape a capture before an id or an attribute uses it. In Typer, a command with no
written name takes its function's name, lowercased, with dashes for underscores:

```yaml typer_text@0.1.0/rules/commands.yaml
values:
  command:
    from: {capture: fn}
    normalize:
    - {replace: '^.*\.', with: ''}
    - {replace: '_', with: '-'}
    case: lower
```

A `replace` pattern may name a path value or a settings value as `{name}`. The engine fills in the
value as literal text, escaped, so a dot in the value matches only a dot. With the settings value
`app_prefix: shop`, `{replace: '^{app_prefix}\.', with: ''}` turns `shop.cart.Basket` into
`cart.Basket`. The `with` text may name one too, filled in as written: `with: '{app_prefix}-'`
gives `shop-`. Everything else in `with` is literal text: `$`, `\1` and `\g<0>` stay as written,
and so does a backslash, so `with: '\{app_prefix}'` gives `\{app_prefix}` and fills nothing in.
There is no way to write the text `{app_prefix}` in `with` while `app_prefix` is a value. A path value's own normalize may name settings values only. A name that is neither
is refused when the pack loads: exit 26 for a rule, exit 19 for a path value. A quantifier such as
`{2}` stays a quantifier. A brace after an odd number of backslashes stays literal, so
`'^\{node}/'` matches the text `{node}/` of a route placeholder.

A quantifier after `{p}` binds to the value's last character only, so `^{p}+` repeats that one
character; write `(?:{p})+` to repeat the value. A value of digits written inside braces, as
`x{{n}}`, becomes a quantifier.

A step naming a value a file lacks, in its pattern or its `with` text, does not run on that
file. Neither does a step whose pattern does not compile once filled in, as `[{p}]` with an empty
value; that one lists a skipped row, at line 1, for each rule and file the rule fires on. An
import's step lists one only for a rule that reads the imports. An id pattern is checked the same
way: the pack loads whatever the value, and where the filled pattern does not compile the rule
makes no node and lists a skipped row at its first match in the file.

A binding rule names what a file's imports bind. It emits only bindings, has no id, writes nothing
to the map, and serves no tree rule. Its values pick the bound name and target from one capture:

```yaml python_text@0.1.0/rules/python.yaml
values:
  bound: {from: {capture: spec}, normalize: [{replace: '^\w+[ \t]+as[ \t]+', with: ''}]}
  orig: {from: {capture: spec}, normalize: [{replace: '[ \t]+as[ \t]+\w+$', with: ''}]}
emits: [{binding: {name: '{bound}', target: '{source}.{orig}'}}]
```

An end or an id with `resolve` runs its steps in order on the written name; the first that holds
gives it. `bound_first_segment` holds when the file binds the first segment; `prefix_with: module`
always holds. An edge end with `on_miss: unresolved` that no rule maps becomes an unresolved node,
which records the rule and the name searched for. Without `on_miss`, the end is a referenced node:

```yaml typer_text@0.1.0/rules/apps.yaml
emits:
- edge:
    kind: mounted_under
    from: this_node
    to: {from: {capture: parent}, resolve: [bound_first_segment, {prefix_with: module}], separator: '.', on_miss: unresolved}
```

An end that leaves the mapped code takes `on_miss: unknown_boundary` instead: no rule maps it, and
no rule has said yet what it reaches. A rule that knows what it reaches writes
`boundary: {into: {template: <name>, type: <type>}, kind: <edge kind>}` on the end. The end then
reads `boundary` and gets an edge of that kind to the into node. The into type is declared
`boundary: true`: a node of it, or of a type below it, reads `boundary` whenever an edge reaches it,
and a rule that emits one as a node is refused. A mapped end gets no mark and no into edge.

A general rutter marks, and a specific rutter that depends on it identifies. Both rules emit the
same edge, so the map keeps one end node and one edge, with both rules in the provenance. The
general rutter names nothing of the specific one:

```yaml
# general@0.0.1, map rule: a call to a function no file declares
to: {template: 'gen.function::{callee}', on_miss: unknown_boundary}
# specific@0.0.1, which depends on general: the call to config enters its API
node_types: [{name: spec.api, id_namespace: spec.api, boundary: true}]
edge_kinds: [{kind: enters, from: gen.function, to: spec.api}]
to: {template: 'gen.function::config', boundary: {into: {template: config, type: spec.api}, kind: enters}}
```

`periplus affected spec.api::config --depth 2` then lists the config end and each function that
calls it.
When rules mark one end differently, mapped beats boundary, boundary beats unresolved, unresolved
beats unknown boundary, and any mark beats referenced, whatever the rule and file order.

Two rules may give one id two types. A type declared below the other with `parent` wins, so a rule
that types a class as a form refines what the class rule found. Types on different branches of one
ancestor, such as two kinds of form, give the node the nearest type they share. Its
`type_conflict` attribute names each candidate as `<type> by <pack>/<rule>`. An edge only a
candidate type could carry is not written, and the map report's Type conflicts section lists the
node and counts those edges. A boundary classification that reaches such a node changes no type,
and adds its type to the list as `<type> by <pack>/boundary.<group>`. Only the engine writes
`type_conflict`: a rule that names it refuses the map with exit 19. Types that share no ancestor
are two things under one id, and refuse the map with exit 21.

Sections are spans of a file type's text that a text rule does not read. A match that starts
inside one gives nothing, unless the rule lists its name, as `match: {reads_sections: [string]}`. Python's sections are its strings and its comments, the first being:

```yaml python_text@0.1.0/pack.yaml
sections:
- name: long_string
  open: '(?<mark>"""|'''''')'
  close: '{mark}'
```

Confidence is declared per rule. It takes one of three values, strongest first:

- `declared`: the file states the thing. A `use Acme\Widget;` line declares the import.
- `inferred`: a convention or a resolved reference gives it. A class named `WidgetTest` is a test by
  naming convention.
- `mentioned`: the link rests only on a name written as text. A string `'widget.settings'` that
  equals a known id, a route name compared in a condition, a selector such as `'.widget-form'` in
  a script, or `widget` inside the name `widget_form_alter`.

When rules at different confidences draw the same node or edge, the map keeps one provenance row
per rule, so a `declared` row is never replaced by a `mentioned` one.

## How to check a rutter

```
$ periplus validate python_text
$ periplus validate typer_text
$ periplus validate speckitty
$ periplus status
$ periplus map --output map.json --format json >report.json
```

`validate` checks each file of a rutter against the two schemas, then runs the checks
`periplus map` runs before it reads a source file. Inside a project it uses the project's
settings values and folders. When the project pins the rutter, or a rutter that depends on it,
and every pinned rutter's dependencies resolve, it runs them on every pinned rutter, as `map`
does; otherwise on the rutter and the rutters it depends on. A pinned rutter finds its
dependencies by the project's pins, as in `map`. Each problem `map` finds in the pinned
rutters' dependencies is reported once, as `map` refuses the project for it: a dependency not on
the pack search path, a name two directories carry, a manifest that cannot be read, or a
dependency cycle. A rutter whose own dependencies are not all found gets no rule checks. A
rutter with a schema error is refused for it before its rules are checked, by `map` as by `validate`, so fix the schema errors
first and run `validate` again; the problems of the other rutters are still reported, and the
exit status is not 0. Each key that names a tree node type or a field, in a rule file or in
`pack.yaml`, is checked against the grammar that reads it: a name the grammar does not define,
such as a misspelt one, is refused with exit 26, and the message names the rule or the file, the
key, the name and the grammar. A key read as a field, such as a declaration rule's `name_child`
written as a string, refuses a name that is no field. A key that reads a child by field, else by
node type, such as a `name_child` list, refuses a name that is neither. A supertype, such as
`expression` in some grammars, is the type of no node, so a key that compares a node's type
refuses it. `body_child` names the node type of the holder's body. A field name is accepted
there too, and it makes a holder whose body ends no walk to an enclosing holder; some bundled
rules use that. With `--format json`, each schema error holds `file`, `pointer`,
`keyword`, `message`, `context` and `hint`. The `hint` is empty except for a fault in the
`boundary` block, where it gives the shape to write, as
`write boundary: {<group>: {type: <node type>, ancestry: [<edge kind>], names: {<name>: <node type or ~>}}}`;
`status` shows which rutters the
project matched, and from where; `periplus spec <pack>` prints the schemas and what the rutter's
manifest declares and inherits. In the map report, `not_executed` lists the rules the engine cannot
run and why, `problems` what the run could not do, `unlisted` the folders it could not list: each
should be empty. `unread` lists the files in the rules' folders that no rule read. No rule reads a
file under `.periplus`, so none is listed. `unread` holds `.git` when a folder is the whole project,
so it is rarely empty there. A
rule holding a key the schemas accept and the engine does not run is not executed;
[Tree references](rutter-author-guide-references.md) lists the keys. An unresolved end is a node in
state `unresolved`, counted in `counts.nodes_by_state`.

## Adding a reference type

A reference is a use of a thing, such as a call. `python_text` states calls with one edge kind and
one rule; a tree rutter, with a [reference rule](rutter-author-guide-references.md). A kind name
takes no dot, so the kind is `calls`, not `python.calls`. Its end lists the types a call can reach:

```yaml python_text@0.1.0/rules/python.yaml
- kind: calls
  from: python.module
  to: [python.function, python.class, python.module]
```

The rule fires once per `name(` or `a.b(` outside a string or a comment, which the sections give.
Its id is the module, so each call is an edge from the module:

```yaml python_text@0.1.0/rules/python.yaml
- rule: call
  reads: file
  in: [python]
  match:
    file: '**'
    filetype: python
    text: '\.[ \t]*\w+(?:\.\w+)*\(|\b(?<callee>\w+(?:\.\w+)*)\('
  id: {template: '{module}'}
  emits:
  - edge:
      kind: calls
      from: this_node
      to: {from: {capture: callee}, types: [python.function, python.class, python.module], resolve: [bound_first_segment], separator: '.', on_miss: unresolved}
  confidence: inferred
```

The end resolves through the file's bindings only. A name whose first segment no import binds
resolves to nothing, and an end that resolves to nothing makes no edge. So a builtin such as
`print(`, a local or a parameter whose name no import binds, a method on an object such as
`self.save(`, a function of the same module, a `def` or `class` header, and a keyword against its
parenthesis, such as `if(`, `return(`, `raise(` or `import(`, give nothing. The format has no
lookbehind, so the first branch consumes any name after a dot, as in `f().name(`, `x .name(` or a
`.name(` that starts a line, and captures nothing. An end whose capture is empty makes nothing.

`types` lists the candidate types in order. The end lands on the first that a rule maps under the
resolved name; when none does, it is an unresolved node of the first type, searched for under that
name. After `from shop.cli import Config`, `Config()` lands on the class. After `import json`,
`json.loads(` is unresolved: a library outside the project. A call on an imported Typer app,
`@app.command()` after `from .cli import app`, is a calls edge to the unresolved
`<package>.cli.app.command` name beside the command's `registered_on` edge.

An edge kind is one name in every rutter a project loads. Two rutters giving one kind different ends
or a different `groups`, `realizes` or `cause` refuse the map with exit 19, naming the kind and both files: `python_text` and `php_basic` each
declare `calls` and `contains`, so one project cannot load both. Give the types at each end of a
kind one id namespace, or a rule building that end from the kind's types is not executed. An end
filled only by whole ids, such as `{declared: <type>}`, may list types of different id namespaces.

An edge kind may set `groups: true` when its edge says the `from` end belongs to the container at
its `to` end, as a class belongs to its module, not that one uses or reaches the other:

```yaml
- kind: class_in_module
  from: php.class_like
  to: drupal.module
  groups: true
```

The map then lists the kind under `grouping_kinds`. A printed `periplus slice` stops at the
container: it shows the container once per start and does not walk on to its other members, and a
slice that starts at a container lists its members by type. Leave `groups` out, or set it `false`,
for a kind that relates two things as peers or as user and used. Two rutters that declare one kind
must agree on `groups` as on its ends. `periplus validate` refuses a value other than `true` or
`false`.

Give each node type and edge kind a `description`: one line of at most 200 characters, in the
words a developer would use. For a kind, say what the edge means read from its `from` end to its
`to` end; for a type, say what the node is:

```yaml
node_types:
  - name: drupal.service
    description: "a service declared in a module's services.yml"
edge_kinds:
  - kind: service_class
    from: drupal.service
    to: php.class_like
    description: "the service is built from that class"
```

Read the rules that emit the kind before you write its text, and say what they find, which may
be narrower or wider than the name. Say so in a few words when a rule finds the link by a naming
convention or by a name written in a string. The map carries the descriptions of the types and
kinds it holds under `legend`, and `periplus legend` and a printed `periplus slice` print them, so
an agent reading the map knows what a link means without opening the rutter. `periplus validate`
refuses a longer text or one with a line break. Two rutters that declare one kind with different
descriptions refuse the map with exit 19, as different ends do; a declaration without one agrees
with one that has it, and the map keeps that text.

An edge kind may set `realizes: true` when its `from` end is a concrete form of its `to` end: a
method that implements an interface method, a method that overrides another, a class that
implements an interface.

```yaml
- kind: implements_method
  from: php.method
  to: php.method
  realizes: true
```

When the `to` end is the code that carries out the `from` end, as a route's controller method or
a service's class, set `realizes: to`:

```yaml
- kind: handled_by
  from: drupal.route
  to: php.method
  realizes: to
```

The map lists the kind under `realizing_kinds`, or under `realizing_to_kinds` for `realizes: to`.
A walk in `slice`, or in `neighbors` and `affected` with `--raw`, that reaches the declared end
adds the concrete ends at the same hop, so the code behind a declaration costs no extra hop. The
walk by cause follows the realizing kind itself, so the concrete end is one hop further. `show`
lists them under `Realized by`. Leave it unset on a kind where one declared end gathers many concrete ends that are
peers more than forms, such as a parent class and its children.
Two rutters that declare one kind must agree on `realizes`. `periplus validate` refuses, with exit
16, a value other than `true`, `false` or `to`.

An edge kind may set `cause` to say which end sets off the other. Set `cause: from` when the
`from` end sets off or uses the `to` end, so the link runs forward, as a function calls another:

```yaml
- kind: calls
  from: php.function
  to: php.function
  cause: from
```

Set `cause: to` when the `to` end sets off the `from` end, so the link runs backward, as a hook
runs the function that implements it:

```yaml
- kind: implements_hook
  from: php.function
  to: app.hook
  cause: to
```

Set `cause: none` when neither end sets off the other and the edge says what a thing is or where
it belongs, as a field belongs to its storage:

```yaml
- kind: field_of
  from: app.field
  to: app.storage
  cause: none
```

Set `cause: touch` when the `from` end only points at the `to` end without running it, as a
template links to a page:

```yaml
- kind: links_to_page
  from: app.template
  to: app.page
  cause: touch
```

Left out, `groups: true` means `none`, `realizes: true` means `to`, `realizes: to` means `from`,
and any other kind is undeclared; nothing implies `touch`. The map lists each kind it holds under
`cause_from_kinds`, `cause_to_kinds`, `cause_none_kinds` or `cause_touch_kinds`; an undeclared
kind is in none of them, and `periplus legend` ends a declared kind's line with `cause: <value>`.
`periplus validate` refuses, with exit 19, a grouping kind that declares a cause other than
`none`, and, with exit 16, any value other than `from`, `to`, `none` or `touch`. Two rutters that declare
one kind must agree on `cause`.

## What the format cannot say today

- Python's scopes, in bindings. A binding holds for the whole file and the later one wins, so a
  name imported twice with a use between, a name rebound after its use, and a function-local
  import unlike the module's binding of that name all take the file's last binding. A name that
  shadows an import is not seen, so a parameter, an assignment, a for target, a with or except
  name, or a comprehension variable gives a false edge: after `from os import path`,
  `for path in paths: path.exists()` gives one to os.path.exists. An import of three dots or more
  binds nothing. An aliased `Typer` is missed, and any `x.Typer(` makes an app, whatever module
  `x` is. Python reads scopes, so Python and the rutter differ on a name a `def` rebinds, an
  import inside an `except` handler, and two calls on one line whose names end in the same segment.
- One registration per id. Two that build one id give one node or edge with two locations, and an
  attribute whose values differ holds both. In spec-kitty, `cli/commands/__init__.py` registers
  `next` twice and mounts `doctor` twice, and `mission_type.py` registers `list` on two functions.
- A form the patterns do not read gives nothing: a keyword value with nested braces or brackets,
  a call nested two deep, or a quote escaped in a text literal; a mount whose first argument is a
  call, `add_typer(typer.Typer(), ...)`; an import continued with `\` or followed by `;`, losing
  the names after it; more than three names in an import list; a call with a space before its
  parenthesis, `helper (x)`, or in an f-string, `f"{helper(x)}"`, which the string section hides.
- A command decorator the patterns miss: more than two decorators before its `def`, a blank line or
  comment between them, one continued with `\`, or an apostrophe in a comment in its arguments.
- A method, a nested function or a base class. A text rule sees text, not scopes, so every call
  is from the module, and a method call on an object gives nothing.
- A pattern that looks ahead or back, or that repeats a capture: RE2 has none. The engine runs
  Python's `re`, which loads a lookahead and refuses a lookbehind of varying width; neither is
  portable. Stacked decorators therefore take one rule per depth, an import list one per position.
- An edge from a text rule whose two ends are both templates. One end must be `this_node`, which
  takes no `on_miss`, so a mount is stated by two rules, one for each end.
- An edge from a whole-file rule on a text file. A template's edge is a text rule on `\A`.
  A word such as `\bexport\b` in its place fires the edge once per word.
