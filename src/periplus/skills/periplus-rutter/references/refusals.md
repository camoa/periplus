# What `periplus validate` and `periplus map` refuse

`periplus validate <pack>` runs every check `periplus map` runs before it reads a source file.
When the project pins the rutter, it checks every pinned rutter, with the project's settings. Run
it after each rule; it reads no source file. Each problem prints its exit code, the file, and a
message that says what is wrong and, most often, what to write instead. Read the message before
changing anything. Fix schema errors first: a rutter with one gets no rule checks until it is
fixed. A schema error prints a value that is not text as JSON, as `null` for an empty value. With
`--format json`, a schema error in a `boundary` block carries a `hint` with the shape to write.

| Exit | Meaning | What to do |
|---|---|---|
| 4 | a settings file cannot be read, or a settings value is not text, as `8` or `true` | quote the value |
| 5 | a pin in the settings matches no rutter folder | fix the pin, or run `periplus update` after an upgrade |
| 6 | a pin matches a rutter in two folders | remove one copy |
| 11 | a `pack.yaml` cannot be read | fix the YAML the message names |
| 12 | `depends` names a rutter no folder holds | fix the name, or add the rutter |
| 13 | `depends` names a rutter two folders hold | remove one copy |
| 14 | the `depends` chain loops | break the loop |
| 15 | the rutter named on the command line is not found | check the name with `periplus status` |
| 16 | a file disagrees with the schema | fix the key at the pointer the message names |
| 18 | a folder is unknown, loops, leaves the project, or two rutters give it values that do not add up | declare the folder, or see [When two rutters give one folder a value](rutter-manifest.md#when-two-rutters-give-one-folder-a-value) |
| 19 | rule files disagree: one edge kind declared two ways, an attribute written where its declaration does not allow it, a setting that a path value also gives | make the declarations agree |
| 19 | a rutter declares a file type for an ending a rutter it loads with already claims, read the same way | delete the type; write the name the message ends with in `match.filetype` |
| 20 | a data file cannot be parsed | fix the file, or exclude it |
| 21 | two rules gave one id types on no one chain | narrow one rule's id, or declare one type with `parent` |
| 22 | an edge end has a type the kind does not allow | narrow the rule, or add the type to the kind's `from` or `to` |
| 23 | a rule emits a type no rutter it can see declares, or a table row names one | declare the type, or fix the name |
| 24 | a rule emits an edge kind no rutter it can see declares | declare the kind, or fix the name |
| 25 | two rules of one rutter share a name | rename one |
| 26 | a rule has a shape the engine cannot run, or the settings lack a value a rutter declares | read the message; it names the key |
| 28 | the grammar a rutter pins is missing, another version, or cannot be imported | run `periplus grammars install`; for `cannot be imported`, fix `module` or `function` |
| 33 | `periplus map` selected no file | point `folders` at the code |
| 36 | one match of a pattern ran past `pattern_time_limit` | rewrite the pattern, as [Text, data and whole-file rules](text-and-data-rules.md#patterns-that-cannot-run-away) says |

## Messages, as printed

A schema error, here a rule that emits a node and an edge at once:

```text
rules/blog.yaml  $.rules[12].emits[0]  required  'edge' is a required property
```

A type, a kind and a rule name, each planted wrong in one rule file:

```text
error 23: blog/rules/hooks.yaml: the rule registered emits the type blog.registry, which neither blog nor a rutter it depends on declares
error 24: blog/rules/hooks.yaml: the rule hook_runs_fn emits the edge kind run, which neither blog nor a rutter it depends on declares
error 25: blog: the rule fn is written 2 times, in rules/hooks.yaml, rules/hooks.yaml
```

Two rules that give one id two types, and an edge whose end has the wrong type:

```text
error 21: inv.item::bolt was found as inv.item, inv.part, which do not lie on one type chain; made by inv/item at notes/stock.note:1, inv/part at notes/stock.note:2; two things share one id: either a rule's id reaches too wide, or the types need one parent
error 22: the edge kept_with from inv.item::bolt to inv.item::shelf needs inv.item::shelf to be one of inv.item, and it is inv.bin; made by inv/kept_with at notes/stock.note:1; the types the kind kept_with declares in inv at its to end do not allow inv.bin: either the rule reaches too wide, or the kind is declared too narrow
```

A custom rutter that declares its own text type for `.yml` beside `drupal_basic`:

```text
error 19: the file ending yml is claimed for different file types read as text: badges_yml in shop_badges/pack.yaml; drupal_yml_text in drupal_basic/pack.yaml; keep one type: a rule reads these files as filetype: drupal_yml_text
```

Exit 26 messages read `the rule <name> cannot be executed: <reason>`. [Follow steps](map-rule-steps.md#when-a-step-is-refused)
shows three for map rules. A tree rule that names a field the node type lacks reads:

```text
kit/rules/settings.yaml: the rule reads_setting cannot be executed: not_within names the field body, which assignment_statement does not have in the go grammar
```

## Refusals an author meets often

- A `normalize` step whose `with` names a group of its pattern, as `$1`: exit 26. Capture the
  parts in the rule's pattern and write them in the template.
- A name the engine gives used for a value, as `line` or `file_stem`, for a group of a tree rule's
  docblock or `match.each`, as `line`, or `index` beside `split` or `match.each`: refused at load.
  A text rule's capture named `line` or `file_stem` wins over the engine's.
- A map rule template that names `{line}`, an attribute's template included: refused, since a
  map rule's fire has no one line.
- A template that names `{column}` anywhere but a declaration rule's id, or there with a docblock
  source's `each`: refused at load. A source of a declaration rule's id, or a group of its
  docblock, named `column` is refused too.
- `id: {from: {key: a.b}}` with a star in the path, with a `template` that does not name `{value}`,
  or on a rule that is no data rule; and a data rule's edge with `this_node` at neither end:
  refused at load.
- `line` or `values` on a map rule, an `id` on a map rule that emits no node, or a `template` beside
  the `from` of an attribute in an attribute or annotation rule: refused at load, since that kind of
  rule reads none of them.
- `imports_table` on a template end, or an end from a call's argument, with no `resolve` or
  `fallback`: refused at load, since only those steps read the table there.
- An imports entry's `keep_when_field_matches` with a fact the entry does not declare or a pattern
  that does not compile, and a `from_first_clause` fact neither `skip_when_field_set` nor
  `keep_when_field_matches` reads: exit 26, naming the entry and the file.
- `split.on` or `item` that can match empty text: refused before any file is read.
- A template end that writes a whole id, as `go.struct::{t}`, under a namespace no type the end
  allows has: exit 26, "the template at the to end of <kind> names the id namespace <namespace>,
  which no type the end allows has". Such an end, or a bare template with its one `type`, makes a
  node of the type its namespace names, whatever the kind's other types.
- An end with no `type` or `types` whose namespace two of the kind's types share, off one type
  chain: exit 26, "... names the id namespace <namespace>, which <A> and <B> share and which lie
  on no one type chain: name the end's type with type or types". A declaration rule's
  `{from: qualified_name}` end and an annotation rule's template end take `type` too.
- An end that lists types sharing no parent type with an id namespace, with no `on_miss_type`: exit
  26, "... so an end no rule finds has no type: name it with on_miss_type". Declare an `abstract`
  parent for them, or add the key. An `on_miss_type` off every chain the kind allows, without an id
  namespace, or in an end with no `type` or `types`: exit 26 too.
- A `name_matches` pattern alone beside a `name_child` path: exit 26; write the condition as
  `{child, pattern}`.
- `tested`, `not_tested`, `bound_by`, `maybe_bound_by` or `ever_bound_by` in a declaration rule, or
  under a grammar whose manifest has no `grammar.flow`: exit 26. So is a capture `as` the rule has.
- Two `within` conditions that name only holder types and share none: exit 26, since the climb
  stops at the nearest holder.
- A reference rule's template end with a group that took no part fills it as empty when another
  group it names took part; one that still lacks a value lists "the code does not
  say the <names> of <the name as written>", or "this code is in no type the map holds" for
  `enclosing_type`.
- A withhold rule that follows a kind only map rules make: `periplus validate` names the rule and
  the map rules that make the kind.
- A `match.file` pattern that holds a `/`: `periplus validate` names the rule. A name is matched
  without its folder, so the pattern selects no file; name the folder with `in`.
- `identity` or a grammar key in a rutter that declares no file type read as a tree: refused, since
  no grammar reads it.

## When the message is the engine's

Write two ways of the rule, run each, and quote each message before you call a gap the engine's.
A guess about the format's limits has been wrong before.
