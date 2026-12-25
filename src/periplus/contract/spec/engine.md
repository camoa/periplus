# The engine

What the tool must do, in order, and what it must refuse. The four schemas in `schema/` are
the machine-checkable half; this is the half a person builds against.

Every requirement here comes from something that happened. Where a line exists because
something broke, the measurement is beside it.

## What the engine is

A program that reads packs and a settings file, opens source files, and writes a map.

It contains no knowledge of any language, framework, or file format. Every construct name,
condition, id part and emit target comes from a pack. The test is mechanical: the string
`php`, `go`, `drupal`, `twig` must not appear in the engine outside a comment.

It is not a server, a daemon, a database, or a language server. It runs, writes a file, and
exits.

## The run, in order

The order is not an implementation detail. Two steps of it are load-bearing and named as
such below.

### 1. Resolve settings

Read the project settings file. It names the packs, and it may override any folder a pack
declares. Absent settings is an error, not a default — the engine must not guess where a
repository keeps its configuration.
A name or a value under `values` that is not text, such as `8` or `true`, refuses the settings
file with exit 4, rather than reading it as a number.

### 2. Resolve the pack graph, and build the type table

**Before any source file is opened.** A pack may only name a type it declares or that a pack
in its dependency graph declares; that check runs here, against zero source files, and a
violation fails the run.

Packs form a directed acyclic graph, not a chain. Contributions merge additively and without
depending on order, because a graph has no single load order to appeal to. Two files
declaring the same type is a conflict and fails. Two files contributing rules to one type is
ordinary.

A folder's value follows the same graph. A pack that names a folder a pack it depends on names
replaces that value. Packs that give one folder different values, none depending on another, add
their values up, sorted and each item once, when they all depend on a pack that gives the folder
a value; with no such pack the run fails with exit 18. With `base` giving `source: ./**`, and
`shop` and `blog` each depending on `base` and giving `source: ./shop/**` and `source:
./blog/**`, a project that pins both reads `source` as `./blog/**` and `./shop/**`. A folder in
the project settings replaces every pack's value. The map report names each folder whose values
were added up, under `added_folders`, with each pack's value and the value used.

There are no kinds of pack. A pack with nothing beneath it is a root and need not be a
language. If any level were special, a third party could not occupy it.

The grammar keys of every pack that declares one file type and pins a grammar combine into one
grammar, in load order. A pack adds keys and list entries; it does not change a value another
pack sets. A key the engine reads with a default counts as set to that default by the first
pack. `identity.call_arguments` has no default. A pack that gives `identity`, a grammar key past
the pin, or `imports`, and declares no file type read as a tree, is refused: no grammar reads
those keys.

A pack file's top-level `units` lists node types. Each name must be a type the pack declares or a
pack it depends on declares; any other name fails the run with exit 19, as `app/rules/units.yaml:
units lists no.such, which neither app nor a pack it depends on declares`. The folder of each
location of each mapped node of a listed type, or of a type below it, is a unit folder. A file
belongs to the nearest unit folder at or above it, and a unit folder inside another is a unit of
its own. Units add no node or edge; they decide only whether and how the map is split (step 7).

### 3. Select files

From the folders each rule names, filtered by the extensions packs claim, minus every
exclusion.

Exclusion is not the boundary. A boundary file is unread and the things inside it may still
be nodes, because first-party code names them. An excluded file does not exist as far as the
map is concerned, not even as the target of a reference, and the check happens here, before
anything parses. A settings file may exclude what a pack would read and re-include what a
pack excluded; the project has the last word in both directions.

### 4. Run source rules

Every rule whose `reads` is `file`, over every selected file, in any order. They cannot see
each other, which is why their order does not matter.

A file is opened as a parse tree when a pack claims its extension and declares a grammar,
and as text otherwise. A pack with no grammar is legal and complete — `packs/twig` maps
templates with patterns alone.

The `grammar` block pins the parser runtime, `provider` at `provider_version`, and the grammar,
`language` at `grammar_version`. Three optional keys name the grammar in full: `distribution`,
the package whose version is `grammar_version`, else `<provider>-<language>`; `module`, the
module imported, else `tree_sitter_<language>`; and `function`, the module's function that gives
the language, else `language_<language>`, or `language` when the module has no such function.
The engine reads these names from the block and knows no grammar of its own. Before the check,
`map` and `validate` install a pinned grammar that neither the Python environment nor Periplus'
grammar folder holds, unless `--no-install` or `PERIPLUS_NO_INSTALL` turns that off.

### 5. Run map rules to a fixpoint

Every rule whose `reads` is `map`, repeatedly, until nothing changes. A rule that writes the mark
`resolution: runtime` is held back from the loop and runs once, in one last pass after it. So
does a rule that emits only attributes: no rule reads a node attribute, so nothing waits on it,
and its `unless` chains see every edge the loop made.

It terminates because a pass may only add attributes or refine a type downward through a
hierarchy the packs declare, and that hierarchy is finite. Nothing moves back up. Edges a map
rule adds terminate too: map rules match and follow only nodes and edges the rules found or file
rules emitted, never an end a map rule composed, so the ids a pass reads are fixed once the file
rules have run. Edges merge on `(kind, from, to)` over that finite set, and a pass that adds
nothing stops the loop.

Each pass reads the map as it stood when the pass began, rules in load order and nodes in id
order, so a rule reads an edge another map rule made in the next pass, and the map stays
byte-identical across runs.

The engine must report how many passes ran and which rules fired in each. The fixpoint hides
its own sequencing, and when a classification comes out wrong, "it fired in pass three off a
type assigned in pass two" is the only thing that makes it traceable.

### 6. Merge and resolve

Nodes merge on their id. Edges merge on `(kind, from, to)`; their locations accumulate and
`occurrences` is the count. Deduplicating per pair and discarding the rest was measured at
186 caller functions against 303 call sites, and one pair in a real map had 58.

An endpoint naming no node becomes one: `boundary` when a pack's `boundary` lists it, when its
type is declared `boundary: true`, or when an edge's end has `boundary`; `unresolved` or
`unknown_boundary` when an edge's end has that `on_miss`; `referenced` when nothing marks it. When
marks differ, mapped beats boundary, boundary beats unresolved, and unresolved beats
unknown_boundary, whatever the rule and file order. A node a rule found whose `resolution`
attribute is `runtime` reads `unknown_boundary`. Doing this took dangling edges in one real map from 792 of 884 to
zero. A boundary group gives a `type`, the `ancestry` edge kinds and its `names`; a listed node
takes the group's type, no location, and the drawing pack's provenance. A name's value is a node
type: a mapped class whose ancestry edges reach the name through mapped classes is classified by
it, or keeps its type with a skipped row when its type and the value lie on no one chain.

### 7. Emit

Canonical JSON. Keys in a fixed order, arrays sorted by a declared key, LF, no trailing
whitespace, no timestamps, no absolute paths.

Every map file Periplus writes (the single file, a cover, a sheet, and what `slice`, `extract`,
`join`, `common` and `minus` write) has this text shape, so each node, edge and cover row is one
line and a diff stays line by line:

- No indentation, ASCII only (other characters as `\uXXXX`), no space after `,` or `:`.
- `{` on the first line. Then each top-level key, sorted, on its own line, the lines joined by
  `,`. A value that is an object or a list with members opens on its key's line with `{` or `[`;
  each member or item follows on its own line, written compact with sorted keys, the lines joined
  by `,`; then `}` or `]` on its own line. Any other value, `{}` and `[]` included, is written
  compact on its key's line.
- `}` and one LF end the file. An empty document is `{}` and one LF.

```
{
"counts":{
"edges":1,
"edges_by_kind":{"calls":1},
...
},
"edges":[
{"from":"a","kind":"calls","locations":[{"file":"a.go","line":3}],"provenance":[...],"to":"b"}
],
"nodes":[
{"id":"a",...},
{"id":"b",...}
],
"periplus_map_version":0,
...
}
```

The map goes to `.periplus/map.json`. When the loaded rutters list no unit type, or the map holds
fewer than two **unit nodes** (mapped nodes of a type a loaded rutter lists in `units`, or of a type
below one), it is that one file. Otherwise it is written as a **cover** at that path and
**sheets** under `.periplus/map/`. There is no size limit. `map --output`, `slice --out`,
`extract`, `join`, `common` and `minus` always write one file.

The layout is a function of the map document and the unit types alone: never of an earlier
layout, the clock or a directory listing.

- The folder of each location of each unit node is a unit folder. A file belongs to the nearest
  unit folder at or above it. Each unit folder is one sheet, holding its files; a unit folder
  inside another is a sheet of its own and is not part of its parent's.
- Files outside every unit folder: one sheet per folder, holding that folder's own files only.
- Nodes with no location are one sheet.
- A node lives in the sheet of its first location's file. An edge lives in its from-node's sheet,
  wherever its to-node is. An id joins sheets; nothing else does.

Sheet names, relative to `.periplus/`, are POSIX paths that mirror the source tree:

| Sheet | File |
|---|---|
| unit folder `F`, or the own files of folder `F` outside every unit | `map/F.json` |
| a unit at the project root, or the root folder's own files | `map/@root.json` |
| unlocated nodes | `map/@unlocated.json` |

Each path segment that ends in `.json` or `~`, or starts with `@`, gets a `~` added, so no source
path takes a reserved name such as `@root`. Two sheet names that are equal case-folded are an
engine fault, since some file systems ignore case.

The cover holds `periplus_cover_version: 0`; `map`, every top-level key of the map document but
`nodes` and `edges`; `unit_types`, the names the loaded packs list, sorted; and `sheets`, one row
per sheet sorted by `file`, with `file`, `folder` (or `null`), `unit` (the unit node's id, or
`null`), `nodes`, `edges` and `digest`, the first 16 hex digits of the sheet's SHA-256. A sheet is
`{"edges": [...], "nodes": [...], "periplus_sheet_version": 0}`, nodes sorted by id and edges by
`(kind, from, to)`. Cover and sheets have the text shape above.

Each sheet, and a map written as one file, is written to a temporary file `.<name>.tmp` beside it
and renamed into place, the cover last. The writer then deletes every `.json` file under `map/`
that the new layout does not hold, listed by the replaced cover or not, and the folders left
empty; it never deletes a file outside `map/`. A single file written over a cover deletes those
files first, then writes the file, so a write cut short leaves a cover whose sheets are gone,
which every read refuses. Besides those, it deletes only its own
`.<name>.json.tmp` files under `map/` that an interrupted write left, when it writes a cover or
replaces one. A map path that is a symbolic link is written through to the file it names, and a
file already there keeps its mode. `.periplus/map/` belongs to Periplus: `map` may overwrite any
file in it, and `--output` and `--out` refuse any path under it with exit 27, whether the map is
one file or a cover. After a write cut short or a `.periplus/map.json` that is not JSON, the next
`map` writes the map again.

A reader decides by content: a document with `periplus_cover_version` is a cover. It reads every
sheet the cover lists, relative to the cover's folder, and returns the map document they hold,
sorted as above. A sheet path that is absolute or holds `..`, a missing sheet, a digest that does
not match, a sheet that is not JSON, a sheet listed twice and a node in two sheets each refuse
the read with exit 30 and `run periplus map`.
An interrupted write therefore gives a refusal, never a wrong answer. `check-map` also checks a
cover's shape and each sheet's, that each node is in exactly one sheet and in the sheet the layout
gives, that each edge is in its from-node's sheet and each edge end in some sheet, that `counts`
match the rebuilt map, that each row's `nodes`, `edges`, `folder` and `unit` match its sheet and
the layout, and that no `.json` file under `map/` is unlisted.
The inputs record's `map` digest is of the cover's bytes, which hold each sheet's digest;
`fresh` also reads the sheets.

## What it must refuse

A run fails, loudly, on any of these. None of them may be a warning.

- A pack naming a type nothing in its dependency graph declares.
- Two packs declaring the same type.
- An edge whose endpoints are not legal for its kind: exit 22. The message names the edge, the
  types the kind allows at that end, the type found, and each rule that made the edge, with its
  file and line.
- Two rules that give one id types that lie on no one chain: exit 21. The message names the id,
  the types, and each rule that found it, with its file and line.
- An unknown key anywhere in a pack. Three separate silent failures in one day came from
  keys that read fine and did nothing: `on:` parsed as the boolean `true` in five rules; two
  `id:` keys in one mapping discarded 48 rule names; a duplicate `pack:` key threw away a
  whole file.
- A rule shape the engine cannot execute. The spike printed these and ran on, which is the
  minimum; refusing is better, because a map missing a third of its rules is worse than no
  map.
- A grammar version that does not match what the pack pinned, or a pinned grammar that is
  missing: exit 28, and the message names `periplus grammars install`.

`periplus validate` runs the same checks before any source file is read, over every pinned
rutter when the project pins the one named. A rutter with a schema error is refused before its
rules are checked; the other rutters' problems are still reported. A schema error prints a value
that is not text as JSON, as `null` or `[{"group": "names"}]`, and one fault at one place is
listed once.

## What it must report

- Which rules fired, and how many times each.
- How many passes the fixpoint took.
- Every rule that matched nothing. A rule that fires zero times is either dead or broken,
  and the difference matters.
- Every unresolved node, with what the rule looked for and what it found. "Unresolved" alone
  is a shrug. The entry has to read as "add an anchor for this symbol", not "unknown".

## What it must never do

**Guess.** Where a rule cannot resolve something, it emits an unresolved node recording the
attempt. It never emits an edge to a name it could not resolve. The spike did, and produced
221 call edges to bare words — `Draft -> t`, where `t` is a translation method.

**Write prose.** Nothing a model or a person wrote about the code enters the map. The
determinism gate extracts twice and byte-compares; a model writing during extraction fails on
the first run. Descriptions are a separate committed artifact keyed by node id, joined through
each node's `source_hash`. A short text a rule reads from the source, such as a declaration's
summary line, is a value it read and may sit in a node's attributes.

**Carry advice.** A pack may recommend; the map holds the count and the pack holds the note,
joined at read time.

**Depend on locale, working directory, or filesystem order.** Proven by running twice and
byte-comparing, including under a Turkish locale, where `I` does not lowercase to `i`.

## Open, and deliberately not decided here

- **Cardinality.** Nothing expresses that a class extends one class and implements many. A
  second `inherits` edge on one PHP class would sit in a map looking fine. It belongs on the
  edge kind, per pack, because Go has no `inherits` at all and a Go struct embeds many.
- **Descriptions.** The join exists, and the descriptions file has a schema,
  `schema/descriptions.schema.json`, which `periplus spec` prints with the other schemas.
- **Incremental runs.** Every run is a full run. `source_hash` is the obvious lever.
- **Addressing inside a data file.** A data rule's `each` takes a key path with a star per
  level, as `regions.*` or `handlers.*.*`, and the rutter guides describe it. This contract does
  not define the path yet.
