#!/usr/bin/env bash
# Fetches Calcite's source into .deps, for the plugin SDK, and builds the server from it.
# Dream Luck needs the `loot` provider, which no nightly has yet. Once one does, use that instead.
# Needs git, and on your PATH a Calx from 22 December 2026 or later.
set -euo pipefail
cd "$(dirname "$0")/.."
commit=924faf14c893136320dad17952ad8bab176a9a33
mkdir -p .deps/server
if [ ! -e .deps/calcite ]; then
    git init -q .deps/calcite
    git -C .deps/calcite fetch -q --depth 1 https://github.com/ellipog/calcite.git "$commit"
    git -C .deps/calcite checkout -q FETCH_HEAD
    # Without this the round server hangs when someone opens a chest with a treasure map or throws an
    # eye of ender in a world that was pregenerated.
    git -C .deps/calcite apply "$PWD/patches/calcite-structure-search.patch"
fi
if [ ! -e .deps/server/calcite ]; then
    (cd .deps/calcite && calx build --release src/calcite.calx -o ../server/calcite)
fi
echo "Ready. Next: scripts/package.sh"
