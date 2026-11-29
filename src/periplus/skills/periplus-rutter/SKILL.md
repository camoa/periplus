---
name: periplus-rutter
description: Writes or changes a Periplus rutter, the pack of data that tells Periplus how to find one stack's things in real files. Use when the user says the map misses something, add a rule, support this framework, or map this stack, to start a rutter for a new stack, or to make a custom rutter in a project's .periplus/packs that extends a bundled one. Each task ends with periplus validate and periplus map.
---

# Writing a Periplus rutter

## Standing rules

1. Rules are small and add to each other: one rule solves one case, and several cases are several rules. Split by rule file inside one rutter, never by adding rutters for one stack; a new rutter repeats the file types and folders the covering one already holds, and a small rule can be read, tested and removed alone. A case is not a literal: four files that differ only in a quoted key are one rule with an alternation.
2. A rutter reads in passes by depth: order 1 is the structure, order 2 one layer inside each class as nodes at their lines, order 3 joins in the map with map rules. Each pass reads what the one before it found, so no rule has to look a thing up itself.
3. There is no stack knowledge in the engine: a new stack is a rutter, never engine code, even where a request seems to ask for engine code. When rules cannot express a pattern, the engine gains a general ability that every rutter can use, so a third-party rutter can do all a built-in one does.
4. Probe before saying a rutter cannot do something: write two formulations of the rule, run each, and quote the engine's message for each before you call it an engine gap. A guess about the format's limits has been wrong before; the message is the evidence. A text rule on a method call, written because a variable argument seemed to leave no row, is the misreading: a reference rule lists that call under `skipped`.
5. A rutter meant for others never names the project it was built on, in its code, rules, examples or prose. The name leaks the project and ties the rule to one site.

## Where the detail lives

This skill gives the steps. Each rule shape, and what the format cannot say, is in the rutter
author guides; read the section the step names instead of guessing a key:

- [Rutter author guide](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide.md): the files of a rutter, one rule of each shape, how to check a rutter.
- [Rutter author guide: text](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-text.md): text spans, nested regions of a text file, and a `root_name` for a project that is one unit at its root.
- [Rutter author guide: abilities](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-abilities.md): a call's class and method in one rule, id patterns, and `match.each` over every entry of a group in a docblock annotation.
- [Rutter author guide: references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md): reference rules on a parse tree, and the keys the engine does not run.
- [Rutter author guide: imports](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-imports.md): imports and bindings.
- [Rutter author guide: map rules](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md): map rules, which join what earlier passes found. Its follow steps are `edge`, `incoming_edge` (an edge walked from its target back to its sources), `ancestors`, `node`, `id_matches` (a `{name}` in its pattern is filled with that capture as literal text), `edge_attribute` (a value a file rule wrote on the edge just walked, as a capture), `place: edge` (what the fire makes sits at the lines of the edge just walked, not at the matched node), `in_table` (the walk goes on only when a capture is a key of a table, and with `value` brings the table's value in as a capture) and `try`: the steps inside a `try` and after it run from the current node, and if they reach nothing the later steps run with the captures it had, so a lookup that may fail (a method on an ancestor the map does not hold) leaves the end to `on_miss`. `match.unless` holds chains of the same steps, such as `unless: [[{node: 'my_module.again::{name}'}]]`, each run from the matched node with the captures of `where`; when any chain reaches a node, the rule makes nothing for that node. `match.unless_matched` holds chains run from the node `follow` reached, with the captures `follow` made, such as `unless_matched: [[{node: 'my_module.stop::{class}'}]]`; one that reaches a node blocks only that result. A chain sees only what the map held when the pass began. A map rule may emit one node with `resolution: runtime` beside it, to mark a place the code decides at run time; such a rule runs in one last pass.
- [Rutter author guide: Drupal](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-drupal.md): the PHP and Drupal rutters, read as worked examples.

[Bundled rutters](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutters.md) lists every rutter that ships with Periplus.

The [README](https://github.com/camoa/periplus/blob/v0.12.0/README.md) section "Write a rutter" and [CONTRIBUTING](https://github.com/camoa/periplus/blob/v0.12.0/CONTRIBUTING.md) give the loop: write the rutter in the
project's own `.periplus/packs` first, and map that project until the map holds what the code holds.

## Write a rule

1. Find the rutter that already covers the stack. Put the new rule in a rule file of that rutter,
   not in a new rutter: a new rule file inside the covering rutter adds to its rules and keeps one
   set of file types and folders.
2. Write one rule for one case. When a request holds several cases, write several rules, even where
   they emit the same type: in `php_basic`, `find_declarations.yaml` and `find_runtime_calls.yaml`
   each find `php.call_site` in their own way, and neither file's rules are stretched over the other's case.
3. Declare each node type and edge kind the rule emits, in that rule file or in a pack the rutter
   depends on. A rule may name only those types. Name a contributed-module type for its module, as `drupal.webform_handler` does, so a later `drupal_basic` type cannot collide.
   An edge end that names one type mints its id in that type's id namespace, not the kind's.
4. Pick the shape from the guide: a whole-file rule, a text rule, a binding rule, a reference rule
   or a map rule.
5. Set the confidence. Confidence is declared on the rule, not decided at runtime. A rule firing on
   an explicit declaration and a rule firing on a naming convention cannot emit the same
   confidence: the first is `declared`, the second `inferred`. A rule that links two things only
   because a name is written as text, such as a string equal to a known id, is `mentioned`.

Language-level knowledge lives in the language rutter, framework-level knowledge in the framework
rutter, and the framework rutter shares into the language rutter's lists through tables. Each
rule is small, covers one case, and adds to the others.

The example adds a rule file to `python_text` in a project that already holds the
[second-stack example](https://github.com/camoa/periplus/blob/v0.12.0/examples/second-stack) rutters. A module-level name in capitals is a constant only by convention,
so the rule is `inferred`:

<!-- example write-rule: .periplus/packs/python_text@0.1.0/rules/constants.yaml -->
```yaml
node_types:
- name: python.constant
  id_namespace: python.constant
rules:
- rule: constant
  reads: file
  in: [python]
  match: {file: '**', filetype: python, text: '(?m)^(?<name>[A-Z][A-Z0-9_]*)[ \t]*='}
  id: {template: '{module}.{name}'}
  emits: [{node: {type: python.constant}}]
  confidence: inferred
```

<!-- example write-rule: shop/limits.py -->
```python
RETRIES = 3
```

Check the rutter, then map the project; the map report's `not_executed` and `problems` should be empty:

<!-- nav-run -->
```console
$ periplus validate python_text
$ periplus map
```

## Close a gap through an internal node

Most gaps close with two rules. A file rule writes an internal node where the code names a thing:
a call site, a hub for a name, or a name guessed from how it is written. A map rule joins that
node to the real target, and only when the map holds the target. A target the map lacks leaves a
mark, an end with `on_miss: unresolved` or a referenced node: never silence, and never an invented
target. An end that leaves the mapped code takes `on_miss: unknown_boundary`; a rule that knows what
it reaches writes `boundary: {into: {template, type}, kind}` on the same end, into a type declared
`boundary: true`. Mark the node's type `internal: true`, so the written map leaves it out; the detail is in
[Internal node types](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md#internal-node-types), and the pattern in
[Join an internal node to its real target](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md#join-an-internal-node-to-its-real-target).

Copy from the bundled rule files `role/role_call.yaml` of `drupal_basic`, a role-name hub joined to
the role's configuration; `member/member_call.yaml` of `js_basic`, a member call joined to the
member function its script declares; and `edges/var_type_as_written.yaml` of `php_basic`, a name
kept as written and as resolved, joined to whichever the map holds.

No mark is removed unless the real target replaces it. No false edge is acceptable: narrow the
rule instead.

## Reach for an ability before a workaround

Each line is a shape, the old workaround it replaces, and the ability to write instead. None of
them needs the engine.

These abilities remove copies. They do not replace small rules. One way of writing a thing is
still one rule, and ten ways are ten rules that end at the same thing in the map. Keep two rules
apart when they differ in what they match, in the walk they follow, in the edge they make or in
what that edge means, even when their names look alike. A table row is right only for the same
rule repeated with another name.

- The fact sits on one line inside a large node, such as a route at line 1 of its file. Do not
  add an internal node only to carry the line. Add `place: edge` right after the step that walks
  the edge a file rule made at that line
  ([Map rules](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md#a-fire-at-the-line-of-the-edge-it-walked)).
- Several rules are copies of one rule: the same match, the same walk and the same edge, and
  only a name, or the type that name reaches, differs. Do not write one rule per row. Put the
  rows in a table, and look the capture up with
  `in_table: {table: <table>, capture: <name>, value: <new name>}`; an end may then take
  `types: ['{<new name>}']`. Every table value must be a type the edge kind allows. The step sits
  outside any `try`, and such an end takes no `boundary`
  ([Map rules](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md#a-table-in-place-of-one-rule-per-row)).
- A join shows that the code names no target. Emit one node with
  `attribute: {name: resolution, template: runtime}` beside it; such a rule runs in one last pass,
  so mark only what no later join could resolve
  ([Map rules](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-map-rules.md#mark-a-place-decided-at-run-time)).
- A docblock annotation holds a group of entries. Do not write a rule per key or per position.
  Use `match.each: <group>.*`, or `<group>.*.*` for every group, with `{key}`, `{value}`,
  `{group}` and `{enclosing_type}`; `normalize` on the id and the `to` end; a dotted
  `annotation_key`; and `to: {from: {annotation_key: <key>}}` for the id another key names
  ([Every entry of a group](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-abilities.md#every-entry-of-a-group-in-a-docblock-annotation)).
- A call is not the rule's business in a closure, an attribute or another tree node. Do not write
  a twin rule to catch it. Use `within` or `not_within` on the declaration or reference rule.
- A static call matters only for classes a table lists by full name. Use
  `in_table: {table: <table>, fill: qualified_name}` on the reference rule, so an aliased import
  still matches and any other class lists no row
  ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#a-name-tested-against-a-table-in_table-and-not_in_table)).
- The project folder is itself one unit, such as one module. Do not map from the parent folder.
  Use `root_name: <settings value>` on the path value that reads the unit's name, and set that
  value in the project's settings
  ([A project that is one unit at its root](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-text.md#a-project-that-is-one-unit-at-its-root)).
- A data edge must skip some values of a key, such as a value with a comma. Do not give the
  `pattern` a catch-all branch that fills nothing: each such value lists a false skipped row.
  Put globs on the value in the end's `where`, as
  `where: [{matches: '*+*'}, {not_matches: '*,*'}]`; a value they leave out lists no row
  ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#filtering-the-keys-of-a-list-form-edge-end)).
- A data rule's filter left out every value. The report lists it under Rules that fired and made
  nothing (`made_nothing`); check the filter against the files. A value the filter leaves out
  lists no skipped row by design, and neither does a null value, which counts as a key left out
  ([Two skipped rows](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-text.md#two-skipped-rows)).

`periplus validate <pack>` runs the checks `periplus map` runs, over every pinned rutter when the
project pins the one named. With `--format json`, a schema error in a `boundary` block carries a
`hint` with the shape to write. A settings value that is not text, as `8` or `true`, is refused
with exit 4: quote it. A tree node type or field a rule file or `pack.yaml` names that the grammar
does not define, such as a misspelt one, is refused with exit 26, and so is a supertype where a
node type is read. A field name is accepted in `body_child`, in `name_child` lists and in
`name_matches` without `nth`; a declaration rule's string `name_child` takes a field only.

## Keys that keep a rule small

Each key below has its detail in the guide section linked:

- `add_table_rows` in `pack.yaml` adds rows to a table a rutter this one depends on owns, and the
  owner's rules read them. Use it in place of copying the owner's rule. Inside a project,
  `periplus validate` reports rows that two pinned rutters add in conflict
  ([Adding rows to a table another rutter owns](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#adding-rows-to-a-table-another-rutter-owns)).
- An item of `skip_names` may be `{table: <name>}`, which skips the table's keys too. The skip
  list is checked before the test that the name is written, so a keyword such as `self` can be
  skipped ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md)).
- The `where` conditions `in_table: <table>` and `not_in_table: <table>` pass over a name that is
  not, or is, a key of the table; `{table: <table>, capture: <name>}` tests a named capture
  instead. Two small rules then split one shape
  ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#a-name-tested-against-a-table-in_table-and-not_in_table)).
  `{table: <table>, fill: enclosing_type}` tests the enclosing type's full name, and with `pattern` and `capture` a capture of it. On a reference rule, `fill: qualified_name` tests the name child resolved through the imports, the name the edge end reads.
- `name_matches: {child: <node type>, nth: 2, pattern: <regex>}` tests the second child of that node
  type, counted from 1, where a plain `child` reads the first. Use it when two children share a
  type and have no field name
  ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md)).
- The `where` conditions `within: [<node type>, ...]` and `not_within: [<node type>, ...]` on a
  declaration or reference rule pass a match only when one, or none, of the tree nodes from its parent up to
  its nearest holder, that holder included, has one of the types. Two rules then split a call in a
  method's body from one in a closure inside it
  ([The method around a match](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-abilities.md#a-field-resolved-through-the-imports-and-the-method-around-a-match)).
- `match.encloses_for: [<pack>]` on a declaration rule makes its node the start of that pack's reference-rule edges written inside it, in place of copying those rules ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#a-dependents-node-as-the-start-of-another-rutters-edges)).
- `on_miss_name: fallback`, on an end that holds `on_miss` and `fallback`, puts the miss mark
  under the fallback name ([Tree references](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#a-second-name-fallback-and-on_miss_name)).
- A declaration rule's `name_child` list is a path of one step or more; each step is a field, else
  the first named child of that node type, so `[name]` reaches a name with no field
  ([A name below the match](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-abilities.md#a-name-below-the-match-and-a-value-from-the-docblock)).
- A declaration rule's attribute `{name, template}` may name its id's sources, such as the group
  of a `{docblock: <pattern>}` source, to store a short text read from the source, like a
  docblock's summary line, cut at 300 characters
  ([An attribute on a declaration rule's node](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-references.md#an-attribute-on-a-declaration-rules-node)).
- On a call node without the field `call_arguments` names, the engine reads the arguments from
  its first named child of that node type
  ([A call's argument and its name](https://github.com/camoa/periplus/blob/v0.12.0/docs/rutter-author-guide-imports.md#a-calls-argument-and-its-name)).

## Start a rutter

Start a rutter only for a stack no rutter covers. For more rules on a covered stack, write a rule
file in its rutter instead.

1. Make the folder `.periplus/packs/<pack>@<version>` in the project, with a `pack.yaml` naming the
   pack, its version, its dependencies, its folders and its file types.
2. Add one rule file with the node types and the first rule. Start with order 1, the structure.
3. Pin `<pack>@<version>` in `.periplus/settings.yml`, beside the rutters the project already uses.

The example maps each reStructuredText page under `docs` as one node:

<!-- example new-rutter: .periplus/packs/rst_pages@0.1.0/pack.yaml -->
```yaml
pack: rst_pages
version: 0.1.0
depends: []
folders:
  pages: ./docs/**
files:
  types:
    rst:
      endings: [rst]
      reader: text
      path_values:
        page:
          pattern: '^(?<path>.+)\.rst$'
          template: '{path}'
```

<!-- example new-rutter: .periplus/packs/rst_pages@0.1.0/rules/pages.yaml -->
```yaml
node_types:
- name: rst.page
  id_namespace: rst.page
rules:
- rule: page
  reads: file
  in: [pages]
  match: {file: '**', filetype: rst}
  id: {template: '{page}'}
  emits: [{node: {type: rst.page}}]
  confidence: declared
```

<!-- example new-rutter: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - python_text@0.1.0
  - typer_text@0.1.0
  - speckitty@0.1.0
  - rst_pages@0.1.0
```

<!-- example new-rutter: docs/intro.rst -->
```rst
Introduction
============
```

Check the new rutter, then map; `periplus status` shows which rutters the project matched:

<!-- nav-run -->
```console
$ periplus validate rst_pages@0.1.0
$ periplus map
```

## Make a custom rutter

A custom rutter is a project's own rutter that extends a bundled one. It lives in the project's
`.periplus/packs`, the first folder Periplus searches for rutters, so it ships with the project and
needs no change to Periplus.

1. Pick the bundled rutter to extend; `periplus spec <pack>` prints what it declares.
2. Make `.periplus/packs/<pack>@<version>/pack.yaml` with `depends: [<bundled rutter>]`, without a
   version. The custom rutter may then use the bundled rutter's file types, folders and node types.
3. Write its rules in rule files, as in "Write a rule".
4. Pin both rutters in `.periplus/settings.yml`.

The example extends `yaml_basic`, which claims the YAML file endings, to map a service file:

<!-- example custom-rutter: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - yaml_basic@0.1.0
  - app_config@0.1.0
```

<!-- example custom-rutter: config/services.yml -->
```yaml
name: billing
image: billing:1.4
stack: shop
```

<!-- example custom-rutter: .periplus/packs/app_config@0.1.0/pack.yaml -->
```yaml
pack: app_config
version: 0.1.0
depends: [yaml_basic]
folders:
  app_config: ./config
```

<!-- example custom-rutter: .periplus/packs/app_config@0.1.0/rules/services.yaml -->
```yaml
node_types:
- name: app.service
  id_namespace: app.service
edge_kinds:
- kind: part_of
  from: app.service
  to: app.service
rules:
- rule: service
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml}
  id: {from: file_stem}
  emits:
  - node: {type: app.service}
  - attribute: {name: image, from: {key: image}}
  confidence: declared
- rule: service_in_stack
  reads: file
  in: [app_config]
  match: {file: services, filetype: yaml}
  id: {from: file_stem}
  emits: [{edge: {kind: part_of, from: this_node, to: {from: {key: stack}}}}]
  confidence: declared
```

Check the custom rutter, then map; the node's provenance names `app_config`:

<!-- nav-run -->
```console
$ periplus validate app_config
$ periplus map
```

## Measure what the rule added

Report what a rule added as numbers read from two maps, never as a number predicted from the rows
the rule would match. A prediction counts every row the rule fires on; a correct edge may already
sit beside each false one, so the map can gain far fewer edges than the rule fires on.

1. Keep a copy of the map before the rule. Copy `.periplus/map.json` to a path outside the project:
   the folder you name or, by default, the system temp folder under a `periplus` subfolder named
   after the project folder. Say the path after you write it.

   ```console
   $ mkdir -p /tmp/periplus/<project-folder> && cp .periplus/map.json /tmp/periplus/<project-folder>/before.json
   ```
2. Write or change the rule, check it with `periplus validate`, and run `periplus map`.
3. Run the block with the copy as `sys.argv[1]`, the live `.periplus/map.json` as `sys.argv[2]`
   and, to list what one rule made, `<pack>/<rule>` as `sys.argv[3]`. It prints `Measured`, one
   line per changed count of `counts.nodes_by_state`, `counts.nodes_by_type` and
   `counts.edges_by_kind`, the nodes and edges added, and with a rule the nodes and edges whose
   provenance names it.

   Save the gap-read block below to a file, such as `/tmp/periplus/<project-folder>/gap_read.py`,
   then run it with the two map paths and the optional rule:

   ```console
   $ python3 /tmp/periplus/<project-folder>/gap_read.py /tmp/periplus/<project-folder>/before.json .periplus/map.json [<pack>/<rule>]
   ```

Read bundled rules through `periplus status` (the pack roots and the matched rutters with paths)
and `periplus spec <pack>`, never through a repository path.
The block below does not copy the map: make the step 1 copy first, or `periplus map` overwrites
the before map.

<!-- nav-run -->
```console
$ periplus status
$ periplus spec python_text
$ periplus map
```

<!-- gap-read -->
```python
import json
import sys


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


before, after = load(sys.argv[1]), load(sys.argv[2])
rule = sys.argv[3] if len(sys.argv) > 3 else None
print("Measured")
for group, key in (
    ("state", "nodes_by_state"),
    ("type", "nodes_by_type"),
    ("kind", "edges_by_kind"),
):
    was, now = before["counts"].get(key, {}), after["counts"].get(key, {})
    for name in sorted(set(was) | set(now)):
        a, b = was.get(name, 0), now.get(name, 0)
        if a != b:
            print(f"{group}  {name}  {a}  {b}  {b - a:+d}")
old_nodes = {n["id"] for n in before["nodes"]}
old_edges = {(e["from"], e["kind"], e["to"]) for e in before["edges"]}
print("added nodes ", len([n for n in after["nodes"] if n["id"] not in old_nodes]))
print("added edges ", len([e for e in after["edges"] if (e["from"], e["kind"], e["to"]) not in old_edges]))
if rule:
    pack, _, name = rule.partition("/")

    def named(item):
        return any(p.get("pack") == pack and p.get("rule") == name for p in item["provenance"])

    for node_id in sorted(n["id"] for n in after["nodes"] if named(n)):
        print(f"node  {node_id}")
    for row in sorted((e["from"], e["kind"], e["to"]) for e in after["edges"] if named(e)):
        print("edge  " + "  ".join(row))
```

## Offer the next rule

After the measurement, read what is left and offer one rule per turn until the person says stop or
the gap is accepted.

1. Run `periplus map --format json` and read `skipped` for the rows whose `rule` names the new
   rule: each is a match the rule could not turn into a node or edge, with its reason.
2. Read the `edge  <from>  <kind>  <to>` lines of the measurement. Run
   `periplus find :: --limit 0 --no-edges --format json` and look up the `to` ids there: the referenced and
   unresolved nodes the new edges end on are what the next rule has to define.
   An end that misses only because the stack tries a second name can list that second resolution
   in `fallback`, run on the name as written after the first name is settled: under `php_basic`,
   whose identity resolves `helper()` in namespace `App` to `App\helper`, `fallback: [as_written]`
   alone lands the call on `App\helper`, else on `helper`, and `on_miss` applies under `App\helper`
   when neither is mapped. With `on_miss_name: fallback`, as `php_basic` writes it, the mark falls
   under `helper` instead, the likelier miss for a global function. A pack whose identity does not prefix the namespace writes
   `resolve: [prefix_with: namespace]` beside it.
3. Offer one next rule from those rows, in plain words, and write it only when the person agrees.

<!-- nav-run -->
```console
$ periplus map --format json
$ periplus find :: --limit 0 --no-edges --format json
```

## Stop with an accepted unknown

The loop stops on the person's word, or on an entry under `accepted_unknowns` in
`.periplus/settings.yml`. An entry holds `id`, `rule`, `reason`, `accepted_by` and `accepted_on`;
the commented stub in the settings file shows the shape. Name the entry as the stop, add it only
when the person accepts the gap, and offer no further rule for it.

## Draft the upstream issue

When `periplus validate` or `periplus map` refuses a shape with a message, or a bundled rule made a
wrong node or edge (its provenance names the bundled rutter), the fix belongs in the bundled
rutter, not in the project's rutter. Never work around a bundled rule's defect inside the project
rutter. The same draft serves a rule any project on the stack could use, as a contribution.

Write the draft to a file outside the project, in the scratch folder from the measurement, and
say the path. Never file the issue. Five parts, in this order:

1. The rule name and the rutter version, from the `packs` list of the map file.
2. One minimal example of the shape, written fresh. Quote no site file.
3. The measured counts, from the measurement.
4. The engine message, verbatim.
5. A link to [When a gap is the engine's](https://github.com/camoa/periplus/blob/v0.12.0/docs/map-report-guide.md#when-a-gap-is-the-engines).
