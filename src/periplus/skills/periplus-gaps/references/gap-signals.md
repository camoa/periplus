# Map report parts that show a gap, and who closes each

`periplus map --format json` prints the map report; the text report gives the same parts under
the headings below. Each part says what a row means and where its fix belongs: a **rule** (a new
rule, or a change to one, in the rutter that covers the stack), a **rutter** (a stack no rutter
covers), the **settings**, the **code**, or the **engine**. No part below is the engine's by
itself; claim an engine gap only as the skill's "Where a rule belongs" says.
[Reading the map report](https://github.com/camoa/periplus/blob/v0.17.0/docs/map-report-guide.md)
explains every part.

## Files the rules did not read

| JSON key, heading | A row means | Fix |
|---|---|---|
| `unread`, Files no rule read | A file in the rules' folders that no rule read. The map knows nothing of it. | A whole family of code files: a rule, or a rutter when no rutter covers the language. A manifest or a single stray file: nothing, or `exclude` in the settings. |
| `parse_errors`, Files that did not parse cleanly | The parser met text it does not know, so rules may miss part of the file. | The code, when it holds a syntax error. Otherwise report it; a form the grammar does not know is not a rule gap. |
| `unlisted`, Folders that could not be listed | A folder the walk could not open. | Its permissions, or `exclude`. |
| `outside`, Files outside every rutter's folders | A folder of project files no rule's folder covers, and how many. | Code: the rutter's folder under `folders` in the settings, or the rutter that reads it. |
| `excluded_by`, Files excluded, by the pattern that took them out | Files an exclude took out, a rutter's or the settings', such as `**/*_test.go 54, rutter go_basic`. | The settings, when the files are the project's: `re_include` takes them back, with no rutter change. |

## Rules that ran and made less than they should

| JSON key, heading | A row means | Fix |
|---|---|---|
| `zero_fires`, Rules that fired zero times | A rule matched nothing. On a broad rutter most rules do. | A rule only when a rule you expected is here and the files hold its shape. |
| `no_file`, Rules whose file pattern selected no file | Files of the rule's type are in its folders, and its `match.file` pattern selects none. The pattern holds a folder or the ending, and a name is matched as its stem. | A rule: write the stem alone, as `'fields-*'`. |
| `not_executed`, Rules not executed | The engine cannot run a key the rule uses, with the reason. | A rule: write it in a form the engine runs. |
| `made_nothing`, Rules that fired and made nothing | A data rule reached values, and its own `where`, `pattern` or `listed_at` left out every one. | A rule: check that filter against the files. |
| `withheld_walks`, Rules that fired zero times and walked to nodes a withhold rule took out | A map rule fired zero times because a withhold rule took out the nodes its walks name. The row names one node and the withhold rule. | A rule: narrow the withhold rule, or test a node it leaves. When the loss is meant, name the withhold rule in the map rule's `yields_to`; the map stays the same. |
| `read_early`, Map rules that read the map before it was finished | A map rule read the map before another map rule finished it. `in the map, not on the finished map`: a fact the finished map would not state. `on the finished map, not in the map`: a fact missing that it would state. | A rule, in the rutter that owns it: make the fact it tests with a file rule, or make the rule emit only an attribute, so it runs in the last pass. |

## Matches skipped (`skipped`)

Each row is a file, a line, a rule and a reason: the rule matched there and could not build what
it emits. Open the file at the line.

Several rules try one call, so a row is a gap only when no edge in the map sits at its file and
line. This lists the rows with no edge there:

```
python3 ${CLAUDE_SKILL_DIR}/scripts/gap_read.py .periplus/map.json --skipped .periplus/map-report.json
```

| Reason in the row | Means | Fix |
|---|---|---|
| `no id: capture key matched empty text`, `no id: the entry's own key is empty` | A text rule's id capture matched empty text, or a data rule's entry has an empty key, as `'': {name: y}`. | The code, when the empty value is a mistake there. Otherwise a rule: narrow its pattern so it does not match there. |
| `the items before item N are read; item N is not read, or is read only in part` | A rule that reads a list item by item stopped before the end of the list. | A rule: its `item` pattern misses that item's form, or the capture runs past the end of the list. |
| `no item of the list is read; it does not start with an item` | The first item has a form the `item` pattern misses. | A rule, as above. |
| `no KIND edge: the code is in no class, function or method the map holds`, `no KIND edge: NAME matched empty text` | One end of an edge had no value; the rule's other edges still emit. | A rule, for the shape at that line. |
| `the id source NAME is absent` | The id names a value the match did not give. | A rule, for the shape at that line. |
| `nothing here declares or imports NAME in a way the rule reads, so the map has no edge` | No `resolve` step of a reference rule gave the name a target. | A rule: a resolution step for that form of name. |
| `the code does not say the X of NAME, so the map has no edge` | The edge's end needs X, as the package of a value's type, and the code does not write it there. | Often none: the code does not say it. A rule, when the type is written elsewhere. |
| `the X NAME is not a plain written name, so the rule cannot say what it is and the map has no edge` | The thing called or read is the result of other code. | A rule, when the code writes the type of that result. |
| `this code is in no function, method or class the map holds, so an edge has nothing to start at` | Code at file level, or in code no rule maps. | A rule that gives such code a node, or none. |
| `it is written inside the code that starts at line N, which has no name the map can use, ...` | The match sits in a holder with no id, as an anonymous class at the top of a file. | A rule that names the holder. |
| `fired and emitted nothing` | The rule matched and made no node and no edge. | A rule, for the shape at that line. |
| a row that names a node a map rule made | A map rule would start from, or reach, a node only another map rule made. Such a node is never read. | A rule: start from a node a file rule finds. |
| any other reason | A shape the rule does not cover. | A rule. |

A value the rule's own `where`, `pattern` or `listed_at` leaves out leaves no row: the rule chose
to make nothing there.

## Facts in conflict

| JSON key, heading | A row means | Fix |
|---|---|---|
| `type_conflicts`, Type conflicts | Rules typed one id as types on two branches of one ancestor. The node keeps the type they share. | A rule: narrow the one that should not match, or declare one type below the other. |
| `differing`, Attributes that differ between files | Two files give one node different values. | The code, when one file is wrong. Otherwise nothing: the map holds both as `differs`. |
| `unknown_boundaries`, Unknown boundaries | `no rule says what it is`: an end the rules reach and cannot name. `chosen when the code runs`: a call the code builds. | `no rule says what it is`: a rule, with `boundary` on the end, when the code writes what it is. `chosen when the code runs`: none; read it and accept it, as "Unknown boundaries" in the skill says. |

## Near misses (`near_misses`)

Heading: Ids a mapped id matches without the marks at the ends of the name. Each row
names the rule, an `unresolved` or `referenced` id with its state, and a mapped id of the same type that equals it once the
marks at either end of the name are dropped. The text report prints it only when it has rows.
Read it after any rule whose edge ends a value in a file names, such as a class in a YAML file.

```
Ids a mapped id matches without the marks at the ends of the name:
  widgets/widget_class: php.type::\Acme\Widgets\Clock is unresolved; the map holds php.type::Acme\Widgets\Clock
```

The fix is in the rule: the value carries a mark, here the leading backslash, that the target's
id lacks. Give the edge end a `pattern` and a `template` that drop it:

```yaml
to: {from: {key: class}, pattern: '^\\?(?<cls>.+)$', template: '{cls}', on_miss: unresolved}
```

After `periplus map`, the row is gone and the edge reaches the mapped class. Only an end in state
`unresolved` is compared; an end left `referenced`, the default, gets no row, so the same mark
shows only as a `referenced` id that starts with `\\`.

## Call sites with no target

A PHP call the rutter could not tie to a method, such as `$this->loader->loadAll()` through a
property with no type, leaves a `php.call_site` node and a `has_call_site` edge from its method.
It leaves no `calls` edge and no mark, so no report part and no state lists it. List the call
sites in the first-party folders:

```
$ periplus find --type php.call_site --path web/modules/custom --no-edges --limit 0
periplus find: 4 things (3 parts, 1 not mapped or with no location), 0 matching edges
not main by type: php.call_site 4

php.call_site::Drupal\shop\Controller\ItemsController::count::$this->loader->loadAll  php.call_site  mapped  web/modules/custom/shop/src/Controller/ItemsController.php:29
      | return new JsonResponse(['count' => count($this->loader->loadAll())]);
php.call_site::Drupal\shop\Controller\ItemsController::create::$container->get  php.call_site  mapped  web/modules/custom/shop/src/Controller/ItemsController.php:14
      | return new static($container->get('shop.item_loader'));
...
```

Then `periplus show` the method that holds each one. A call site whose line has a `calls` edge
reached a target, even an `unresolved` one; here `create` has `calls` at line 14. A call site
whose line has none, as `list` at line 18, is a gap. Group these by the property they call
through. With a type on the property, as `protected ItemLoader $loader`, `php_basic` gives `list`
a `calls` edge to `ItemLoader::loadAll`. Without one, the class is known only from what fills the
property, such as a service: that is a rule in the rutter of that framework. A call site in state `unknown_boundary` is a run-time call, as the
skill's Unknown boundaries section says.

## A name no file defines

A map holds the project's own code only. No rule reads the framework's files or a contributed
module's: a rutter lists what they define, as boundary groups, and an edge to a listed name ends
at a `boundary` node. So an `unresolved` service, hook or event, as `drupal.service::shop.mailer`,
is a name the project's code uses that no project file declares and no pinned rutter lists. It
means one of four things. Run `periplus show <id>` to see the rule and the line that name it,
then search the whole code base for its definer, the folders the map skips included:

```
$ grep -rn '^  shop.mailer:' .
```

For a hook, search `function hook_<name>(` in the `*.api.php` files; for an event, the text or
the constant the code names.

- The framework defines it, as Drupal core: a missing list entry in the framework's rutter, such
  as `drupal_basic`. The fix belongs in the bundled rutter: draft the upstream issue, as the
  rutter skill says.
- A contributed module defines it, and `periplus status` shows a bundled rutter for that module:
  pin the rutter when it is not pinned. When it is pinned, the name is a missing list entry in
  it, often from a newer module release: an upstream issue for that rutter.
- A contributed module with no rutter defines it: a missing rutter. Group the unresolved names by
  the module that defines them; the module with the most is the next add-on rutter to write. It
  lists the module's names, read once from its source, as the rutter skill shows. The gap-read
  program prints a first grouping under Detail gaps, as `unresolved  drupal.service  shop  2`:
  the type, then the name up to its first `.`, `_` or `\`. That lead is a question to check,
  not a fact: often it is the module, and the search above says which.
- The project's own mapped code defines it: a rule bug. The rule that should find the definer
  misses its shape, or the rule that names it misreads the id; check `near_misses`.

No hit anywhere: a site fault. The code names a thing that does not exist, and no rule fixes it.

An unresolved or unidentified find is the map doing its job, not a defect to hide: the code wrote
a name no pinned rutter lists. Close it with the list entry or the rutter that names it, never
with a rule that guesses the target from the name's shape.

A `referenced` node is a name a file uses that no rule looked for, such as a route path no route
file serves. Search for its definer the same way. A hit outside the mapped folders: not a
fault; set `folders` when the map should read it, or list the name in a rutter. A hit in a
mapped file: a missing rule, for the shape at that line.
