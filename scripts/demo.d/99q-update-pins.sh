#!/usr/bin/env bash
# `periplus update` moves a pin to the installed version and leaves the rest of the settings file,
# comments included, byte-identical. A pin to a rutter that only the project's own packs hold is
# kept. The JSON form carries the same entries. Outside a project the exit is 3.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
python="$(head -1 "$(command -v "$PERIPLUS")" | sed 's/^#!//')"
site="$work/site"
mkdir -p "$site/.periplus/packs/mine@1.0.0"
printf 'pack: mine\nversion: 1.0.0\ndepends: []\n' >"$site/.periplus/packs/mine@1.0.0/pack.yaml"
cat >"$site/.periplus/settings.yml" <<'YML'
# Kept comment, top.
periplus_version: 0

# Kept comment, above packs.
packs:
  # Kept comment, above the first pin.
  - drupal_basic@0.1.0   # kept trailing comment
  - mine@1.0.0

# Kept comment, bottom.
YML
cp "$site/.periplus/settings.yml" "$work/before.yml"

(cd "$site" && "$PERIPLUS" update --format json >"$work/report.json")
out="$(cd "$site" && "$PERIPLUS" update)" || true
[ "$out" = "kept drupal_basic@0.6.2: already current
kept mine@1.0.0: shipped from the project's own rutters
checked mine@1.0.0: loads" ] \
    || { echo "second run printed: $out"; exit 1; }
sed 's/drupal_basic@0.6.2/drupal_basic@0.1.0/' "$site/.periplus/settings.yml" | cmp - "$work/before.yml" \
    || { echo "the settings file changed beyond the pin"; exit 1; }
"$python" - "$work/report.json" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
assert [(c["name"], c["old"], c["new"]) for c in report["changed"]] == [("drupal_basic", "0.1.0", "0.6.2")], report
assert report["kept"] == [{"pin": "mine@1.0.0", "reason": "shipped from the project's own rutters"}], report
PY
cp "$work/before.yml" "$site/.periplus/settings.yml"
text="$(cd "$site" && "$PERIPLUS" update)"
printf '%s\n' "$text" | grep -qxF "drupal_basic: 0.1.0 -> 0.6.2" || { echo "text: $text"; exit 1; }

# The file `init` writes keeps its long header, double blank lines and quoted pin through an update.
mkdir "$work/init"
printf '{"require": {"drupal/core": "^11"}}\n' >"$work/init/composer.json"
(cd "$work/init" && "$PERIPLUS" init >/dev/null)
sed -i 's/drupal_basic@0.6.2/drupal_basic@0.1.0/' "$work/init/.periplus/settings.yml"
cp "$work/init/.periplus/settings.yml" "$work/init-before.yml"
(cd "$work/init" && "$PERIPLUS" update >/dev/null)
sed 's/drupal_basic@0.6.2/drupal_basic@0.1.0/' "$work/init/.periplus/settings.yml" | cmp - "$work/init-before.yml" \
    || { echo "update changed the init-written file beyond the pin"; exit 1; }
grep -qF '"drupal_basic@0.6.2"' "$work/init/.periplus/settings.yml" \
    || { echo "the init-written pin was not moved"; exit 1; }

mkdir "$work/bare"
status=0
(cd "$work/bare" && "$PERIPLUS" update >"$work/bare.txt") || status=$?
[ "$status" -eq 3 ] && grep -qF "no .periplus/settings.yml found for this project" "$work/bare.txt" \
    || { echo "outside a project: $status"; cat "$work/bare.txt"; exit 1; }
echo "update pins ok"
