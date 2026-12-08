#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
output="${1:-dist}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
staging="$(mktemp -d)"
trap 'rm -rf -- "$staging"' EXIT
cp -R src "$staging/"
cp pyproject.toml LICENSE README.md "$staging/"
python -m build --outdir "$output" "$staging"
