#!/usr/bin/env bash
# Builds dist/manhunt.calcite and dist/manhunt-launcher.
#   CALCITE=path/to/calcite scripts/package.sh
set -euo pipefail
cd "$(dirname "$0")/.."
calcite="$(realpath "${CALCITE:-.deps/server/calcite}")"
mkdir -p dist
calx build --plugin --release manhunt.calx -o dist/libmanhunt.so
calx build --release launcher/launcher.calx -o dist/manhunt-launcher
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/manhunt/native"
cp plugin.toml "$stage/manhunt/"
cp dist/libmanhunt.so "$stage/manhunt/native/linux-x64.so"
(cd "$stage" && "$calcite" --pack-plugin manhunt)
mv "$stage/manhunt.calcite" dist/manhunt.calcite
ls -l dist/manhunt.calcite dist/manhunt-launcher
