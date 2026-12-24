#!/usr/bin/env bash
# Fetches Calcite's source into .deps, for the plugin SDK, and builds the server from it.
# It's the version the rounds were tested on.
# Needs git, and on your PATH a Calx from 24 December 2026 or later.
set -euo pipefail
cd "$(dirname "$0")/.."
commit=4ca2141d776c92c7dfd1d10efcda788a175299e4
mkdir -p .deps/server
git init -q .deps/calcite
if [ "$(git -C .deps/calcite rev-parse -q --verify HEAD || true)" != "$commit" ]; then
    git -C .deps/calcite fetch -q --depth 1 https://github.com/ellipog/calcite.git "$commit"
    git -C .deps/calcite checkout -qf FETCH_HEAD
    rm -f .deps/server/calcite
fi
if [ ! -e .deps/server/calcite ]; then
    (cd .deps/calcite && calx build --release src/calcite.calx -o ../server/calcite)
fi
echo "Ready. Next: scripts/package.sh"
