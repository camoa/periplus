# Contributing to Periplus

Periplus maps a code base with rutters, which are folders of YAML files. Most contributions are a
new rutter, a change to a rutter, or a report of a wrong map. This page says how to make each one
and how to run the tests and the checks.

## Propose a rutter

General rutters are welcome: one for a language, a framework, a platform or common software that
other projects use too. A rutter for one project's own conventions stays in that project's
`.periplus/packs`.

Improvements to the bundled rutters are welcome too, from people who use those stacks every day.
Many of them are starting points, written from what each framework exposes, and they get better
from real projects. A rutter change holds to the way every rutter maps a stack:

- **It maps the project's own code.** That is its custom code, its templates and theming, and
  its configuration, joined together, so one map can follow a route to its code, its template and
  the configuration it reads. Drupal's custom modules and themes, and a WordPress site's own
  plugins and themes, are such code.
- **It never maps the framework's code.** Drupal core, WordPress core, a library under `vendor`
  and an installed package are the boundary. A call or a name that points into them ends at a
  boundary node.
- **The framework's code is read, not mapped.** Read it to learn what it exposes to a project:
  its registration calls, attributes, hooks, events, configuration keys and template functions.
  Write rules for those shapes, and list the names it defines in the rutter, as boundary groups
  and tables, as `drupal_basic` lists Drupal core's services, hooks and events. No rule reads
  the framework's files when a map is built.

A bundled rutter lives in `src/periplus/packs/<pack>@<version>/`. The folder name gives the
rutter's name and its exact version. The `pack` and `version` keys in its `pack.yaml` give the
same two values. Most bundled rutters that make a map are named `<stack>_basic`, as `php_basic`,
`laravel_basic` and `go_basic`.

To learn how to write a rutter, read [`docs/rutter-author-guide.md`](docs/rutter-author-guide.md)
and the pages it links. Write the rutter in your own project first, in `.periplus/packs/`, and map
that project until the map holds what the code holds.

A pull request for a rutter contains:

- The rutter folder, with `pack.yaml` and its pack files.
- A list of known gaps at the top of `pack.yaml`, as comments. `laravel_basic@0.1.2/pack.yaml`
  and `go_basic@0.1.2/pack.yaml` show the form.
- In-process pytest tests of the rutter's rule shapes. Each test plants a small project and maps it
  by calling the code in the test process, not by running the `periplus` program or a script.
- When the rutter adds a stack family, one acceptance script in `scripts/demo.d` that maps a small
  project and compares the result with what it expects. `98c-go-pack.sh` and
  `98d-laravel-pack.sh` are examples. A rutter for a family that has a script updates that script
  and adds none.
- A row in the table of [docs/rutters.md](docs/rutters.md), with what the rutter finds.

A rutter that adds to a list another rutter owns adds rows to that rutter's table through
`add_table_rows`, rather than copying its rule. A bundled rutter that changes gets a new version:
rename its folder and move every pin to the new version. A change to rules alone is a patch
version. `periplus update` moves a project's pins to the versions installed, then checks the
project's own rutters.

Run `periplus validate <rutter>` before you open the pull request. A rutter that does not validate
stops the map.

## Run the tests and the checks

Install `uv`. Then, in the repository:

```
uv sync --frozen --all-extras
```

This installs Periplus, the development tools and the PHP, Go, JavaScript and Python grammars
the bundled rutters pin into `.venv`, at the versions in `uv.lock`.

Run the pytest suite:

```
.venv/bin/python -m pytest -o addopts="" -q
```

To run the suite as the CI workflow runs it, omit `-o addopts=""`. The options in
`pyproject.toml` then add `--strict-markers --strict-config`.

Run the static checks that the CI workflow runs:

```
.venv/bin/python -m ruff check .
.venv/bin/python -m mypy
```

Run the acceptance scripts:

```
ROOT=$PWD PERIPLUS=$PWD/.venv/bin/periplus bash scripts/demo.sh
```

`scripts/demo.sh` runs each executable file in `scripts/demo.d` in name order. It stops at the
first script that fails. `PERIPLUS` names the command the scripts run. A new script must be
executable, or `demo.sh` does not run it. The scripts need `python3` on the path.

Several scripts find Python by reading the first line of the `PERIPLUS` script. When the path to
`.venv` is longer than 127 bytes, uv writes a `/bin/sh` launcher there, and those scripts fail.
Clone the repository into a short path.

The CI workflow, `.github/workflows/checks.yml`, does not run the acceptance scripts. The demo run
is a person's check at the end of a task: run it yourself before you open a pull request.

## The rules a rutter holds

**No false node.** A false node or edge is a defect. A node or edge that the rutter does not make
is a limit, and the rutter states it. Until a known false result is fixed, the gap list names it
under its own heading, as `laravel_basic` does under "False results".

**A stated confidence.** Each rule declares `confidence`, as `declared`, `inferred` or `mentioned`. Use
`declared` when the file states the thing, such as a class declaration. Use `inferred` when the
rule depends on a convention, such as a folder name or a naming pattern. A rule on an explicit
declaration and a rule on a naming convention never state the same confidence.

**State every limit as observed.** A shape that the rutter does not map goes in the gap list at
the top of `pack.yaml`. Write what you saw on real code: the input, and what the map holds for
it. Do not write a guess about code you did not run.

**A gap is a rutter issue first.** Fix a gap in the rutter. Change the engine only when a rutter
cannot say what the code holds. In that case, say in the pull request what the rutter format
cannot say.

**A new version replaces the old one.** A bundled rutter at a new version replaces the folder of
the old version. Maps made with the old version must be made again.

**A change under `src/periplus/packs` bumps the version.** A bundled rutter that changes without a
new `version` in `pyproject.toml` leaves two installs with one version and different rutters.
`periplus status` prints a `rutters:` digest of the bundled packs, so the two installs still differ.

**A check or a test makes its own input.** Each test and each check writes the small project it
maps, in a temporary folder. The repository holds no site to map. Map your own projects to find
gaps, then write each gap as a small input that a check can hold.

## Report a wrong map

Open an issue at <https://github.com/camoa/periplus/issues>. The maintainers cannot see your code,
so give a case that anybody can run:

1. The output of `periplus --version`.
2. Your `.periplus/settings.yml`, and each rutter it pins, with its version.
3. The smallest set of files that shows the problem. Write new files that have the same shape as
   your code. Do not attach private code.
4. The command you ran, such as `periplus map --output map.json --format json`.
5. The wrong node or edge, from the map: its `id` or its ends, its `locations` and its
   `provenance`, which names the rutter and the rule.
6. What the code holds, and whether the map holds a false result or misses a result.

If the rutter's gap list already states the case, say so. The issue then asks for the gap to be
closed, and it is not a new defect.

## Reviewer checklist

Check each item by hand before you merge. No test checks them.

- The README badges and the tagline are current.
- The classifiers in `pyproject.toml` match the Python versions the CI workflow tests.
- A release has a `CHANGELOG.md` entry.
- Each command, rutter and link that the README names exists.
- Public text makes no verification claim, such as "checked by", "proven" or "audited".
- The release steps below stay in order.

## License

Periplus is licensed under the Apache License 2.0. See `LICENSE` and `NOTICE`. A contribution
that you submit to this repository is licensed under the same terms, as section 5 of `LICENSE`
states.

## Making a release

The workflow `.github/workflows/publish.yml` publishes Periplus to PyPI as `periplus-map`. It runs
when a tag of the form `vX.Y.Z` is pushed, and at no other time.

Set up two things once, before the first tag push:

- In the repository settings, under Environments, create the environment `pypi` and add a
  required reviewer.
- On PyPI, add the trusted publisher: project `periplus-map`, repository `camoa/periplus`,
  workflow `publish.yml`, environment `pypi`. These names must match the workflow exactly.

Then make each release in this order:

1. Bump `version` in `pyproject.toml`, and run `uv lock`. Change the tag in the skill links, the
   text `blob/vX.Y.Z/` in each `src/periplus/skills/*/SKILL.md`, to the new version. The tag does
   not exist until step 4, so those links fail until then.
2. Write the `CHANGELOG.md` entry, dated the day you write it. Set the version in the README status
   line.
3. Merge to `main`.
4. On `main`, create the annotated tag `vX.Y.Z` and push the tag.
5. The publish workflow builds the wheel and sdist and publishes them to PyPI through the trusted
   publisher. It stops if the tag does not match the version in `pyproject.toml`. GitHub asks the
   environment's reviewer to approve the run in the `pypi` environment.
6. Confirm that <https://pypi.org/project/periplus-map/> shows the version.
7. Run `gh release create vX.Y.Z --verify-tag`, with notes from the changelog entry.
   `--verify-tag` stops when the tag is not on GitHub; without it, `gh` makes a new tag from the
   head of the default branch.

A version published on PyPI can never be replaced, only yanked. To fix a mistake, release a new
version.
