#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m unittest discover tests
if command -v node >/dev/null 2>&1; then
    # The extension is JS-compatible TS; remove only Pi's import/export wrapper.
    python3 tests/node-source.py | node --check --input-type=commonjs
fi
