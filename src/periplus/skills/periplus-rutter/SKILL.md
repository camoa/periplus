---
name: periplus-rutter
description: Writes or changes a Periplus rutter, the pack of data that tells Periplus how to find one stack's things in real files. Use when the user says the map misses something, add a rule, support this framework, or map this stack, to start a rutter for a new stack, or to make a custom rutter in a project's .periplus/packs that extends a bundled one. Each task ends with periplus validate and periplus map, one map per batch of rules.
---

# Writing a Periplus rutter

## Standing rules

1. Rules are small and add to each other: one rule solves one case, and several cases are several rules. Split by rule file inside one rutter, never by adding rutters for one stack; a new rutter repeats the file types and folders the covering one already holds, and a small rule can be read, tested and removed alone. A case is not a literal: four files that differ only in a quoted key are one rule with an alternation.
2. A rutter reads in passes by depth: order 1 is the structure, order 2 one layer inside each class as nodes at their lines, order 3 joins in the map with map rules. Each pass reads what the one before it found, so no rule has to look a thing up itself.
3. There is no stack knowledge in the engine: a new stack is a rutter, never engine code, even where a request seems to ask for engine code. When rules cannot express a pattern, the engine gains a general ability that every rutter can use, so a third-party rutter can do all a built-in one does.
4. Probe before saying a rutter cannot do something: write two formulations of the rule, run each, and quote the engine's message for each before you call it an engine gap. A guess about the format's limits has been wrong before; the message is the evidence. A text rule on a method call, written because a variable argument seemed to leave no row, is the misreading: a reference rule lists that call under `skipped`.
5. A rutter meant for others never names the project it was built on, in its code, rules, examples or prose. The name leaks the project and ties the rule to one site.

## What a rutter is

A rutter is a folder `<pack>@<version>` of YAML: a `pack.yaml` manifest, and rule files that
declare node types and edge kinds and hold rules. The engine runs the rules over the project's
files and writes `.periplus/map.json`. A project keeps its own rutters in `.periplus/packs` and
pins them in `.periplus/settings.yml`. Use this skill to add a rule to a rutter, to start a rutter
for a new stack, or to make a custom rutter that extends a bundled one.

## The work loop

1. Look at the code. Find two or three real places that hold the shape, and note the file, the
   line and the text. Ask the map what it already holds for the shape: `periplus find --type <type>`,
   `periplus legend --type <type>` and `periplus show <id>`. Never parse `map.json` by hand.
2. Find the rutter that already covers the stack: `periplus status` lists the pinned rutters and
   their folders, and `periplus spec <pack>` prints each name a rule of that rutter may use. Put
   the new rule in a rule file of that rutter.
3. Write the smallest rule for one case. Declare each type and kind it emits.
4. Run `periplus validate <pack>`. Read each message; it names the fix.
5. Run `periplus map`, once per batch of rules.
6. Read the report: `not_executed` and `problems` empty, the rule's fires under Rules executed,
   and its rows under `skipped`.
7. Compare the map before and after, as [Measure what the rule added](#measure-what-the-rule-added)
   says, and check a few new edges against the code: `periplus find --type <new type>` lists
   them, and `periplus show <id>` prints each with its line.
8. Offer the next rule, one per turn, until the person says stop.

The [README](https://github.com/camoa/periplus/blob/v0.17.0/README.md) section "Write a rutter" and [CONTRIBUTING](https://github.com/camoa/periplus/blob/v0.17.0/CONTRIBUTING.md) give the loop: write the rutter in the
project's own `.periplus/packs` first, and map that project until the map holds what the code holds.

## Which kind of rule

| The fact is | Write | Read |
|---|---|---|
| in one file, found by a pattern over its text | a text rule | [text and data rules](references/text-and-data-rules.md) |
| in a YAML or JSON file, under a key | a data rule | [text and data rules](references/text-and-data-rules.md) |
| one node per file, named by its path | a whole-file rule | [text and data rules](references/text-and-data-rules.md) |
| in code a grammar parses: a declaration or a use, such as a call | a tree rule | [tree rules](references/tree-rules.md) |
| a PHP attribute, `#[X(...)]`, or a docblock annotation, `@X(...)` | an attribute or annotation rule | [tree rules](references/tree-rules.md#attribute-and-annotation-rules) |
| a link between things found in different files | a map rule, which reads the map, not files | [map rules](references/map-rules.md) |
| a thing a name convention found that other code shows is something else | a withhold rule, a map rule that takes it back | [map rules](references/map-rules.md#withhold-rules) |
| something the framework or a contributed module defines and the project's code uses, such as a core service, hook or event | a `boundary` group listing each name, a table for each fact a join needs, read with `in_table`, and `on_miss: unresolved` on the edge; a contributed module's names in that module's rutter, added with `add_table_rows`; never a rule that reads the framework's or the module's files, which stay outside the map | [rutter-manifest](references/rutter-manifest.md#list-what-the-framework-defines), [map rule steps](references/map-rule-steps.md#in_table); `drupal_basic`'s `core_services`, `core_hooks` and `core_events`; `webform_basic`'s `webform_services` |

A rule emits nodes or edges, never both. Set its confidence on the rule: `declared` when the file
states the thing, `inferred` when a convention or a resolved reference gives it, `mentioned` when
the link rests only on a name written as text. A rule firing on an explicit declaration and a rule
firing on a naming convention cannot emit the same confidence.

## Declare what a rule emits

Each node type and edge kind a rule emits is declared in its rule file, or in a rutter it depends
on. Name a type for its stack, as `shop.order`. Give every edge kind a `cause`: every walk
(`neighbors`, `affected`, `depth`, `reach`, `slice`, `only`, `hubs`) follows edges by cause, and a
kind without one is walked by its raw direction, wrong whenever its `to` end is the one that acts.
Add `groups`, `realizes` and a `description` where they apply. The keys and a worked example are in
[declare-types-and-kinds](references/declare-types-and-kinds.md).

## Write a rule

Several cases are several rules, even when they emit one type: in `php_basic`,
`find_declarations.yaml` and `find_runtime_calls.yaml` each find `php.call_site` in their own way.
The example adds a rule file to `python_text` in a project that already holds the
[second-stack example](https://github.com/camoa/periplus/blob/v0.17.0/examples/second-stack) rutters. A module-level name in capitals is a constant only by convention,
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

## A rule never guesses

A rule states only what the project's code writes or what a rutter lists: a table, a boundary
list, a name list, a framework's placeholder pattern. It guesses when it makes a node, or picks a
target, a type or an owner, from a naming pattern, a position or a likeness with nothing written
and nothing listed behind it. Remove such a rule; never add one. A written name no rule lists stays
unresolved, and a name a variable holds is an unknown boundary: that find shows a missing rutter or
list entry, and it is the map working.

Right: a step's first part names a task only when the table lists it. Wrong: the same rule without
`in_table`, which turns `clean_cache` into a task `clean` that nothing names.

```yaml
- rule: step_runs_listed_task
  reads: map
  match:
    node_type: chores.step
    where:
    - {id_matches: '^chores\.step::(?<task>[a-z]+)_\w+$'}
    - {in_table: {table: tasks, capture: task}}   # drop this line and the rule guesses
  emits: [{edge: {kind: runs_task, from: this_node, to: {template: '{task}', type: chores.task}}}]
  confidence: inferred
```

With `tables: {tasks: {build: build, deploy: deploy}}` and `step build_site`, `step clean_cache`
in a `.chore` file, the right shape gives one edge, to the boundary node `chores.task::build`. The
wrong shape adds an edge to `chores.task::clean`, which nothing lists or writes.

## Close a gap through an internal node

Most gaps close with two rules. A file rule writes an internal node (a type with
`internal: true`) where the code names a thing: a call site, or a hub for a name. A map rule joins
it to the real target, only when the map holds the target. A target the map lacks leaves a mark,
an end with `on_miss: unresolved`; an end that leaves the mapped code takes
`on_miss: unknown_boundary`. Never invent a target, and never drop the call in silence. No mark is
removed unless the real target replaces it. No false edge is acceptable: narrow the rule instead.
The pattern, and bundled rule files to copy, are in
[map rules](references/map-rules.md#join-an-internal-node-to-its-real-target).

## Reach for an ability before a workaround

None of these needs the engine. They remove copies; they do not replace small rules. Keep two
rules apart when they differ in what they match, in their walk, or in the edge they make.

| You want | Reach for | Read |
|---|---|---|
| a link that runs the right way in every walk | `cause` on the kind | [declare-types-and-kinds](references/declare-types-and-kinds.md#why-cause-decides-every-walk) |
| a thing that belongs to a container, or a concrete form of a declared one | `groups`, `realizes` | [declare-types-and-kinds](references/declare-types-and-kinds.md#edge-kinds) |
| a mark a reader sees beside a node | a declared attribute with `mark` | [declare-types-and-kinds](references/declare-types-and-kinds.md#node-attributes) |
| the map split into one sheet per module, plugin or package | `units` | [declare-types-and-kinds](references/declare-types-and-kinds.md#units) |
| a member found on a class or its nearest ancestor | `ancestors` | [map-rule-steps](references/map-rule-steps.md#ancestors) |
| a lookup that may fail and must still leave a mark | `try`, with a default captured before it | [map-rule-steps](references/map-rule-steps.md#try) |
| candidates a climb must pass over | `not` | [map-rule-steps](references/map-rule-steps.md#not) |
| a rule that must not fire where another node exists | `unless`, or `unless_matched` per result | [map-rule-steps](references/map-rule-steps.md#unless-and-unless_matched) |
| the fact at the line of the edge walked, not the node | `place: edge` | [map-rule-steps](references/map-rule-steps.md#edge_attribute-and-place-edge) |
| a value a file rule wrote on an edge | `edge_attribute` | [map-rule-steps](references/map-rule-steps.md#edge_attribute-and-place-edge) |
| one rule in place of one per name or type | `in_table` with `value` | [map-rule-steps](references/map-rule-steps.md#in_table) |
| the nearest folder or dotted name at any depth | `prefixes`, with `every`, `join`, `rest` | [map-rule-steps](references/map-rule-steps.md#prefixes) |
| an id another capture names, as text | `{name}` in `id_matches` | [map-rule-steps](references/map-rule-steps.md#node-and-id_matches) |
| a mark where an expected edge is missing | an attribute-only map rule with `unless` | [map rules](references/map-rules.md#say-where-an-expected-edge-was-not-found) |
| a place the code decides at run time | `resolution: runtime` beside one node | [map rules](references/map-rules.md#mark-a-place-decided-at-run-time) |
| take back what a name convention found | a withhold rule, and `yields_to` on rules meant to lose it | [map rules](references/map-rules.md#withhold-rules) |
| one fire per item of a list in one value | `split`, with `item` when items hold the separator | [one-fire-per-item](references/one-fire-per-item.md) |
| one fire per entry, child, docblock line or annotation entry | `match.each`, docblock `each: true` | [one-fire-per-item](references/one-fire-per-item.md) |
| records with no key of their own | `{line}` in the id | [one-fire-per-item](references/one-fire-per-item.md#line) |
| two nameless declarations on one line | `{column}` beside `{line}` in a declaration rule's id | [one-fire-per-item](references/one-fire-per-item.md#column) |
| a match only inside, or outside, some code | `within`, `not_within`, `{type, field, direct}` | [tree-rules](references/tree-rules.md#pass-a-match-only-inside-or-outside-some-code) |
| two operators of one node type told apart | `with: {field, kind, text}`, with `{name}` | [tree-rules](references/tree-rules.md#with-test-another-child-of-that-node) |
| a name tested against a table, or the second child | `in_table`, `fill`, `name_matches` with `nth` | [tree-rules](references/tree-rules.md#name-tests) |
| a call's argument, a second name, a dependent's start | `{argument: N}`, `fallback`, `encloses_for` | [tree-rules](references/tree-rules.md#ends-of-a-reference-rule) |
| two imports of one short name in separate tables, as `use function` | `bind.table` and `keep_when_field_matches` on an imports entry, `imports_table` on the end | [tree-rules](references/tree-rules.md#ends-of-a-reference-rule) |
| code nested in a method or in an anonymous class | a holder rule whose id names `enclosing_type` | [tree-rules](references/tree-rules.md#code-nested-in-a-method-or-a-nameless-class) |
| a grammar key the bundled rutter lacks | `files.extends` and the key in your manifest | [tree-rules](references/tree-rules.md#grammar-keys-in-a-rutter-you-extend) |
| a document named by one of its own keys, not by its file | `id: {from: {key: a.b}}` in a data rule | [text-and-data-rules](references/text-and-data-rules.md#a-document-that-writes-its-own-name) |
| a name the rule computes, on a data end | `values`, `file_stem`, `key` | [text-and-data-rules](references/text-and-data-rules.md#values-a-rule-computes) |
| a part of a value moved, as `ab-cd` to `cd.ab` | captures in the template, not `$1` | [text-and-data-rules](references/text-and-data-rules.md#normalize) |
| some values of a data key skipped | `where` globs on the end | [text-and-data-rules](references/text-and-data-rules.md#skip-some-values-of-a-data-key) |
| a project that is one unit at its root | `root_name` | [text-and-data-rules](references/text-and-data-rules.md#a-project-that-is-one-unit-at-its-root) |
| a pattern that cannot run away, after exit 36 | linear patterns, `pattern_time_limit` | [text-and-data-rules](references/text-and-data-rules.md#patterns-that-cannot-run-away) |
| `periplus init` to pin a new rutter | `detect`, `folder_candidates` | [rutter-manifest](references/rutter-manifest.md#start-a-rutter-that-init-finds) |
| rows added to another rutter's table | `add_table_rows` | [rutter-manifest](references/rutter-manifest.md#tables) |
| a walk that crosses from one stack into another, as a front end into its back end | a third rutter with one shared node type and `cause: from` kinds | [joining-two-stacks](references/joining-two-stacks.md) |
| to know what a refusal or exit code means | the table of exit codes | [refusals](references/refusals.md) |
| to know what a report part tells you | the report parts, in order | [reading-the-report](references/reading-the-report.md) |

## Start a rutter

Start a rutter only for a stack no rutter covers. For more rules on a covered stack, write a rule
file in its rutter instead.

1. Make `.periplus/packs/<pack>@<version>/pack.yaml` with the name, version, dependencies,
   folders and file types. Add `detect`, so `periplus init` pins it in other projects. A file
   type read as a tree pins its grammar in full, as [tree-rules](references/tree-rules.md#pin-the-grammar)
   shows, with names taken from the grammar's own package, not from memory.
2. Add one rule file with the node types and the first rule. Start with order 1, the structure.
3. Pin `<pack>@<version>` in `.periplus/settings.yml`, beside the rutters the project uses.
4. Run `periplus validate <pack>`, then `periplus map`.

A worked example is in [rutter-manifest](references/rutter-manifest.md#start-a-rutter-that-init-finds).

## Make a custom rutter

A custom rutter is a project's own rutter that extends a bundled one, in `.periplus/packs`. Give
it `depends: [<bundled rutter>]` with no version; it may then use that rutter's file types,
folders and node types. Pin both rutters. A folder the custom rutter names again replaces the
bundled value. Two sibling rutters that each give a folder of a rutter below both a value add
them up; with no such rutter below both, `periplus map` stops with exit 18. A worked example is in
[rutter-manifest](references/rutter-manifest.md#make-a-custom-rutter-that-extends-a-bundled-one).

## Measure what the rule added

Report what a rule added as numbers read from two maps, never as a number predicted from the rows
the rule would match: a correct edge may already sit beside each false one.

1. Before the batch, save the map as one file under `.periplus/`:
   `periplus single --out .periplus/before.json`. Say the path.
   `periplus map` overwrites the map. Never copy `.periplus/map.json` or `.periplus/map/` by hand.
2. Write the batch's rules, running `periplus validate <pack>` after each, then `periplus map` once.
3. Run `python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py .periplus/before.json .periplus/map.json [<pack>/<rule>]`.
   It prints each changed count by state, type and kind, the nodes and edges added, and with a
   rule the nodes and edges whose provenance names it.
4. `periplus diff .periplus/before.json .periplus/map.json --by-rule --limit 0`
   lists, under each `<pack>/<rule>`, what it added, removed or changed.

## Offer the next rule

1. Run `periplus map --format json` and read `skipped` for the rows whose `rule` names the new
   rule: each is a match the rule could not turn into a node or edge, with its reason.
2. Run `periplus find :: --limit 0 --no-edges --format json` and look up the `to` ids of the new
   edges: the referenced and unresolved nodes are what the next rule has to define.
3. Offer one next rule from those rows, in plain words, and write it only when the person agrees.

## Stop with an accepted unknown

The loop stops on the person's word, or on an entry under `accepted_unknowns` in
`.periplus/settings.yml`. An entry holds `id`, `rule`, `reason`, `accepted_by` and `accepted_on`;
the commented stub in the settings file shows the shape. Add it only when the person accepts the
gap, and offer no further rule for it.

## Draft the upstream issue

When `periplus validate` or `periplus map` refuses a shape with a message, or a bundled rule made a
wrong node or edge (its provenance names the bundled rutter), the fix belongs in the bundled
rutter. Never work around a bundled rule's defect inside the project rutter. Write the draft to a
file outside the project, in the scratch folder from the measurement, and say the path. Never file
the issue. Five parts, in this order:

1. The rule name and the rutter version, from the `packs` list of the map file.
2. One minimal example of the shape, written fresh. Quote no site file.
3. The measured counts, from the measurement.
4. The engine message, verbatim.
5. A link to [When a gap is the engine's](https://github.com/camoa/periplus/blob/v0.17.0/docs/map-report-guide.md#when-a-gap-is-the-engines).

## The full guides

The [rutter author guide](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide.md)
and its pages on [text](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-text.md),
[abilities](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-abilities.md),
[references](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-references.md),
[imports](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-imports.md),
[map rules](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-map-rules.md) and
[the Drupal rutters](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutter-author-guide-drupal.md)
hold every detail and edge case. [Bundled rutters](https://github.com/camoa/periplus/blob/v0.17.0/docs/rutters.md)
lists every rutter that ships with Periplus.
