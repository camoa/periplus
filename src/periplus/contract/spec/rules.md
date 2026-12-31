# The rules

Sixteen rules. Every one came from something breaking, and the evidence is beside it.

They are here because the format was proved across five packs — `php`, `yaml`, `go`,
`drupal`, `twig` — and what made that work is not the schema's field list. It is these.

---

## 1. A rule fills the same few slots, and none of them names a language

```
rule         its own name, recorded as provenance on everything it produces
reads        file, or map
in           named folders — only when it reads files
match        one kind, plus a where list
id           where the id comes from, and how it is reshaped
emits        node, edge, attribute, binding, or withhold
confidence   declared, inferred, or mentioned
```

Three more keys serve one shape each: `values`, texts a text or data rule computes before its id;
`line`, on a text rule, the capture whose line the fire sits at; and `yields_to`, on a map rule, the
withhold rules it expects to lose nodes to. The schema also accepts the emits `type` and `role`,
which the engine does not run. A rule that finds a PHP class, a YAML mapping entry, a Go interface
and a Drupal block plugin has the same shape in all four cases.

**The test applied to every proposed key:** can it be stated without naming a language or a
language construct? `deriver_argument`, `unwrap: constructor_arg_0` and
`alter_hook_definition_key` all failed it and were removed. Those belong in the values a pack
writes.

---

## 2. Two relationships, and `reads` is the whole of it

```
supplementary   independent. each rule finds the thing on its own.
complementary   dependent.   the second reads what the first produced.
```

`reads: file` and `reads: map` make that mechanical, and it is the only ordering the engine
ever needs. No weights, no numbers — Drupal's own weight systems show where numbers end up,
with everything at `-49` beside a comment explaining why it is not `-50`.

**It tracks how explicit a language is, not where a pack sits.** PHP writes `extends` and
`implements` at the declaration site, so 21 of its 21 rules read files and none reads the
map. Go states no interface relationship anywhere, so it needs map rules — and Go is a base
pack with nothing beneath it.

```
php     21 file rules    0 map rules
yaml     1              0
go       6              2
drupal  32             16
```

---

## 3. Merging is an outcome of matching ids, not a property of rules

Two rules land on one node **only if both extract the same id**. If they do not, the map
grows two nodes for one thing, looks fully populated, and nothing errors.

> The PHP pack's identity was `parts: [namespace, declared_name]` — right for a class, wrong
> for anything inside one. Run against a real module it merged four different `build()`
> methods on four different classes into one node. No error, no warning.

The failure modes differ, which is why the two names in rule 2 are worth having. Lose a
supplementary rule and the node still arrives by the other route — what is lost is the link.
Lose a complementary rule and the thing never appears.

---

## 4. Identity is a named source, optionally reshaped

```
from        a named source: a file stem, a matched argument, a captured value
pattern     optional. searched in that source; its named captures become parts
template    optional. assembles the parts into the id
normalize   optional. declared substitutions
```

The steps run in that order: from, pattern, template, normalize. On a tree declaration rule,
`pattern` reads one source and is searched in its text, not matched whole. A source it does not
fit makes nothing: no node, no edge, no skipped row, and no fire. A `{name}` in the pattern, or
in a normalize step's `replace` pattern or `with` text, is a path value or a settings value,
filled in as literal text; a brace after an odd number of backslashes stays literal. The rest of
the `with` text is literal, a backslash included. A reference in `with` to a group its `replace`
pattern has, as `$1`, `${a}`, `\1` or `\g<a>`, is refused at load, and other text stays literal: exit 26 for a rule, exit 19 for a path value. A pattern is not refused at load for what a value
may hold: one that does not compile once filled in does not run where it would have, and lists a
skipped row there.

This closed the sharpest question the design had open — whether id transformations are a
closed set of engine functions, in which case a pack needing a new one needs a release. They
are not a set. Regex is a general string language written as data.

> `field.field.block_content.type_way_code.body` carries three facts in one name — entity
> type, bundle, field. One pattern with named captures reads it, and reads
> `field.field.node.article.body` unchanged.

**The id comes from the thing, never from the rule.** Renaming a rule must not churn ids
across a committed map.

---

## 5. A rule emits nodes or edges, never both

The part of a file that makes a node is a different part from the part that makes an edge,
and they sit on different lines. One rule doing both stamps one location on all of it.

```
block.block.block_ways_1_attribute.yml
  line 1    the file exists                  -> the node
  line 5    dependencies: block_ways         -> an edge
  line 13   plugin: 'block_ways_attribute'   -> another edge
```

The schema refuses a rule that emits both. Before the split, all three said line 1, and
"where is this block placed" answered with the top of the file.

An edge rule still computes an id — it needs one to name its endpoint. It just does not emit
a node with it.

A file rule's edge sits at the line that writes the name of its end: an argument's own line, the
last capture a template end names, the method's name in a chain over several lines. A template that
names no capture keeps the match's line, as does a rule that names its `line`, and `{line}` is
always the match's line.

A map rule's fire sits at each location of the node it matched, and only at those where an edge its
walk took from or to that node is written, when there are any: a name two templates pass on is one
node, and the value the first passes sits at the first's line alone. A `place: edge` follow step,
right after a step that walks an edge, sits it at each location of that edge instead, so a fact
a file rule found on one line keeps that line. It sits in `follow` only, and a rule that
withholds takes none. An `edge_attribute` step holds only at the locations that write its value: the
`place` step after it, and a second `edge_attribute` step on the same edge, see those alone. As the
first step of a `try` right after the edge step, it reads that edge too, and the steps after the
`try` also run without the value for the locations that do not write it.

A `first_ancestor` follow step merges a node and its ancestors over `kinds` into one line, C3 over
the numbers the edge attribute `order` holds, and gives the first node from which a chain of `until`
reaches something. A cycle, a base with no number, two with one number, or bases with no such line
give nothing. The numbers may be those a map rule wrote; `edge_attribute` still reads only a file
rule's.

A `not: [<steps>]` follow step runs its steps as a side walk from the current node. When the side
walk reaches a node, the current node is refused and an `ancestors` step before it moves on to
its next candidate; when every candidate is refused, the walk reaches nothing. The side walk's
captures stay inside it, and a `place` step inside it, or an empty list, refuses the rule.

A `prefixes: {of, on, as, node}` follow step cuts the value `of` gives at the literal text `on`
and tries its prefixes longest first, the whole value first. It moves to the first node that the
`node` template names with that prefix under `as` and that a rule found, and stops there: a
nearer node blocks a farther one even when the steps after it reach nothing. A nearer node that a
map rule made, which a map rule cannot read, stops it as a `node` step stops: no edge, a skipped
row, and no farther prefix. When that node is made only from the rule's own edge, the rule gives
nothing there, and a skipped row says that its nearest match depends on its own edge. So one rule reaches
the nearest marked folder above a file at any depth, where a `node` step names one depth:

```yaml
follow: [{prefixes: {of: '{path}', on: '/', as: area, node: 'kit.area::{area}'}}]
```

An empty value has no prefix, and an empty prefix, as a leading `on` gives, is never tried; an
empty `of` refuses the rule. The prefix stays a capture for the steps after it. An `as` name a
step before it already captures, and a `node` template that does not name it, refuse the rule.

Three optional keys widen it. `every: true` runs the steps after it from the node of each prefix
a rule found, and goes on past a nearer prefix the steps after it leave, or one a map rule made;
in an `unless` chain or a `not` it asks whether any prefix passes them. `join: <text>` writes the prefix's parts joined by that text in place of `on`, so a path cut
at a backslash may name a node written with slashes. `rest: {as, each_part}` puts the parts a
prefix leaves off under a new name, each written as `each_part` and joined like the prefix, empty
for the whole value: the prefix `a` of `a.b.c` with `each_part: '*'` leaves `*.*`.

A step of any kind inside `try` or `not` is held to the same shape the schema gives a step in
`follow`, at any depth, and one of another shape refuses the rule with the schema's reason.

A map rule may write declared attributes beside its edges. They land on a node another rule
found, at that node's own place, so no location is stamped twice. Two values of one attribute on
one node are stored as `{differs: [{file, line, value}, ...]}`, each value with its place. This
holds for two rules, and for one rule whose walk reaches two nodes at one place. A map rule that emits only
attributes runs in the one last pass, so an `unless` chain on an edge another map rule makes sees
that edge whatever pass made it.

Beside the one node it emits, a map rule writes only `resolution: runtime`, the mark a file rule
writes beside its node, and the map stores the two alike. A map rule that writes `resolution` with
no node of its own is not executed. Such a rule runs in one last pass, after a pass of the other
map rules adds nothing, and reads the map as it stood then: a mark is never taken back. An edge
to an end no file rule found or named is taken back when the finished map refuses it: no rule can
walk to that end, so no other fact rests on it.

---

## 6. A rule never writes a path

The pack names folders; the project settings override them.

```
pack       config = ./config/sync
rule       in: [config, module_config]
settings   config = ./drupal-app/config/default
```

A path value may name, with `root_name`, a settings value that stands for the project folder's
name. When the project folder is itself one unit, as one module, the value is put before each
path that starts at the project folder, so the ids are the ones the unit gets inside a larger
project.

> Three real Drupal sites keep exported config in three different places, and one of them is
> computed in PHP at runtime: `dirname($app_root) . '/config/default'`. With the path in the
> rule, that is a pack edit. With a name, it is one line of settings and no rule changes.

---

## 7. A rule never writes a file extension

```
match:
  file: "block_content.type.*"
  filetype: yaml
```

The rule names the file and declares the type. The pack that owns the language claims the
extensions — `[yml, yaml]` — so a site keeping config as `.yaml` needs no rule change, and
a glob can never accidentally match a file of another type sharing a name.

`match.ending` is the one place a rule names an ending, and only one a pack already claims: it
keeps the files of that ending, or of any in a list, where the glob, which reads the stem, cannot
tell `.inc` from `.theme`. An ending that no loaded pack claims is refused, and the refusal lists
the claimed endings.

---

## 8. Confidence is declared on the rule, never computed

```
Go      formatter.go   ^[A-Z] on a name   declared    capitalisation IS visibility
React   Footer.tsx     ^[A-Z] on a name   inferred    a convention people can ignore
```

Same primitive, same regex, same character. Only the pack author knows which. The third value,
`mentioned`, is for a link that rests only on a name written as text.

The case that proves it is not the regex: the alter-hook rule reads a string **literal**, so
a runtime check would call it `declared`. What is uncertain is not the literal — it is that
assigning into `$definitions[...]` inside a `block_alter` implementation *constitutes
declaring a plugin*. That is a claim about what the hook means.

---

## 9. A type is declared once; rules for it arrive from anywhere

```
block/block_type.yaml          declares drupal.block_type, finds nothing
block/block_type_config.yaml   one rule, the config file
block/block_type_code.yaml     one rule, BlockContentType::create
```

Each mechanism file names what it contributes to, so a typo fails the type-table build rather
than minting a type nothing ever finds.

**What this opens is the point.** A rule file written locally for one repository is the same
kind of thing as a rule file in the shipped pack. The test, and it is mechanically checkable:
*a local rule file, copied unchanged into the official pack, does exactly the same thing.*

A type's declaration may also say how the names of its nodes behave:

- `place_in_id: {text, written, holder}`, on a type whose rules build the id from a line or a
  column, as a function with no name. The rules read and join by the id with the place. After the
  last rule, the engine writes `written` in place of the part `text` matches, in that id and in
  every id that starts with it. `{holder}` is the name of the thing an edge of a kind under `holder`
  leads to, else the file, and `{ordinal}` counts the ids that are otherwise the same. Code that
  only moves so keeps its ids.
- `own_name: {of, separator, type}`, on a type of outside names. An end of this type that no rule
  finds takes the type `type` when the first part of its name is the first part of a mapped node of
  the type `of`. With `along: [<edge kinds>]`, the end moves instead to the node those edges lead
  to that holds the rest of its name, as `Child::m` to `Base::m`. The kinds are tried in order.
- `copies_value: true`, on an attribute that copies a value a file writes. The engine never writes
  it on a thing whose name holds one of the `withheld_words` that a loaded pack lists at the top of a
  pack file, and it writes `…` for the quoted text after such a name in any id or text attribute.
  A pack that declares such an attribute and sees no list is refused at load.

An edge kind's declaration says how a walk reads it. `cause` names the end that sets off the other:
`from`, `to`, `both` (as `to`, and a change to the `to` end reaches the `from` end too), `none` or
`touch`. `realizes: true` says the `from` end is a concrete form of the `to` end, and `realizes: to`
the other way round. `groups: true` says the `from` end belongs to the container at the `to` end.
Left out, `groups: true` means the cause `none`, `realizes: true` means `both` and `realizes: to`
means `from`; any other kind is undeclared, and a walk follows it by its raw direction.

---

## 10. An edge target is an id, not a second vocabulary

Edge targets grew eight keys — `compose`, `namespace`, `key`, `argument_key`,
`class_from_argument`, `matching`, `each`, `template`. Every one of them collapsed into the
id block that already existed. What is left is `from`, `template`, `where` for filtering, and
`each` for cardinality — three of which are the id block and one of which is not identity at
all.

A tree declaration rule's end may also be `{declared: <type>}`: the id of the node of that
type that a rule of the same pack, or of a rutter it depends on, declares at the same match; the
first such rule that fires there and mints an id gives it. The type must be declared by one of
those packs, or the map stops with exit 23, and must meet the kind's types at that end, or it
stops with exit 22. When no such rule mints an id there, the edge is not made and one skipped row
names the end; when no rule maps that id, the end is a referenced node of the named type alone.
The end does not test the other rule's folders. It, `enclosing_class` and `enclosing_method` take
another rule's whole id, so an end filled only by whole ids may list types with different id
namespaces.

An end may also find its name in a table the pack carries. `tables`, a top-level key of
`pack.yaml`, maps a table's name to a map of written name to node name; the resolution step
`lookup_last_segment_in: <table>` gives the value of the name's last segment, and a rule may name
the tables of its pack and of the packs it depends on, the nearer pack's winning whole. A step
naming a table none of them declares is refused, naming the `tables` key. A reference rule's
`skip_names` may hold `{table: <name>}` beside its names, and skips that table's keys; a table none
of those packs declares refuses the rule. `skip_names` is compared with the first `name_child`
field's text as written, before the test that the text is a written name, so a listed keyword
leaves no skipped row. The table is data, so the engine still holds no language
knowledge. A pack adds rows to a table of a pack it depends on,
directly or not, under `add_table_rows: {<pack>: {<table>: {<written name>: <node name>}}}`;
every rule that sees the table, the owner's among them, then finds them, in a run that loads the
adding pack. Before any source file is read, the run is refused, exit 19, for rows naming a pack
the adding pack does not depend on, a table that pack does not declare under `tables`, or a key
the owner, or another adding pack, gives a different value. The grown table lists the owner's rows
and then the added keys sorted. An end read `{argument: N}` also takes a class constant
declared as text, when the grammar block declares `constant_access` and `constant_declaration`,
the node types of a constant read and of a declaration; one without the other is refused.
An end or id read `{argument: N, qualified: true}` takes the full name a constant read stands
for when `constant_access.names_scope` lists the constant's name: its scope resolved through the
file's imports and namespace, or the enclosing class for a scope `enclosing` lists. Any other
argument makes nothing and lists a row under skipped: `argument N is a <node type>, not a constant
naming its scope` for one that is no constant, and for a constant the cause: a scope of a type
`scope` does not list, a scope neither written nor listed in `enclosing`, a scope that resolves
to no full name, or a name `names_scope` does not list, compared exactly; a rule that reads it where the grammar declares no `names_scope` is not executed.
An end or id read `{argument: N}` finds the arguments in the field `identity.call_arguments`
names, else in the matched node's first named child of that node type; a rule that reads one
where the grammar declares no `call_arguments` is not executed.

An end of one type mints its id in that type's id namespace, and an end that names no type in the
kind's.

An end with `fallback` tries a second name after the first, and `on_miss` marks the first when
neither is mapped. `on_miss_name: fallback` marks the fallback name instead, for a language that
looks a name up locally first and globally second, where the global name is the likelier miss. The
order tried does not change. The key needs `on_miss` and `fallback` in the same end, or the rule is
refused.

An end that lists several `types` and finds no mapped node under any of them asserts none of them. It
takes the type `on_miss_type` names, else the nearest parent the listed types share that has an id
namespace, and its id is minted there. `on_miss_type` also replaces the one type of an end with
`type`. An id a boundary group lists under one of the types comes first, since the listing states the
type. Types that share no such parent are refused without `on_miss_type`.

An imports entry binds into the file's default import table, or with `bind.table: <name>` into a
table of that name; the name is the rutter's choice. A reference rule's to end with
`imports_table: <name>` reads that table, and no other, wherever `bound_first_segment` runs for it:
in the grammar's identity resolve of the written name and in the end's own `resolve` and
`fallback`. Every other end and rule reads the default table. An end naming a table no imports
entry of its file type's grammar binds into is not executed, exit 26, naming the table. A template
end, or an end from a call's argument, has no written name to resolve, so its table reaches only
its own `resolve` and `fallback`; with neither, the key would do nothing, and the rule is not
executed, exit 26. `bind.skip_when_field_set` leaves out the clauses where a fact's field is set,
and `bind.keep_when_field_matches: {fact, pattern}` keeps only those where it is set and its whole
text fits. A fact an ungrouped import writes once, on its first clause, holds for its later clauses
when `bind.from_first_clause` lists it. So a
language that keeps function and class imports apart writes two entries for one declaration, and
each end names the table its kind of name lives in.

---

## 11. A match is one kind plus a `where` list

`match` reached 24 keys, most used once. The top eight name what is being matched:

```
declaration  attribute  annotation  static_call  method_call  array_entry
subscript_assignment  node_type  text
```

Everything else was a condition wearing the wrong shape — `in_method_with_attribute`,
`argument_present`, `on_service`, `has_child`, `ancestor_reaches` — and moved under `where`.

Two conditions force `reads: map`, because they cannot be answered from one file:
`ancestor_reaches` and `contained_by_type`.

A dependent's tree declaration rule may name, under `encloses_for`, packs it depends on whose
reference rules take its node as an enclosing declaration, as they take their own pack's, ahead
of theirs at one tree node. The edge kinds still bound it: the node's type must be allowed at the
from end of each edge such a rule emits. Before any source file is read, the rule is refused when
it emits no node, when a named pack is not one its pack depends on, or when the named pack has no
reference rule of the same file type that could start at the type.

A declaration or reference rule's `match.each: {child, of, pattern}` fires once for each child of
an `of` type, one level below the node `child` reaches. With `through: [<node types>]` it fires once
for each `of` node at any depth under the nodes `child` reaches, in document order; the walk enters
nodes of the listed types only. A listed type the grammar lacks is refused at load.

An annotation rule reads the keys at the top level of the annotation's body. With
`match.each: <key>.<key>.*` it fires once for each entry of the group that path names, and one
more star, as `parts.*.*`, stands for any group's key. Its templates name `key`, `value`,
`enclosing_type` and, with the second star, `group`, and nothing else. The id and a `to:
{template}` end take `normalize`. An `annotation_key` with dots names an entry inside a group,
and an edge's `to: {from: {annotation_key: <key>}}` is the id that key's value names. A path or a
template outside those limits is refused at load.

A text rule's `split: {group, on}` cuts the group's value at each match of `on`. With `item`, as
`split: {group: parts, on: '\s*,\s*', item: '''@(?<tool>\w+)''|''[^'']*''|\w+'}`, the value is
read from its start instead: an item where `item` matches, `on` right after it, the next item,
until either does not match. So `kit drill('fast, slow', '@bit')` gives two items, the second with
`tool` bound to `bit`. `item` holds at most one named group; an item whose group is empty or took
no part makes nothing and still counts in `index`. A reading that stops where text other than
spaces remains is one row under `skipped` per rule and list, at the line of the stop, as `the
items before item 1 are read; item 1 is not read, or is read only in part`. An `item` that matches
empty text, or that never takes a character, is refused, and so is `item` on a docblock source.

Some names belong to the engine. On a tree rule, a group of a docblock or `match.each` pattern,
a capture of an id pattern and a source of the id may not be named `line` or `column`, names the
engine fills, or a path value or settings value of the rule's file type, which it would hide from the
templates. Where a rule fires once per item, with `each: true`, `match.each` or `split`, no
capture, value, source or group may be named `index`. A value may not be named `file_stem`, nor,
on a data rule, `key`. Each is refused at load, and the message names the name, as `the group of
match.each's pattern is named index, which the engine or another source of the rule gives`.

A data rule's id may come from a key of the document, `id: {from: {key: a.b}}`: the text at that key
path in the entry the rule fires on, or in the whole file. Its template, `{value}` when unwritten,
names the text `{value}` beside the names any data rule's id may name, over a path value of that
name. A number or a boolean is its text. A fire with no text there makes nothing and lists `id: no
value for key a.b`.

`line` is the line the fire sits at, as text: the line the record's location shows. Any template
of a text, data or tree rule may name `{line}`. On a text rule it is the match's line, or the line its `line` capture starts on, so
under `split` with `line` naming the split group it is the item's own line. On a data rule it is
the line of the entry's key, and line 1 for a whole file. On a tree rule it is the line of the
declaration's name, of an annotation's name or entry, of a reference, or of a docblock or
`match.each` match. A map rule has no line of its own, since a fire makes a record at each
location of the node it matched: its template naming `line` is refused at load. A value or a path
value named `line` is refused; a text rule's capture named `line` wins over it, as one named
`file_stem` does. An id that holds a line changes whenever a line is added or removed above it,
so `periplus diff` shows that node removed and added, and the edges that end on it move with it.
Use it only for records with no stable key, one per line; a key from the record's own text is
better. The map stays deterministic: the same files give the same ids.

`column` is the 1-based column, as text, of the place a declaration rule's `line` is read at: the
name child's start, a `match.each` child's start, or else the matched node's start. It counts
bytes from the start of the line, as the parse tree gives it, so a tab is one column. Only a
declaration rule's id template may name `{column}`, with or without `{line}`, wherever it may name
`{line}`; so two nameless declarations on one line get one id each. With a docblock source's
`each`, whose line is a line inside the comment, a template naming `column` is refused at load;
so is a map rule's, and any other template that names it.

A declaration rule's `name_child` list is a path of one step or more, each step a field or else
the first named child of that node type; `[name]` reaches a name that has no field. A reference
rule's list is one field or two, the name and a member. A reference rule's `name_child: itself`
is the matched node, so the rule reads a name the grammar gives a node type of its own, as Go's
`type_identifier`, wherever the code writes it. It stands alone: in a list it is refused at load,
and on a declaration rule it is a field no grammar has. An empty step, or an empty string
`name_child`, is refused at load.

`name_matches` tests a child's whole text. Its string form tests the first `name_child`. Its
mapping form, `{child: scope, pattern: Config}`, names the child: a field of the match, or else
its first child of that node type. So one rule can test a call's class and its method. With
`nth`, `{child: name, nth: 2, pattern: class}`, it tests the match's nth child of that node type,
counted from 1, and reads no field. A match without that child, or whose child does not match,
makes nothing and is not a fire.

`within: [<node type>, ...]` and `not_within: [<node type>, ...]`, on a tree declaration or
reference rule, test the tree nodes from the match's parent up to its nearest holder, that holder
included: `within` passes a match when one of them has one of the types, and `not_within` when none
has. A match they leave out makes nothing, is not listed and is not a fire. `outside_body: [<node type>, ...]`
beside a declaration's `body_child` names the children of the holder that are written where the
holder stands, as the arguments of an anonymous class: what they hold belongs to the holder around. An entry may be
`{type: <node type>, field: <field>}`, met only when the climb reaches a node of that type from its
child in that field, the match itself or a node above it; with `direct: true`, only when the match
is that child. Such an entry may add `with: {field: <field>, kind: <node type>, text: <pattern>}`,
with `kind`, `text` or both: it is met only when that node also has a child in the `with` field of
that kind, named or anonymous, whose whole text matches the pattern. So
`{type: unary_expression, field: argument, with: {field: operator, kind: delete}}` tells `delete
x` from `typeof x`. A `text` may name a capture of the rule's `name_matches` patterns as
`{name}`, a name that starts with a letter: it is filled per match with the text the capture took,
escaped and as one group, and the entry is not met when the capture took no text or empty text. `{2}` and `{1,3}` stay quantifiers.
A name no such pattern captures refuses the rule at load. The type names are checked against the grammar at load as node types, and each
field as a field the grammar allows on that entry's type; a `with` field on the entry's type, and
its kind as a node type the grammar can put in that field. The climb stops at the nearest holder
only, so it crosses any other node, such as a closure no rule fires on. `direct` skips no node: a
wrapper the grammar puts between the match and the field, such as a parenthesized expression, is
not that field's child.

Five conditions of a reference rule read what the code writes about a name at the match: `tested` and
`not_tested`, a test that holds there, as an `instanceof` around it; `bound_by`, every binding that
may give the name its value there; `maybe_bound_by`, one of them; and `ever_bound_by`, one anywhere
in the scope. The grammar's `flow` block says which nodes are scopes, loops, tests and bindings, so
the engine knows no language here either. Under a grammar with no `flow`, the rule is refused.

`in_table: <table>` holds when a name is a key of the table, and `not_in_table: <table>` when it is
not; the values are not read. The name is the first `name_child` field's text on a tree declaration
or reference rule, the whole node id on a map rule, and the entry's key or else the file's stem on
a file rule. `{table: <table>, capture: <name>}` tests a named capture of a `name_matches` pattern
(tree rules) or an `id_matches` pattern (map and file rules) of the same `where` instead; a capture
that took no text is a key of none. So two rules, one with each, split one shape by the root of a
dotted name. The table is found as a lookup step finds one, with the rows `add_table_rows` adds. A
table none of those packs declares, or a capture no pattern of the `where` defines, refuses the
rule. On a tree declaration or reference rule, `{table: <table>, fill: enclosing_type}` tests the
full name of the type that holds the match, and with `pattern` and `capture` a capture of that
pattern searched in it. On a reference rule, `fill: qualified_name` tests its first `name_child`
resolved through the file's imports, the name its edge end reads. On a declaration rule whose
`name_child` is a list, a condition with no
capture and no fill is refused. The table is data: the engine holds no list of names.

A map rule's `follow` takes the same test as a step, `in_table: {table: <table>, capture: <name>}`:
the walk goes on only when the capture is a key. With `value: <new name>` the step also brings the
table's value for that key into the captures, so a later `node` step or template can name it. A
new name a step before it already captures refuses the rule. A template end may name such a value
as the one item of its types, `types: ['{sort}']`. The set of types stays known before any file
is read, because every value of the table, the rows `add_table_rows` adds included, must be a
type the pack may name and one the edge kind allows at that end. A row that is not refuses the
map and names the row and the pack that added it.

---

## 12. Code is text; the tree is an optimisation

A file is text and a pattern can read it. The parse tree makes containment and disambiguation
cheap and correct, and it is not the foundation.

> Signature normalisation was called "language knowledge the format cannot express". It is a
> pattern and three substitutions:
>
> ```yaml
> pattern: '(?s)interface\s*\{(?<body>.*?)\}'
> normalize:
>   - {replace: 'interface\{\}', with: 'any'}
>   - {replace: '\n',            with: ';'}
>   - {replace: '[ \t]+',        with: ' '}
> ```
>
> That produced `MarshalYAML() (any, error)` and four correct `satisfies` edges, from an
> engine containing no Go.

**The consequence is the floor.** `packs/twig` has no grammar block, two files, and it maps
templates. Adding a stack needs patterns, not a tree-sitter grammar.

**Patterns.** A pattern is a Python `re` regular expression: it may use named groups written
`(?<name>...)`, look-ahead, look-behind of fixed width and back-references, and a look-behind of
varying width is refused. A pattern whose alternatives overlap under a repeat, as `(?:\w+\s?)+$`,
can take exponential time on a line that almost matches. `periplus map` names a rule that runs
long on standard error, and stops with exit 36 when one match of one pattern runs past
`pattern_time_limit` seconds of processor time, 60 by default: the message names the rutter, the
rule, the pattern's key and the file, and no map is written. The limit only stops a run; it never
changes a map that is written. Where Python has no `setitimer`, as on Windows, nothing stops a match.

---

## 13. Claim only what the method can see

A pattern cannot tell these apart:

```
{{ way }}            a variable
{{ way|upper }}      a variable with a filter
{{ path('front') }}  a function call
{{ user.name }}      a property on an object
```

So the twig pack emits `twig.reference`, not `twig.variable`, and marks it `inferred`. The
alternative is calling `path` a variable, which is a wrong entry in a committed artifact.

Nothing is lost by being honest. The names are still there, still connected, still findable —
and a reader knows not to trust them as variables.

---

## 14. A pack may only name types it declares or a dependency declares

Checkable before a single source file is opened, which is what makes building the type table
an ordering commitment rather than an implementation detail.

There are no kinds of pack. A root is a pack with nothing beneath it and need not be a
language. If any level were special, a third party could not occupy it.

---

## 15. Something is a node when the two sides can exist without each other — and always when something names it

```
a block plugin and its class   two nodes    views_block:… is a plugin with no first-party class
a field storage and its use    one node,    one `body` storage, three bundles,
                               three edges  the attachment is the edge
a class extending another      one edge     "the extending" is not a thing anyone asks about
```

**And the harder half:** if something else names it by id, it must be a node, because an edge
cannot be the target of an edge. Two displays name a field instance, and that was the
argument for keeping it a node — until the displays turned out to declare their own bundle,
so pointing at the storage loses nothing.

**A boundary is named, never read.** A pack's `boundary` groups list the framework names the
project builds on. Each group gives a `type`, its `ancestry` edge kinds and its `names`. A listed
name that an edge reaches is a node with state `boundary`: the group's type, no location, the
drawing pack's provenance. A name's value classifies a mapped class whose ancestry reaches the
name. A class whose type lies above the value takes the value's type. A class already of that
type or below it keeps its type. Either way it gains an `inferred` row. When its type and the
value lie on no one chain, it keeps its type and the report holds a skipped row naming both.

A rutter never reads a framework's or a third-party module's files when the map runs. What the
project's code uses of them, such as services, hooks and events, is listed in `boundary` groups,
with a table for each fact a join needs. An edge end with `on_miss: unresolved` that names a
listed name is a boundary node; one that names a name no group lists and no file declares is
unresolved, so a missing entry shows in the map.

A group lists a whole library with `members: [{type, separator}]`: with `subprocess` listed and the
separator `.`, `subprocess.Popen` is a boundary node too. `names_from: [<node type>]` adds the
names of the nodes a rule finds of those types, as the packages the project's dependency file
names.

---

## 16. Silence is the enemy

Every failure worth naming from building this was silent. A pack that reads fine and does
nothing:

```
on: class_declaration       parsed as the boolean key `true`, in five rules
two `id:` keys in a mapping YAML kept the last, discarding 48 rule names
a duplicate `pack:` key      discarded an entire file of React rules
find: {file: "*.yml"}        matched nothing on three real sites, silently
name_child                   a field name in one pack, a node type in another
```

So: the meta-schema rejects unknown keys, the engine reports every rule that fired zero times,
and a rule shape it cannot execute is named rather than skipped.

A filter is not silence. A data rule's `where`, `pattern` or `listed_at` that leaves a value out
chose to, so that value lists no row. A data rule whose filters left out every value it reached,
in the whole map, is named once in the report, under `made_nothing`. A file rule whose
`match.file` pattern can select none of the files its folders hold of its type and ending is named
under `no_file`, with the reason: a name is matched as its stem, without its folder and its claimed
ending, so a pattern that holds a `/`, or that fits only a whole name, selects nothing. Each map
rule's answer on the finished map is compared with what it made: a fact it made that it would not
make there, or would make there and did not, is named under `read_early`, with the map rule whose
facts made the difference when the search finds it. `validate` names a withhold rule that follows
an edge kind only map rules make, since it runs before them. A map rule that fired zero times
while its walks named nodes a withhold rule took out is named under `withheld_walks`, except for
nodes a withhold rule its `yields_to` names, as `<pack>/<rule>` of its pack or a pack it depends
on, took out; a name that is no such withhold rule refuses the rule. An unresolved or referenced
id that equals a mapped id of its type once the marks at either end of its name are dropped, such
as a leading backslash, is named under `near_misses`, with its state and the rule that made it.
A text rule's id capture, or a capture its id template names, that matched empty text lists the
skipped row `no id: ... matched empty text`, and so does a data rule's empty key in its id; an absent
capture and an empty value list none.

A holder hands on its own id. A match's nearest holder gives `enclosing_type` its full name when
its id is that name. A holder whose rule has no full name, or names `enclosing_type` in its id,
as a method or an anonymous class, reads its own `enclosing_type` from the holder around it and
gives its id. A holder whose id names `enclosing_method` reads it as its own fire does, so a
function in a method mints the same id as a holder and as a declaration. A match with no holder
has no enclosing type or method, which is not a gap and lists no row. A match whose nearest holder
mints no id for want of an enclosing value lists the row `it is written inside the code that
starts at line <n>, which has no name the map can use, so its <name> is not known and it is left out`, once per file and rule, for each enclosing value its id names. A
match whose id names `enclosing_method`, whose nearest holder hands on its own id, as a method
made a holder, and that sits in no member of it a rule mints, lists `the id source
enclosing_method is absent: no member of <holder> holds it`, once per file and rule. Under a
holder that gives its full name, as a top-level function, it lists none.

**And the map does the same.** A rule that looked and failed emits a node recording what it
searched for and what it found — not a warning, and never an edge to a name it could not
resolve.

> The spike emitted 221 call edges to bare words. `Draft -> t`, fifty-eight times, where `t`
> is a translation method.

---

## Still open

- **Cardinality.** Nothing says a class extends one class and implements many. A second
  `inherits` edge would sit in a map looking fine. It belongs on the edge kind, per pack —
  Go has no `inherits` at all and a Go struct embeds many.
- **Descriptions.** Each node carries `source_hash`. The artifact keyed by node id has a
  schema, `schema/descriptions.schema.json`, which `periplus spec` prints with the other
  schemas.
- **Addressing inside a data file.** A data rule's `each` takes a key path with a star per
  level, as `regions.*` or `handlers.*.*`, and the rutter guides describe it. This contract does
  not define the path yet.
- **Resolution.** The PHP pack declares a whole section — `scope`, `match`,
  `never_match_by`, `on_zero_definitions` — and nothing specifies how an engine uses it.
