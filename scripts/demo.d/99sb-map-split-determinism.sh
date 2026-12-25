#!/usr/bin/env bash
# A map with two or more units is the same cover, sheets and inputs record under two hash seeds,
# two locales and two working folders. Each of the eight runs maps a fresh copy of the project into
# its own .periplus, so no earlier layout is there to shape the next. The project is a Go module
# whose packages a project pack lists as units, one sheet each. Left with one package, the map is
# one file, the same bytes as --output, and no map/ folder; with the packages back, the first tree
# is written again.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export PERIPLUS_CONFIG_DIR="$work/userconf"
mkdir "$PERIPLUS_CONFIG_DIR"
python="$(head -1 "$(command -v "$PERIPLUS")" | sed 's/^#!//')"

site="$work/pristine"
mkdir -p "$site/.periplus/packs/app@0.0.1/rules" "$site/util" "$site/internal/deep" "$site/api/v1"
cat >"$site/main.go" <<'EOF'
package main

import (
	"fmt"

	"example.com/app/api/v1"
	"example.com/app/util"
	dg "example.com/app/internal/deep"
)

type Server struct{ name string }

type Handler interface{ Serve() }

func (s *Server) Serve() { helper() }

func helper() {}

func main() {
	s := &Server{}
	s.Serve()
	util.Help()
	dg.Dig()
	fmt.Println("x")
	v1.F()
	helper()
}
EOF
cat >"$site/stack.go" <<'EOF'
package main

type Stack[T any] struct{ items []T }

func (s *Stack[T]) Push(v T) { s.items = append(s.items, v) }

func fresh() []int { return make([]int, 0) }
EOF
printf 'package util\n\nfunc Help() { inner() }\n\nfunc inner() {}\n' >"$site/util/util.go"
printf 'package deep\n\nfunc Dig() {}\n' >"$site/internal/deep/d.go"
printf 'package v1\n\nfunc F() {}\n' >"$site/api/v1/v1.go"
printf 'pack: app\nversion: 0.0.1\ndepends: [go_basic]\n' >"$site/.periplus/packs/app@0.0.1/pack.yaml"
printf 'units: [go.package]\n' >"$site/.periplus/packs/app@0.0.1/rules/units.yaml"
printf 'periplus_version: 0\npacks:\n  - go_basic@0.1.1\n  - app@0.0.1\nvalues:\n  go_module: example.com/app\n' \
    >"$site/.periplus/settings.yml"

for loc in C C.UTF-8; do
    LC_ALL="$loc" "$python" -c 'import locale; locale.setlocale(locale.LC_ALL, "")' \
        || { echo "the locale $loc is not installed"; exit 1; }
done

# The map's own files under .periplus, one per line, sorted by byte.
tree() { (cd "$1/.periplus" && find map.json map.inputs.json map -type f 2>/dev/null | LC_ALL=C sort); }

runs=()
for run in 0:C:one/site 2:C:two/deeper/project 0:C.UTF-8:two/deeper/project 2:C.UTF-8:one/site \
    0:C:two/deeper/project 2:C:one/site 0:C.UTF-8:one/site 2:C.UTF-8:two/deeper/project; do
    seed="${run%%:*}" rest="${run#*:}"
    loc="${rest%%:*}" folder="${rest#*:}"
    project="$work/run-${#runs[@]}/$folder"
    mkdir -p "$(dirname "$project")"
    cp -R "$site" "$project"
    (cd "$project" && PYTHONHASHSEED="$seed" LC_ALL="$loc" "$PERIPLUS" map >"$work/report.txt") \
        || { echo "map failed under seed $seed, locale $loc, folder $folder"; cat "$work/report.txt"; exit 1; }
    runs+=("$project")
done

first="${runs[0]}"
listed="$(tree "$first")"
[ "$listed" = "$(printf '%s\n' map.inputs.json map.json map/@root.json map/@unlocated.json \
    map/api/v1.json map/internal/deep.json map/util.json)" ] \
    || { echo "the split map holds these files:"; echo "$listed"; exit 1; }
for project in "${runs[@]:1}"; do
    [ "$(tree "$project")" = "$listed" ] \
        || { echo "the map under $project holds other files than under $first"; exit 1; }
    while read -r file; do
        cmp "$first/.periplus/$file" "$project/.periplus/$file" \
            || { echo "$file under $project differs from the one under $first"; exit 1; }
    done <<<"$listed"
done
(cd "$first" && "$PERIPLUS" check-map >/dev/null) || { echo "check-map refused the split map"; exit 1; }

# Leave the root package alone: one unit, so one file, the bytes --output writes, and the sheets gone.
mkdir "$work/kept" "$work/away"
cp -R "$first/.periplus/map.json" "$first/.periplus/map.inputs.json" "$first/.periplus/map" "$work/kept/"
mv "$first/util" "$first/internal" "$first/api" "$work/away/"
(cd "$first" && "$PERIPLUS" map >/dev/null && "$PERIPLUS" map --output "$work/one.json" >/dev/null)
[ ! -e "$first/.periplus/map" ] || { echo "the map/ folder is left with one unit"; exit 1; }
cmp "$first/.periplus/map.json" "$work/one.json" \
    || { echo "the map with one unit is not the --output single file"; exit 1; }

# Put the packages back: the first tree, byte for byte.
mv "$work/away/util" "$work/away/internal" "$work/away/api" "$first/"
(cd "$first" && "$PERIPLUS" map >/dev/null)
[ "$(tree "$first")" = "$listed" ] || { echo "the packages back wrote other files"; tree "$first"; exit 1; }
while read -r file; do
    cmp "$work/kept/$file" "$first/.periplus/$file" \
        || { echo "$file with the packages back differs from the first run"; exit 1; }
done <<<"$listed"
echo "split map determinism ok"
