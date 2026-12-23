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
