# Reading the map report

`periplus map` writes the map and prints a report on the run. The map says what was found. The
report says how far to trust it: what stopped the run, which files no rule read, and which matches
a rule could not finish. This page lists each part of the report in the order to read it, says what
it means, and says what to do when it is not empty. It runs on a small Drupal module, planted
below, and every command on the page prints what is shown.

The report comes in two forms. `periplus map` prints text for a person; `periplus map --format
json` prints one JSON document for a script. The JSON keys and the text headings differ, so each
section below names both. The README's [loop](../README.md#the-loop) is the short form of this page.

## The planted project

The project pins three bundled rutters, `drupal_basic`, `js_basic` and `drupal_js_basic`, and its
own rutter `myproject`, planted under [Where a rule belongs](#where-a-rule-belongs).

<!-- nav-file: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - drupal_basic@0.6.2
  - js_basic@0.0.4
  - drupal_js_basic@0.3.1
  - myproject@0.0.1
```

A module named `greet`:

<!-- nav-file: web/modules/custom/greet/greet.info.yml -->
```yaml
name: Greet
type: module
core_version_requirement: ^10
```

Its libraries file holds two libraries: `banner` lists one script by a path relative to the
module, and `cdn` lists one script by URL only.

<!-- nav-file: web/modules/custom/greet/greet.libraries.yml -->
```yaml
banner:
  js:
    js/banner.js: {}
cdn:
  js:
    https://cdn.example.com/banner.js: {type: external}
```

Its `.module` file attaches the library and one setting, `greetBanner`, with the key `color`
nested below it. Then it calls a function whose name it reads from `$variables`.

<!-- nav-file: web/modules/custom/greet/greet.module -->
```php
<?php

/**
 * Implements hook_preprocess_page().
 */
function greet_preprocess_page(array &$variables): void {
  $variables['greet'] = [
    '#attached' => [
      'library' => ['greet/banner'],
      'drupalSettings' => [
        'greetBanner' => [
          'color' => 'red',
        ],
      ],
    ],
  ];
  $variables['greet_notify']($variables['greet']);
}
```

Its script declares one behavior, which reads the setting. It fetches one path written whole and
one joined with `+`.

<!-- nav-file: web/modules/custom/greet/js/banner.js -->
```js
(function (Drupal, drupalSettings) {
  Drupal.behaviors.greetBanner = {
    attach(context) {
      const banner = drupalSettings.greetBanner;
      fetch('/greet/hello');
      fetch('/greet/user/' + banner.color);
    },
  };
})(Drupal, drupalSettings);
```

Its `README.md` says what the module does. No rule of the pinned rutters reads Markdown.

<!-- nav-file: web/modules/custom/greet/README.md -->
```markdown
# Greet

Shows a greeting banner on every page.
```

## Run the map

Run `periplus map` in the project folder. The report is long, because it lists every rule the
pinned rutters and the ones they depend on hold; open it below.

<details>
<summary>The text report</summary>

<!-- nav-run -->
```
$ periplus map
periplus map

Map:
  path    /path/to/project/.periplus/map.json
  nodes   18
  edges   20
  internal: 37 nodes and 21 edges left out

Boundaries:
  total 2
  drupal.hook::preprocess_HOOK 1
  js.function::fetch 1

Unknown boundaries:
  total 1
  by rutter: drupal_js_basic 1
  by reason: chosen when the code runs 1

Type conflicts:
  total 0
  edges left out 0

Files:
  selected  5
  excluded  0
  unread    1
  unlisted  0
  outside   0

Files excluded, by the pattern that took them out:
  none

Files no rule read, by ending:
  md 1

Files no rule read:
  web/modules/custom/greet/README.md

Folders that could not be listed:
  none

Files outside every rutter's folders, by folder:
  none

Files that did not parse cleanly:
  none

Rutters:
  drupal_basic 0.6.2
  drupal_js_basic 0.3.1
  js_basic 0.0.4
  myproject 0.0.1
  php_basic 0.5.2
  twig_basic 0.1.0
  yaml_basic 0.1.0

Rules executed:
...
  drupal_js_basic path_requested fired 1
...

Rules that fired zero times:
...

Rules whose file pattern selected no file:
  none

Rules that fired zero times and walked to nodes a withhold rule took out:
  none

Rules that fired and made nothing:
  none

Map rule passes:
  pass 1: drupal_basic preprocess_instance_by_shape fired 1, drupal_basic claim_folder fired 3, drupal_basic library_in_module fired 2
  pass 2: drupal_basic function_in_module fired 1, drupal_basic template_member_of_module fired 1, drupal_js_basic script_in_module fired 1
  pass 3: drupal_js_basic behavior_in_module fired 1
  pass 4: none
  pass 5: none

Map rules that read the map before it was finished:
  none

Rules not executed:
  none

Matches skipped:
  web/modules/custom/greet/greet.module:17 calls_function_not_a_name the function `$variables['greet_notify']` is not a plain written name, so the rule cannot say what it is and the map has no edge

Attributes that differ between files:
  none

Problems:
  none
```

</details>

## The report, part by part

Read the parts in this order. The first ones say whether the map can be trusted at all; the later
ones say how the rules spent the run.

### `problems`

Text heading: Problems. Each row is an exit code and a message. A problem stops the run: no map is
written, `map` is `null` (text: `not written`), and the command exits with the lowest code listed.
When it is not empty, fix what the message names first, and run the map again. Nothing else in the
report is worth reading until it is empty.

Exit 33 says no file was selected at all: every pinned rutter looked only in folders that hold
none of its files. No map is written, and a map already at the path is left as it was. Read
`empty_packs`, then declare where the code is under `folders` in `.periplus/settings.yml`.

Exit 36 says one match of one rutter pattern ran past `pattern_time_limit` seconds of processor
time, 60 by default, on one file. No map is written. The message names the rutter, the rule, the
pattern's key and the file; in JSON, `detail` holds `step`, `file`, `key` and `limit`. Rewrite the
pattern as [the text rules page](rutter-author-guide-text.md#patterns-that-cannot-run-away) shows,
or raise the limit in `.periplus/settings.yml`; `0` turns it off. Many short matches that add up to
more than the limit never stop the run.

Exit 22 says a rule made an edge whose end has a type the edge kind does not allow there. The run
lists one problem per such end, in message order, up to ten; the tenth counts the rest. Each
message names the edge, the end and its type, then `made by <pack>/<rule> at <file>:<line>` for
each rule that made the edge, then a hint. In JSON, `detail` holds `kind`, `from`, `to`, `end`
(`from` or `to`), `made_by` (every place, each with `pack`, `rule`, `file` and `line`), `hint`,
`group` when a boundary group lists the end as the refused type, and `more` on the tenth when more
were found. Either the rule reaches too wide, or the kind declares too few types at that end:
narrow the rule, or add the type to the kind's `from` or `to`. The hint names the pack that
declared the kind; when several do, the first in load order, which does not depend on the order of
the pins. Exit 21, two types on no shared chain for one id, is listed the same way, with `id`,
`types`, `made_by` and `hint` in `detail`. Type collisions are found before any edge is checked,
so a run with both shows only the 21s until they are fixed.

### `empty_packs`

Text heading: Rutters that selected no file, printed first and only when a row exists. Each row is
a pinned rutter whose file rules selected no file. It names each folder those rules reach that
names no other folder, with its value and how many folders it found, or `no such folder`. When a
folder is missing, the row ends by saying where to declare it; when every folder was found, it
says they hold no file the rutter's rules read. A rutter that matches nothing in this project is
not an error, so the run goes on. When the rutter should
have found files, declare the folder it names under `folders` in the settings, and run the map
again.

### `added_folders`

Text heading: Folders whose values rutters that do not depend on each other add up, printed after
`empty_packs` and only when a row exists. Each row is a folder that two or more rutters give a
value, neither depending on the other, above a rutter that declares it. It names each such rutter
with its value, and the value used, which holds every item of theirs once, sorted. The rules of
every rutter that read the folder read all of it, so a project rutter that sets the folder widens
what another rutter's rules read. A folder that the settings set is not listed:

```text
Folders whose values rutters that do not depend on each other add up:
  source: blog gives ./blog/**; shop gives ./shop/**; used ./blog/**, ./shop/**
```

When the sum reads more than one rutter's rules should, set the folder under `folders` in the
settings, or give that rutter a folder of its own. In JSON each row has `folder`, `given`, each
with `pack` and `value`, and `used`.

### `parse_errors`

Text heading: Files that did not parse cleanly. Each row is a file whose parse tree holds an
error, so the rules may have missed part of what it declares. When it is not empty, open the file:
it may hold a syntax error, or a form the grammar does not know.

### `unread`

Text headings: the `unread` count under Files; Files no rule read, by ending; and Files no rule
read, which shows the first 20 and says how many more the JSON report lists. Each row is a file in
the rules' folders that no rule read. The map knows nothing about it. When it is not empty, look at
the endings first: a whole family of files is a rule to write, and a single file may be one to
exclude. Here the `greet` module's `README.md` is listed, since no rule reads Markdown. A file
outside every rule's folder is counted under `outside` instead. No rule reads a file under `.periplus` or under a
`.git` folder, even when a rule's folder is the whole project, so such a file is never mapped and never counted here.

### `unlisted`

Text headings: the `unlisted` count under Files, and Folders that could not be listed. Each row is
a folder below the rules' folders that the walk for unread files could not list, most often for
want of permission. Its files are neither read nor counted as unread. When it is not empty, fix
the folder's permissions or exclude it.

### `outside`

Text headings: the `outside` count under Files, and Files outside every rutter's folders, by
folder. Each row is a folder and how many project files it holds that no rule's folder covers:
the topmost folder with no covered file in it, or `.` for files at the root. The map knows
nothing about them. When a row is code you ask questions about, set the rutter's `folders` in the
settings, or load the rutter that reads it. A file the settings or a rutter exclude, and one a
`.gitignore` file of the project ignores, is not counted.

### `not_executed`

Text heading: Rules not executed. A row would be a pack, a rule and the reason the engine cannot
run it, such as a key the engine does not support. Every such rule stops the map with exit 26,
which names the rule and the reason, so a map that was written lists none. Rewrite the rule in a
form the engine runs.

### `skipped`

Text heading: Matches skipped. Each row is a file, a line, a rule and the reason. The rule matched
there but could not build the node or edge it emits, so nothing was made for that match. A row
that says the map has no edge for a name is left out when another rule made an edge to a thing of
that name at that line. When it
is not empty, open the file at the line. The shape there is one the rule does not cover. A value
that the rule's own `where`, `pattern` or `listed_at` leaves out is not such a shape: the rule
chose to make nothing there, so the value leaves no row.

The reason quotes the source text the rule stopped at, on one line and cut at 60 characters. The
most frequent ones:

- `the code does not say the package of `c.JSON`, so the map has no edge`: the rule needs a fact the
  code does not write there, here the type of `c`.
- `the function `f().g` is not a plain written name, so the rule cannot say what it is and the map has no edge`:
  the thing called or read is the result of other code, or stands for another, as `self`.
- `nothing here declares or imports `load` in a way the rule reads, so the map has no edge`.
- `this code is in no function, method or class the map holds, so an edge has nothing to start at`.
- `it is written inside the code that starts at line 9, which has no name the map can use, so its
  enclosing type is not known and it is left out`: a member of an anonymous class, for one.
- `argument 0 is a class constant whose class gives it no written text in the project`.

A map rule also has a row when it would start from, or follow a `node` step to, a node another map
rule made with an id no file rule found. The reason names that node and the rule that worked
it out. Such a node is never read, so start the rule from a node a file rule finds.

### `zero_fires`

Text heading: Rules that fired zero times. Each row is a pack and a rule that ran over the project
and matched nothing. Most rules of a broad rutter fire zero times on a small project, as here.
When a rule you expected to fire is listed, the files hold a shape it does not match: plant that
shape alone in a small project to see why.

### `no_file`

Text heading: Rules whose file pattern selected no file. Each row is a pack, a rule, its
`match.file` pattern and the reason. Each rule here is also under `zero_fires`. Its folders hold
files of its type and ending, and the pattern can select none of them. A name is matched as its
stem, without its folder and without the ending its file type claims, so `'**/fields-*'` and
`'fields-*.shop'` select nothing where `'fields-*'` selects `fields-one.shop`:

```text
Rules whose file pattern selected no file:
  kit deep_glob '**/fields-*': names are matched without their folder, and it holds a /
  kit ending_glob 'fields-*.shop': names are matched without their ending, and it matches fields-one.shop with it
```

A rule whose folders hold no file of its type and ending, or whose pattern fits no name there for
another reason, is listed only under `zero_fires`: a project often lacks a kind of file a rule
reads. Fix the pattern as the reason says. `periplus validate` names a pattern that holds a `/`
before any map.

### `withheld_walks`

Text heading: Rules that fired zero times and walked to nodes a withhold rule took out. Each row
is a pack, a map rule that fired zero times, the number of walks whose `node` or `prefixes` step
named a node a withhold rule took out, that no rule found anywhere else, one such node, and the
withhold rule that took it out. A withhold rule runs before every map rule, so such a walk ends
there:

```text
Rules that fired zero times and walked to nodes a withhold rule took out:
  own by_name: 2 walks named such a node, as own.hook::ha, which own/hidden took out
```

A rule that fired at least once is not listed, since taking a node out so that other rules do not
reach it is what a withhold rule is for. An `unless` chain that names a node a withhold rule took
out does not hold, so the rule fires there as if the node were never found; the report lists
nothing for it. When the rule should not fire there, narrow the withhold rule, or test a node it
leaves.

A row means the rule's author did not expect to lose those nodes. If the loss is intended, as when
a withhold rule takes out a general node because a more specific one replaces it, say so: name
the withhold rule in the map rule's `yields_to`, as `<pack>/<rule>`. The rule's walks to nodes
that rule took out then count for no row; walks to nodes any other withhold rule took out still
do. The map stays the same:

```yaml
- rule: hook_of_name
  reads: map
  match:
    node_type: kit.fn
    where: [{id_matches: '^kit\.fn::(?<name>\w+)$'}]
    follow: [{node: 'kit.hook::on_{name}'}]
  emits: [{edge: {kind: seen, from: this_node, to: matched_node}}]
  confidence: inferred
  yields_to: [kit/registered_hook]
```

### `near_misses`

Text heading: Ids a mapped id matches without the marks at the ends of the name. The
text prints it only when it has rows. Each row is the rule that made an unresolved or referenced
end, its id and state, and a mapped id of the same type that equals it once the characters that
are not letters, digits or `_` at either end of the part after `::` are dropped. The rule is the
one in the end's `unresolved_detail`, else the first in its provenance:

```text
Ids a mapped id matches without the marks at the ends of the name:
  shop/badge_class: php.type::\App\Badge is unresolved; the map holds php.type::App\Badge
```

The rule most likely reads a value written with a mark its target's id does not carry, such as
a leading backslash. Change the value in the rule, with a `pattern` and a `template` on the edge
end, so the end names the mapped id. In JSON each row has `id`, `state`, `mapped` and `rule`.

### `made_nothing`

Text heading: Rules that fired and made nothing. Each row is a pack and a data rule whose edges
reached values, which the edges' own `where`, `pattern` or `listed_at` then left out everywhere: the
rule made no node, edge or attribute in the whole map, and listed no skipped row. A single fire
left out that way lists no row, since the filter says the rule has no business there. When a whole
rule is listed, check its filter against the files: a pattern that fits none of them looks the same.

### `differing`

Text heading: Attributes that differ between files. Each row is a node and an attribute that two
files give different values. The map writes the attribute as `differs` rather than pick one. When
it is not empty, find the files that declare the node and decide which value is right.

### `executed`

Text heading: Rules executed. Each row is a pack, a rule and how many times it fired. It is the
count behind `zero_fires`. When a count is higher or lower than the files suggest, run the
navigation commands on the nodes the rule makes.

### `map_passes`

Text heading: Map rule passes. Map rules join what the file rules found. Each pass lists the map
rules that fired in it. The passes stop at one that adds nothing. When a loaded rutter has map
rules that mark a place decided at run time, or map rules that emit only attributes, one more pass
after it runs those rules alone. When every map rule is of that kind, pass 1 shows `none`: it ran
and had no rule to fire. An empty list means no map rule runs. There is nothing to fix here; it
explains edges no single file holds.

### `read_early`

Text heading: Map rules that read the map before it was finished. After the last pass, the engine
runs every map rule once more over the finished map, changing nothing, and compares. Each row is
a pack, a rule, the file and line of a fact, the fact, `in_map`, and the reason. A row comes in
two kinds:

- `in_map: true`, in the text `in the map, not on the finished map`: the rule made the fact, and
  on the finished map it would not. An `unless` chain, a `not` step, a `try` fallback, or the
  nearest node of an `ancestors` or `prefixes` step read the map before another map rule made
  what changes the answer. An edge to an end no file rule found or named, as an `on_miss` mark,
  makes no row: the engine takes it back.
- `in_map: false`, in the text `on the finished map, not in the map`: the rule would make the
  fact on the finished map, and no pass made it. The rule last ran before another map rule made
  what it reads, such as a node a rule of the last pass made.

The reason says when the rule read the map, as the start of a pass, and which map rule made the
fact that changes its answer, and in which pass. When taking out one fact gives back the rule's
answer, it names that fact. A fact a rule made at several places is taken out whole, at all of
them. When only all of that rule's facts of one kind at one node do, it names the kind, as
`kit/claim made owned_by edges`. Otherwise it says that the result differs on
the finished map, and names the map rules that made what the rule reads. Only the first 16 rows
of a rule get this search; the others name the map rules that make the edge kinds its steps walk.
A difference the rule's own facts decide lists no row, such as a rule that refuses where its own
edge already is. The map is the same with or without this check:

```text
Map rules that read the map before it was finished:
  kit orphan yard/a.yard:1 in the map, not on the finished map: edge stray kit.item::a -> kit.item::a: this rule read the map at the start of pass 1, before kit/claim made edge owned_by kit.item::a -> kit.box::x in pass 1
  kit ring yard/a.yard:2 on the finished map, not in the map: edge rings kit.call::x -> kit.call::x: this rule last read the map at the start of pass 2, before kit/mark made node kit.call kit.call::x in pass 3; kit/mark runs in the last pass, after every other map rule, as each rule that emits only attributes or a run-time mark does
```

Here `orphan` marks each item no box owns with an `unless` on `owned_by`, and `claim` makes
`owned_by` in the same pass. The passes cannot be reordered from a rule, so for a row in the map:

- Make the fact the rule tests with a file rule. It is then in the map before pass 1.
- When the rule only marks a place, as `orphan` does, emit only an attribute. Such a rule runs in
  the last pass, after every rule that makes edges, so its `unless` sees each of them.
- Otherwise restate the rule so that it does not test the absence of a fact a map rule makes:
  test the file-rule facts that the other map rule reads.

In the second row, `mark` writes a run-time mark, so it runs in the last pass, after `ring`, and
no rule that makes edges ever reads its node. For a row not in the map, read the file-rule facts
the last-pass rule reads, or make the node with a file rule. Then map again and check that the
row is gone.

### `packs`

Text heading: Rutters. Each row is a rutter and its version: the ones pinned and the ones they
depend on, such as `php_basic` here. When a version is not the one you pinned, run `periplus
status`.

### `selected`

Text: the `selected` count under Files. How many files the rules read. When it is lower than you
expect, compare it with `unread`.

### `opened`

Not in the text report. The JSON list of the files the rules opened, in order. Use it to confirm a
file was read at all.

### `excluded`

Text: the `excluded` count under Files. How many files that a rule would have read an exclude
pattern removed, of a rutter or of the settings. A folder whose every file a pattern excludes is
not entered, so its files are not counted. `excluded_by` names the patterns.

### `excluded_by`

Text heading: Files excluded, by the pattern that took them out. Each row is a pattern, how many
files it removed and who wrote it: `rutter NAME`, or the key in the settings. A file counts once,
for the first pattern that takes it, those of the settings before those of the rutters. A file
that no folder under `first_party.include` holds has no pattern, and is counted as
`outside first_party.include`. When you want the files read, as the tests a rutter leaves out,
give `re_include` in the settings a pattern that matches them. In JSON each row holds `pattern`
(or null), `by` and `files`.

### `nodes`

Text: the `nodes` count under Map. How many nodes the map holds. When it is lower than you
expect, check `unread` for files no rule read and `skipped` for matches that made
nothing.

### `edges`

Text: the `edges` count under Map. How many edges the map holds. With `nodes`, it is the quickest
sign that a change to a rule did something.

### `internal`

Text: the line `internal: N nodes and M edges left out` under Map, printed only when either count
is above zero. JSON: `{"nodes": N, "edges": M}`. How many nodes of a type marked `internal`, or
below one, the written map leaves out, and how many edges with an end on one. Those types serve
the map rules only. There is nothing to fix here; it explains why `nodes` and `edges` are lower
than the rules made. The README's [What the map holds](../README.md#what-the-map-holds) says what
stays in the map, call sites marked `resolution: runtime` among them.

### `boundaries`

Text: the Boundaries section. JSON: `{"total": N, "by_node": [{"node", "edges"}]}`. `total` counts
the nodes in state `boundary`: what a rule identified outside the mapped code. Each row is one such
node and the number of edges into it, most first; the text shows ten. An API node's row counts the
project things and the marked ends that enter it.

### `unknown_boundaries`

Text: the Unknown boundaries section. JSON: `{"total": N, "by_pack": {...}, "by_reason": {...}}`.
`total` counts the nodes in state `unknown_boundary`: what the map could not make known.
`by_pack` names the pack whose rule set the mark. `by_reason` is `no rule says what it is`,
an end the rules reach and cannot name, as a method called on a value whose type the code does not
write, or `chosen when the code runs`, a call whose target the code builds. A node of the first
reason may be a rule a rutter still lacks. `periplus find --state unknown_boundary` lists them;
the map's `counts.nodes_by_state` counts them, and each row a command prints names its state.

### `type_conflicts`

Text: the Type conflicts section. JSON: `{"total": N, "edges_left_out": M, "by_node": [{"node",
"candidates"}]}`. `total` counts the nodes that rules typed as types on different branches of one
ancestor, such as two kinds of form for one class. Each such node keeps the nearest type the
candidates share, and its `type_conflict` attribute names each candidate as `<type> by
<pack>/<rule>`. `edges_left_out` counts the edges only a candidate type could carry, which the map
does not write. Each row is one node and its candidates; the text shows ten. Fix the rule that
should not match the node, or declare one candidate below the other. `periplus find --type <type>`
lists the nodes a candidate type names.

### `map`

Text: the `path` row under Map. Where the map was written, or `null` when a problem stopped the
run. Read the map with the navigation commands in [docs/navigation.md](navigation.md).

### Slow rules, on standard error

Not part of the report. A rule or span that spends more than 10 seconds on one file is named on
standard error as it runs, `periplus map: slow: rule <rule> of rutter <rutter> on <file>: 10.00 s
so far, still running`, and again with its time when it ends. Timings differ between machines, so
they stay out of the report and the map. A line almost always means a pattern that backtracks;
[the text rules page](rutter-author-guide-text.md#a-rule-that-runs-long) says how to find it.
`--slow-after SECONDS` changes the limit. One match that runs past `pattern_time_limit` seconds
of processor time stops the run with exit 36.

## Read the map

The setting `greetBanner` is one node. The `.module` file provides it and the behavior reads it.

<!-- nav-run -->
```
$ periplus show drupal.js_setting::greetBanner
periplus show drupal.js_setting::greetBanner
type: drupal.js_setting
state: mapped
location: web/modules/custom/greet/greet.module:11
provenance: drupal_js_basic:setting_attached_in_array  declared
description: none

Outgoing (0):
  none

Incoming (2):
  provides_setting:
    php.function::greet_preprocess_page  php.function  mapped  web/modules/custom/greet/greet.module:11  x1  inferred  drupal_js_basic:setting_attached_in_array_in_function
      | 'greetBanner' => [
  reads_setting:
    drupal.js_behavior::web/modules/custom/greet/js/banner.js:greetBanner  drupal.js_behavior  mapped  web/modules/custom/greet/js/banner.js:4  x1  declared  drupal_js_basic:setting_read_in_behavior
      | const banner = drupalSettings.greetBanner;
```

The script reaches the behavior it declares, the path it fetches whole and the module whose
folder holds it. The function `attach` written in the behavior's object is the behavior's, so it
is no node of its own. The path joined with `+` is known only when the script runs, so that call of
`fetch` ends at an unknown boundary, and the start the code writes is a `js.url_prefix`. `--raw`
follows every edge leaving the script, whatever its cause:

<!-- nav-run -->
```
$ periplus neighbors js.file::web/modules/custom/greet/js/banner.js --raw
periplus neighbors js.file::web/modules/custom/greet/js/banner.js
5 items
  1  drupal.js_behavior::web/modules/custom/greet/js/banner.js:greetBanner  drupal.js_behavior  mapped  via script_declares_behavior from js.file::web/modules/custom/greet/js/banner.js  web/modules/custom/greet/js/banner.js:2
      | Drupal.behaviors.greetBanner = {
  1  drupal.module::greet  drupal.module  mapped  via script_in_module from js.file::web/modules/custom/greet/js/banner.js  web/modules/custom/greet/js/banner.js:1
      | (function (Drupal, drupalSettings) {
  1  drupal.url_path::/greet/hello  drupal.url_path  referenced  via script_links_to_path from js.file::web/modules/custom/greet/js/banner.js  web/modules/custom/greet/js/banner.js:5
      | fetch('/greet/hello');
  1  js.url_call::web/modules/custom/greet/js/banner.js|fetch  js.url_call  unknown_boundary  via script_requests_url from js.file::web/modules/custom/greet/js/banner.js  web/modules/custom/greet/js/banner.js:6
      | fetch('/greet/user/' + banner.color);
  1  js.url_prefix::/greet/user/  js.url_prefix  mapped  via script_requests_url_below from js.file::web/modules/custom/greet/js/banner.js  web/modules/custom/greet/js/banner.js:6
      | fetch('/greet/user/' + banner.color);
```

## A shape the map lacks

The map lacks a node or an edge the code holds. Before you write a rule for it, look for it in the
list of what the rutter that maps that part of the stack does not read: `periplus legend --missing`
prints it for every rutter of the map, `periplus legend --missing go_basic` for one.
A shape listed there is a rule not written yet: the rutter's authors saw it and left it out, so it needs a new rule, not a fix.

Do not wait for the report to point at it. A rutter refuses a shape by not matching it, so a
refused shape beside shapes the rule accepts leaves no report row at all: the rule fires on the
accepted ones and is listed under `executed` with its count. The report shows a shape not mapped
yet only in two cases: a rule that matched nothing in the whole project, under `zero_fires`, and a match the
rule found and could not finish, under `skipped`. The three examples below show both rows, and a
shape that leaves none.

A path joined with `+` is a shape the rule `path_requested` of `drupal_js_basic` does not take. In
the planted project that rule fires once, on the whole path, and no row of its own tells of the
joined one. A second project, `joined-only`, beside the planted one, holds one script with only a
joined path.

<!-- nav-file: joined-only/.periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - drupal_basic@0.6.2
  - js_basic@0.0.4
  - drupal_js_basic@0.3.1
```

<!-- nav-file: joined-only/web/modules/custom/join/js/join.js -->
```js
const id = 7;
fetch('/join/user/' + id);
```

Mapped there, the report lists `path_requested` under `zero_fires`, in the text heading Rules that
fired zero times. Another rule keeps the call itself, as the one row under Unknown boundaries.

<details>
<summary>The text report of joined-only</summary>

<!-- nav-run: joined-only -->
```
$ periplus map
periplus map

Rutters that selected no file:
  drupal_basic: config = ./config/sync, no such folder; custom_module = ./web/modules/custom, 1 folder found; custom_theme = ./web/themes/custom, no such folder; if the code is elsewhere, declare the folder under folders in .periplus/settings.yml

Map:
  path    /path/to/project/.periplus/map.json
  nodes   4
  edges   3
  internal: 8 nodes and 5 edges left out

Boundaries:
  total 1
  js.function::fetch 1

Unknown boundaries:
  total 1
  by rutter: drupal_js_basic 1
  by reason: chosen when the code runs 1

Type conflicts:
  total 0
  edges left out 0

Files:
  selected  1
  excluded  0
  unread    0
  unlisted  0
  outside   0

Files excluded, by the pattern that took them out:
  none

Files no rule read, by ending:
  none

Files no rule read:
  none

Folders that could not be listed:
  none

Files outside every rutter's folders, by folder:
  none

Files that did not parse cleanly:
  none

Rutters:
  drupal_basic 0.6.2
  drupal_js_basic 0.3.1
  js_basic 0.0.4
  php_basic 0.5.2
  twig_basic 0.1.0
  yaml_basic 0.1.0

Rules executed:
...
  drupal_js_basic path_requested fired 0
...

Rules that fired zero times:
...
  drupal_js_basic path_requested
...

Rules whose file pattern selected no file:
  none

Rules that fired zero times and walked to nodes a withhold rule took out:
  none

Rules that fired and made nothing:
  none

Map rule passes:
  pass 1: none
  pass 2: none

Map rules that read the map before it was finished:
  none

Rules not executed:
  none

Matches skipped:
  none

Attributes that differ between files:
  none

Problems:
  none
```

</details>

A call whose function is a value, not a written name, is a shape not mapped yet too: the map
cannot say which function runs. The rule `calls_function_not_a_name` matches the call
`$variables['greet_notify'](...)` in the planted `.module` file and cannot build an edge from it,
so the report of the planted project lists it under `skipped`, in the text heading Matches
skipped, at its line. The library `cdn` leaves no row: `library_script` leaves out a script
listed by URL with its own `where`, since a URL names no file to map.

<details>
<summary>The text report of the planted project</summary>

<!-- nav-run -->
```
$ periplus map
periplus map

Map:
  path    /path/to/project/.periplus/map.json
  nodes   18
  edges   20
  internal: 37 nodes and 21 edges left out

Boundaries:
  total 2
  drupal.hook::preprocess_HOOK 1
  js.function::fetch 1

Unknown boundaries:
  total 1
  by rutter: drupal_js_basic 1
  by reason: chosen when the code runs 1

Type conflicts:
  total 0
  edges left out 0

Files:
  selected  5
  excluded  0
  unread    1
  unlisted  0
  outside   0

Files excluded, by the pattern that took them out:
  none

Files no rule read, by ending:
  md 1

Files no rule read:
  web/modules/custom/greet/README.md

Folders that could not be listed:
  none

Files outside every rutter's folders, by folder:
  none

Files that did not parse cleanly:
  none

Rutters:
  drupal_basic 0.6.2
  drupal_js_basic 0.3.1
  js_basic 0.0.4
  myproject 0.0.1
  php_basic 0.5.2
  twig_basic 0.1.0
  yaml_basic 0.1.0

Rules executed:
...

Rules that fired zero times:
...

Rules whose file pattern selected no file:
  none

Rules that fired zero times and walked to nodes a withhold rule took out:
  none

Rules that fired and made nothing:
  none

Map rule passes:
  pass 1: drupal_basic preprocess_instance_by_shape fired 1, drupal_basic claim_folder fired 3, drupal_basic library_in_module fired 2
  pass 2: drupal_basic function_in_module fired 1, drupal_basic template_member_of_module fired 1, drupal_js_basic script_in_module fired 1
  pass 3: drupal_js_basic behavior_in_module fired 1
  pass 4: none
  pass 5: none

Map rules that read the map before it was finished:
  none

Rules not executed:
  none

Matches skipped:
  web/modules/custom/greet/greet.module:17 calls_function_not_a_name the function `$variables['greet_notify']` is not a plain written name, so the rule cannot say what it is and the map has no edge

Attributes that differ between files:
  none

Problems:
  none
```

</details>

A setting key nested below a first-level key is the third. The rule `setting_attached_in_array`
fires on the first-level key `greetBanner` of the planted `.module` file, and the nested key
`color` appears nowhere: no node, no report row. `periplus find color` meets the word only in the
source line of another match.

<!-- nav-run -->
```
$ periplus show drupal.js_setting::greetBanner
periplus show drupal.js_setting::greetBanner
type: drupal.js_setting
state: mapped
location: web/modules/custom/greet/greet.module:11
provenance: drupal_js_basic:setting_attached_in_array  declared
description: none

Outgoing (0):
  none

Incoming (2):
  provides_setting:
    php.function::greet_preprocess_page  php.function  mapped  web/modules/custom/greet/greet.module:11  x1  inferred  drupal_js_basic:setting_attached_in_array_in_function
      | 'greetBanner' => [
  reads_setting:
    drupal.js_behavior::web/modules/custom/greet/js/banner.js:greetBanner  drupal.js_behavior  mapped  web/modules/custom/greet/js/banner.js:4  x1  declared  drupal_js_basic:setting_read_in_behavior
      | const banner = drupalSettings.greetBanner;
```

<!-- nav-run -->
```
$ periplus find color
periplus find: 0 things, 3 matching edges
edges by kind: js_calls 1, script_requests_url 1, script_requests_url_below 1

edges:
  web/modules/custom/greet/js/banner.js:6  [source]  js_calls web/modules/custom/greet/js/banner.js:greetBanner -> js.function::fetch; script_requests_url web/modules/custom/greet/js/banner.js -> web/modules/custom/greet/js/banner.js|fetch; script_requests_url_below web/modules/custom/greet/js/banner.js -> /greet/user/
      | fetch('/greet/user/' + banner.color);
```

## Where a rule belongs

A rule for a convention only this project uses stays in the project's own rutter, a folder under
`.periplus/packs` named `<pack>@<version>` with a `pack.yaml`. A rule for a shape any project on
the stack can hold goes to the bundled rutter for that stack, so every project gets it. Write a
rule in the project first, and move it once a second project needs it. The pins sit in
`.periplus/settings.yml`, and a bundled rutter loads by its pin alone; `periplus status` lists the
search path the pins are found on: the project's packs, the user configuration directory, the bundled
rutters, and any `pack_paths`.

The bundled example is `path_requested` in `drupal_js_basic`: a path written whole in a
script string, `fetch('/greet/hello')`, is plain JavaScript on any Drupal site, so the rule ships
with the rutter.

The project-only example is the rule `event_from_data_track` of the planted project's rutter
`myproject@0.0.1`. The planted templates mark an element to track with a `data-track` attribute, a
convention of this project and no other, so the rule stays in the project. Its `pack.yaml` depends
on `drupal_basic`, whose type `drupal_template_text` the rule reads. Its `event.yaml` declares the
node type `myproject.event` and holds the rule.

<!-- nav-file: .periplus/packs/myproject@0.0.1/pack.yaml -->
```yaml
# What it maps, and what it does not map yet.
# This project's own rutter: its templates mark an element to track with a data-track
# attribute, a convention no other project shares. event.yaml declares the node type
# myproject.event and reads drupal_basic's type drupal_template_text for the attribute.
# - A value written by Twig, data-track="{{ name }}", makes no node.
pack: myproject
version: 0.0.1
depends: [drupal_basic]
```

<!-- nav-file: .periplus/packs/myproject@0.0.1/event.yaml -->
```yaml
node_types:
- name: myproject.event
  id_namespace: myproject.event

rules:
# data-track="name" in a template: the event the element sends.
- rule: event_from_data_track
  reads: file
  in: [module_root, theme_root]
  match:
    file: '*.html'
    filetype: drupal_template_text
    text: 'data-track="(?<event>[\w-]+)"'
  id: {template: '{event}'}
  line: {capture: event}
  emits: [{node: {type: myproject.event}}]
  confidence: declared
```

A template of the `greet` module carries the attribute.

<!-- nav-file: web/modules/custom/greet/templates/card.html.twig -->
```twig
<div class="card" data-track="card-open">{{ title }}</div>
```

The map holds the event.

<!-- nav-run -->
```
$ periplus show myproject.event::card-open
periplus show myproject.event::card-open
type: myproject.event
state: mapped
location: web/modules/custom/greet/templates/card.html.twig:1
provenance: myproject:event_from_data_track  declared
description: none

Outgoing (0):
  none

Incoming (0):
  none
```

## When a gap is the engine's

A gap is the engine's only when no rule can state the shape. The test is to write the rule two
ways: two formulations, each written and run, and each refused by `periplus validate` or by the
map command with an engine message. One refusal shows only that one formulation cannot run; the
other may. Any other gap is a rule not yet written. A gap no rule can state is the only reason to
touch the engine; quote the engine's message for each formulation when you report it.

A third project, `broken`, beside the planted one, pins its own rutter `own@0.0.1`. Its one rule
takes the node's id from a call's argument and also sets `match.body_child`. The run below shows
one refusal; a second formulation of the same shape must be refused as well before the gap is the
engine's.

<!-- nav-file: broken/.periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - own@0.0.1
```

<!-- nav-file: broken/.periplus/packs/own@0.0.1/pack.yaml -->
```yaml
pack: own
version: 0.0.1
depends: [php_basic]
```

<!-- nav-file: broken/.periplus/packs/own@0.0.1/rules/own.yaml -->
```yaml
node_types:
- {name: own.entry, id_namespace: own.entry}

rules:
- rule: group
  reads: file
  in: [source]
  match:
    declaration: scoped_call_expression
    name_child: name
    body_child: arguments
    filetype: php
  id: {from: {argument: 0}}
  emits: [{node: {type: own.entry}}]
  confidence: declared
```

The map command refuses the whole project and writes no map, with the engine's message under
Problems and exit 26.

<!-- nav-run: broken -->
```
$ periplus map
periplus map

Map:
  path    not written
  nodes   0
  edges   0

Boundaries:
  total 0

Unknown boundaries:
  total 0

Type conflicts:
  total 0
  edges left out 0

Files:
  selected  0
  excluded  0
  unread    0
  unlisted  0
  outside   0

Files excluded, by the pattern that took them out:
  none

Files no rule read, by ending:
  none

Files no rule read:
  none

Folders that could not be listed:
  none

Files outside every rutter's folders, by folder:
  none

Files that did not parse cleanly:
  none

Rutters:
  none

Rules executed:
  none

Rules that fired zero times:
  none

Rules whose file pattern selected no file:
  none

Rules that fired zero times and walked to nodes a withhold rule took out:
  none

Rules that fired and made nothing:
  none

Map rule passes:
  none

Map rules that read the map before it was finished:
  none

Rules not executed:
  none

Matches skipped:
  none

Attributes that differ between files:
  none

Problems:
  error 26: own/rules/own.yaml: the rule group cannot be executed: an id from a call's argument cannot be combined with match.body_child
(exit 26)
```
