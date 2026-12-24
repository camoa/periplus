# Periplus docs

Find the page for what you want to do. Each line says what the page gives you. The pages are
grouped by kind: lessons to follow, recipes for one task, facts to look up, and the reasons behind
the design.

New to Periplus? Read [Get started](../README.md#get-started), then the
[glossary](glossary.md) when a word is new.

## Tutorials

Follow these from the start to learn by doing.

- [Get started](../README.md#get-started): install Periplus, pin a rutter, make a first map and
  ask it a question.
- [Using the map with an AI agent](using-the-map-with-an-agent.md): requests to copy that make an
  AI agent use the map, and how to tell that it did.

## How-to guides

Each one solves one task.

- [Reading the map report](map-report-guide.md): read what `periplus map` reports, part by part,
  and decide where the rule for a gap belongs.
- [Extending Periplus](extending-periplus.md): what a rule can do today, and how to choose
  between a new rule, a new rutter and an engine change.
- [One word, several things](disambiguation.md): tell apart the things that share one name, and
  save the answer as descriptions.
- [Visualize the map](visualize-the-map.md): export a slice of the map and look at it in a graph
  tool.

Write a rutter. Start with the first page, then open the one that fits the rule you need.

- [Writing a rutter](rutter-author-guide.md): the files of a rutter, pinning a grammar and how
  Periplus installs it, grammar keys added to a rutter you extend, one rule of each shape, the
  exit 21 and 22 messages, how to check a rutter, code marked as old with what reaches it, and
  which ability to reach for before a workaround.
- [Text spans](rutter-author-guide-text.md): rules on text files. Spans, values from enclosing
  spans, the line of a node, a path below a folder, a project that is one unit at its root, and
  which data-rule values list a skipped row.
- [Reading the Drupal rutters](rutter-author-guide-drupal.md): parse-tree rules, read through the
  PHP and Drupal rutters.
- [Tree references](rutter-author-guide-references.md): calls read from a parse tree, tables,
  `add_table_rows`, `in_table` with `fill: qualified_name`, `encloses_for`, and every key the
  schemas accept that the engine does not run.
- [Import paths and call arguments](rutter-author-guide-imports.md): a name bound from an import
  path, import tables kept apart by name, and a call's arguments.
- [Second children and id patterns](rutter-author-guide-abilities.md): a condition on a second
  child, an id that must fit a pattern, a declared end, `within` and `not_within` with a field,
  code nested in a method or a nameless holder, every match in a docblock, every child of a tree
  node, every item of a list in one value, a docblock further back, every entry of a group in a docblock annotation, every annotation of a
  docblock, annotations and doc comments in another language, a class constant as a call's
  argument, a class a call's argument names, and the line and column in an id.
- [Map rules](rutter-author-guide-map-rules.md): rules that read the map the file rules made, run
  in passes, one hop each. A fire placed at an edge it walked, a candidate refused in a climb, a
  capture looked up in a table, an attribute from a map rule and two values under `differs`, a
  place marked as decided at run time, and a mark where an expected edge was not found.
- [Joining two stacks](joining-two-stacks.md): a third rutter that joins two stacks, such as a
  front end and its back end, through one node both sides name, so one walk crosses from one
  stack into the other.

## Reference

Look these up while you work.

- [Navigating the map](navigation.md): which command answers which question, and each command's
  options, output and exit codes.
- [Bundled rutters](rutters.md): every rutter that ships with Periplus, what it maps, what it
  depends on, and which rutters load together.
- [Settings and exit codes](settings-and-exit-codes.md): every key of `.periplus/settings.yml`
  with when to set it, and every exit code with what to do.
- [Questions and answers](faq.md): short answers to what people and agents ask, each with a
  link to the page that holds the detail.
- [Glossary](glossary.md): the words Periplus uses, each in one or two sentences, and the pairs
  that get confused.
- [Size, time and memory](scalability.md): how long a map takes to build and to ask as a project
  grows, from one set of runs, and what to do with a large map.
- `periplus spec`: the contract, printed by the tool. The schemas, the rule format, the engine,
  and what the format cannot say yet. `periplus spec <pack>` also lists each name a rule of that
  rutter may use.
- [Changelog](../CHANGELOG.md): what each release added and changed.
- [Contributing](../CONTRIBUTING.md): how to propose a rutter, run the tests and report a wrong
  map.

## Explanation

Read these to understand why Periplus works as it does.

- [How Periplus fits together](architecture.md): the five parts, what passes between them, and
  how what you learn is kept.
- [Principles](principles.md): why a new mapper, why rutters and not built-in support, and what
  the map must hold.
- [Rule composition](rule-composition.md): how small rules build on what other rules found.
- [Judging a map](mapping-quality.md): how far to trust a map, and what a map cannot tell you.
- [The evals page](evals.md): jobs done by the same agent with a map and without one, and what each side
  cost.

## For AI agents

[`AGENTS.md`](../AGENTS.md) holds the rules an agent follows in this repository or with a map.
[`llms.txt`](../llms.txt) lists the main pages for a language model. The skills that Periplus
installs with `periplus skills install` hold the fuller instructions.
