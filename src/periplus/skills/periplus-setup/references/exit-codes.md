# Exit codes at setup and build

`periplus init`, `status`, `update`, `map` and `upgrade` exit 0 when they finish. Otherwise the
report ends with a Problems section: each row is a code and a message, and the command exits with
the lowest code. A `map` that stops writes no map and leaves an old one as it was. Fix what the
message names, then run the command again. The codes of the commands that read a map, 29 to 34,
are in the periplus-map skill and in Navigation.

## The codes a person meets

| Code | What happened | What to do |
|---|---|---|
| 3 | A settings file named with `--settings` is not there. | Fix the path. |
| 4 | The settings file cannot be read, such as a key written twice. | Open the file named; each key once. |
| 5 | A pin names no rutter folder on the search path. It is the usual state after `periplus upgrade`: the pins still name the old versions. Also a misspelled pin, and a `name@latest` pin of a rutter that is not installed. | Run `periplus update`, which moves each pin to the installed version. For a misspelled pin, take the name and version from `periplus status`, under Candidates. For a `name@latest` pin, `update` does nothing: install the rutter, or fix the name. |
| 6 | A pinned rutter is found in two places, such as a copy of a bundled rutter in `.periplus/packs` with the same name and version. | Remove the copy, or give it another version and pin that. |
| 9 | A Python package Periplus needs is not installed. | Install the package the message names. |
| 10 | `init` found a settings file already. | Read the file and go on from it. Never delete it. |
| 11 to 14 | A rutter folder is broken: its `pack.yaml` cannot be read, or a rutter it depends on is missing, found twice or depends back on it. 13 also shows when a copy of a bundled rutter sits in `.periplus/packs`. `update` prints 11 for a pinned folder in `.periplus/packs` with no `pack.yaml`. | Fix or remove the rutter folder the message names. |
| 17 | No rutter is pinned. | Pin one under `packs`, as setup step 3 says. |
| 18 | A folder value cannot be used: it leaves the project root, as `../elsewhere`, or two loaded rutters give one folder different values. A folder name under `folders` that no loaded rutter declares stops the map too. | Fix the value under `folders`. For an unknown name, pick one of the names the message lists. When two rutters disagree, the message names both; do not pin both. |
| 19, 22 | Two loaded rutters cannot load together: one edge kind is declared two ways, one file ending is claimed by two file types, or a rutter's text name is also a settings value. | Pin one of the two. [bundled-rutters](bundled-rutters.md) says which load together. In a rutter of the project's own, it is a rutter fault: the periplus-rutter skill. |
| 16, 21, 23 to 25 | A rutter breaks its own format. | A rutter fault: the periplus-rutter skill, and `periplus validate NAME`. |
| 20 | A source file or folder cannot be read. | Fix its permissions, or exclude it. |
| 26 | A rule cannot run. Most often a rutter needs a settings value the project does not give; the message names it. | Add that value under `values`. |
| 27 | The map cannot be written to the path, or `--output` names a file under `.periplus/map/`, the folder Periplus keeps a split map in. | Fix the folder's permissions, or give `--output` another path, outside `.periplus/map/`. |
| 28 | A rutter pins a parser or grammar version other than the one installed, or one that is missing, or Periplus could not install the grammar. The message names the rutter, the package and both versions, or why the install failed. | Run `periplus grammars install`. Without access to PyPI, the grammar must come another way: tell the user. |
| 33 | No pinned rutter found a file. The section Rutters that selected no file names each folder it looked in. | Set the right folders under `folders`. |
| 35 | `periplus upgrade` failed: it cannot read PyPI, cannot tell how Periplus was installed, the upgrade did not change the version, or the new Periplus could not install the project's grammars. | Read the message. `periplus upgrade --check` prints the installed version and the newest, and changes nothing. |
| 36 | One match of one rutter pattern ran past `pattern_time_limit` seconds of processor time on one file. The message names the rutter, the rule, the pattern and the file. | Tell the user which rule is slow. Raise `pattern_time_limit` to finish this map, or fix the pattern with the periplus-rutter skill. |

Exit 2 is a bad option; `periplus COMMAND --help` lists the options.

## Examples

```
$ periplus map
```

with a pin of a version that is not installed ends:

```
Problems:
  error 5: no rutter directory is named 'drupal_next@0.1.3' on the rutter search path
```

and `periplus update` then prints `drupal_next: 0.1.3 -> 0.1.4`. A `name@latest` pin of a rutter
that is not installed ends:

```
Problems:
  error 5: no version of 'nope' is installed on the rutter search path
```

A folder value that leaves the project ends:

```
Problems:
  error 18: folder value ../elsewhere/**/src/Plugin/Action/** leaves the project root
```
