#!/usr/bin/env bash
# Rewrite srwz-display.patch and srwz-display-iop.patch from the edited fast stage, check that they
# rebuild it exactly, and copy the same sources into the other stages.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD L=$PWD/SRWZ-native/local
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
make() { # <base> <stage> <patch>
    mkdir "$tmp/d"; ln -s "$1" "$tmp/d/a"; ln -s "$2" "$tmp/d/b"
    (cd "$tmp/d"; diff -urN a/ b/ || true) > "$tmp/patch"
    cp -R "$1" "$tmp/check"; patch -s -d "$tmp/check" -p1 -F0 -f < "$tmp/patch"
    diff -qr "$tmp/check" "$2"; cp "$tmp/patch" "$3"; rm -rf "$tmp/d" "$tmp/check"
}
make "$L/rgds-tuned/base" "$L/rgds-display-fast/runtime" "$root/tools/srwz-display.patch"
make "$L/rgds-tuned/src/ps2xIOP" "$L/rgds-display-fast/src/ps2xIOP" "$root/tools/srwz-display-iop.patch"
# By content, stamped now: with the edit's own time ninja misses a change older than its objects.
for stage in "$L"/rgds-display-{pgo,train}; do
    [[ -d $stage/runtime ]] || continue
    rsync -rlpc --delete "$L/rgds-display-fast/runtime/" "$stage/runtime/"
    rsync -rlpc --delete "$L/rgds-display-fast/src/ps2xIOP/" "$stage/src/ps2xIOP/"
done
