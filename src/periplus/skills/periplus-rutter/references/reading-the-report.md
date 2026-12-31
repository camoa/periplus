# Read the map report after a rule

`periplus map` prints a report; `periplus map --format json` gives the same parts under the JSON
keys below. After a new rule, read these parts, in this order.

| Part (JSON key) | Text heading | What it tells the author |
|---|---|---|
| `problems` | Problems | what the run could not do; should be empty |
| `added_folders` | Folders whose values rutters that do not depend on each other add up | a folder two rutters add up; the rules of every rutter that reads it read both values; printed only with rows |
| `not_executed` | Rules not executed | each rule the engine cannot run, with the reason; should be empty |
| `executed` | Rules executed | how many times each rule fired; compare with the files |
| `zero_fires` | Rules that fired zero times | rules that matched nothing; a rule you expected here holds a shape the files lack, or each match starts inside a section the file type skips, such as a comment or a string. The file type's `sections`, in its rutter's `pack.yaml`, name them, as `php_basic`'s `block_comment`; name the one the rule must read in `match.reads_sections`, as `[block_comment]` for a docblock |
| `no_file` | Rules whose file pattern selected no file | a `match.file` with a folder part or an ending; write the stem alone, as `'fields-*'` |
| `skipped` | Matches skipped | each match that made less than its rule names, with file, line, rule and reason |
| `near_misses` | Ids a mapped id matches without the marks at the ends of the name | an edge end whose value carries a mark the target's id lacks, such as a leading backslash; printed only with rows |
| `made_nothing` | Rules that fired and made nothing | a data rule whose filter left out every value; check the filter |
| `map_passes` | Map rule passes | which map rules added something in each pass |
| `read_early` | Map rules that read the map before it was finished | a map rule fact that depends on pass order |
| `withheld_walks` | Rules that fired zero times and walked to nodes a withhold rule took out | a loss its author may not expect; see [Map rules](map-rules.md#yields_to) |
| `differing` | Attributes that differ between files | a node two places give different values |
| `type_conflicts` | Type conflicts | nodes typed on two branches of one ancestor |
| `unread` | Files no rule read | files in the rules' folders that no rule read; a whole ending is a rule to write |
| `unlisted` | Folders that could not be listed | folders the walk could not open |
| `outside` | Files outside every rutter's folders | project files no rule's folder covers, by folder |
| `internal` | Map, `internal:` line | nodes and edges of internal types left out of the written map |

## Skipped rows

A skipped row is a match the rule could not turn into what it emits. Open the file at the line:
the shape there is one the rule does not cover. Common reasons:

- `no id: capture key matched empty text`: the id capture matched empty text, as an empty cell.
- `no <kind> edge: the capture b matched empty text`: one edge end lacked its value; the rule's other edges
  still emit.
- `nothing here declares or imports NAME in a way the rule reads, so the map has no edge`: no
  `resolve` step gave the name a target.
- `the code does not say the X of NAME, so the map has no edge`: the end's template names `{X}`, and
  the match gives it no value.
- `it is written inside the code that starts at line N, which has no name the map can use, so its
  enclosing type is not known and it is left out`: the match's holder
  lacks an enclosing value of its own, as an anonymous class at the top of a file.
- `the id source enclosing_method is absent: no member of X holds it`: no member of the holder X
  that a rule mints holds the match, as a function in a method that is itself a holder; use
  `{enclosing_type}` there, which is the method's id.
- `the items before item 1 are read; item 1 is not read, or is read only in part`: a `split` with
  `item` stopped before the end of the list.
- A map rule that would start from, or reach by a `node` step, a node only a map rule made. The
  row names that node and the rule that made it. Start from a node a file rule finds.

A value the rule's own `where`, `pattern` or `listed_at` leaves out is not a skipped row: the rule
chose to make nothing there.

## Rows for a reference rule

A reference rule lists a call it could not resolve under `skipped`, with the written name. That
row, not a text rule, is the place to start when an argument is a variable. A call whose method
name is a variable is an unknown boundary: mark it, and never invent a target.

## Find what the new edges end on

Run `periplus find :: --limit 0 --no-edges --format json` and look up the `to` ids of the new edges
there. A `referenced` or `unresolved` node is what the next rule has to define.
