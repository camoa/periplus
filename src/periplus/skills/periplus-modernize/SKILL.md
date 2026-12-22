---
name: periplus-modernize
description: Marks deprecated code, bad practice and old code in a Periplus map, with small rules in the project's own rutter, then plans each fix by what reaches the marked code. Use when a project has a .periplus/map.json and the user asks to modernize or upgrade code, find deprecated code, bad practices or old patterns, plan an upgrade, or size technical debt of a kind a rule can name, such as a deprecated call or an old API. It takes names from the user, the framework's change records or a linter's report; it does not run or replace a linter or an upgrade tool.
---

# Modernize code with a Periplus map

A linter finds the line that uses an old pattern. The map adds what that line sits in: what
holds the code, what calls it, what it extends, and which routes or features reach it. So a fix
can cover what must change together. The rules are written for this project, in its own rutter.
Periplus itself does not change, and ships no list of patterns.

## Three marks

The standard set, so skills and people share the words. A team may add its own the same way.

| Mark | Means | Edge kind | Attribute | Example |
|---|---|---|---|---|
| `deprecated` | its owner will remove it or marks it deprecated; a removal version, where one exists, sets the priority | `uses_deprecated` | `deprecated` | Go's `io/ioutil`, deprecated with no removal date |
| `bad practice` | it was never right: a risk or a design fault; the risk sets the priority | `uses_bad_practice` | `bad_practice` | a query joined from strings, logic in a template |
| `old code` | it was fine when written, and a better way exists now; fixing it is a choice | `uses_old_pattern` | `old_code` | a static `\Drupal::` call in a class that could inject the service |

Sort each pattern in this order. Its owner announced removal or deprecation, with or without a
date: `deprecated`; if it is also a risk, add a `uses_bad_practice` edge to the same pattern node,
and the code carries both marks. Never right: `bad practice`. Otherwise: `old code`. A team may
sort a style rule, such as a static service call, another way; record the choice in a comment
above the rule.

Each pattern is one `<pack>.pattern` node, named in plain words. Each edge kind has
`cause: from`, from the code that uses the pattern to the pattern node. A map rule writes the
attribute on each node with that edge: one mark rule per node type the edge can start at, or one
on a parent type, such as `php.callable`, that the edge kind and attribute name. The pattern node
may carry `instead` and `removed_in`. A mark is a pointer, not a verdict: a rule sees a shape, not
the intent.
[Mark old code](https://github.com/camoa/periplus/blob/v0.14.1/docs/rutter-author-guide.md#mark-old-code)
gives the shape with a complete example.

## The loop

1. **Agree which patterns matter.** Take the names from the user, the framework's change records,
   or a linter's report the user gives you. They are input for rules: do not run the linter in
   their place. Sort each pattern into a mark, with the removal version where one exists. For
   each, find one or two real places in the code, with file and line. Agree the list first.
2. **Write the rules** in the project's own rutter under `.periplus/packs`, which depends on the
   bundled rutter for the stack: one edge rule per form of the pattern, plus its mark rules, and
   an advice rule where `instead` helps. The periplus-rutter skill says how to write each.
3. **Check and map.** Run `periplus validate PACK`, then `periplus map`. The report lists the
   rule's fires, and nothing under not executed or problems.
4. **List what carries each mark.** Run `periplus find --mark deprecated --limit 0`, and the
   same with `--mark 'bad practice'` and `--mark 'old code'`. Each place from step 1 must be in a
   list. A missing one is a form the rule misses, or a node type no mark rule covers.
5. **Read what holds it and what depends on it.** `periplus show ID` lists what holds a marked
   thing and what it uses. `periplus affected PATTERN --depth all --limit 0` lists the code that
   uses the pattern and everything that reaches it. `periplus path FROM PATTERN` shows one chain.
   For the features that reach marked code, save the set and list its entrances:

```
periplus find --mark deprecated --ids | periplus affected - --depth all --limit 0 --ids | periplus extract - --out deprecated.json
periplus find --mark deprecated --ids | periplus affected - --depth all --limit 0 --ids | periplus depth - --entrances
```

   Ask the slice with `--map deprecated.json`, as `periplus find --type drupal.route --map deprecated.json`.

6. **Plan by reach, not by line.** Group the marked code by what it shares: a class, a service,
   an entrance. Plan bad practice that is a risk first, by risk and reach; then deprecated code
   in full, by removal version, then reach; then old code where the fix pays. Where a bad
   practice is a security matter, ask a person to check the code before you report a fault. For
   each group, say what changes together, in what order, and what to test. Read the code at each
   line before you propose a change.
7. **Map again after the fix.** Copy `.periplus/map.json` first. After the change, run
   `periplus map`, then `periplus diff OLD NEW`. The edge to the pattern is gone where the code
   changed. Read every other edge the diff removes: a fix can break a link, or hide one.

## Find the shape for your stack

A tree reader, such as PHP or Go, draws the edge `from: enclosing_declaration`. A stack read as
text, such as TypeScript, React or JavaScript, names the code around the match by a span: a
value `{from: {enclosing: <span>, capture: <capture>}}` in the id, and `from: this_node`.
`periplus spec <pack> --summary` lists, under "Names a rule may use", the rutter's folders, path
values, spans with their captures, node types with their parents, and attributes with their
marks. Copy the id of a rule that already finds the same code.

## What the map cannot tell here

- A pattern no rule names is not marked. Code with no mark is not proof that it is clean.
- A rule finds only the forms it was written for. An alias or a wrapper is a new form.
- The map does not hold run-time behaviour. Read the code, and test.

## Examples

references/examples.md holds three worked projects, every file and real output:

- Drupal: a static call as old code and `user_roles()` as deprecated, in a class and a `.module` function, with one mark rule on `php.callable`.
- Go: the deprecated `io/ioutil`, with one mark rule per type.
- TypeScript and React: the deprecated `ReactDOM.findDOMNode` in a component, through a span.
