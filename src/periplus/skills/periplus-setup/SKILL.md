---
name: periplus-setup
description: Sets Periplus up in a project and builds its first map. It pins the rutters the project needs, sets the folders, exclusions and values only the project knows, runs periplus map, and says in plain words what the map holds and what it lacks. Use when the user says set up Periplus, install or initialise Periplus in this project, map this project, make a map of this code base, or which rutters does this project need, and when the project has no .periplus folder or no .periplus/map.json and the user asks a question a map would answer. Answering from a map that exists is the periplus-map skill.
---

# Set a project up and make its first map

A map holds what its rutters look for. Setup decides which rutters load and where they look, so
most of the map's quality is decided here. Change only files under `.periplus/`. Never write
inside the project's code.

## 1. Check the tool

Run `periplus --version`. If the command is missing, tell the user how to install it and stop:
`uv tool install periplus-map`, or `pip install periplus-map`. Do not install it without asking.

To get a newer Periplus, the order is: `periplus upgrade` first, which upgrades the tool and
refreshes the installed skills, then `periplus update` in each project, which moves that
project's pins to the new rutter versions and checks the project's own rutters in
`.periplus/packs`. A line `checked <pin>: <code>  <message>` names a rule the new Periplus
refuses; fix it with the periplus-rutter skill before you map. `upgrade` installs the grammars
the pins need; `update` installs them only when a pin moves. When the pins name rutter versions
the new Periplus does not ship, `upgrade` leaves them to `update`. A pin written `name@latest`
needs no update. Then run `periplus map`: the first map after an upgrade may rewrite every line
of the map once. A map split into `.periplus/map/` can be read only by Periplus 0.16.0 or later,
so every teammate needs that version too. Do not upgrade without asking. `periplus upgrade --check` says whether a newer release exists and changes nothing.

`periplus skills install` copies the skills that ship with Periplus into the Claude skills folder of your home folder,
replacing older copies. A teammate runs it once after installing Periplus; `periplus upgrade`
refreshes them after that.

## 2. Run init

Run `periplus init` in the project root, the folder that holds the code and its manifests.

- It creates `.periplus/settings.yml` and `.periplus/packs/`. It prints one `detected` line per
  rutter it pinned, with the file that matched.
- It prints one line per folder a pinned rutter lists places to look for, under
  `folder_candidates`: `folder` when found, `optional` when the rutter needs none, and `unplaced`
  when it found the folder nowhere. A folder found away from the
  rutter's default is written under `folders` in the settings.
- When it prints `refused` and exit 10, the project already has a settings file. Read it and go
  on from what it says. Never delete it or write it again.
- It installs the grammars the pinned rutters read code with, one `installed the grammar` line
  each, or one line that every grammar is present. Tell the user in plain words which grammars
  were installed. After you change the pins,
  run `periplus grammars install`.

Then run `periplus status`. Under Effective settings it shows the pins and folders now in force.
Under Candidates it lists every rutter Periplus can load, the bundled ones included.

## 3. Find what init could not see

A rutter is pinned only when its `pack.yaml` declares a detector that matches. The detectors of
the language and framework rutters look at the project root and its `src` or `lib` folder, so a
stack in a subfolder, such as a front end in `frontend/`, is not detected. When nothing matched,
init says so. So look at the project yourself: the manifests at the root and in subfolders, and
the file endings that hold most of the code. After the first map, a family of the project's own
code files under Files no rule read that a bundled rutter covers, such as `.js` and `.mjs` for
`js_basic`, is present and not pinned, even when it is a small part of the project.

[bundled-rutters](references/bundled-rutters.md) lists each bundled rutter, what it maps, what
it depends on, and which rutters load together in one project. For each stack you find:

- **Pinned.** Nothing to do.
- **Pinned, not wanted.** The list under `packs` is the project's to change. When the user does
  not want a rutter that init pinned, delete its line and say so.
- **Present, not pinned.** Pin it by hand under `packs`, with the version `periplus status`
  lists, exclude its built bundles, such as `static/app.js`, and map again. Tell the user why
  init missed it. For example, a JavaScript project whose scripts are
  not in `index.js`, `src` or `lib` gets:

```yaml
packs:
  - js_basic@0.0.4
```

  Two stacks that a rutter joins need that rutter alone: for a Drupal back end with a Next.js
  front end, pin `drupal_next`; it loads the other seven. bundled-rutters gives other pairs.

- **Present, and no rutter covers it.** Say so plainly, and name the files the map will not
  hold. A Ruby project is one: no bundled rutter reads Ruby. The
  [example rutters](https://github.com/camoa/periplus/blob/v0.17.0/examples/second-stack/packs)
  can be copied into `.periplus/packs`. A new rutter is the periplus-rutter skill's work. Never
  pin a rutter the project gives no evidence for.
- **Bad-code rutters.** A bundled rutter whose name ends in `_bad_code`, such as
  `drupal_bad_code`, `php_bad_code`, `python_bad_code` or `go_bad_code`, marks deprecated code, bad practice
  and old code, and init never pins it.
  Pin it beside the stack's rutter only when the user plans an upgrade or asks what is
  deprecated; the periplus-modernize skill uses it.

When init left nothing under `packs`, the settings file has no active `packs` key. Add one at the
end of the file.

## 4. Set what only the project knows

The settings file names every key, with a comment on each. [settings](references/settings.md)
says when to set each one, such as `first_party`, `extensions`, `supporting` and `re_include`,
and how to keep a second settings file for a second map. A first setup needs these:

- `folders`: where the code is, when it is not where a rutter's default says. Run
  `periplus spec <rutter> --summary` for each pinned rutter: it lists each folder name and its
  default under Names a rule may use. Check that each default exists, even when init printed
  no folder line for it. When the project keeps that code elsewhere, set the folder; for an
  `unplaced` folder too. Leave it when the project has none.
- `exclude`: what is not the project's code: generated output, vendored copies, build folders,
  and tool folders. A `.claude/` folder holds skills and their Python scripts, so add
  `.claude/**` before the first map.
  `php_basic` already leaves out `vendor` and `node_modules`, and `js_basic` and `typescript`
  leave out `node_modules`. A generated file that is read anyway can show as a skipped match.
- `values`: text a rutter cannot find for itself. `go_basic` needs the module path as `go_module`.
  `typescript`, which `react` and `nextjs` load, needs `typescript_alias_root`, the folder the
  `@/` import alias points at, from the project root: `frontend/src` for `"@/*": ["./src/*"]` in
  `frontend/tsconfig.json`. A wrong value still maps; settings says how to spot it.

Ask the user when the code alone cannot say, such as whether a folder of copied code is theirs.

For Drupal, two more cases:

- No rule reads a file of Drupal core or of a contributed module. `drupal_basic` lists core's
  services, hooks and events, and each contributed module's rutter lists that module's, so a
  listed name the code uses is a boundary node with no location. A service, hook or event no
  pinned rutter lists is unresolved: pin the rutter of each contributed module the site enables
  that has one, and name the rest as gaps.
- A module, theme or install profile that is its own repository has its `*.info.yml` file at the
  root. init detects it, but the rules name a module by the folder that holds it, so they need
  its machine name. Run `periplus init` in the module's own folder, then add
  `folders: {custom_module: .}`, or `custom_theme: .` for a theme, and
  `values: {drupal_extension: <machine name>}`, the name of its `*.info.yml` file. Run
  `periplus map` in that folder.

## 5. Build the map

Run the map and keep its report, thousands of lines, in a file under `.periplus/`. A file
elsewhere in the project is read as code.

```
periplus map > .periplus/map-report.txt
```

It reads every selected file, so it can take minutes on a large project. It is
the one command here that runs only because setup was asked for. Run it again only to fix a
setup fault it reports, or when the user asks.

When it stops, the Problems section names the cause, and no map is written:

- exit 17: no rutter is pinned. Go back to step 3.
- exit 26 naming a settings value: add that value under `values`.
- exit 33: no pinned rutter found a file. The section Rutters that selected no file names each
  folder it looked in. Set the right ones under `folders`.
- exit 5: a pin names a rutter version that is not installed, as after `periplus upgrade`. Run
  `periplus update`.
- exit 28: a grammar is missing or the wrong version. Run `periplus grammars install`. When it
  cannot reach PyPI, tell the user; do not read the code by hand in place of the map.
- exit 36: one rutter pattern ran too long on one file. Tell the user the rule it names; to
  finish this map, raise `pattern_time_limit` in the settings.

[exit-codes](references/exit-codes.md) lists every code `init`, `status`, `update`, `map` and
`upgrade` can stop with, such as 18 for a folder value, and what to do for each.

## 6. Tell the user what they have

The report lists every rule of every loaded rutter. Read one part whole at a time, as
`sed -n '/^Problems:/,/^$/p' .periplus/map-report.txt`. Read these parts:
Problems, Rutters that selected no file, Files, Files no rule read, Files outside every rutter's
folders, Files that did not parse cleanly, and Matches skipped. When Matches skipped runs past a screen, count its rows by rule
and reason in one command, and report the top counts with one example row each, never a reading
of a sample:

```
sed -n '/^Matches skipped:/,/^$/p' .periplus/map-report.txt | sed '1d;$d' | cut -d' ' -f4- | sed 's|[0-9][0-9]*|N|g' | sort | uniq -c | sort -rn | head -20
```

Then run `periplus types` for the counts by type. Tell the user,
in plain words:

- what was mapped: the main types and their counts, and the rutters that loaded;
- which files no rule read, by ending. The map knows nothing about them. A manifest such as
  `composer.json` is normal; a family of code files is a rule or a rutter still missing;
- any pinned rutter that found nothing, any skipped match and any file that did not parse;
- that a map holds what its rutters look for, so a link no rule reads is not in it.

[Reading the map report](https://github.com/camoa/periplus/blob/v0.17.0/docs/map-report-guide.md)
explains each part, and [Judging a map](https://github.com/camoa/periplus/blob/v0.17.0/docs/mapping-quality.md)
says how far to trust it.

## 7. Say what to commit and what comes next

Commit `.periplus/settings.yml`: the settings decide what the map holds. The map,
`.periplus/map.json`, is a file to commit, compare and review. A map with two or more units,
such as modules or packages, is written as a cover at `.periplus/map.json` and sheets in
`.periplus/map/`: commit that folder with the file. Periplus owns that folder: never write or
edit a file in it. To read or copy the whole map as one file, run `periplus single --out FILE`.
Commit the inputs record beside
it, `.periplus/map.inputs.json`, so that `periplus fresh` can tell whether the map still matches
the code. Commit `.periplus/packs` when it holds a rutter of the project's own.

Next steps: ask the map questions (the periplus-map skill), describe what the main things do (the
periplus-describe skill), or find what the map lacks (the periplus-gaps skill).
