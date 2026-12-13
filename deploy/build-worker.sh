#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$root/web"
npm ci
npx next build
rm -rf "$root/deploy/dist"
mkdir -p "$root/deploy/dist"
cp -a "$root/web/out/." "$root/deploy/dist/"
cp "$root/web/src/data/benchmark.json" "$root/deploy/dist/benchmark.json"
