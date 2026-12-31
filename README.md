<div align="center">

# Periplus

**Map your code. Understand your system. Keep what you learn.**

A deterministic, framework-aware semantic code graph, for people and AI agents.

[![checks](https://img.shields.io/github/actions/workflow/status/camoa/periplus/checks.yml?branch=main)](https://github.com/camoa/periplus/actions/workflows/checks.yml)
[![License](https://img.shields.io/github/license/camoa/periplus)](LICENSE)
[![Latest tag](https://img.shields.io/github/v/tag/camoa/periplus)](https://github.com/camoa/periplus/tags)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue)](pyproject.toml)

Status: **beta**, version 0.17.0.

</div>

> *periplus* (n.): an ancient coastal record of the ports and the distances between them.
>
> *rutter* (n.): a mariner's book of written sailing directions for one coast, from the French
> *routier*; it told a pilot what to look for before charts did.

Code stays. What a team understands about it does not. It lives in people's heads, and in AI
sessions that start from nothing every time. Periplus turns that understanding into files you
keep.

Periplus reads a code base and writes a map: the classes, routes, hooks, templates and settings
it was told to look for, and the links between them, each with the file and line where it was
found. The same code, settings and rutters, on the same version of Periplus, give the same map,
byte for byte. Making it needs no AI and no server. A person or an AI agent asks the map first, to
find where to look: what calls this, what breaks if this changes, every way a request reaches
this method. They read the code there to confirm what it does, and where the map has no answer.
What they learn is kept as rules and descriptions.

### Without a map, and with one

| Without a map | With a map |
|---|---|
| Search the code for a word | Ask the map what is linked to a thing |
| Read files to find what depends on what | Follow the links, each with its file and line |
| Work it out again in the next session | Start from the map and the descriptions, and read the code they point to |
| A different route through the code each time | The same map each time, from the same code, settings, rutters and version |
| What you learned stays in the chat | What you learned becomes a rule or a description |
| One word with several meanings, found out late | Each thing listed with its type and place, so the meanings show first |

### Five things to know

- **The engine** runs rules and writes the map. Knowledge of a language or a framework belongs in
  rutters, never in the engine. When rules cannot express a pattern, the engine gains a general
  ability that every rutter can use.
- **Rutters** hold the knowledge of one stack, such as PHP, Drupal or Laravel, as small YAML
  rules. Each rule finds one thing, and rules build on what other rules found. File names and
  settings call a rutter a *pack*: it lives in a folder named `<pack>@<version>`.
- **The map** is JSON: nodes and edges, in one file, or in a cover and one file per unit when the
  map has two or more units. Each link carries the file and line where it
  was found, and each thing found in the code carries its own. A thing only named by a link has
  none. A reference a rule found and could not resolve, or that is decided at run time, is in the
  map and marked. A thing or link that no rule looks for is not in the map, and nothing marks its
  absence: `periplus legend --missing` prints what each rutter says it does not read.
- **Descriptions** say in plain words what a thing does. They sit beside the map in their own
  file, so facts and words stay apart. `periplus stamp` ties a description of a thing to that
  thing's code, so a stamped description shows as stale once the code changes. Descriptions of
  links are not stamped.
- **Skills** teach an AI agent to use all of this: to set a project up, to answer from the map, to
  analyse code with it, to describe what it reads, to connect the docs to the code, to find what
  the map lacks, and to write the rule that fills the gap.

### What ships, and what you add

Periplus does not try to ship rules for every stack. No tool can. It ships the engine, which knows
no language, a small format for rules, and skills that let an AI agent write the rules your code
needs.

The bundled rutters show what that makes possible. Drupal is the deep stack, chosen because one
Drupal site mixes PHP, YAML configuration, templates and plugins. A second rutter, `drupal_next`,
links a Next.js front end to the Drupal site behind it. One map then follows a request from the
front end to the Drupal code that answers it. The rutters for other stacks are starting points.
[Bundled rutters](docs/rutters.md) marks each one.

When the map lacks something, that is a rule nobody wrote yet. An agent with the `periplus-gaps`
and `periplus-rutter` skills finds the gap and writes the rule in your project's own rutter. A
person can do the same with [Writing a rutter](docs/rutter-author-guide.md). From then on, the map
holds what the rule finds. [Extending Periplus](docs/extending-periplus.md#what-a-rule-can-do-today) lists what a rule can do without an engine change. A general rule, for a language, a framework or software that other
projects use too, is welcome in Periplus itself, as [Contributing](CONTRIBUTING.md#propose-a-rutter)
says. That is how Periplus grows.

The routes of [`examples/rule-composition`](examples/rule-composition) and what handles them, cut
by `periplus slice --path config/ --out routes.map.json` and drawn by
`periplus export --format mermaid --map routes.map.json`:

```mermaid
flowchart LR
  n0["inv.route::DELETE /invoices/:id (inv.route)"]
  n1["inv.route::GET /invoices/:id (inv.route)"]
  n2["inv.route::POST /invoices (inv.route)"]
  n3["inv.route::POST /invoices/:id/send (inv.route)"]
  n4["js.function::src/invoices.js:createInvoice (js.function)"]
  n5["js.function::src/invoices.js:deliver (js.function)"]
  n6["js.function::src/invoices.js:load (js.function)"]
  n7["js.function::src/invoices.js:save (js.function)"]
  n8["js.function::src/invoices.js:sendInvoice (js.function)"]
  n9["js.function::src/invoices.js:showInvoice (js.function)"]
  n1 -- "handled_by" --> n9
  n2 -- "handled_by" --> n4
  n3 -- "handled_by" --> n8
  n4 -- "js_calls" --> n7
  n8 -- "js_calls" --> n5
  n8 -- "js_calls" --> n6
  n9 -- "js_calls" --> n6
```

### What to expect

A map is not the code, and Periplus is not magic. The map holds what its rutters look for. A
link that no rule reads is not in the map, so a missing link does not show that the code has
none. The map also holds no run-time behaviour. What it gives is a steady base: the same answer
to the same question.

In the project's own runs on one code base, the work with a map was steadier from run to run. A
map improved with new rules and descriptions helped more than the map as first built. On the map
as first built, the side without a map reported more likely problems, and the first job took
longer with the map. The likely problems were counted, not tested. See
[the evals page](docs/evals.md).

### Where to go next

| You want to | Read |
|---|---|
| Make a first map | [Get started](#get-started), below |
| Ask the map questions yourself | [Navigating the map](docs/navigation.md) |
| Have an AI agent use the map | [Using the map with an AI agent](docs/using-the-map-with-an-agent.md) |
| Understand how the parts fit | [How Periplus fits together](docs/architecture.md) and [Principles](docs/principles.md) |
| Make the map hold more | [Write a rutter](#write-a-rutter), below, and [Extending Periplus](docs/extending-periplus.md) |
| Read what `periplus map` reports | [Reading the map report](docs/map-report-guide.md) |
| Judge how complete a map is | [Judging a map](docs/mapping-quality.md) |
| Find a quick answer | [Questions and answers](docs/faq.md) |
| Look up a word | [Glossary](docs/glossary.md) |
| See every page | [The docs index](docs/README.md) |

An AI agent that works in this repository, or uses Periplus in another one, starts at
[`AGENTS.md`](AGENTS.md).

## Contents

- [Get started](#get-started)
- [Why Periplus](#why-periplus)
- [What the map holds](#what-the-map-holds)
- [Write a rutter](#write-a-rutter)
- [Read the map](#read-the-map)
- [CLI reference](#cli-reference)
- [Troubleshooting](#troubleshooting)
- [Tests and checks](#tests-and-checks)
- [How Periplus behaves](#how-periplus-behaves)
- [License](#license)

## Get started

Periplus needs Python 3.11 or later. It declares support for 3.11 to 3.14.

If you work through an AI agent, do step 1, then ask the agent to set the project up, as in
[Using the map with an AI agent](docs/using-the-map-with-an-agent.md#things-you-can-ask).

### 1. Install Periplus

Install it from PyPI:

```
uv tool install periplus-map                # or: pip install periplus-map
periplus --version
```

To install a tagged version from the repository:

```
uv tool install git+https://github.com/camoa/periplus@v0.17.0
```

To install from a local copy of this repository:

```
uv tool install /path/to/periplus           # or: pip install /path/to/periplus
```

After any of these installs, run `periplus skills install` to copy the Claude skills Periplus
ships into `~/.claude/skills`. Run it again after an upgrade to replace the older copies.

#### Use the skills with other agents

The skills follow the [Agent Skills](https://agentskills.io) format: a folder with a `SKILL.md`
file. After `periplus skills install`, the folders `periplus-setup`, `periplus-map`,
`periplus-analyze`, `periplus-describe`, `periplus-document`, `periplus-gaps`,
`periplus-modernize` and `periplus-rutter` are in `~/.claude/skills`. Copy them to the folder the agent reads, and copy them
again after each upgrade. The folder `~/.agents/skills` serves four agents at once:

```
mkdir -p ~/.agents/skills && rsync -a --delete ~/.claude/skills/periplus-* ~/.agents/skills/
```

- [Codex CLI](https://learn.chatgpt.com/docs/build-skills): `~/.agents/skills`, or `.agents/skills` in a repository.
- [Gemini CLI](https://geminicli.com/docs/cli/skills/): `~/.gemini/skills` or `~/.agents/skills`, or `.gemini/skills` or `.agents/skills` in a workspace.
- [GitHub Copilot in VS Code](https://code.visualstudio.com/docs/copilot/customization/agent-skills): `~/.copilot/skills`, `~/.agents/skills` or `~/.claude/skills`, so the Claude install already works. A repository can use `.github/skills`.
- [Cursor](https://cursor.com/docs/context/skills): `~/.cursor/skills` or `~/.agents/skills`, and it also reads `~/.claude/skills`. A repository can use `.cursor/skills`.

To upgrade an install from PyPI, run `periplus upgrade`. It asks PyPI for the newest version,
finds how Periplus was installed, and runs the matching command. `periplus upgrade --check` prints
the installed version, the newest and the command, and changes nothing. To run the command
yourself, use the tool you installed with:

```
uv tool upgrade periplus-map
pipx upgrade periplus-map
pip install -U periplus-map
```

`uv tool upgrade` leaves an install pinned to an exact version, such as `periplus-map==0.5.1`,
where it is. `periplus upgrade` then says the version did not change and exits 35. For that one,
run `uv tool install periplus-map@latest`.

`periplus upgrade` refreshes the skills in `~/.claude/skills` when they are installed. After an
upgrade by hand, run `periplus skills install` again. Repeat the copy above for any other agent.
Read the [changelog](CHANGELOG.md) before you upgrade: when a bundled rutter's version changes, run
`periplus update` in each project to move its pins, and map again.

`periplus upgrade` does not change a local install. To upgrade one, pull the repository and run
`uv tool install /path/to/periplus` again. A local directory is rebuilt when `pyproject.toml`
changes or a file under `src/periplus` does. Run `uv tool install --reinstall /path/to/periplus`
for the form that always rebuilds. The command
`periplus status` prints a `rutters:` digest of the bundled rutters, so you can compare two installs.

The distribution name is `periplus-map`. Its six runtime dependencies are pinned exactly. One
package that `jsonschema` brings is compiled, so your platform needs a prebuilt wheel or Rust.

A rutter that reads code as a tree pins a grammar, and grammars are not part of the install.
`periplus init` and the first `periplus map` install the grammars the project's rutters pin, and
`periplus grammars install` does it by itself. Each comes from PyPI into a folder Periplus keeps
under the user cache folder, one line printed for each. A machine with no access to PyPI, or a CI
job run with `PERIPLUS_NO_INSTALL=1`, needs them installed another way:
[Settings and exit codes](docs/settings-and-exit-codes.md#grammars) says how.

To work on Periplus itself, run `uv sync --frozen --all-extras` in the repository. This installs
the development tools into `.venv`.

### 2. Pin a rutter

Run `periplus init` in the project folder. It creates `.periplus/`, a folder for the project's own rutters and a commented
settings file. It pins each bundled rutter whose detector matches the project, and writes the
folders it found where a rutter's default folder does not exist:

```
cd /path/to/project
periplus init
```

The settings file, `.periplus/settings.yml`, names the rutters to load, each pinned to an exact
version. A pin such as `drupal_basic@latest` follows the installed version instead, as
[Exact pins and latest](docs/rutters.md#exact-pins-and-latest) explains:

```yaml
periplus_version: 0
packs:
  - drupal_basic@0.6.2
folders:
  config: ./config/default
```

The `folders` line moves the config folder from `drupal_basic`'s default, `./config/sync`. Leave
it out when your site uses the default.

In a Drupal project, `periplus init` pins `drupal_basic@0.6.2` when `composer.json` names
`drupal/core` or `web/core/lib/Drupal.php` exists. It also pins it for a module, theme or install
profile with its `*.info.yml` file at the root, which is mapped from the folder that holds it, as
[Questions and answers](docs/faq.md#how-do-i-map-a-drupal-module-that-is-its-own-repository)
says. It also pins each contributed-module rutter, such as `webform_basic`, whose module
`core.extension.yml` lists, plus `drush_basic` for Drush commands and `drupal_js_basic` for
scripts in custom modules and themes. It prints one line per
pin with the file that matched. Where `web/modules/custom`, `web/themes/custom` or `config/sync`
do not exist, it looks for the `docroot/` and project-root versions and `config/default`. It
writes each one it finds under `folders` and prints what it chose. A folder it found nowhere is
printed as `unplaced`; declare it under `folders` yourself. The rutters that `drupal_basic`
depends on load without a pin of their own. After `periplus upgrade`, run `periplus update` to
bring the pins to the installed versions.

Outside Drupal, `init` pins `laravel_basic` when `composer.json` requires `laravel/framework`, and
`go_basic` for a `go.mod`. It pins `nextjs` when `package.json` names `next` or a `next.config`
file exists, `typescript` for a `tsconfig.json`, and `react` for a `.tsx` file in `src`. It pins
`php_basic` for PHP files in the project folder or `src`, and `js_basic` for `index.js` or scripts
in `src` or `lib`. It pins `symfony_basic` when `composer.json` requires
`symfony/framework-bundle` or `config/bundles.php` exists, and `wordpress_basic` for
`wp-config.php` or `wp-content/index.php`, with `elementor_basic` when a plugin or theme extends
Elementor. It pins `python_basic` for Python files, and `django_basic`, `flask_basic`,
`fastapi_basic` or `wagtail_basic` when the settings, the requirements or the imports name that
framework. Beside `go_basic`, it pins `gin_basic` or `echo_basic` when `go.mod` names Gin or
Echo, and `nethttp_basic` for a Go file, not a test, that calls `http.Handle()`,
`http.HandleFunc()` or `http.NewServeMux()`. It never pins a bad-code rutter. A stack in a
subfolder is not detected. When nothing matches, `init` says so.
`go_basic` needs `go_module` and `typescript` needs `typescript_alias_root` under `values`; without
them `periplus map` stops at exit 26.

### 3. Map the project

```
periplus map
```

`periplus map` writes the map to `.periplus/map.json`, where the other commands look for it.
Beside it, it writes `.periplus/map.inputs.json`, the record that `periplus fresh` reads to say
whether the map still matches the code; commit both. A map with two or more units, such as
modules or packages, is written as a cover at `.periplus/map.json` and one file per unit in
`.periplus/map/`; commit that folder too ([A map in sheets](docs/settings-and-exit-codes.md#a-map-in-sheets)). It also prints a run report. It names each rule and how often it fired, and the files
no rule read. A pinned rutter that selected no file is listed first, under `Rutters that selected no
file`, with the folders it looked in. Exit 33 means no rutter selected any file: `map` writes no
map, leaves an existing one as it was, and asks you to declare where the code is under `folders`
in `.periplus/settings.yml`. The report also names folders it could not list, files that did not parse, and rules it
could not run. The [map report guide](docs/map-report-guide.md) reads each part in turn.

### 4. Ask the map

```
periplus types
periplus find TEXT
periplus show ID
```

`periplus --help` lists every command that reads the map, grouped by what it is for.
[Navigating the map](docs/navigation.md) says which command answers which question.

An AI agent tends to skip the map and search by words. [Using the map with an AI
agent](docs/using-the-map-with-an-agent.md) gives requests to copy that make it use the map.

## Why Periplus

**What you work out is kept.** You ask the map, and the answer lists each link
with its file and line. The next question, the next session and the next person start from the
same map and from the descriptions already written. When the map lacks a link, you write the rule
once, and every later map holds it.

How the work changes:

- **Framework code is in the map.** Rutters read configuration, templates and settings files as
  they read source files. A route, a service or a hook is in the map with the code that uses it.
- **A new stack does not wait for a release.** You teach Periplus a stack it does not know with a
  rutter of YAML rules, in your own project.

The map helps as much as its rutters hold, and each rule you add makes it help more. Installing
Periplus alone is not enough.

The map is one file you commit, or a cover and the files of its units, with the inputs record
beside it that `periplus fresh` reads. Nothing serves it.
[`docs/principles.md`](docs/principles.md) gives the reasons for this design: why a new mapper,
and why rutters and not built-in support for each stack. The table compares Periplus with the
kinds of tool that page describes.

| | Periplus | A source indexer | A server-backed tool | An AI summary |
|---|---|---|---|---|
| Framework configuration and templates | Read by rutter rules, as the source files are | Little or nothing | Little or nothing | What the model happens to read |
| What you get | A JSON map to commit, compare and review | An index for the tool's own queries | A database behind a server or viewer | Ranked text made for one prompt, never saved |
| What it needs to run | The command line | The tool | A database, a server or a viewer | A model |
| A new stack | A new rutter | Code in the tool | Code in the tool | A new prompt |

## What the map holds

The map is one JSON file, `.periplus/map.json`, or for a map with two or more units a cover there
and sheets in `.periplus/map/`, which every command reads as one map. Its nodes are the things the rutters found, and its
edges are the links between them. Each edge carries the file and line where it was found, and
each node found in the code carries its own. A node only named by an edge has none. Each carries
the rutter and rule that found it, and the rule's declared confidence: `declared`, `inferred` or
`mentioned`, strongest first.

The map is made to be committed and shared, so it holds names and places, not a site's own
values. It never copies the value of an exported configuration key, an environment variable or a
connection string. Where it does copy a value the code itself ships, as a module's default, it leaves the value out when the name beside it holds a word such as `key`, `secret`, `token` or
`password`. A literal the code writes with no such name beside it can stand in an id, so a
password written in code that way is not known as one.

The engine writes five states:

- `mapped`: a rule found the thing in a file of the project.
- `boundary`: the thing is outside the project's code, and something says what it is: a rutter
  lists it or the module it is in, or a dependency file of the project names its package. For a
  name inside such a module or package, the map does not check that it is there.
- `unresolved`: the code writes the name and a rule looked for it. Nothing in the project declares
  it, and no rutter or dependency file lists it. The node records what was searched.
- `unknown_boundary`: the code does not say which thing it is. It is chosen when the code runs, as
  in `$this->$name()`, or a rule reached an end it cannot name, such as a method of a value whose
  type the code does not write. The node records why.
- `referenced`: a file names the thing, and no rule looked for where it is declared. An entity type
  Drupal core declares, such as `node`, is an example.

An unresolved name is not an error in the map. It shows a wrong name in the code, or a rule, a
rutter or a list entry that is missing. The map never fills it with a guess.

An unresolved node from a map of a Drupal site, shortened: a method calls `my_module_format()`,
which no mapped file declares.

```json
{"id": "php.function::my_module_format",
 "state": "unresolved", "type": "php.function",
 "unresolved_detail": {"rule": "php_basic/calls_function", "found": "no mapped node of this name",
   "searched_for": "my_module_format", "types_tried": ["php.function"]}}
```

The id of an unresolved method says which class the search stopped at, not which class declares
the method. `php.method::Outside\Base::m`, unresolved, says: the code calls `m` on a class whose
written parent chain leaves the project at `Outside\Base`, and the map does not know which class
declares it.

**Determinism.** The same code, settings and rutters, on the same version of Periplus, give the
same map, byte for byte. The design aims for identical maps on every machine.

<details>
<summary><strong>The map file, field by field</strong></summary>

The map holds the nodes, the edges, counts by type and by kind, the packs
loaded and the settings file used. When it holds an edge of a kind its rutter declares grouping
(`groups: true`: the edge's `from` end belongs to the container at its `to` end), it lists those
kinds, sorted, under `grouping_kinds`. `legend` holds the texts its rutters give its node types
and edge kinds, and the four `cause_..._kinds` lists sort its edge kinds by cause, as
[`periplus legend`](docs/navigation.md#legend) prints them. When a node holds
an attribute its rutter gives a mark, `marks` names the mark of each such attribute.
`part_types` names each type whose things are mostly parts of what holds them, as parameters,
with its share in percent, counted over the whole map; a slice carries it. Each node has an `id`, a `type`, a `state` and its `locations`
(file and line, empty for a node only named by an edge). Its `provenance` names the pack, the rule and the rule's declared confidence: `declared`,
`inferred` or `mentioned`, strongest first. Rules that reach one node or edge at different
confidences each keep their own row.

Each edge has `from`, `to`, `kind`, its locations, an `occurrences` count and its provenance, and
`attributes` when a rule wrote some, such as the key a form callback is registered under; an edge
found at several places with different values keeps each place's value.

- A call whose target is built at run time, such as `$this->$name()`, is a call-site node, as
  `php.call_site`, whose `attributes` hold `resolution: runtime`. The map keeps the call and draws
  no edge from it, because no rule can name the target. A node of a type a rutter marks
  `internal` serves that rutter's map rules and is left out of the written map, with every edge
  that has an end on it.
- A node that two rules type as two kinds of one type, such as two kinds of form, keeps the type
  both kinds descend from. Its `attributes` hold `type_conflict`, each candidate type with the
  pack and rule that gave it, and the map report lists it under Type conflicts.

</details>

### The rutters provided

What the map holds depends on the rutters loaded. A rutter is one of three kinds.
[Bundled rutters](docs/rutters.md) says what each maps, what job it does and what it depends on.

- **Ships with the package**, and loads by its pin alone:
  - Languages and file types: `php_basic`, `js_basic`, `go_basic`, `python_basic`, `typescript`,
    `react`, `nextjs`, `yaml_basic` and `twig_basic`, plus `js_typescript_basic`, pinned when the
    project's JavaScript calls its TypeScript.
  - Drupal: `drupal_basic`, `drupal_js_basic` and `drupal_more`, plus 16 rutters for contributed
    modules, each pinned beside `drupal_basic` when the site uses that module.
  - Other PHP frameworks: `laravel_basic`, `symfony_basic` and `wordpress_basic`, plus
    `elementor_basic`, pinned beside `wordpress_basic` when the site extends Elementor.
  - Python frameworks: `django_basic`, `flask_basic` and `fastapi_basic`, plus `wagtail_basic`,
    pinned beside `django_basic` when the site uses Wagtail.
  - Go frameworks: `nethttp_basic`, `gin_basic` and `echo_basic`.
  - Bad code, opt-in: `drupal_bad_code`, `php_bad_code`, `python_bad_code` and `go_bad_code` mark
    deprecated code, bad practice and old code. `periplus init` never pins one; pin it beside the
    rutter of its stack.
- **An example in the repository:** `python_text`, `typer_text` and `speckitty`, in
  `examples/second-stack/packs`. Copy one into `.periplus/packs`, or name its folder under
  `pack_paths`, then pin it.
- **Any other stack:** write a rutter, as [Write a rutter](#write-a-rutter) shows.

What each release added is in the [changelog](CHANGELOG.md). `periplus upgrade` refreshes the
installed skills. After an upgrade by hand, run `periplus skills install`.

## Write a rutter

A rutter for a new stack is a folder of YAML files in the project. You write it, map the
project, read what the map cannot explain, and write the next rule.

### The loop

1. Run `periplus init` in the project folder. It creates `.periplus/packs/` and the settings file
   `.periplus/settings.yml`. It pins a bundled rutter when it recognises the stack. For a new
   stack, write a first rutter and pin it, as in the example below.
2. Run `periplus map --output map.json --format json >report.json`. A map needs at least one
   pinned rutter, and with none it stops at exit 17.
3. Read the unknowns. In the report, `unread` lists the files in the rules' folders that no rule
   read, and `outside` the project files no rule's folder covers. `skipped` lists each match whose rule could not build a node or edge it emits, with the
   reason. `made_nothing` lists the data rules whose own filters left out every value they
   reached. `not_executed` lists the rules the engine cannot run, and why. In the map,
   `counts.nodes_by_state` counts the `referenced` nodes, which a file names and no rule looked
   for. It also counts the `unresolved` nodes, which a rule looked for and did not find.
4. Write a rule for those names in a rutter under `.periplus/packs/`. Pin a new rutter under
   `packs` in the settings. To build on a bundled rutter, name it in `depends`, as
   `depends: [php_basic]`. Your rutter may then use its folders, file types and types, and add
   rules. The bundled rutter's own files stay as installed.
5. Run `periplus validate <rutter>`. It names each file and place that disagrees with the schemas,
   and reports what `periplus map` refuses the rutter for before it reads a file. A rutter that
   does not validate stops the map.
6. Map again. The unknowns you covered disappear. Go back to step 3.

### Where a rutter and its settings live

A project's own rutters sit in `.periplus/packs/`, one folder per rutter, named
`<pack>@<version>`. Each holds a manifest, `pack.yaml`, and pack files: every other `.yaml` or
`.yml` file, in any subfolder.

The settings file, `.periplus/settings.yml`, holds these keys, among others. The file that
`periplus init` writes names every key Periplus reads, each with a comment, and
[Settings and exit codes](docs/settings-and-exit-codes.md#the-settings-file) lists every key with
when to set it.

- `packs`: the rutters to load, each pinned as `<pack>@<version>`. A pinned rutter's dependencies
  load without a pin of their own.
- `folders`: a new place for a folder that a rutter names. A project that keeps the example's
  lists in `todo` sets `folders: {lists: ./todo/**}`. The rules then read `todo` and every folder
  below it.
- `values`: named text values that any template of any rutter may name, such as `{module}`.
- `pack_paths`: more folders to find rutters in, relative to the project folder.
- `re_include`: globs that take back the files a rutter's `files.exclude` leaves out.
- `pattern_time_limit`: the seconds one match of one rutter pattern may run on one file, 60 by
  default. A match that runs longer stops the map with exit 36. `0` turns the limit off.

`periplus status` lists where Periplus looks for a pinned rutter: the project's
`.periplus/packs`, the user configuration directory, the bundled rutters and each `pack_paths`
folder. A bundled rutter, such as `php_basic`, loads by its pin alone.

### A complete small rutter

This rutter reads a line format invented for this example, a list of chores. A line
`chore <name>` declares a chore. `after <name>` at its end names the chore it waits for. Write
these four files in an empty folder.

<!-- example: .periplus/settings.yml -->
```yaml
periplus_version: 0
packs:
  - chores@0.0.1
```

<!-- example: .periplus/packs/chores@0.0.1/pack.yaml -->
```yaml
pack: chores
version: 0.0.1
depends: []
folders:
  lists: ./lists
files:
  types:
    chores:
      endings: [chores]
      reader: text
```

<!-- example: .periplus/packs/chores@0.0.1/rules/chores.yaml -->
```yaml
node_types:
- name: chores.chore
  id_namespace: chores.chore
edge_kinds:
- kind: waits_for
  from: chores.chore
  to: chores.chore
rules:
- rule: chore
  reads: file
  in: [lists]
  match: {file: '*', filetype: chores, text: '(?m)^chore (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: chores.chore}}]
  confidence: declared
- rule: chore_waits
  reads: file
  in: [lists]
  match: {file: '*', filetype: chores, text: '(?m)^chore (?<name>\w+) after (?<after>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: waits_for, from: this_node, to: {from: {capture: after}}}}]
  confidence: declared
```

<!-- example: lists/home.chores -->
```text
# the week
chore dishes
chore laundry after dishes
chore floors after sweeping
```

`pack.yaml` gives the rutter's name and version, a folder `lists`, and a file type `chores` for
files ending in `.chores`, read as text. The pack file declares the node type `chores.chore` and
the edge kind `waits_for`. The rule `chore` fires once per match of its `text` pattern, and the
capture `name` gives the node's id. The rule `chore_waits` adds a `waits_for` edge from that node
to the name after `after`. `periplus validate` refuses one rule that emits both the node and the
edge, so the edge has its own rule. `confidence: declared` says the file states the thing.

Run `periplus validate chores`, then `periplus map --output map.json`. The map holds exactly these
nodes and edges, each with its state or kind and its file and line:

<!-- example-map -->
```text
node chores.chore::dishes   mapped      lists/home.chores:2
node chores.chore::laundry  mapped      lists/home.chores:3
node chores.chore::floors   mapped      lists/home.chores:4
node chores.chore::sweeping referenced
edge chores.chore::laundry  waits_for  chores.chore::dishes    lists/home.chores:3
edge chores.chore::floors   waits_for  chores.chore::sweeping  lists/home.chores:4
```

`sweeping` is `referenced`: line 4 names it, and no rule looked for where it is declared. That is the kind of unknown
that step 3 of the loop finds.

### What to read next

- `periplus spec` prints the contract: the schemas, the rule format, the engine, and what the
  format cannot say yet. `periplus spec <rutter>` adds what one rutter declares and inherits.
- [Writing a rutter](docs/rutter-author-guide.md) is the guide to start with: the files of a
  rutter, one rule of each shape, and how to check a rutter. The
  [docs index](docs/README.md#how-to-guides) lists the other guide pages and what each covers.
- [Extending Periplus](docs/extending-periplus.md) helps you choose between a new rule, a new
  rutter and an engine change.
- `examples/second-stack/packs` holds three working rutters to copy.

## Read the map

The commands after the set-up group in `periplus --help` read a written map, and stop. They read the map, the descriptions file and
the source line under each row, and nothing more. Most are small commands that do one job each:
count, list or fetch one kind of answer. Two macros, `reach` and `slice`, combine them in one
reply. `periplus --help` lists them all, grouped by job, and `periplus <command> --help` gives the
options of one.

`periplus check-map` runs the full schema check that the other commands skip. The
[navigation guide](docs/navigation.md) says which command answers which question, how `--ids` and
`-` join two commands, and each command's options, output and exit codes.

### Draw part of the map

`periplus slice --out FILE` writes a piece of the map to a map file of its own, and `periplus
export` prints a map as GraphML, DOT or Mermaid. To draw a part of the map, slice it to a file,
then export the slice. A slice is a smaller map, so name it so it cannot replace the full map.

```
periplus slice --path src/Billing/ --out billing.map.json
periplus export --format graphml --map billing.map.json > billing.graphml   # open in Gephi Lite
periplus export --format dot --map billing.map.json > billing.dot           # render with Graphviz
periplus export --format mermaid --map billing.map.json > billing.mmd       # wrap in a mermaid code fence in a pull request
```

Gephi Lite handles light graphs; use Gephi for more than about 10,000 nodes. Mermaid on GitHub may
not draw a graph above 500 edges or 50,000 characters, and the export warns when it passes either.
[Visualize the map](docs/visualize-the-map.md) says more.

## CLI reference

Run each command in the project folder. These commands set up a project and build the map. The
commands that read the map are in [Read the map](#read-the-map) and the
[navigation guide](docs/navigation.md).

```
periplus init                      # create .periplus/ and a settings file, pinning the rutters and folders it finds
periplus status                    # report the settings, where each value came from, and the rutter search path
periplus spec [RUTTER] [--summary] # print the rutter contract, and what one rutter declares and inherits
periplus validate RUTTER           # check one rutter against the schemas and what map refuses it for
periplus update                    # move each pin to the installed version, then check the project's own rutters
periplus map                       # map this project and write .periplus/map.json, with a run report
periplus check-map                 # check every node and edge of the map against the map schema
periplus fresh                     # say whether the map still matches the code, settings, rutters and tool
periplus skills install            # copy the Claude skills Periplus ships into ~/.claude/skills
periplus grammars install          # install the grammars this project's rutters pin
periplus upgrade [--check]         # upgrade Periplus from PyPI and refresh the installed skills
```

`periplus validate` takes a bare `name`, or `name@version` to pick one of several copies.
`periplus update` leaves project-local and unknown pins as they are, then loads each project-local
rutter as `validate` does and prints `checked <pin>: loads` or each problem with its code; it exits
with the lowest problem code. Every command but `init`, `skills`,
`grammars`, `upgrade`, `export` and `single` takes `--format json`. `periplus upgrade` and the grammar install reach the
network. `map`, `validate`, `init` and `update` install a missing grammar unless `PERIPLUS_NO_INSTALL=1`,
or `--no-install` on `map`, `validate` and `update`, turns it off; `update` installs only when it moves a pin, and `upgrade`
installs the grammars of the project it runs in. `periplus upgrade` exits 35 when it cannot read PyPI, cannot tell how Periplus was installed, the
upgrade command fails or leaves the version as it was, the skills cannot be refreshed, or the grammars cannot be installed. Every command that reads one map takes `--map PATH`.
`periplus --version` prints the installed version, and `periplus <command> --help` gives each
command's options. `python -m periplus` runs the same commands where the `periplus` command is not
on the path. [Settings and exit codes](docs/settings-and-exit-codes.md) lists every settings key
and every exit code.

## Troubleshooting

[Settings and exit codes](docs/settings-and-exit-codes.md#exit-codes) lists every exit code, with
what to do. The ones met most often:

- **`periplus map` stops at exit 17.** The project pins no rutter, so there is nothing to map.
  Run `periplus init`, or pin a rutter under `packs` in `.periplus/settings.yml`. Exit 17 also
  marks a map that fails its own schema, which is an engine defect. Nothing is written in
  either case.
- **`periplus map` stops at exit 28: a grammar mismatch.** A rutter's `grammar` in `pack.yaml`
  pins a parser runtime or a grammar version other than the one installed, or one that is not
  installed. The message names the rutter, the package, the version pinned and the version
  found. Run `periplus grammars install`, which installs the version each pinned rutter names.
  The check runs before any source file is opened.
- **`periplus map` stops at exit 33: no file was selected.** Every pinned rutter looked only in
  folders that hold none of its files, so no map was written and an existing map was left as it
  was. The report's first section names each rutter and the folders it looked in. Declare where
  the code is under `folders` in `.periplus/settings.yml`.
- **`periplus map` stops at exit 36: a pattern ran too long.** One match of one rutter pattern ran
  past `pattern_time_limit` seconds on one file. The message names the rutter, the rule, the
  pattern's key and the file. Rewrite the pattern as
  [the text rules page](docs/rutter-author-guide-text.md#patterns-that-cannot-run-away) shows, or
  raise the limit in `.periplus/settings.yml`. No map is written.
- **A navigation command stops at exit 29, 30 or 31.** It found no map, the file is not a map,
  or the id names no node. The [navigation guide](docs/navigation.md) gives the remedy for each.

## Tests and checks

The pytest suite tests the engine and the bundled rutters. The acceptance scripts in
`scripts/demo.d` each map a small project and compare the result with what it expects. The CI
workflow behind the checks badge runs pytest on Python 3.11 to 3.14, ruff and mypy, and validates
every bundled rutter. It does not run the acceptance scripts, and it never maps a Go project.
`scripts/demo.d/99s-map-determinism.sh` maps one project in separate processes under different
hash seeds and locales, and compares the bytes of the maps. No check compares maps built on two
machines.
[`CONTRIBUTING.md`](CONTRIBUTING.md) says how to run each, and how to propose a change.

## How Periplus behaves

The engine and the map format work as follows. Each rutter's `pack.yaml` header says what it does
not map yet.

- **Keys accepted but not executed.** The schemas accept more than the engine runs, for example
  `resolution` and `excluded_tokens`. A rule with such a key does
  not run. Such a key outside a rule stops the map. `rutter-author-guide-references.md` lists every key.
- **No order among rutters.** Two rules in one rutter on one parse-tree node: the last one wins.
  Nothing settles two rutters that give one attribute two values.
- **One edge kind name for all rutters.** `php_basic` and the example `python_text` each declare
  `calls` with different ends. So one project cannot load `php_basic` beside `python_text`.
- **A runaway pattern stops the map; it is not rewritten.** A pattern is a Python `re` regular
  expression: it may use named groups written `(?<name>...)`, look-ahead, look-behind of fixed width
  and back-references, and a look-behind of varying width is refused. A pattern whose alternatives
  overlap under a repeat, as `(?:\w+\s?)+$`, can take exponential time on a line that almost
  matches. When one match runs past `pattern_time_limit` seconds, `periplus map` stops with exit 36
  and names the rutter, the rule, the pattern and the file. On Windows, which has no `setitimer`,
  nothing stops it.
- **An unresolved end keeps no guessed type.** An end that may be one of several types takes the
  parent type they share, or the type its rule names with `on_miss_type`. `periplus validate`
  refuses an end whose types share no parent and that names none.
- **Every run is a full run.** There is no incremental run.

## License

Apache License 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).

Built with AI assistance. Periplus uses no AI to make a map.
