---
name: periplus-map
description: Answers code questions from a Periplus map, the deterministic graph of a codebase in .periplus/map.json, and saves the set of things that take part in a feature as a map file. Use when a project has a .periplus/map.json and the user asks what calls or uses this, who uses this service, what breaks if this changes, where something is defined, how A reaches B, which subscribers listen to an event, what makes up a feature, everything that takes part in X, which files take part in a feature, or for an inventory of an area such as login or invoicing. Ask the map first; read code to confirm a line or where the map has no answer.
---

# Answer code questions from a Periplus map

Using the map means following its nodes and edges to find everything that is connected and still
related to the topic. Words only find where to start. "Still related" is also when to stop: walk
until what you reach is no longer about the topic. That judgement is yours.

Know which kind of work you are doing. A **lookup** asks one question about one thing: who calls
this, where is that defined. A **set** asks for everything that takes part in something: a
feature, a flow, an area. The product of set work is a slice. Before set work, read
references/find-a-feature.md: what the work holds, a worked example, and how to keep calls few.

## Words

- A **walk by cause** follows the kinds where one thing sets off another: the walk off lists
  what a thing sets off, the walk by what sets it off. `periplus legend` prints each kind's
  cause; `none` (structure) and `touch` (points, runs nothing) are not walked.
- A **hub** has more links to follow than `--hub N`, 40 by default. A walk lists it and stops.
  It is often shared code: walk on with `--through ID` only when it belongs to the topic.
- A **shared thing** is one that code writes and other code reads: a variable handed to a
  template, a config value, a global. Writers and readers both point at it, so a walk off
  ends there. They are still connected: `periplus show THING` lists every reader and writer.
  Walk on from the readers that belong to the topic.
- A **start** is where your words land. An **entrance** sets something off, and nothing in the
  map sets it off. A slice read with `--map` is the map. `periplus depth IDS --entrances` lists
  the entrances among many ids. The periplus-describe skill means the same.
- A **slice** is a map file that `periplus slice --out FILE`, `periplus extract`,
  `periplus join`, `periplus common` or `periplus minus` writes. Commands read it with `--map`.
- The **rim** of a set is what lies one hop from it, either way, and is not in it.
- Row states: `mapped`, found in a project file; `boundary`, outside, and a rutter or a
  dependency file says what it is; `unresolved`, a rule looked and nothing declares or lists the
  name, but the link and line are real; `unknown_boundary`, the code does not say which thing:
  read it; `referenced`, a file names it and no rule looked for it. `[marks]`, such as `[not installed]`, are facts about a thing. `#` starts its
  description.

## The tools

`periplus --help` prints this list; `periplus find --help` prints one command's options. Every
option, output and exit code is in [Navigation](https://github.com/camoa/periplus/blob/v0.17.0/docs/navigation.md).

<!-- periplus-help -->
```text
set up and build:
  init         create this project's .periplus directory and a stub settings file
  status       report the settings, the rutter search path and the directories on it
  spec         print the rutter contract: the schemas, the rule format, the engine, what is open
  validate     check one rutter against the shipped schemas, then report what map refuses it for
  update       move this project's pins to the rutter versions that are installed
  map          extract the map of this project and write it
  check-map    check the written map against the map schema
  fresh        say whether the map still matches the code, the settings, the rutters and the tool
  skills       manage the Claude skills this package ships
  grammars     install the grammars this project's rutters pin
  upgrade      upgrade Periplus to the newest release on PyPI, and refresh installed skills

learn the map's words:
  types        list the node types and edge kinds in the written map
  legend       say what each edge kind and node type in the written map means

cheap counts: ask these before pulling rows:
  depth        say how far the walks from an item go, both ways, and where hubs stop them
  count        count the things ids name, by type and state, and the edges among them
  pieces       split ids into the groups that edges among them join
  files        list the files that hold a set of things, most first
  hubs         list the hubs the walk by cause from the ids stops at

fetch things and their links:
  find         find the things and edges that hold some words
  show         show nodes and the edges at each
  neighbors    list what an item sets off, hop by hop
  affected     list what sets an item off, hop by hop
  only         list what the ids set off that nothing else sets off
  members      list what a container holds, by the map's grouping kinds
  in           list the things the map holds in each file, in line order
  at           name the mapped thing at a file and line, and what holds it
  path         show every shortest chain of edges from one item to another

macros: several answers in one reply:
  reach        print depth, then what an item sets off and what sets it off, in one reply
  slice        print the piece of the map around some words, ids or a path, or write it to a file

sets and map files:
  extract      write the things ids name, and the edges among them, to a map file
  join         count or write the things and edges in any of the maps
  common       count or write the things and edges in every one of the maps
  minus        count or write the things in the first map and in no other, and the edges among them
  diff         list the things and edges added, removed and changed from one map to another
  export       print the map as GraphML, DOT or Mermaid
  single       print the map as one map file

descriptions:
  undescribed  count the main things with no description, by file, type or container
  order        list a set so that each thing comes after what it calls or uses
  stamp        write a fingerprint of its code into each node entry of the descriptions file
  stale        list the node entries whose code changed or whose node is gone

Shared options, where a command has them: --ids prints only full ids, one a line; - in place
of the ids reads them from standard input; --format json prints JSON; --map PATH reads
another map or a slice file. --limit 0 lifts the budget of find, show, neighbors, affected,
path, reach, slice and diff; the other commands print every row and take no --limit.
periplus COMMAND --help prints the options of one command.
```

When the `periplus` command is not found, as when its virtual environment is not active, run
`python -m periplus` with that environment's Python. It takes the same commands.

Each reference below says when to use an option, with one command and its reply:

| You want | Read |
|---|---|
| the map's words, `find` options, every link of one thing and the code that realizes it, what a container holds | [look-up](references/look-up.md) |
| a walk deeper, by one kind, with what a thing only points at, or across stacks; what only some ids set off | [walks](references/walks.md) |
| a slice by folder, by type or with its tests; slices combined | [slices-and-sets](references/slices-and-sets.md) |
| what changed between two maps; a drawing of a slice; the whole map as one file, for a script or a copy | [compare-and-export](references/compare-and-export.md) |
| everything that takes part in a feature | [find-a-feature](references/find-a-feature.md) |
| the code, where the map has no answer | [code-search](references/code-search.md) |

The commands are small; you combine them. By job:
- **Find starts:** `periplus find` (`--type`, `--path`, `--mark`, `--any`), `periplus at`,
  `periplus in`, `periplus members`, and `affected --depth all` from what the topic does. Run
  `periplus find WORDS` without `--type` first, and take type names only from `periplus types`.
  A `--type` that names no type in the map drops every row and every edge, so its `no matches`
  says nothing about the map.
- **Bound and plan:** cheap facts, the same each run, to decide what to read and how to slice.
  `depth` says how far each walk goes, both ways, and where hubs stop it; `hubs` names them.
  `count` and `files` say how big a set is and what it holds; `pieces`, one flow or several.
  `neighbors` lists what a start sets off, `affected` what sets it off, `reach` both.
  `neighbors`, `affected` and `slice` keep one edge kind with `--kind K`, repeated for several,
  named as `periplus legend` prints them. Before a
  slice, they should say roughly how big it will be and whether it leaves the topic; a refused or
  oversized slice means a planning question was skipped. references/find-a-feature.md shows how
  to read each reply. Leave counting and walking to the commands; spend your effort on meaning:
  which words, what is still related, what is in or out.
- **Save and combine:** `periplus slice --out FILE`, `extract`, `join`, `common`, `minus`.
- **Inspect one thing:** `periplus show`, `periplus path`.

Defaults that bound a result:
- `slice` from words takes at most 12 starts (`--starts`), favouring two of one type, and walks
  2 hops each way (`--depth`). It prints 50 things past the starts; with `--out` it holds at
  most 500, and over that writes nothing and exits 32.
- `neighbors` and `affected` walk 1 hop unless given `--depth`; `reach` and `hubs` walk all.
- `--limit` counts characters in `find` (12,000), `neighbors`, `affected` and `reach` (20,000),
  rows in `show` (50) and chains in `path` (10). `--ids` is never cut.

## Rules

- Before the first command, check that `.periplus/map.json` exists. When it does not, or a
  command exits 29, use the periplus-setup skill to build the map first.
- Ask the map first: it holds links no text search finds. A thing missing from it is a missing
  rule, not proof the code lacks it.
- Before set work, run `periplus fresh`. On exit 34, tell the user the map is older than the
  code and name the files it lists; rebuild only when asked.
- Set work always goes through a slice. Ask the user whether a saved slice for it exists, and
  read it with `--map FILE`. If none does, make one with `periplus slice --out FILE`. Save it
  under `.periplus/` and tell the user where; `periplus fresh` reads no file there. Saved
  elsewhere in the project, a map file that a rule's file pattern matches, such as one for
  `*.json`, counts as a file added, and `periplus fresh` exits 34.
- Before you say a set is complete: it is saved as a slice; it was walked from its entrances
  until what the walk reached was no longer about the topic; and its rim was read, with a
  stated reason for each thing left out.
- Read periplus output whole, or narrow it with periplus: `periplus find WORDS --limit 1` for
  the counts, `--type`, `--path`, `--ids` piped into `periplus count -`, slices. Never cut it
  with `grep`, `head`, `awk`, `cut` or a script, JSON included: they drop rows without a word.
- A cut reply names the command for the rest. It never shows that nothing else is there.
- Widen loose words yourself (login: authentication, sign in, session); drop what does not fit.
- When the words land on several things that share a name, say which one you mean before you go
  on. Ask the user when the map and the code cannot tell.
- `periplus find` prints the terms its words match before the rows, and a line for a word with
  several meanings. Rows a term names end `[term NAME]`. Pick the meaning by the term text before
  you go on; an old name leads to the thing its term names.
- Run from the folder that holds `.periplus/`, and run `periplus map` only when asked. A short
  name that fits several things exits 31 and lists their ids, the likeliest first, unless all but
  one are parts, such as parameters; paste one as printed. Never build an id by hand: its prefix depends on the node
  type, not the type column. A PHP class is `php.type::`; in Python a class is `py.class::`, a
  function or method `py::`, a field `py.variable::`. Pass a short name or paste a printed id.
- When the map and the code disagree, say so. It is a map gap; the periplus-gaps skill records it.
- Exit 28 means a grammar a rutter pins is missing or the wrong version. Run the command the
  message names, `periplus grammars install`. Do not read the code by hand in place of the map.

## Ways that tend to work

- Before you say a thing has no link of some kind, run `periplus legend --missing <rutter>`: it
  prints what that rutter does not read.
- On a map you do not know, run `periplus legend` first: each edge kind, its cause and what it
  means. A kind it lists is a fact the map holds.
- A lookup: `periplus find` on the words, then `periplus reach` or `periplus show`.
- Across stacks: an edge kind's declared cause lets a walk cross from a front end to the back end.
  `periplus path` runs from a front-end call to the route and its controller in one chain.
  A plain relative `fetch` call goes to the Next.js server, not to Drupal; [Which call shapes `drupal_next` joins](https://github.com/camoa/periplus/blob/v0.17.0/docs/joining-two-stacks.md#which-call-shapes-drupal_next-joins).
- What a change did to how things connect: `periplus diff OLD NEW` on two maps. It counts the
  things that only moved to other lines, and lists each real change with its old and new values.
- The steps from A to B: `periplus path A B`, one step a line, each with its file and line. A
  chain holds only the steps that lead to B. For what a method does after that step, run
  `periplus show` on the method: it lists every call the method makes, each with its line. A path
  is one spine. A reply that says `not a chain of calls` joins the two without one setting off the
  other: do not report it as calls. For everything that runs on the way, such as every write a request makes, walk off
  the entrance with `periplus neighbors ROUTE --depth 3`, at the depth `depth` gave, and read
  each step's calls there, not in the code.
- What breaks if a field changes: `periplus show FIELD` lists its readers, a reads-attribute kind
  with cause `touch`. Then run `periplus affected CLASS --depth all` on the class that holds it,
  for the routes and code that use it, and `periplus show CLASS` for its subclasses. No readers
  means the rutter joins no such reads: search the code for them, as references/code-search.md
  says, and tell the user.
- From a line, in an error, a diff or a search hit: `periplus at FILE:42` names the thing on
  that line and what holds it. `periplus in FILE` lists what else the map holds in that file, in
  line order.
- What touches a thing, such as a role, a permission or a config value: `periplus show THING`.
  It lists every link in and out, the `touch` kinds too, such as a role check, which no walk
  follows. `periplus find` lists only the links that hold your words, never all links of a thing.
- One slice need not hold it all. When the start count, the depth or the 500 cap gets in the
  way, make partial slices, one per entrance or part, and join them into one file:

```
periplus slice --from ENTRANCE --direction off --depth 4 --out .periplus/login-form.map.json
periplus join .periplus/login-form.map.json .periplus/login-reset.map.json --out .periplus/login.map.json
```

- Read the rim, then decide what belongs. `periplus extract` and `periplus minus` take things out:

```
periplus find --map .periplus/login.map.json --ids | periplus reach - --depth 1 --ids | periplus extract - --out .periplus/rim.map.json
periplus minus .periplus/rim.map.json .periplus/login.map.json
```

- A set that should be one flow but falls into pieces may lack a start, or a link in the map.
- The periplus-describe skill describes a thing whose code you read, and a saved set (`--map`).
- The periplus-analyze skill guides a review of the code the map named: what can go wrong.
- The periplus-document skill connects the project's docs to the map: which pages name a thing.
  For a feature as a whole, read the pages that name its things. A description says what one
  thing does; a page says how they fit. A page shows what someone wrote, not what the code does.
- When the map has no answer, or to confirm a line, see references/code-search.md.
